# The boat that built its bridge

Build a dry arch from fifteen loose wooden toys. The blue packet boat serves twice. Its inverted hull carries two inner arch stones while the mason fits the key. Once the five stones can carry their own weight, the boat comes out, turns upright and returns below the road. A red coupe parks above it.

## Reading the pictures

- **Initial.** Each of the fifteen parts starts on the tabletop, clear of every other part. The initial image and all live observations use the standard dual YAM external and wrist views at their native resolution. The first two goal pictures use close-ups for the external view.
- **Goal 1 (intermediate) · Centering.** The open gap at the crown shows where the key will go. The inverted boat's cabin rests on the small timber stand. Its hull matches the sloping undersides of the two inner stones.
- **Goal 2 · Crossing.** The red key closes the gap. The road stripes align across the joints and the coupe straddles the crown. The boat now faces the wave marks, upright and just forward of the stand.
- **Goal 3 · Standard observation.** The same final arrangement appears in the full station view with both wrist feeds. The road runs left to right. The upright boat sits under the car with its blue paddle box towards the front edge of the table.

## Construction and control

All fifteen bodies move freely under gravity. There is no mounting plate or fixed bridge. The blue-green canal block raises both the boat stand and the boat's final berth to the height of the two independent piers. Each ramp is cut from a single wedge of wood. The arch transfers the crown load out through the haunches, springers and seats to the piers. Friction at the dry joints resists outward thrust. There are no magnets, inter-body constraints or simulation patches.

The reference solves the two arms' kinematics offline and sends twelve synchronized `move_j` paths. One hand sets the canal block on the table and the other places the stand. The arms lift both piers together. The left arm places its green seat while the right arm stays home. Then the right arm places the other seat with the left arm clear. Both arms fit the ramps together. The left hand turns the boat a quarter turn off its broadside to set it cabin down on the stand. The arms fit the two springers, then the two haunches. The left hand seats the key and approaches the boat horizontally. It pinches the paddle box above and below, backs clear of the arch and rolls the boat 180° in free space. The boat lands on the canal and the right hand parks the coupe.

The visual timber has rounded edges and a seeded grain pattern. Convex collision cuts retain the original flat bearing faces. The cabin and paddle box have their own contact hulls. Each of the car's four rigid wheel discs has a convex collider. Inlays, hubcaps, windows and thin brass details are cosmetic. The goal is a static display. The coupe does not drive and the painted canal contains no liquid.

## Progress

The score is the sum of the following marks divided by 100. A bearing requires direct contact with at least 0.015 N of normal force at a recorded sample. Contacts between samples can be missed.

| Component | Points | Evidence |
|---|---:|---|
| Canal | 3 | The canal rests on the table and lines up with the supported trestle or at least one seated pier. |
| Trestle | 3 | The little timber stand bears on the canal. |
| Piers | 6 | Each pier rests on the table in its position beside the water. |
| Seats | 6 | Each green seat rests on its pier. |
| Ramps | 6 | Each ramp rests on the same pier as its corresponding seat and rises toward the arch. |
| Centering | 15 | The inverted boat rests on the trestle before closure for 5 points. Each haunch bearing on the boat adds another 5. |
| Springers | 8 | Each outer arch stone bears on its green seat. |
| Haunches | 8 | Each inner stone bears on its springer. |
| Key | 8 | The tapered key bears on the inner stones, with 4 points per side. |
| Self-support | 15 | The two load paths from the key through haunch, springer, seat and pier to the table are complete. The arch is clear of the boat. |
| Boat | 11 | The packet rests upright on the canal, clear of the arch, with its paddle box toward the waves on the front. |
| Car | 11 | The coupe rests on the arch at the crown. |

The bridge can move or turn as a whole on the tabletop. For the final assembly the scorer tries the canal centre and its marked front, then the line between the pier centres in each direction. It keeps the highest total using one common position and heading for all pieces. Table height and gravity stay fixed. A canal by itself earns no points.

Matching pairs use whichever one-to-one assignment gives the higher sum of pose scores. The piers, seats, trestle, key and car can turn 180° about vertical. Opposite ramps, springers and haunches can exchange places with a half-turn. A pose earns full credit through 5 mm and 5°. Translation and rotation credit each decrease linearly, reaching zero at 20 mm and 25° respectively. The weaker value counts.

The centering mark uses the best ten consecutive samples before the first time the key bears on both inner stones in the arch. To establish closure, all three pieces must be clear of the tabletop and fit the pictured crown relative to the key in plan, with their heights measured from the table. A collision among loose parts cannot close the arch. The scorer measures the temporary arrangement relative to the canal. The trestle must bear on the canal and the canal on the table. The boat, stand, canal and any credited haunch must be free of the grippers. Both haunches must bear on the hull together for all 15 points. Reopening the arch cannot earn a missed centering mark.

Other marks use the final thirteen samples, about 0.4 seconds at 30 Hz. Each credited joint needs both pieces released and in contact throughout. Each must stay within 1.5 mm and 2.5° of its own terminal pose. The weaker pose across the joint and across those samples sets the mark. Each side earns its own share. A break lower down can lose the separate self-support mark while preserving credit for joints higher up. For self-support the weakest joint across both load paths counts.

## Checks

Run `gib check tasks/keystone_bridge` and `gib verify tasks/keystone_bridge`. Pass either resulting reference directory to `python tasks/keystone_bridge/test_score.py`. The script reads the trajectory and tests perturbations on copies. It finds the first loaded closure from the recorded contacts and poses without assuming a motion number.

The first half second of the CPU replay showed no contacts between pieces. All fifteen parts rested on the table. Checks of all 105 pairs of collision shapes at the start and at 0.5 seconds found at least 27.9 mm of separation.

The bridge scored 0.55 with both haunches resting on the inverted packet. Seating the key raised this to 0.63. The load transferred off the boat during withdrawal. With the boat upright on the canal, the score reached 0.89. Parking the coupe brought it to 1. Starting the record at the first closure yielded 0.85 because there was no earlier evidence of centering.

Before closure, the inverted hull carried at least 0.35 N from each haunch over the final thirteen samples of the ninth motion. At the end, the car bore on the key and the right haunch. Both paths from the key to the table remained loaded while the boat supported no stones.

A separate physical simulation omitted key insertion and withdrew the boat. Both haunches fell onto the table. The result scored 0.58 for the foundations, springers, earlier centering and upright boat. It received no points for haunches, key, self-support or car.

In the replay tests, moving the assembly 79 mm along one table axis and −38 mm along the other while turning it 57° preserved full credit. Exchanging either pair of arch stones with the required half-turn also kept full credit. Removing the load between one seat and its pier reduced the result to 0.82. The missing joint lost three points and the broken load path lost fifteen. Other seated joints kept their marks.

## Provenance

Adapted from the author's D03 task in the AsPictured assembly collection. This design uses loose piers, seats, approaches and a canal block, with a timber stand under the cabin in place of lowering wedges. All geometry, grain and inlays are generated locally by `scene.py` and `workshop.py`. No external textures, meshes, photographs or model-generated images are distributed. The original artwork is contributed for redistribution with this task. The stock station and renderer retain their existing terms as recorded in `THIRD_PARTY.md`.

The review image in `assets/rollout-final.png` is the full terminal video frame of the selected Astra High run at 882.338641 s. The car rests on the inner stones while the red key remains on the table. The upright boat and timber stand still carry part of the load. The image is excluded from the robot’s inputs.
