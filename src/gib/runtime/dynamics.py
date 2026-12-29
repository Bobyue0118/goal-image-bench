"""Newton rigid and flexible dynamics for both stations."""

import mujoco
import newton as nt
import numpy as np

from .world import World

DT = 0.002
FRICTION_MIX = mujoco.mjtFricMix.mjFRICMIX_GEOMETRIC
# Impedance grows from zero to 0.95 over 1 mm. Bend the curve at 0.1 mm
# so that resistance builds well before the end of the compliant layer.
CONTACT_ONSET = 0.0
CONTACT_MIDPOINT = 0.1
IMPEDANCE_RATIO = 100
NOSLIP_ITERATIONS = 10
NOSLIP_TOLERANCE = 1e-11
CONTACT_ARENA_BYTES = 256 * 1024**2
# A native auto-reset can erase a preceding allocation warning in the same step.
INVALID_SOLVE = (
    mujoco.mjtWarning.mjWARN_CONTACTFULL,
    mujoco.mjtWarning.mjWARN_CNSTRFULL,
    mujoco.mjtWarning.mjWARN_BADQPOS,
    mujoco.mjtWarning.mjWARN_BADQVEL,
    mujoco.mjtWarning.mjWARN_BADQACC,
)


class InvalidPhysics(FloatingPointError):
    """An incomplete solve must escape the bridge's recoverable tool errors."""


def _check_solver(data, start):
    counts = data.warning.number
    for warning in INVALID_SOLVE:
        if counts[warning]:
            raise InvalidPhysics(f"MuJoCo {warning.name} at {start:.6f} s")


def configure_contacts(m):
    # Start each normal constraint continuously at first touch. With a
    # nonzero onset, sliding friction can repeatedly unload the support
    # and switch it back on with a large force at almost zero overlap.
    m.geom_solimp[:, 0] = CONTACT_ONSET
    m.geom_solimp[:, 3] = CONTACT_MIDPOINT
    m.opt.fricmix = FRICTION_MIX
    # Resolve static tangential loads without soft-constraint creep.
    # Keep Coulomb limits active on every surface.
    m.opt.noslip_iterations = NOSLIP_ITERATIONS
    m.opt.noslip_tolerance = NOSLIP_TOLERANCE
    m.geom_solref[:] = [0.005, 1.0]
    # Newton supplies a 10 cm proximity band. Only physical contacts are needed.
    m.geom_gap[:] = 0.0
    m.geom_condim[:] = 6
    m.geom_friction[:, 1:] = [0.003, 0.001]


def _configure_flexes(m, world):
    flex = m.eq_type == mujoco.mjtEq.mjEQ_FLEX
    cloth = world.meta.get("cloth", {})
    elastic = sum("net" in row or "knit" in row for row in cloth.values())
    if flex.sum() != len(world.cords) - elastic:
        raise ValueError("Missing flex equality")
    m.eq_solref[flex] = [0.005, 1.0]
    m.eq_solimp[flex] = [0.98, 0.999, 0.001, 0.5, 2.0]
    connectors = np.flatnonzero(m.eq_type == mujoco.mjtEq.mjEQ_CONNECT)
    for kind in ("cord", "cloth"):
        for name, row in world.meta.get(kind, {}).items():
            if "anchor_equality" not in row:
                continue
            bodies = [m.body(f"particle_{world.cords[name].start + a['node']}").id for a in row["attached"]]
            selected = connectors[np.isin(m.eq_obj1id[connectors], bodies)]
            if len(selected) != len(bodies):
                raise ValueError(f"Unexpected connector count for {name}")
            for field, values in row["anchor_equality"].items():
                if field not in ("solref", "solimp"):
                    raise ValueError(f"Unknown anchor equality parameter {field}")
                getattr(m, "eq_" + field)[selected] = values
    for name, span in world.cords.items():
        row = cloth[name] if name in cloth else world.meta["cord"][name]
        if "surface_contact" not in row and "edge_equality" not in row:
            continue
        (i,) = np.flatnonzero(m.flex_vertadr == span.start)
        if m.flex_vertnum[i] != span.stop - span.start:
            raise ValueError(f"Incorrect flex mapping for {name}")
        if "surface_contact" in row:
            for field, values in row["surface_contact"].items():
                if field not in ("priority", "friction", "solref", "solimp"):
                    raise ValueError(f"Unknown flex contact parameter {field}")
                getattr(m, "flex_" + field)[i] = values
        if "edge_equality" in row:
            (j,) = np.flatnonzero(flex & (m.eq_obj1id == i))
            for field, values in row["edge_equality"].items():
                if field not in ("solref", "solimp"):
                    raise ValueError(f"Unknown flex equality parameter {field}")
                getattr(m, "eq_" + field)[j] = values
    if world.meta.get("cloth_table_contact"):
        top = m.geom("cloth_table").id
        (i,) = [
            j
            for j in range(m.ngeom)
            if j != top
            and np.array_equal(m.geom_size[j], m.geom_size[top])
            and np.array_equal(m.geom_pos[j], m.geom_pos[top])
        ]
        if m.geom_conaffinity[i] & m.flex_contype[0] or m.geom_contype[top]:
            raise ValueError("Overlapping table collision masks")
        spec = world.meta["cloth_table_contact"]
        spec = {} if spec is True else spec
        if set(spec) - {"solref", "solimp", "mix_fingers"}:
            raise ValueError("Unknown cloth-table contact parameter")
        m.geom_solref[top] = spec.get("solref", [0.004, 1.0])
        m.geom_solimp[top] = spec.get("solimp", [0.05, 0.9998, 0.00025, 0.1, 2.0])
        mix_fingers = spec.get("mix_fingers", False)
        dominant = m.flex_priority[0] and not mix_fingers
        m.geom_condim[top] = 3 if dominant else 6
        m.geom_friction[top] = (
            m.flex_friction[0] if dominant else np.sqrt(m.flex_friction[0] * m.geom_friction[i])
        )
        if mix_fingers:
            # Match the geometric friction of the original hand contact while
            # letting the sheet normal dominate the soft finger response.
            tips = [j for j, body in enumerate(m.geom_bodyid) if m.body(body).name in world.finger_bodies]
            if (
                m.flex_priority[0] != 1
                or not tips
                or not np.all(m.geom_friction[tips] == m.geom_friction[tips[0]])
            ):
                raise ValueError("Expected a single finger friction profile")
            m.flex_condim[0] = 6
            m.flex_friction[0] = np.sqrt(m.flex_friction[0] * m.geom_friction[tips[0]])


class _RigidSolver(nt.solvers.SolverMuJoCo):
    def _init_flexes(self, model, spec, shape_mapping, particles):
        # Newton runs this hook before compilation even for a rigid-only model.
        spec.memory = CONTACT_ARENA_BYTES
        return super()._init_flexes(model, spec, shape_mapping, particles)


class _FlexSolver(nt.solvers.SolverMuJoCo):
    """Compile permanent ball joints to flex points, before the stretch equalities."""

    def __init__(self, model, *, world, **kwargs):
        self.cloth = bool(world.meta.get("cloth"))
        self.cloth_table = world.table if world.meta.get("cloth_table_contact") else None
        self.fold_limits = []
        for k, row in world.meta.get("cloth", {}).items():
            sl = world.cords[k]
            for a, b, distance, *upper in row.get("fold_limits", ()):
                (limit,) = upper or [1.0]
                if not (0 <= a < b < sl.stop - sl.start and 0.0 < distance < limit <= 1.0):
                    raise ValueError(f"Invalid fold limit for {k}")
                self.fold_limits.append((sl.start + a, sl.start + b, distance, limit))
        self.attachments = [
            (world.cords[k].start + link["node"], link["body"])
            for kind in ("cord", "cloth")
            for k, row in world.meta.get(kind, {}).items()
            for link in row.get("attached", ())
        ]
        super().__init__(model, **kwargs)

    def _init_flexes(self, model, spec, shape_mapping, particles):
        # CPU contacts and surface constraints share MuJoCo's precompiled arena.
        if self.cloth:
            spec.memory = CONTACT_ARENA_BYTES
        for i, body in self.attachments:
            eq = spec.add_equality(objtype=mujoco.mjtObj.mjOBJ_BODY)
            eq.type = mujoco.mjtEq.mjEQ_CONNECT
            eq.active = True
            eq.name1 = f"particle_{i}"
            eq.name2 = body
            eq.data[:3] = 0.0
            eq.solref = [0.005, 1.0]
            eq.solimp = [0.98, 0.999, 0.001, 0.5, 2.0]
        bodies = super()._init_flexes(model, spec, shape_mapping, particles)
        if self.cloth_table is not None:
            # Give flex contacts a separate normal compliance on exactly the
            # same finite tabletop. Robot and rigid contacts keep the original.
            table = self.cloth_table
            size = np.array([table["length"], table["width"], table["thickness"]]) / 2
            pos = [0.0, 0.0, table["height"] - size[2]]
            (top,) = [
                g
                for g in spec.geoms
                if g.type == mujoco.mjtGeom.mjGEOM_BOX
                and np.allclose(g.size, size)
                and np.allclose(g.pos, pos)
            ]
            (sheet,) = spec.flexes
            bit = sheet.contype
            if not self.cloth or top.contype or not (top.conaffinity & bit):
                raise ValueError("Expected one cloth on a fixed YAM table")
            top.conaffinity &= ~bit
            spec.worldbody.add_geom(
                name="cloth_table",
                type=top.type,
                pos=top.pos,
                quat=top.quat,
                size=top.size,
                contype=0,
                conaffinity=bit,
                priority=2,
                rgba=[0.0] * 4,
            )
        # A finite-thickness fold cannot collapse its opposite vertices onto
        # one another. Knit edges can also have finite tensile slack.
        for i in sorted({v for a, b, _, _ in self.fold_limits for v in (a, b)}):
            spec.body(f"particle_{i}").add_site(name=f"sheet{i}", size=[0.0001] * 3, rgba=[0.0] * 4)
        for a, b, distance, limit in self.fold_limits:
            t = spec.add_tendon(
                limited=1,
                range=[distance, limit],
                solref_limit=[0.004, 1.0],
                solimp_limit=[0.55, 0.9995, 0.00045, 0.15, 2.0],
            )
            t.wrap_site(f"sheet{a}")
            t.wrap_site(f"sheet{b}")
        return bodies

    def _update_tendon_limit_gains(self):
        # Direct spec constraints already have final limit gains. They have no
        # Newton tendon indices and no Newton motor attributes to synchronize.
        if self.fold_limits and not hasattr(self.model.mujoco, "tendon_solref_limit_mode"):
            if (
                self.mj_model.ntendon != len(self.fold_limits)
                or (self.mjc_tendon_to_newton_tendon.numpy() != -1).any()
            ):
                raise ValueError("Unexpected driven tendon alongside passive folds")
            return
        super()._update_tendon_limit_gains()


class Dynamics:
    def __init__(self, folder, *, world=World):
        self.world = w = world(folder, False, "cpu")
        self.solver_substeps = w.meta.get("solver_substeps", 1)
        if type(self.solver_substeps) is not int or self.solver_substeps not in (1, 2, 4):
            raise ValueError("Expected 1, 2 or 4 solver steps per 2 ms drive command")
        self.control = w.model.control()
        self.a = w.state
        self.b = w.model.state()
        if w.meta.get("cloth"):
            # Apply the same zero gap during compilation, before MuJoCo's first
            # forward pass allocates contacts between each triangle and fixture.
            w.model.shape_gap.zero_()
        solver = _FlexSolver if w.cords else _RigidSolver
        self.solver = solver(
            w.model,
            **(dict(world=w) if w.cords else {}),
            use_mujoco_cpu=True,
            enable_multiccd=True,
            iterations=30,
            cone="elliptic",
            impratio=IMPEDANCE_RATIO,
            integrator="discrete" if w.meta.get("cloth") else "implicitfast",
        )
        _check_solver(self.solver.mj_data, 0.0)
        m = self.solver.mj_model
        assert m.body_gravcomp.sum() > 0
        configure_contacts(m)
        if w.meta.get("cloth"):
            # Discrete integration handles the flex bending forces in the solve.
            m.opt.noslip_iterations = 0
        if w.cords:
            _configure_flexes(m, w)
        self.q = self.control.joint_target_q.numpy()
        self.qd = self.control.joint_target_qd.numpy()
        self.record_substep = None

    def step(self):
        # Preserve the 500 Hz drive and external wrench sample periods. A
        # finer contact solve still records every individual integration step.
        n = self.solver_substeps
        for i in range(n):
            start = self.solver.mj_data.time
            self.solver.step(self.a, self.b, self.control, None, DT / n)
            _check_solver(self.solver.mj_data, start)
            if i + 1 < n:
                self.b.body_f.assign(self.a.body_f)
                self.b.particle_f.assign(self.a.particle_f)
            self.a, self.b = self.b, self.a
            if self.record_substep is not None:
                self.record_substep(self.solver.mj_data)

    def snapshot(self):
        return self.a.joint_q.numpy().copy()

    def contacts(self):
        from gib.stations.camera import TABLE_Z

        model, data = self.solver.mj_model, self.solver.mj_data
        contacts = []
        wrench = np.empty(6)
        for i, contact in enumerate(data.contact):
            if contact.dist > 0:
                continue
            mujoco.mj_contactForce(model, data, i, wrench)
            names = [
                model.body(int(model.geom_bodyid[g])).name
                if g >= 0
                else mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_FLEX, int(f))
                for g, f in zip(contact.geom, contact.flex, strict=True)
            ]
            contacts.append(
                dict(
                    bodies=names,
                    normal_N=float(wrench[0]),
                    distance_m=float(contact.dist),
                    xyz=(contact.pos - [0.0, 0.0, TABLE_Z]).tolist(),
                )
            )
        return contacts
