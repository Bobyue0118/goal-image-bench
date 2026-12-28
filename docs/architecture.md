# Architecture

One task folder is the unit of contribution, validation and versioning. A checkout contains the platform, fixed station assets and its dependency lock. The command line is the same on contributor and reviewer machines. No server or model token is needed to render a task, verify a reference, replay decisions or recompute a score.

| Layer | Responsibility |
|---|---|
| `src/gib/registry` | Parse manifests, identify inputs, run author entry points, build private material modules and validate release records |
| `src/gib/sdk` | Author-facing scene data and external camera calibration |
| `src/gib/embodiments` | Official device registry, tool schemas, station construction, observation composition, published limits and camera mounts |
| `src/gib/stations` | Shared resources, calibration math, USD export and the Isaac Sim RTX worker |
| `src/gib/runtime` | Compile rigid and flexible geometry, create Newton models and apply fixed controllers |
| `src/gib/validation` | Compare images, read privileged records and check progress |
| `src/gib/evaluator` | Orchestrate reference, model and replay through the same controller, audit and timing path |
| `src/gib/agents` | Restricted script environment and a trusted client that reissues frozen public actions |
| `vendor/` | Pinned robot descriptions, SimpleRUA transport, scheduling and native CLI integration |

## Execution boundary

The CLI resolves the task and optional patch before importing the runtime. Scene construction runs in a short-lived Python subprocess with a filtered environment. It writes numerical geometry and label-specific layouts.

Newton's `SolverMuJoCo` runs dynamics on the CPU. SAPIEN supplies the Franka pose and Pinocchio kinematics helpers. The YAM covers and recessed lettering are visual meshes only. The URDF hulls determine arm collisions.

Both stations use Isaac Sim 5.0 RTX in synchronous RealTimePathTracing mode with frame generation disabled. Preview, image verification, references, model observations, recordings and replays share the renderer. Newton exports visual geometry through ViewerUSD once. A private socket sends body and camera transforms, rope segments and cloth vertices to one dedicated Kit process. Each exposure updates every view from the same sample. Kit renders at zero simulation delta with the timeline paused. Newton alone advances physics.

The platform owns the lighting, white oak maps and wrist mounts. The external camera can change per label. Kit assumes square pixels, so the renderer covers the full field using the shorter pixel focal length and resamples the corresponding raster axis to recover the requested pinhole intrinsics. Static labels and frame zero use fresh render products with physics held fixed for lighting convergence. Motion uses one synchronized capture per exposure.

## Runtime ownership

The evaluator resolves a station once. Static registration is a closed list maintained by the platform. It accepts no author-provided device code. The controller translates commands to drive targets and reads measurements. Only the runtime advances Newton. Both stations use the [same protection policy](../protocols/deployment-v2.md#whole-robot-protection). Physical retreat never restores the world or clears render history.

Each idle checkpoint combines Newton integration and scratch state, controller state and the protection history. Checkpoints belong to one world and one action boundary. Restore the last solver interval privately to rebuild derived contacts. The public observation, rendering input and privileged scoring record are separate projections of the physical sample. None of those projections is used to restore physics.

During a rewindable live evaluation the driver may advance physics, render and encode at up to 0.95× while waiting for a tool call. The recorder withholds tentative packets, observations and scores. An anticipated wrist limit stops tentative advancement. Recompute that interval on the confirmed timeline. A cut keeps every exposure through the requested time. If only physics advanced too far, the renderer stays untouched. Otherwise the encoder starts a new prediction chain, the renderer recreates the camera render products and clears accumulation. Up to seven valid exposures warm the new temporal filters. Reauthoring unchanged cloth face counts alongside positions and bounds invalidates stale Kit mesh buffers. The last three observations and one spare retain original RGB. A deeper cut can require rebuilding the delivery tail and its matching video packets. No discarded exposure is published. Lighting noise can differ after a cut.

The evaluator supplies the goals in manifest order, then the actual initial camera observation, with public calibration and robot information. It owns the evaluation clock and motions. The model's script interpreter sees its working directory and read-only observations. Scoring receives a separate copy of the state log and goal coordinates through a short-lived process. No author scoring function participates in the online controller.

The task digest includes the code, assets, configuration, ordered goal list, images and any patch. The root task README and generated evidence index are excluded to avoid a self-reference. The platform identity hashes the installed source and station data. Run records include the engine versions, station, task, time limit and material identity. Use the frozen checkout and lockfile for reproduction.

## A task-specific Newton patch

Keep a clean copy of the benchmark revision for verification. Develop your change in a separate Git branch or worktree. Include the difference in this task's `sim/changes.patch`, together with `sim/reason.md` explaining its motivation, observable effects, reproduction and comparisons with the baseline. The submission PR changes only the task folder.

From the development branch, export a plain unified patch against the selected clean base. Write it to the task folder in the clean worktree.

```sh
git diff "$BASE" -- src/gib/runtime/cord.py src/gib/runtime/fabric.py src/gib/runtime/dynamics.py > "$TASK_DIR/sim/changes.patch"
sha256sum "$TASK_DIR/sim/changes.patch"
```

Run `gib doctor` in the clean worktree for the Newton base digest. Set `base_sha256` and `patch_sha256` in the task's optional `[simulator]` table to those two digests. Run preview, verify and eval from that clean worktree. The per-run copy is rebuilt from the clean base and the declared patch every time. The loader fails on changed digests or unexpected paths. Removing the simulator table also requires removing its patch.

Changes are limited to `cord.py`, `fabric.py` and the bodies of `_configure_flexes` and `_FlexSolver` in `dynamics.py`. The official driver, robot limits, force and velocity controls, wrist mounts, render pipeline, score harness and time accounting remain fixed. Keep Newton as the physics engine. A solver that writes a desired result, changes the robot or inspects the goal to produce forces is ineligible.

The path and syntax checks catch mistaken edits. They cannot establish the semantics of arbitrary Python. A patch runs inside the simulation process. Code review, separate credentials and an isolated machine or disposable environment are essential before evaluating outside submissions. A local receipt or digest establishes internal consistency only. The maintainers' own rerun is the independent measurement.

### Optional idle restoration for flexible solvers

Tasks with a physics patch run serially by default, including in `gib suite`. Declaring `rewindable = true` under `[simulator]` tells the evaluator that the patch supports restoration. The operator must also pass `--lookahead` to `gib eval` to enable it. Serial runs skip restoration probes and snapshot capture.

To declare restoration support, implement both methods on the task's `_FlexSolver`.

- `save_state(self)` returns a dictionary with string keys and numeric NumPy arrays covering all additional state, including random or integration history that affects future motion. A solver with no additional state can return an empty dictionary.
- `restore_state(self, state)` restores those fields without advancing time or publishing an event. The platform copies arrays in both directions.

When an operator enables lookahead on a patch, the platform tests the initial interval twice from a restored state and checks the saved arrays at each restore. A missing declaration or failed validation stops that run. Reviewers must also compare recorded actions through contacts and multiple cuts against `--no-lookahead`. An initial check cannot prove all later solver behavior. The default Newton path already covers rigid, rope and cloth state. Most tasks need no patch.

## Adding an official station

Register the built-in ID in `src/gib/embodiments/__init__.py`. Implement `Embodiment` and `MotionController`, including a distinct calibrated sensor per arm and a feasible whole-station retreat planner. Keep task parsing free of simulator dependencies. Test tool schemas, published measurements and camera crops against the implementation. The registration is private to the platform. Task folders cannot supply executable station classes.
