# Simplified watch assembly

Assemble a 308 mm teaching model of a Swiss hand-wound movement on an inclined watchmaker’s stand. The stock Franka has 600 seconds and its standard parallel jaws. The challenge is identifying similar compound wheels, seating them in the right order and fitting the parts that hide the lower bearings.

## Real-world asset scale

The `simplified_` prefix identifies an enlarged teaching model. The case measures 308 mm across the circular rim, excluding the mounting lugs and crown. For comparison, the hand-wound [Hamilton Khaki Field Mechanical H69439931](https://www.hamiltonwatch.com/en-us/h69439931-khaki-field-mechanical.html) has a 38 mm case. The teaching model is about 8.1 times that diameter.

The gripping flats on the loose parts are 20–34 mm apart. That spacing lets the Franka’s standard parallel jaws withdraw each arbor from its inclined rest and turn it in the air. A 9 mm square stem and enlarged bores make the winding connection visible in the goal views. The contacts and clearances are designed for this tabletop assembly, so the diameter ratio applies only to the case.

## Reading the pictures

The initial image, all live observations and Goal 4 use the fixed Franka camera. The first three images show details that are small or hidden in the full view.

1. **Gear train (intermediate)** shows the wheel sizes, spoke patterns, finish and registration of four pairs of teeth. The bridge conceals the lower bearings and parts of the train. The steel winding pinion belongs in the small pocket on the right.
2. **Bridge and socket (intermediate)** shows how the feet span the wheels and where the square side opening meets the winding pinion. The fitted crown hides this opening.
3. **Bridge and crown** shows the finished movement close up. The four ruby settings each cover an upper pivot. The knurled crown is outside the rim.
4. **Station view** shows the same finished movement in the complete 960 × 720 frame returned by `observe()` with the Franka at home.

Only the settled assembly is graded. The pictures do not prescribe a route or a sequence of checkpoints.

## Mechanical design

Four mounting lugs bolt the case to the posts of a sloped machining fixture. The plate normal is 23.45° from vertical. The winding stem rises 14° toward the crown, so a horizontal push misses the socket. The balance, spiral hairspring and its cock are preinstalled. Five four-post stands support the loose wheels under their thrust collars. The stands lean 23° to 26° from vertical in different directions. Each pair of gripping flats is indexed independently around its arbor. In the tabletop frame the starting yaw angles are 38° for the bridge, −34° for the winding pinion and 29° for the crown. Two blocks support the crown and its stem. Each wheel must change its axis by 29° to 48° after leaving its rest. All eight loose parts are free rigid bodies weighing 42–176 g. The enlarged collars have machined flats for the Panda Hand. The bridge has an integral lifting boss.

The lower journals enter 14 mm deep wells. Each arbor has a thrust collar that rests on four small bearing pads around the jewel. These carry the overturning moment as the wheel settles on the incline. Each toothed wheel shares a level with the next pinion. The four stages have 48/18, 42/18, 34/18 and 30/16 teeth. The bridge stands on four feet, with clearance over the train and four bores underneath its ruby endstones. The crown’s 9 mm square stem slides through two case guides and the winding pinion. The reference aligns the fingers with each pair of machined flats, pulls the wheel clear along its inclined axis and reorients it in the air before insertion. The pinion goes in before the adjacent wheel restricts access. The hand rotates the bridge by its offset lifting boss, aligns the four upper bearings and lowers the feet together. The crown travels down the inclined winding axis through both guides. All moves use the public Cartesian and jaw controls.

Newton uses ordinary gravity, friction and convex contacts. The tooth flanks, bores, guide openings, support surfaces and gripping flats have physical geometry. The collision model uses octagonal bearing bores and a separate convex solid for each tooth. The proxies span decorative spoke openings and simplify fluting and small chamfers. The model represents assembly and static engagement. The balance is fixed and there is no simulation of escapement dynamics, winding torque, screw tightening or timekeeping. No simulator patch is required.

## Scoring

At every sample in the final 0.5 s, each credited part must stay within 0.8 mm and 0.7° of its final pose. A positive normal force from the robot disqualifies the touched part. Zero-force contacts are ignored. A chain of contacts with positive normal force must connect the part to a fixed surface without passing through the robot or a part it holds. This allows the stem and winding pinion to support each other when one rests on the case.

| Fit | Points | Test |
| --- | ---: | --- |
| Five lower bearings | 35 | 2 per inserted journal, increasing to 7 when seated on its endstone. Check two points on the shaft, depth and tilt. |
| Four gear pairs | 24 | 6 per seated pair with the correct separation, level and tooth phase. |
| Bridge feet | 8 | 2 per foot at its pictured site with positive plate contact under that pad throughout the interval. |
| Upper bearings | 12 | 3 per seated arbor whose upper pivot enters the corresponding bridge bore. |
| Winding pinion | 8 | Both ends of the bore align with the case guides at the correct seat depth. |
| Crown | 13 | 5 for passing the outer guide and 8 more for reaching the inner guide through a fitted pinion. |

The scorer uses the final picture’s bridge frame as the case frame. It measures axial depth perpendicular to the plate and radial errors parallel to it. The mesh test uses the actual line of centres and wraps the combined tooth phase by a full pitch. It accepts re-indexed teeth and compensating wheel rotations. The stem test projects the square cross section into each opening, so quarter turns and equivalent pinion orientations are accepted. A wheel balanced on a lip cannot earn mesh credit. A bridge over an empty bearing cannot earn its pivot credit.

## Checks

A public-action omission test leaves the centre wheel on its stand while installing the bridge and the rest of the train. The resulting assembly earned **0.78**. It lost 7 points for the missing lower journal, 12 for the two open meshes and 3 for the empty upper bearing. The four bridge feet, remaining train and winding mechanism kept their credit.

In offline tests on copies of a successful recording, removing all support contacts from the centre wheel and raising it 0.5 mm scored **0.78**. Removing contact under one bridge foot scored **0.98**. A zero-force fingertip contact on the bridge preserved **1.00**. Applying 0.01 N there reduced the score to **0.80**.

A geometric check sampled each pair of tooth profiles at 31 positions across one conjugate pitch at the design centres, with no planar intersection. Scorer tests preserved full credit for advancing the barrel one tooth, conjugate rotations across the train and a quarter turn of the crown. A half-pitch error on the barrel lost the corresponding six points.

Run `gib check tasks/simplified_watch_assembly` and `gib verify tasks/simplified_watch_assembly` from the checkout root to reproduce image and motion checks.

## Asset provenance

The task adapts the project’s AsPictured Assembly W1 design, including the balance and screw profiles from `tasks/assembly/projects/w1.py` and geometric primitives from `tasks/assembly/kit.py`. The meshes, collision hulls, mat, perlage, turned finish and Geneva stripes were generated for this submission and may be redistributed with the task. The lettering is rasterized Lato Bold by Łukasz Dziedzic, SIL Open Font License 1.1. No font file, manufacturer CAD, downloaded watch texture or external rendering is included. The robot and oak tabletop are supplied by the benchmark.

`assets/rollout-final.png` contains the full final frame of the selected Astra-6.3 High x Codex evaluation at 592.054 s. It is included only for review.
