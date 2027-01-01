# Why the range uses a Newton extension

The scene API supplies rigid mesh bodies and a flexible cable, but it does not provide a motorized rolling target, a guided plunger, or a projectile launch impulse. The patch stays local to the task's `_FlexSolver` and leaves the station, controller, camera, collision reporting and scoring harness unchanged.

## Mechanical model

* Each vertical target is a 104 mm disc on a 60 mm axle. Two connect equalities per disc hold the axle at the backboard while leaving one twist axis free. A tachometer-like torque drives all three wheels at one revolution per 6.4 seconds. Their phases are independent and the wheels continue rotating after a hit.
* The 48 mm amber button is a 14 mm vertical plunger. A planar guide and return spring keep it over the printed control plate. The first measured stroke starts the launch. Its depth maps monotonically to 3.2–8.8 m/s and is sampled once at launch, so the robot must choose both a time and a depth.
* The 14 mm ball is supported at the muzzle before launch. The launch force is applied over 24 ms along the barrel axis. After that impulse the ball is a normal Newton body under gravity and collision response. The patch never moves the ball directly, reads a target name, reads a goal pose or reads the scorer.
* Checkpoint state includes whether the launch has fired, the elapsed impulse time and the selected launch speed. Replaying a prefix therefore preserves the same physical episode.

The standard 2 ms drive uses two 1 ms Newton substeps. Applied loads are limited to the three wheel torques, the button spring and the projectile launch/support forces. The solver has no access to robot commands beyond the measured body poses and velocities.

## Reproduction and controls

Run `gib verify tasks/target_shoot` in a clean checkout. Both official reference runs hit the gold wheel at 8.400 s with 0.112 mm centre error and 3.55 ms phase error. A 30 ms delayed partial reference still contacts the gold wheel but scores 0.7878787818, demonstrating that timing and rolling phase matter. Replacing the target contact with either red or blue, holding the button during the final quarter second, or grazing the outer ring scores zero.

The electrical button and motor feedback are idealized. The model omits internal bearings, air drag, barrel rifling and contact bounce. The projectile speed curve represents a calibrated spray mechanism and should be treated as simulated hardware.
