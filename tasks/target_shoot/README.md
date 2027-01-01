# Rolling digit target

A Franka Panda operates a compact target range. Three vertical wheels carry numbered bullseyes and rotate continuously through a six-point-four-second cycle. A chrome spray gun is aimed at the centre of the gold wheel. The single amber button beside the arm controls the ball's launch speed. A deeper stroke gives a higher initial velocity.

The instruction plate reads **HIT GOLD TARGET 7 AT 08.400 s**. The robot must press the button, release it, and send the ball through the barrel so that it contacts the centre bullseye of the gold wheel, whose large centre numeral is 7, at the pictured rolling phase. The red and blue wheels are moving distractors. A contact with either one earns no credit.

## Reading the goals

* `goal` shows the three wheels at the required phase, the stopped button, and the ball touching the gold bullseye.
* `range` is an axial view of the numbered faces. The large centre numerals identify the red, gold and blue distractor wheels. The smaller numbers around each ring make the rolling phase visible.

The target wheels are mounted on a rigid backboard. Their front faces stand in the XZ plane and their axles point toward the robot. The projectile starts inside the muzzle at `NOZZLE` and travels along +Y. It is a 14 mm lacquered ball. The button has a 14 mm usable stroke and a return spring. Its first full stroke starts one projectile launch. The speed curve is monotone, saturating at 8.8 m/s. The physics model applies the launch impulse from the measured depth and then leaves the ball to Newton gravity and target collision.

## Scoring

The target contact must be with `target_gold`, the normal force must be positive, and the contact point must lie near the gold centre. The button must have been touched and released during the final 0.25 s. The impact time and wheel phase are scored continuously.

| Evidence | Full credit | Zero credit |
| --- | ---: | ---: |
| Impact timing | within 10 ms | 120 ms or later |
| Rolling phase | within 10 ms equivalent | 100 ms equivalent |
| Centre hit | within 8 mm | 30 mm radial error |

The final progress is the minimum of the timing and phase credits, multiplied by the centre credit. A wrong wheel, a held button, a grazing rim contact, or a projectile that misses the target gives zero.

## Checks

Run these commands from the checkout root.

```sh
python tasks/target_shoot/test_score.py
python tasks/target_shoot/test_launch.py
gib check tasks/target_shoot
gib verify tasks/target_shoot
```

The task-specific Newton patch adds the rolling-wheel bearings, motor feedback, button guide, launch impulse, and projectile gravity support. It does not inspect the goal, score, robot commands, or target identity. The scene remains fully physical and the scorer only reads the terminal record.

## Provenance

All range geometry, target artwork, textures, labels, button hardware and reference waypoints were created for this task. The three face textures are procedural artwork with original number layouts. The station, robot, lighting and rendering pipeline are supplied by Goal Image Bench.
