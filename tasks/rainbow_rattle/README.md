# Rainbow rattle

Build a wooden roller that traps two loose beech balls. Twelve dyed staves join a pair of round maple wheels. Each wheel has twelve blind sockets on one face and a walnut journal on the other.

The **open** view shows the colour order and where the balls go. **Closed** shows how the second wheel fits. **Rattle** and **reverse** show the finished roller on its two bearings, viewed from opposite sides. Only the assembled result matters. Any assembly order is valid.

## Parts and fixtures

All sixteen loose parts are free rigid bodies under gravity. Both wheels are whole, 161 mm in diameter and 25 mm thick. Each stave is 154 mm long and 11 mm across. The sockets are 17 mm deep on a 130 mm pitch circle. A 19 mm flared mouth guides the chamfered end into a 12.2 mm bore. The collision model approximates each round socket with eight flats. Adjacent sockets share convex wall sections, with a continuous plate behind the holes. The exposed span of a fully seated stave is 120 mm.

At the start one wheel rests face up on a bored assembly pedestal. Its downward journal fits inside the pedestal. The other wheel lies face down on a low rest that supports its solid centre. Four shallow wooden pads between sockets protect each drilled face when laid flat and provide flat surfaces for the grippers. The twelve staves stand on their own ends, six on each side. Two 59.2 mm balls sit to the left. The stand at the rear has a pair of open, flared forks. The pedestal, rest and stand are fixed to the bench.

The stock dual YAM uses contact alone. The joints are a dry fit. There are no latches, magnetic forces or scripted object motions. The model covers assembly and bearing support. It does not simulate sound or gluing.

## Scoring

The score is the fraction of 48 points retained throughout the final 0.4 seconds. A robot contact above 0.005 N disqualifies the touched part for that sample.

| Feature | Points | Check |
| --- | ---: | --- |
| Seated ends | 24 | One per occupied socket. Insertion depth must be 13–18 mm, axial error at most 7°, and radial error at most 2 mm at both the face and the tip. Two ends assigned to the same socket earn nothing there. |
| Colour order | 12 | One per stave in the correct place around the wheel. Both ends must be seated. The best common cyclic shift and reading direction are used. |
| Captured balls | 4 | Two per ball with its centre at least 27 mm inside both faces and within 52 mm of each wheel axis. There must be no two consecutive missing staves. |
| Bearing support | 8 | Four per journal seated on a fork. Each wheel must have load-bearing contact at the bearing seat and be within 6 mm axially, 3.5 mm radially and 4° of its target axis. |

The two wheels are interchangeable, as are the two balls. The assembled roller may turn about its axle. The balls may roll freely inside. One missing stave leaves a 54 mm gap, too narrow for a ball. Two missing neighbours open an escape route.

## Reference motion

The reference calls only the public `move_j` tool. Each waypoint gives the six joint angles and normalized opening of the left arm, then the same seven numbers for the right. The arms pick the two far central staves individually, insert four pairs in succession with one stave in each hand, then insert the two near central staves individually. The left gripper loads the balls one at a time. The right gripper grasps the remaining wheel by its journal and lowers it onto all twelve exposed tips.

For the final move each arm pinches a wheel at the rim between sockets. The grippers maintain inward pressure while lifting clear of the pedestal. They tip the cylinder through 90° and roll it about its axis to stay within joint limits, lower both journals into the forks, release and withdraw. The external camera covers the whole path, including the highest point of the turn. The two wrist views show the fit between the fingers and each wheel.

## Checks

A reference replay using the stock physics engine took 114.21 seconds. The first eight calls left 1, 2, 4, 6, 8, 10, 11 and 12 staves seated in the lower wheel. The score stayed at 12/48 until the second wheel captured the balls, then rose to 40/48. Both journals settling into the forks brought it to 48/48. During the final call and settling period all 24 ends stayed engaged for 622 recorded samples. The shallowest insertion was 14.59 mm.

For a physical negative control, omit the tenth call, which picks up the second ball. Starting from the same loose parts, the robot completed the roller and mounted both journals. The second ball stayed on the table. The resulting score was 46/48.

Separate scoring checks on copies of the completed trace gave 46/48 for exchanging two colours and 38/48 for removing two neighbouring staves. Exchanging the two balls or reversing the colour cycle preserved full credit.

## Provenance

This task adapts the author's AsPictured D12 rainbow rolling rattle. It preserves the full end wheels, independent staves, socket pattern, colour cycle and two captive balls. The assembly pedestal is separate from the forked stand to give the two arms room to turn the roller. The contributor created the geometry, procedural wood textures, inlays and arm trajectories for redistribution with Goal Image Bench. The shared station provides the robots, table and lighting under the existing notices in `THIRD_PARTY.md`.
