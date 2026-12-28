# Watch movement

Assemble a 308 mm teaching model of a Swiss hand-wound movement on a watchmaker’s mat. The stock Franka has 600 seconds and its standard parallel jaws. The challenge is identifying similar compound wheels, seating them in the right order and fitting the parts that hide the lower bearings.

## Reading the pictures

1. **Gear train** exposes the wheel sizes, spoke patterns, finish and registration of four pairs of teeth. The steel winding pinion belongs in the small pocket on the right.
2. **Bridge and socket** shows how the feet span the wheels and where the square side opening meets the winding pinion.
3. **Bridge and crown** shows the finished movement. The four ruby settings each cover an upper pivot. The knurled crown is outside the rim.

Only the settled assembly is graded. The pictures do not prescribe a route or a sequence of checkpoints.

## Mechanical design

Four mounting lugs bolt the case to the bench. The balance, spiral hairspring and its cock are preinstalled. Five turned cups support the wheels under their hubs. The cups lean 23° to 26° from vertical in different directions. Each pair of gripping flats is indexed independently around its arbor. The bridge starts 38° away from its installed orientation. The winding pinion and the crown start at −34° and 29° respectively, with a pair of blocks supporting the crown and its stem. All eight loose parts are free rigid bodies weighing 42–176 g. The enlarged collars have machined flats for the Panda Hand. The bridge has an integral lifting boss.

The lower journals enter 14 mm deep wells. Each toothed wheel shares a level with the next pinion. The four stages have 48/18, 42/18, 34/18 and 30/16 teeth. The bridge stands on four feet, with clearance over the train and four bores underneath its ruby endstones. The crown’s 9 mm square stem slides through two case guides and the winding pinion. The reference aligns the fingers with each pair of machined flats, pulls the wheel clear along its inclined axis and reorients it in the air before insertion. The pinion goes in before the adjacent wheel restricts access. The hand rotates the bridge by its offset lifting boss, aligns the four upper bearings and lowers the feet together. The crown requires a horizontal stroke at constant height. All moves use the public Cartesian and jaw controls.

Newton uses ordinary gravity, friction and convex contacts. The tooth flanks, bores, guide openings, support surfaces and gripping flats have physical geometry. The collision model uses octagonal bearing bores and a separate convex solid for each tooth. The proxies span decorative spoke openings and simplify fluting and small chamfers. The model represents assembly and static engagement. The balance is fixed and there is no simulation of escapement dynamics, winding torque, screw tightening or timekeeping. No simulator patch is required.

## Scoring

A part must be clear of robot contact for the final 0.5 s and stay within 0.8 mm and 0.7° of its final pose over that interval. Each part is assessed independently.

| Fit | Points | Test |
| --- | ---: | --- |
| Five lower bearings | 35 | 2 per inserted journal, increasing to 7 when seated on its endstone. Check two points on the shaft, depth and tilt. |
| Four gear pairs | 24 | 6 per seated pair with the correct separation, level and tooth phase. |
| Bridge feet | 8 | 2 per foot resting at its pictured site on the plate. |
| Upper bearings | 12 | 3 per seated arbor whose upper pivot enters the corresponding bridge bore. |
| Winding pinion | 8 | Both ends of the bore align with the case guides at the correct seat depth. |
| Crown | 13 | 5 for passing the outer guide and 8 more for reaching the inner guide through a fitted pinion. |

The mesh test uses the actual line of centres and wraps the combined tooth phase by a full pitch. It accepts re-indexed teeth and compensating wheel rotations. The stem test projects the square cross section into each opening, so quarter turns and equivalent pinion orientations are accepted. A wheel balanced on a lip cannot earn mesh credit. A bridge over an empty bearing cannot earn its pivot credit.

## Checks

A public-action omission test placed the bridge and inserted the stem with all wheels and the winding pinion still on the mat. It earned **0.13** for the four feet and the outer guide. The complete trajectory seats the train before installing the bridge.

A geometric check sampled each pair of tooth profiles at 31 positions across one conjugate pitch at the design centres, with no planar intersection. Scorer tests preserved full credit for advancing the barrel one tooth, conjugate rotations across the train and a quarter turn of the crown. A half-pitch error on the barrel lost the corresponding six points.

Run `gib check tasks/watch_movement` and `gib verify tasks/watch_movement` from the checkout root to reproduce image and motion checks.

## Asset provenance

The task adapts the project’s AsPictured Assembly W1 design, including the balance and screw profiles from `tasks/assembly/projects/w1.py` and geometric primitives from `tasks/assembly/kit.py`. The meshes, collision hulls, mat, perlage, turned finish and Geneva stripes were generated for this submission and may be redistributed with the task. The lettering is rasterized Lato Bold by Łukasz Dziedzic, SIL Open Font License 1.1. No font file, manufacturer CAD, downloaded watch texture or external rendering is included. The robot and oak tabletop are supplied by the benchmark.
