# Wedged spice caddy

Assemble a tabletop carrier from nine loose parts. The two pale end boards slide over the tenons of a walnut tray. A dark tapered key passes through the exposed mortise at each end. The turned handle has two narrow journals that must enter blind sockets in the boards. The images also specify which of the three sealed spice jars belongs in each well.

The first goal uses the live dual YAM view. The second shows the same completed carrier from the front left, close enough to read the joinery, the shoulders of the handle and the spices through the glass. The third looks down from the opposite end to show how the second key seats against the outer face. Both wrist cameras retain the station calibration.

## Physical model and reference

All nine bodies are dynamic under gravity. The tray and jars rest on their bases. Both end boards lie flat with their blind sockets facing the table. The handle rests on its barrel. Each loose key lies on the 21 × 17 mm side of its head, with the tapered shank horizontal. The tenon windows, key mortises and blind sockets use compound convex colliders with open passages. Keys have tapered shanks, and the two handle journals are smaller than the barrel. Glass, contents and cork form one sealed rigid body per jar. The grains do not pour and the stopper cannot be removed. The task uses the default Newton runtime.

The reference uses ten public synchronized `move_j` commands. The trajectory in `assets/trajectory.json` lists paired YAM joint targets and normalized jaw openings in execution order, grouped by operation. After loading the jars, the left gripper spans the 76 mm width of the first board, lifts it, turns it upright and slides it over the tenon. The left gripper pinches the head of the first key, lifts it off the table, turns the shank down in midair and lowers it through the exposed mortise. The left hand holds the handle in the first socket while the right hand lifts and turns the other board, then slides it over the opposite tenon and the free journal. Both hands release the assembly. The right hand then picks up the second key, turns it upright and seats it in the other mortise. Both arms return home.

## Progress

Each completed joint or placement earns points. Progress is the total divided by 100. Only the last half second counts. At every sampled frame a credited part must be within 1 mm and 2° of its terminal pose, without robot contact above 0.02 N. The tray must be level within 3° and within 1.5 mm of tabletop height. Its position on the table is free. The tray axis pointing toward increasing table x defines the order of the wells.

| Component | Points | Test |
| --- | ---: | --- |
| Pepper, salt, paprika | 10 each | Correct well, within 7.6 mm along the tray, 7.1 mm across and 1.3 mm in height, upright within 5°. Jar yaw is free. |
| End boards | 15 each | Fully over the tenon with the socket facing inward. Maximum errors along, across and above the tray are 2.0, 1.4 and 1.2 mm. Rotation tolerance is 2.5°. Either matching board can serve on either side. |
| Keys | 10 each | Corresponding board fitted, key seated within 1.2, 1.1 and 1.6 mm on the same axes, upright within 4° and aligned within 6°. Keys are interchangeable and a half turn about the upright axis is valid. |
| Handle | 20 | Both boards fitted. Each journal must be 7.5–12.6 mm inside its socket and within 1.4 mm of the socket axis at both the mouth and the tip. The angular error must stay within 3°. End reversal and barrel roll are free. |

The score checks the resting assembly. It does not test lifting a loaded carrier or the strength of a wooden joint under load.

## Checks and provenance

During a 5.5 s Newton run without arm motion, all nine parts settled on the tabletop. No part moved more than 0.43 mm or rotated more than 0.33°. In two additional runs with the parts initially tilted by ±2°, the boards settled flat and the keys stayed on their sides.

The physical reference trace scored 0.30 with just the jars, 0.55 with the left end locked, 0.90 before the right key and 1.00 when complete. On copies of the final state, exchanging pepper and salt scored 0.80, raising one key 11 mm scored 0.90 and facing one socket outward scored 0.55. Swapping the equivalent boards and keys and reversing the handle retained full credit.

The meshes and collision solids derive from this project's original As Pictured D07 design. The wood grain, cork, spice textures and detailed contents were generated procedurally for this task. These original assets are included for redistribution with the task. No external texture library or third-party product scan is required. The images are Newton layouts rendered in Isaac Sim RTX.
