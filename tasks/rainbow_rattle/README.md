# Rainbow rattle

Build a horizontal wooden roller on a walnut assembly jig. Six frames form a single cage around two loose beech balls. Each frame carries a pair of differently stained staves between matching slices of the end wheels.

The open view shows the two balls on the lowest pair and the exposed registration pins. The last two views show the completed rattle from opposite sides. Follow the sequence of colours on **both** faces. The curved cheeks and the circular inlay at each end line up when the frames are in order. The open view is a construction detail. Any route to the assembled result is valid.

## Mechanics

The stock dual YAM starts with two stacks of loose parts at different angles. A single frame spans 262 mm. Two tapered square tenons, spaced 234 mm apart, must enter the flared mortises underneath the next frame together. The 10 mm shanks fit 15 mm square throats. The outside of each end block has a projecting shoulder for the fingers. Narrow dark strips under each block bear on the course below.

The four visible screws secure the jig to the bench. All six frames and both balls are independent Newton bodies under gravity. There are no latches, welds between courses, scripted object forces or simulator changes. This is a dry fit before glue-up. The wheel stays on the locating pins for inspection. Rotation on a stand, adhesive curing and sound are outside the simulation.

The balls are 54 mm across. Once the crown is on, even the widest opening between adjacent staves is too small to pass one. The ends have real cavities built from convex wall sections. The balls use four convex portions each to retain surface resolution. The wood grain, dyed staves, inlay, fasteners and brass ferrules are modelled in the task. Small finish details and edge roundovers share the underlying structural colliders.

## Progress

Each of the 12 end joints and each of the two loaded balls earns one point out of 14. A point must survive the last 0.4 seconds of recorded observations. Contact under load with a robot link disqualifies the touched piece and its mating joint for that observation.

* Each socket is measured against the actual pin directly below it, starting on the jig. A seated joint allows 3 mm along each transverse axis and 1.1 mm vertically. The coloured frame must also be within 6° of its pictured orientation and its end within 8 mm on each horizontal axis and 4 mm vertically of the pictured seat. This allows accumulated fit and compression while rejecting an offset stack, an inverted colour pair or a frame resting on top of a pin. The two ends can earn credit independently.
* Both bottom joints must be seated for the balls to count. The centres must be in the trough between the lowest rails, within 77 mm of the middle along the length, 4 mm across and 27–35 mm above the bottom frame's datum. The balls are interchangeable and may roll along the rails. Their spin and order do not matter.

## Reference and checks

The reference uses only synchronized 14-value `move_j` waypoints. Both grippers grasp the two ends, lift clear of the preceding pins, correct the yaw and lower the frame onto its supports. After four frames the wrists cant out 21° and load the two balls together. The arms then install the two remaining frames, release and return home.

For a physical negative control, replay the same solution while keeping the right arm at its approach pose during the ball transfer. Specifically, in the fifth call copy the right seven values of the first waypoint to every interior waypoint. This makes the robot finish the entire shell with just one ball. The result earns 13/14. A second control swaps the two equatorial frames at pickup and preserves the target heights in the third and fourth transfers. All six frames still close around both balls. This earned 8/14 in a Newton action replay. The first two levels, the crown joint and both balls count. The three seams involving the swapped pair do not match the pictured order.

## Provenance

This is a new procedural adaptation of the author's AsPictured D12 rainbow rattle concept. The horizontal assembly uses paired stave frames to make two-handed handling possible on the stock arms. The contributor created the task geometry, textures and motion sequence for redistribution with Goal Image Bench. They use no downloaded models or texture packs. The station supplies the robot, table and lighting. Its existing notices in `THIRD_PARTY.md` still apply.
