# Crossing marble run

Build a wooden track that crosses itself and seat the single striped ball in the circular hollow at the high end. Leave the orange stop at the low end empty. The initial image and the only goal, `ready`, use the same stock dual YAM view as the live observations. The left wrist shows the empty low end behind the bridge. The goal depicts a stationary assembly. The robot can build it in any order.

## Assembly

The 98 mm portal is bolted to the worktop through the four visible brass screws in its base. A 121 × 71 mm extension of its 8 mm thick cherry base supports the sloped return and sets its height under the crossing. The 68 × 78 mm opening accepts the 56 mm wide lane with 6 mm clearance on either side. Ten pieces of track and supporting timber move freely, as does the 36 mm lacquered wooden marble. The two halves of the bridge meet over the portal. A 16 mm tenon on the launch section slides horizontally between the upper and lower lips of the next section. Each half rests on the portal and a separate trestle. The orange catcher slides into line from the back.

Each curved section sits across the two posts of a separate riser. Both risers have a 66 × 49 mm base. The upper and lower bearing heights are 67 and 38 mm. Each bend has a 56 × 40 × 4 mm maple sole under the channel. Its centre lies 10 mm inside the track centreline. The sole provides a flat seat while the long curved edges clear the worktop and the posts. The green grip plates finish flush with the sole and can share load at the inner edge. The visible sole has a matching collision shape. The running surface remains at its original height. Short mitres leave room to lower each curve independently.

The two arcs stop 1.4° short of their common radius on each side. At a 75 mm track radius this leaves a 3.66 mm centreline gap and a 3 mm drop from 84 to 81 mm. Measured along the mean end tangent, the assembled reference had a 7.91 mm gap, a 0.57 mm lateral offset and a 3.26 mm drop. The two centreline edges were about 8.57 mm apart in space, less than half the 36 mm ball diameter.

Each trestle has a 98 mm shoulder and a 16 × 44 × 7 mm maple rib on top. Its full height is 105 mm. Each deck half has a matching 24 mm wide, 8 mm deep groove across the underside. With the deck seated on the shoulder, the rib has 4 mm clearance on either side and 1 mm above. The rib limits sliding along the slope. The open ends of the groove reveal the fit from either side.

Both trestles start lying on their sides with their long axes horizontal. The stock dual YAM reference sends ten public `move_j` paths. Each hand pinches one trestle across its width, turns it upright in the air, sets it down and withdraws. The right arm threads the return, places the short and tall risers in turn, then lowers a bend onto each of them. Both arms then grasp the standing trestles higher up and carry them around the loose stock. They slide the tenon into the socket in midair, then lower both halves together over the two ribs. The left hand feeds in the catcher, lifts the marble and releases it into the hollow before withdrawing. The parts rely on contact and gravity throughout.

Each shallow V bed and both side walls have convex contact pieces. Each arc uses sixteen angular intervals. The 36 mm ball uses four sectors of a subdivided icosphere to retain its round contact surface under the convex vertex limit. It is slightly faceted in physics. The nominal bearing planes approximate small roundovers. Slotted heads, maple stripes and paint are finish details. The two curved parts have opposing flat cheek plates to give the parallel jaws a purchase.

A 58 × 56 mm maple block at the head of the upper lane holds a turned cherry insert. Its 40 mm diameter dish rises 3.2 mm from the centre to the lip. Two shallow conical slopes provide the seat. The lip is flush with the centre of the downhill channel. The insert uses the same convex sectors for rendering and contact. The marble stays there under gravity until pushed over the lip.

## Scoring

Only the final 16 samples count, covering about half a second. A ball placed directly in the upper seat earns the same credit as one returned there after a trip around the track.

| Points | Evidence |
|---:|---|
| 11 | Return seated through the portal |
| 16 | Two bends resting on correctly placed risers, 8 per pair |
| 6 | Catcher aligned on the table |
| 8 | Two trestles, 4 each |
| 16 | Deck halves keyed to their trestles and supported by the portal, 8 each |
| 8 | Tenon engaged inside the receiving slot |
| 25 | Five aligned, downhill transitions, 5 each |
| 5 | Joined bridge above a return with room for the ball under the portal |
| 5 | Released marble stationary in the upper hollow |

Each credited part must be clear of both arms throughout. Each support needs a contact above 0.005 N in at least 13 samples. For timber, the contact must lie within 1.5 mm vertically of its base to exclude side brushes higher up. Eight landmarks spanning each timber must move by at most 1.5 mm from their final positions. Pose credit is full within 5 mm of the target at every landmark and falls linearly to zero at 18 mm. The weaker placement limits each supported joint.

Each bend needs a stationary riser on the table and a stationary track bearing on it. The lower of the two placement scores sets that pair's credit. A correctly fitted bend keeps its points if the opposite one fails. Either curve can occupy either position if supported there. A half turn about the vertical axis leaves a riser equivalent. The two heights are distinct.

Each deck half also needs the matching rib inside its groove. The scorer checks all four top corners of the rib in the moving deck frame at every sample in the stability interval. Insertion credit increases linearly from zero at 0.5 mm to full at 6.5 mm. Overlap with a side wall or the roof reduces credit to zero over 0.5 mm of penetration. A rib protruding from an open end loses credit in proportion to its exposed length. The weaker deck limits the splice. For the splice, both sides of the nose must enter the slot at least 6 mm, clear the lips within 0.5 mm contact tolerance, and stay centred laterally within 4 mm.

The two trestles may trade places and each may turn 180° around its vertical axis. The ribs need to face up. The ball's spin, which hand moves each part, and the assembly sequence are unrestricted.

For each transition, the scorer transforms the two bed profiles by their measured final poses. Both beds must descend and both must have stable support. The first transition also needs the engaged tenon. Each transition is limited by the weaker neighbour and three geometric measurements. Credit falls linearly between the following bounds.

| Measurement | Full credit through | Zero at |
|---|---:|---:|
| Distance between the two bed ends | 12 mm | 36 mm, one ball diameter |
| Lateral offset across their average tangent | 4 mm | 8 mm, the diametral clearance in the 44 mm bed |
| Upward step into the next bed | 1 mm | 4 mm |

The underpass check samples the return at 1 mm intervals. It estimates the centre height of a 36 mm ball on the sloping V and measures clearance to the base, sides and header of the portal. Credit rises from zero at contact to full at 4 mm clearance. These geometric checks describe the assembled passage. They cannot predict the result of every launch speed or spin.

The ball needs contact with the launch piece in at least 13 samples and no other loaded contact. Its centre must stay within 2 mm of its final position. Seat credit is full within 5 mm of the centre over the hollow and falls to zero at the 20 mm radius. It is limited by the support of the launch piece.

## Checks

With no commands for five seconds, the loose parts moved at most 0.41 mm and turned at most 0.061°. The maximum displacement includes the marble settling onto the table. Each timber’s projected centre of mass was at least 19.68 mm inside the convex hull of its active tabletop contacts. The initial score was zero.

Both stock reference runs scored 1.0 with no wrist protection events. In each run from the loose layout, the two fallen trestles stood within 0.02° of upright by 8 s. The short riser landed a half turn from its pictured orientation. The tenon entered its socket with the receiving half still about 29 mm above its supports. At rest the curves applied 1.37 N and 1.25 N to their respective risers. The two trestles carried 0.91 N and 0.36 N of deck load and the portal carried 1.77 N.

The diagonal return earned 0.11. Adding the two risers kept that score until the bends landed on them. The bends raised the total to 0.24 and 0.37. The trestles, joined deck and catcher brought progress to 0.45, 0.84 and 0.95. Seating the ball brought progress to 1.00 at 94.37 s. The score held through the last observation at 97.54 s. The terminal ball centre stayed within 0.95 mm of the goal.

A separate function test started from the same loose pieces. It repeated the ten public reference actions, waited 1.5 seconds and nudged the ball out of its seat with an eleventh public left-arm motion. The first 2,927 samples matched the reference poses and contacts exactly. The last recorded finger contact was at 102.47 s. The ball rolled down the launch lane, over the bridge, around both curves and under the portal. It first touched the catcher at 104.90 s. The path after release was about 902 mm long and the ball turned about 7.93 times. It stopped against the orange end. This test scored 0.95 because the upper hollow was now empty.

Two additional runs began from the loose layout and used public arm motions. Omitting the short riser put the lower bend on the table. It lost its 8 points and the two adjacent joints lost 5 each. The upper bend kept all 8 points and the score was 0.82. Placing the catcher about 45 mm too far along the outlet axis lost 6 points for the catcher and 5 for its connection, giving 0.89.

Separate scorer tests varied the recorded poses and contacts. Swapping the trestles, exchanging the two bends or turning a symmetric support by 180° preserved full credit. Exchanging the unequal risers yielded 0.69. A substituted side contact in place of the upper bearing yielded 0.82. A ball held by a gripper or left without support yielded 0.95. Scoring only the last 16 frames and prepending the separate roll recording to those same 16 frames both reproduced 1.0.

## Provenance

Adapted from the author's AsPictured D04 beech marble run. The high pocket and the single ball reproduce the original resting arrangement. A fixed portal replaces the separately held piers. The two stepped supports and both hairpin modules are separate pieces. The outlet and receiving cup form one stopped lane. All task geometry, textures, hardware and waypoints were made for redistribution with the benchmark. The robot and table are stock station assets. There are no external downloads or simulator patches.

The selected Astra High run ends at 855.840 seconds. The full frame in `assets/rollout-final.png` is included for review.
