# Crossing marble run

Build a wooden run that crosses itself. The initial scene and every live observation use the stock dual YAM station camera and both wrist feeds. The three goal images use separate external views. In `threaded` the diagonal return already passes through the green portal. This view shows both elevations of the hairpin and the pale transverse ribs on the bare trestles. In `launch` both ribs sit in grooves under the deck, the central tenon is engaged and the striped ball is starting down the high lane. In `catch` it has rolled over the bridge, around the hairpin and back under its starting route to the orange stop. The overhead view reveals the end of the run, which the bridge partly hides in the live external view. The left wrist camera shows the ball in the catcher when the arms return home.

## Assembly

The 98 mm portal is bolted to the worktop through the four visible brass screws in its base. Its 68 × 78 mm opening accepts a 56 mm wide return. Eight pieces of track and supporting timber move freely, as does the 36 mm lacquered wooden marble. The two halves of the bridge meet over the portal. A 16 mm tenon on the launch section slides horizontally between the upper and lower lips of the next section. Each half rests on the portal and a separate trestle. The two freestanding curves carry their own feet at different heights. Their short mitres leave clearance for assembly. The orange catcher slides into line from the back.

Each trestle has a 98 mm shoulder and a 16 × 44 × 7 mm maple rib on top. Its full height is 105 mm. Each deck half has a matching 24 mm wide, 8 mm deep groove across the underside. With the deck seated on the shoulder, the rib has 4 mm clearance on either side and 1 mm above. The rib limits sliding along the slope. The open ends of the groove reveal the fit from either side.

Both trestles start lying on their sides with their long axes horizontal. The stock dual YAM reference sends eight public `move_j` paths. Each hand pinches one trestle across its width, turns it upright in the air, sets it down and withdraws. The right arm threads the return, brings the lower curve across the front and seats the higher curve from above. Both arms then grasp the standing trestles higher up and carry them around the loose stock. They slide the tenon into the socket in midair, then lower both halves together over the two ribs. The left hand feeds in the catcher, lifts the marble, releases it above the high end and withdraws. The parts rely on contact and gravity throughout.

Each shallow V bed and both side walls have convex contact pieces. Each arc uses sixteen angular intervals. The 36 mm ball uses four sectors of a subdivided icosphere to retain its round contact surface under the convex vertex limit. It is slightly faceted in physics. The nominal bearing planes approximate small roundovers. Slotted heads, maple stripes and paint are finish details. The two curved parts have opposing flat cheek plates to give the parallel jaws a purchase.

## Scoring

| Points | Evidence |
|---:|---|
| 11 | Return seated through the portal |
| 16 | Two correctly positioned curves, 8 each |
| 6 | Catcher aligned on the table |
| 8 | Two trestles, 4 each |
| 16 | Deck halves seated over the ribs and supported by both the portal and the corresponding trestle, 8 each |
| 8 | Tenon inside the mating slot |
| 30 | Unassisted rolling along six successive sections, 5 each |
| 5 | Completed run with the ball at rest against the catcher |

The final sixteen samples cover about half a second. Each credited part must be clear of the robot throughout. Each required support must carry contact in at least thirteen samples. The contact threshold is 0.005 N. Eight landmarks spanning each timber must move by at most 1.5 mm from their final positions. Pose credit is full within 5 mm of the target at every landmark and falls linearly to zero at 18 mm. The weaker placement limits each supported joint.

Each deck half also needs the matching rib inside its groove. The scorer checks all four top corners of the rib in the moving deck frame at every sample in the stability interval. Insertion credit increases linearly from zero at 0.5 mm to full at 6.5 mm. Overlap with a side wall or the roof reduces credit to zero over 0.5 mm of penetration. A rib protruding from an open end loses credit in proportion to its exposed length. The weaker deck limits the splice. For the splice, both sides of the nose must enter the slot at least 6 mm, clear the lips within 0.5 mm contact tolerance, and stay centred laterally within 4 mm.

The two trestles may trade places and each may turn 180° around its vertical axis. The ribs need to face up. The ball's spin, which hand moves each part, and the assembly sequence are unrestricted. The first two goal views clarify the assembly. Neither imposes a timing requirement.

The rolling score looks for loaded marble contacts in order near two locations on each pictured section, including a location under the portal. Each has a 27 mm radius to accommodate 30 Hz sampling. Touching the marble with the robot, touching the lane carrying it or dropping the ball onto the table breaks the current sequence. The best uninterrupted run earns section credit. The final bonus requires a complete unbroken passage followed by a released ball on the catcher within 7 mm of its target and 2 mm of its terminal centre throughout the stability interval. A very brief contact between exposures may go unobserved.

## Checks

In a stock Newton CPU replay, both trestles started horizontal. They stood within 0.02° of vertical by 8 s and stayed upright on the table until the second grasp at 39.6 s. The tenon entered the slot with both deck halves still in the air. The receiving half was about 29 mm above its supports. At rest the two outer trestles carried 0.91 N and 0.36 N. The portal carried the remaining 1.60 N. Real prefixes after the return, both bends, both trestles, the deck and the catcher scored 0.11, 0.27, 0.35, 0.59 and 0.65. The complete trajectory reached 1.0 in 75.94 s with no wrist protection events.

While setting down the right trestle, one fingertip brushed the upper bend for about 0.1 s. The bend's origin shifted by less than 0.02 mm. After release, the ball travelled about 909 mm in 2.70 s from the first ramp contact to within 7 mm of its resting position. Its cumulative rotation was about eight turns. The recorded contacts followed all six sections in order, with no further contact between the ball and either arm. Its centre finished within 2.58 mm of the target.

A public negative run repeated the assembly and changed the last carry to release the marble near table x = 39 mm on the second lane. It traversed both curves and the return and stopped within 2.93 mm of the pictured ball centre. This earned 0.65 because it bypassed the launch lane. The same assembly before releasing a ball also earns 0.65.

Three four-second gravity checks began at the pictured layouts, with both arms at home. The `threaded` arrangement stayed seated and earned 0.35. From `launch` the ball reached the stop by 2.7 seconds and earned full credit. Starting at `catch` earned only the 0.65 for construction.

Additional scoring checks used the recorded reference. Swapping trestle labels throughout the poses and contacts preserved full credit, as did turning a trestle 180° about its vertical axis. Inverting the right trestle reduced total progress to 0.80 while the left deck retained all 8 points. Removing the recorded bearing between the right trestle and deck reduced progress to 0.84. Removing the ball's contacts with the second lane gave 0.70.

## Provenance

Adapted from the author's AsPictured D04 beech marble run. The portal replaces the separately held keyed piers. The two stepped supports are integrated into the hairpin modules, and the outlet and receiving cup form one stopped lane. This version adds the two fallen trestles and a scored gravity run. All task geometry, textures, hardware and waypoints were made for redistribution with the benchmark. The robot and table are stock station assets. There are no external downloads or simulator patches.
