# Rainbow rattle

Build a wooden roller that traps two loose beech balls. Twelve dyed staves join a pair of round maple wheels. Each wheel has twelve blind sockets on one face and a walnut journal on the other.

The **rattle** view shows the final state. Both journals rest in the forks and the arms have let go. The front rods and the wheels obscure part of the colour sequence. The **open_intermediate** view shows the complete ring and both loose balls before the second wheel closes the cage. Only the final assembly is scored. Any assembly order is valid.

## Parts and fixtures

All sixteen loose parts are free rigid bodies under gravity. Both wheels are whole, 161 mm in diameter and 25 mm thick. Each stave is 154 mm tip to tip and 11 mm across. Each end has a 4.8 mm flat bearing surface with a rounded edge over the last 1.85 mm. Both the visible surface and the collision shape follow this profile. The sockets are 17 mm deep on a 130 mm pitch circle. Each socket flares to 17.6 mm across at the face. It narrows to 11.9 mm over the first 4.5 mm, then tapers gently to 11.6 mm over the remaining 12.5 mm. These dimensions are measured across the flats. The visible and collision surfaces share the same twelve-sided profile. Adjacent sockets share convex wall sections, with a continuous plate behind the holes. The exposed span of a fully seated stave is 120 mm.

Both wheels start with all their sockets facing up. Each rests on a separate wooden pedestal with a central opening for the downward journal. Four shallow wooden pads between sockets protect each drilled face when laid flat and provide flat surfaces for the grippers. The twelve staves lie horizontally, six on each side. Each rests directly on the table, with 35 mm between neighbouring centrelines. Two 59.2 mm balls sit to the left. The stand at the rear has a pair of open, flared forks. The pedestals and stand are fixed to the bench.

The stock dual YAM uses contact alone. The joints are a dry fit. There are no latches, magnetic forces or scripted object motions. The model covers assembly and bearing support. It does not simulate sound or gluing.

## Scoring

The score is the fraction of 48 points retained throughout the final 0.4 seconds. A robot contact above 0.005 N disqualifies the touched part for that sample.

| Feature | Points | Check |
| --- | ---: | --- |
| Seated ends | 24 | One per occupied socket. Each tip must enter 13–18 mm. The rod axis must pass within 2 mm of the socket axis at the end of the entrance flare and at the tip. Two ends assigned to the same socket earn nothing there. |
| Colour order | 12 | One per stave in the correct place around the wheel. Both ends must be seated with at most 7° of axial error at each wheel. The best common cyclic shift and reading direction are used. |
| Captured balls | 4 | Two per ball with its centre at least 27 mm inside both faces and within 52 mm of each wheel axis. There must be no two consecutive missing staves. |
| Bearing support | 8 | Four per journal seated on a fork. Each wheel must have load-bearing contact at the bearing seat and be within 6 mm axially, 3.5 mm radially and 4° of its target axis. |

A loose stave can lean in the socket before the other wheel braces it. Insertion depth starts at the wheel face. The first radial check is 4.5 mm below that face, where the flare ends. Checking there and at the tip bounds the axis error along the entire inserted length beyond the flare. The geometric fit and release must persist for the full 0.4 s. A stave needs contact above 0.005 N at least once in that interval, in the tapered bore or on its floor, from 4.5 mm below the face and within 6.005 mm of the socket axis (the corner radius at the narrow end). A single end needs contact in its own socket. An aligned bridge can bear on either end while the other briefly unloads. A tip resting on the rim or floating in the hole earns nothing. Only aligned pairs count towards colour order and ball retention.

The two wheels are interchangeable, as are the two balls. The two yellow staves (`rod2` and `rod10`) may trade places. Their end faces have overlapping hues in the open view, and their apparent brightness changes with the viewing angle. The scorer applies one colour assignment to the entire ring. Each occupied socket and each paired stave can earn credit only once.

The assembled roller may turn about its axle. The balls may roll freely inside. One missing stave leaves a 54 mm gap, too narrow for a ball. Two missing neighbours open an escape route.

## Reference motion

The reference calls only the public `move_j` tool. Each waypoint gives the six joint angles and normalized opening of the left arm, then the same seven numbers for the right. The left arm grasps the second wheel at the rim, turns it over and sets it back on the same pedestal with its journal pointing up. The arms then seat the two rear staves, one at a time. They insert four pairs in succession, one stave in each hand, and then place the last two individually. Each gripper closes near the free end of a horizontal stave, lifts it from the tabletop, turns it upright in the air and lowers the other end into a socket. The left gripper loads the balls one at a time. The right gripper grasps the remaining wheel by its journal, turns it one sixth of a revolution during transfer to line up the grip pads, and lowers it onto all twelve exposed tips.

For the final move each arm pinches a wheel at the rim between sockets. The grippers maintain inward pressure while lifting clear of the pedestal. The arms tip the cylinder through 90° and roll it about 45° around its axis to stay within joint limits. They lower both journals into the forks, release the wheels and withdraw. The initial image, both goal images and all live observations use the same fixed external camera and two wrist cameras on the dual YAM station.

## Provenance

This task adapts the author's AsPictured D12 rainbow rolling rattle. It preserves the full end wheels, independent staves, socket pattern, colour cycle and two captive balls. The assembly pedestal is separate from the forked stand to give the two arms room to turn the roller. The contributor created the geometry, procedural wood textures, inlays and arm trajectories for redistribution with Goal Image Bench. The shared station provides the robots, table and lighting under the existing notices in `THIRD_PARTY.md`.
