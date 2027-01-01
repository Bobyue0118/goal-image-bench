# Why the stopwatch needs a Newton extension

The scene API can add a flexible cable, fixed housings and free bodies. A free key cap drops to the bottom of its well. A counterweighted hand still needs an axle, a drive and a brake. None of these can be supplied by the scorer, which runs after the session, or by a light that follows a pose.

## Mechanical model

The patch is local to the task's `_FlexSolver`. The flexible object is the signal lead running between the remote and the clock. Its two ends are pinned at the boots. Its nodes, contacts and flex constraints run through the standard implementation.

* Each moving pointer is a balanced rigid body. Two body-to-world point constraints on its local z axis leave the shaft free to turn. These bearings sit in a stationary case under a collision-enabled crystal.
* Each 75 g key rides in a spring guide. The lateral stiffness is 18 kN/m. The axial spring is 850 N/m with 14 N s/m damping and a preload equal to the cap's weight. A rotational spring and damper resist tilting. The solid deck limits downward travel to 11 mm.
* The first 6 mm stroke latches the stop circuit for the rest of the episode. A shallow touch leaves the circuit armed. A long press, release, rebound or subsequent press cannot restart either motor.
* On release the stem parks 3 mm below its running position. A pawl catches it as it returns through 3.15 mm. Further compression loads a one-sided stop with 0.15 mm clearance, 24 kN/m stiffness and 38 N s/m damping. The stop can yield under load. The irreversible circuit keeps the reading even if a hard impact pushes the cap past 6 mm again. Both latch and pawl state travel with the simulator's idle checkpoints.
* The two motors in a lane share that switch. The motor torque about each spindle is its polar inertia times 250 per second times the difference between demand and measured angular velocity. Demand is clockwise at one revolution per second for the sweep and one per 30 seconds for the register, or zero for braking. The same short response time on start and brake lets the integrated angle record running time.

The normal 2 ms drive uses two 1 ms Newton substeps. All applied loads are confined to the three caps and six rotors. The solver reads their current poses and velocities, and the opening axes and spring seats. It never reads a goal, desired stopping time, robot command or score. It changes no body pose or velocity directly. The driver, robot, wrist protection, camera, timing and scoring harness are unchanged.

## Reproduction and controls

Run `gib verify tasks/photo_finish` in a clean checkout. The CLI checks both digests and applies the patch to a private copy. Inspect the hand and key poses in either reference record. For a control, remove the simulator declaration and the two simulator files in a scratch copy. Use the same scene and play the same public actions. For the rigid-only control also omit the call to `signal_lead` and set `solver_substeps=1`. The base driver's second substep copies a particle buffer which is absent in a rigid-only scene.

| Offline Newton control | Observable result |
| --- | --- |
| Stock solver, cable in place | All three keys bottom out about 11.26 mm below their opening positions before the first press. The unmounted hands fall and the actions score 0. |
| Cable removed, stock rigid solver, one substep | Again the keys fall about 11.26 mm, the hands lose their axes and the actions score 0. |
| Wired instrument with the patch | Each key returns to the 3 mm detent. All six pointers stop. The same motions score 1. |
| Repeat the red press twice more, with 0.4 and 0.6 s dispatch delays | Red keeps its first reading. The other two pairs continue running. |

Run `python tasks/photo_finish/test_latch.py` for a CPU-only regression. A shallow probe precedes three full press-and-release cycles per lane. The test restores an idle checkpoint after each first stroke and compares the two hands before and after each retry. It also checks key travel, isolation of the running lanes and wrist protection.

The electrical switch and motor feedback are idealized. The model omits the internal gear train, contact bounce, battery and wire resistance. The spring guide represents a bushing fixed to the panel. The enclosure and console are mounted to the station.
