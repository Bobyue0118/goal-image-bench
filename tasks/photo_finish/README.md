# Photo Finish

A Franka Panda has six minutes to stop three running splits on a tabletop racing stopwatch. Each button works **once**. The first full stroke must stop its pair of hands within **±10 ms** of the pictured reading. The three lanes start at different elapsed times.

## Reading the goal

The long red, gold and blue hands share a hundred-division track. Each turns clockwise once per second. The three matching small hands count whole and fractional seconds, turning once in 30 seconds. Each physical button stops its own pair. The dial reads “ONE PRESS EACH” and the switchplate reads “PRESS ONCE” and “NO RESET”. A lit lamp after release marks a locked split.

* [Finish](images/finish.png) shows the required state in the same 960 × 720 view as the [initial scene](images/initial.png), with the arm at home.
* [Dial](images/dial.png) shows the same instant along the spindle axis. Read the individual sweep tips against the chapter ring and match each to its smaller register. The full view alone makes neighbouring register marks hard to distinguish.

All three long hands can look right while a split is off by one or more whole seconds. For example, the red hand and blue register both point towards the upper right. They belong to different circuits. The image specifies six orientations on unnumbered scales, including where the tips fall between marks, and which small reading belongs to each sweep. The robot chooses the order, route and timing. Before committing to a press, the robot may wait for another complete 30-second turn. Once stopped, a split stays fixed even if the robot presses again. The other lanes continue independently.

## Physical setup

This is a deck timer with a 380 mm case, comparable to a [15-inch portable pace clock](https://www.sprintaquatics.com/COMPETITOR-15-PACE-CLOCK/productinfo/616/). The stand inclines the dial 38° above the table. A clear 3 mm lens protects the balanced hands. The fixed 346 × 207 mm remote carries three 54 mm plungers at 102 mm pitch, with 76 mm surrounds. For scale, round panel switches are sold in [63 mm](https://plexishop.it/en/buttons/25158-illuminated-dome-pushbutton-with-white-led-63mm-3a.html) and [100 mm](https://www.botnroll.com/en/arcade/552-big-dome-push-button-blue.html) sizes. These are original parts, with visual detail such as knurling, trim, fasteners and dial printing attached to the structural meshes.

The cradle and console are fixed on a rubber-backed mat. A flexible 8 mm lead lies on the mat between two strain reliefs. The first 6 mm stroke opens the motor circuit for the rest of the episode. A shallow touch leaves the switch armed. When the cap returns to its 3 mm detent, a mechanical pawl supports it against subsequent presses. The [Newton extension](sim/reason.md) models the switch, pawl, spring guides, axle bearings and drive torques.

The reference closes the gripper and makes top-down Cartesian moves. Its dispatch delays account for approach, key travel and camera feedback. A joint move returns the arm to its opening configuration. Nothing in the simulation waits for a target angle.

## Progress

Each lane contributes one third. The one-press rule is enforced by the physical switch at 1 ms substeps. Later contact can temporarily prevent a stable release but cannot change the recorded time. A positive-force robot contact with its cap must have been recorded. For the last 0.25 s the cap must be released and seated within 0.4 mm of its stopped detent. The hands must remain on their axles and the recovered time must remain within 0.2 ms of the terminal reading throughout that interval. Moving past a target or holding a key down earns nothing for that lane.

The scorer measures clockwise twist relative to the goal poses. The fast difference gives the fractional second. The slow difference resolves the nearest whole second, with a consistency check of 3 ms. It wraps the signed result over 30 seconds and rounds to the nearest microsecond. This reads a stopped mechanical state even when the switch closed between 30 Hz images. A very brief contact entirely between exposures could go unrecorded.

| Absolute error on a valid stopped split | Share of that lane |
| --- | ---: |
| 1 second or more | 0.10 |
| 1 second down to 100 ms | Linear from 0.10 to 0.35 |
| 100 ms down to just outside 10 ms | Linear from 0.35 towards 0.70 |
| 10 ms or less, inclusive | 1.00 |

## Checks

Run these commands from the checkout root in the benchmark environment.

```sh
python tasks/photo_finish/test_score.py
python tasks/photo_finish/test_latch.py
gib check tasks/photo_finish
gib verify tasks/photo_finish
```

Both independent reference runs used 10 public motions in 11.61 s and scored 1.0. The red, gold and blue errors were −1 ms, −2 ms and −1 ms in both. Each press produced six or seven consecutive contact samples. No wrist protection event was recorded.

The [latch regression](test_latch.py) uses the simulated Panda. A 2.71 mm touch left red running. After pressing each key once, two further attempts per key reached depths of 4.65–4.84 mm below the original seats. All six attempts left the corresponding reading unchanged to the scorer’s microsecond precision. Restoring an idle checkpoint preserved the lock.

A separate 360 s idle run left all switches open. The lead moved less than 0.8 mm at the sampled checkpoints. After allowing for the motor's initial 3 ms phase lag, the largest sampled error on a register was below 0.06 ms. The time model and tolerances refer to simulated time. Physical hardware would require calibration of its own actuator and switch latencies.

Offline public-motion checks changed only the wait before the blue press. A 12 ms extra delay produced an 11 ms late reading and 0.8987037037037037 overall. A one-second extra delay left the blue sweep in the same place, but the small register advanced a division. The result fell to 0.7000925925925926. The scorer tests cover both edges of the window, a 30-second wrap, quaternion sign, press order, contact, release, a passing hand, axle displacement and inconsistent registers.

## Credits

All instrument, switch, stand and mat geometry and collision proxies were created for this task. The three locally packaged print textures are original artwork. The printed labels and the two thin, extruded dial legends use Lato by Łukasz Dziedzic, under the SIL Open Font License 1.1. No font files or manufacturer assets are included. The task code and artwork may be redistributed under the repository's MIT license. The robot, table, lighting and rendering pipeline come from Goal Image Bench. The review frame in `assets/rollout-final.png` is excluded from simulation and scoring.
