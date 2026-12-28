# Rainbow rattle

Build a wooden roller that traps two loose beech balls. Twelve dyed staves join a pair of round maple wheels. Each wheel has twelve blind sockets on one face and a walnut journal on the other.

The **open** view shows the colour order and where the balls go. **Closed** shows how the second wheel fits. **Rattle** and **reverse** show the finished roller on its two bearings, viewed from opposite sides. Only the assembled result matters. Any assembly order is valid.

## Parts and fixtures

All sixteen loose parts are free rigid bodies under gravity. Both wheels are whole, 161 mm in diameter and 25 mm thick. Each stave is 154 mm long and 11 mm across. The sockets are 17 mm deep on a 130 mm pitch circle. The mouth is 19 mm across. It narrows over the first 4.5 mm to a straight 12.2 mm bore. The collision model approximates each round socket with eight flats. Adjacent sockets share convex wall sections, with a continuous plate behind the holes. The exposed span of a fully seated stave is 120 mm.

At the start one wheel rests face up on a bored assembly pedestal. Its downward journal fits inside the pedestal. The other wheel lies face down on a low rest that supports its solid centre. Four shallow wooden pads between sockets protect each drilled face when laid flat and provide flat surfaces for the grippers. The twelve staves stand on their own ends, six on each side. Two 59.2 mm balls sit to the left. The stand at the rear has a pair of open, flared forks. The pedestal, rest and stand are fixed to the bench.

The stock dual YAM uses contact alone. The joints are a dry fit. There are no latches, magnetic forces or scripted object motions. The model covers assembly and bearing support. It does not simulate sound or gluing.

## Scoring

The score is the fraction of 48 points retained throughout the final 0.4 seconds. A robot contact above 0.005 N disqualifies the touched part for that sample.

| Feature | Points | Check |
| --- | ---: | --- |
| Seated ends | 24 | One per occupied socket. Each tip must enter 13–18 mm. The rod axis must pass within 2 mm of the socket axis at the start of the straight bore and at the tip. Two ends assigned to the same socket earn nothing there. |
| Colour order | 12 | One per stave in the correct place around the wheel. Both ends must be seated with at most 7° of axial error at each wheel. The best common cyclic shift and reading direction are used. |
| Captured balls | 4 | Two per ball with its centre at least 27 mm inside both faces and within 52 mm of each wheel axis. There must be no two consecutive missing staves. |
| Bearing support | 8 | Four per journal seated on a fork. Each wheel must have load-bearing contact at the bearing seat and be within 6 mm axially, 3.5 mm radially and 4° of its target axis. |

A loose stave can lean in the socket before the other wheel braces it. Insertion depth starts at the wheel face. The first radial check is 4.5 mm below that face, where the flare ends. Checking there and at the tip bounds the axis error along the entire inserted length inside the straight bore. The geometric fit and release must persist for the full 0.4 s. A stave needs contact above 0.005 N at least once in that interval, in the straight bore or on its floor, from 4.5 mm below the face and within the octagon’s 6.60 mm outer radius. A single end needs contact in its own socket. An aligned bridge can bear on either end while the other briefly unloads. A tip resting on the rim or floating in the hole earns nothing. Only aligned pairs count towards colour order and ball retention.

The two wheels are interchangeable, as are the two balls. The two yellow staves (`rod2` and `rod10`) may trade places. Their end faces have overlapping hues in the open view, and their apparent brightness changes with the viewing angle. The scorer applies one colour assignment to the entire ring. Each occupied socket and each paired stave can earn credit only once.

The assembled roller may turn about its axle. The balls may roll freely inside. One missing stave leaves a 54 mm gap, too narrow for a ball. Two missing neighbours open an escape route.

## Reference motion

The reference calls only the public `move_j` tool. Each waypoint gives the six joint angles and normalized opening of the left arm, then the same seven numbers for the right. The arms pick the two far central staves individually, insert four pairs in succession with one stave in each hand, then insert the two near central staves individually. The left gripper loads the balls one at a time. The right gripper grasps the remaining wheel by its journal and lowers it onto all twelve exposed tips.

For the final move each arm pinches a wheel at the rim between sockets. The grippers maintain inward pressure while lifting clear of the pedestal. They tip the cylinder through 90° and roll it about its axis to stay within joint limits, lower both journals into the forks, release and withdraw. The initial image and all live observations use the station’s fixed external and wrist cameras. The four goal images use separate external views to show the sockets, colour order and bearing seats.

## Checks

A reference replay using the stock physics engine took 114.21 seconds. The first eight calls left 1, 2, 4, 6, 8, 10, 11 and 12 staves seated in the lower wheel. The score stayed at 12/48 until the second wheel captured the balls, then rose to 40/48. Both journals settling into the forks brought it to 48/48. During the final call and settling period all 24 ends stayed engaged for 622 recorded samples. The shallowest insertion was 14.59 mm.

A physical probe left the first stave clamped at 15.35 mm of insertion, with less than 0.5 mm of radial error at the start of the straight bore and at the tip. It scored zero. In another probe the released stave stood upright on solid wood between two holes, also scoring zero.

In a misassembly test the arms inserted four staves, then lowered the second wheel with an 8 mm sideways offset in its target. Three lower ends and one upper end still fit and carried load. One lower tip missed the axis by more than 2 mm. The only stave seated in both wheels leaned more than 12° relative to each wheel axis, so it earned no colour credit. This scored 4/48.

For a physical negative control, omit the tenth call, which picks up the second ball. Starting from the same loose parts, the robot completed the roller and mounted both journals. The second ball stayed on the table. The resulting score was 46/48.

On copies of the completed trace, exchanging the two yellow staves preserved 48/48. Swapping red (`rod0`) and blue (`rod4`) gave 46/48. Removing either yellow stave gave 45/48, with two ends and one colour match missing. Removing two neighbouring staves gave 38/48. Exchanging the balls or reversing the colour cycle preserved full credit.

## Provenance

This task adapts the author's AsPictured D12 rainbow rolling rattle. It preserves the full end wheels, independent staves, socket pattern, colour cycle and two captive balls. The assembly pedestal is separate from the forked stand to give the two arms room to turn the roller. The contributor created the geometry, procedural wood textures, inlays and arm trajectories for redistribution with Goal Image Bench. The shared station provides the robots, table and lighting under the existing notices in `THIRD_PARTY.md`.

The full final frame of the selected Astra High run appears in `assets/rollout-final.png`. At 882.442 s, all twelve rods have entered the first wheel, but the second wheel rests on their tips. The two forks remain empty.
