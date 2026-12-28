# Tengwang Pavilion

Assemble eight loose timber sections on a stepped stone base. The stair defines the front. The portico, pediment and inscriptions face the stair. A single diamond marks each end of the open west wall. Two diamonds mark each end of the windowed east wall.

## Reading the photographs

The initial photograph and all live observations use the stock dual YAM station cameras. Only the six goal photographs use custom viewpoints.

- **Pavilion** shows the finished model. The four lower mortises and two sliding roof joints are hidden in this view.
- **Mortises** shows the east cross tie seated. The west tie is 15 mm outside its final position, exposing the tongue and the overhanging cheek of the socket.
- **Joinery** shows all four corners seated and the two raised cedar beams that carry the first roof.
- **Keyways** shows the first two roofs side by side, facing the stair. The gallery on the left has a wide opening on its right. The balcony on the right has a wide opening on its left.
- **Underside** shows the smaller attic and larger balcony resting upside down to expose their T-shaped keys. This view and the keyways view illustrate the hardware. The robot can keep every roof upright during assembly.
- **Terraces** shows the rear of the model and the last open seat before the crown goes on.

## Construction

The fixed 222 × 158 mm base has two raised floor stops and an outer balustrade. Each end of a gate has a 14 mm high slot open to the side. Each cross tie has two 6 mm thick tongues with raised outer shoulders. The tongues slide under the upper cheeks of the two gates together. At the nominal seat each tongue extends 9.5 mm under a cheek. The cheek blocks lowering the tie from above, and the bottom sill blocks lowering the gate over the tongue.

A 4 mm high beam on each tie carries the gallery. The gallery has a tapered underside plug. The balcony and attic each carry an integral T-shaped key that projects 10 mm below the roof. Its 4 mm thick foot fits through the wide opening. The narrow neck slides between two overhanging cheeks, and a solid end stop limits travel. Each pocket is 12 mm deep. A seated foot extends 5 mm beneath each cheek with 3 mm of vertical clearance above the foot.

| Upper part | Foot length × width | Throat width | Entry position relative to the receiver centre | Slide |
| --- | --- | --- | --- | --- |
| Balcony | 20 × 28 mm | 18 mm | 22 mm to the right | Left |
| Attic | 14 × 24 mm | 14 mm | 16.5 mm to the left | Right |

The crown closes the final rectangular seat. The model uses gravity, bearing surfaces and friction. The stock station and Newton solver are unchanged. The hollow timber sections weigh 21–69 g. Solid backing pieces determine their mass distribution. Convex collision pieces follow the grips, mating surfaces and main architectural volumes. Fine latticework, ornaments and individual tile rolls share their parent's motion. Their carving and the sweep of the roof corners are simplified for contact.

## Scoring and reproduction

A locked joint can hold even when the building leans. The joint earns its own points. Full placement credit also requires the pictured alignment because the stair, inscriptions, open wall and windowed wall fix the orientation of the finished pavilion.

| Section | Joint points | Placement points |
| --- | --- | --- |
| River wall and portico | — | 8 each |
| West and east cross ties | 3 per captured end | 3 per captured end on an aligned tie |
| Gallery | — | 16 |
| Balcony | 8 | 8 |
| Attic | 7 | 7 |
| Crown | — | 14 |

Every credited part and its supports must remain released and settled for the last 0.4 seconds, within 0.8 mm and 1° of their terminal poses. A contact must exceed 0.005 N. Alignment requires a position within 4.5 mm horizontally and 2.5 mm vertically of the goal, with rotation error at most 4° and tilt at most 1.5°. The crown accepts rotations of 0° and 180° about the vertical. The order of construction is free.

- **Cross ties.** The tie and the gate must both stand on the stone floor. Each tongue and socket counts once. The scorer locates the facing ends in the parts' local frames, including on a reversed gate. Two samples 12 mm apart on the tongue must reach at least 5 mm under the cheek, with room for the full thickness inside the slot. The shoulder must stay outside the cheek, allowing 0.5 mm for contact compliance.
- **Sliding keys.** Each foot must lie between the lip and pocket floor, allowing 0.5 mm of compliance at the floor. Both flanges must extend at least 1 mm beneath their respective cheeks across an 8 mm span. Each key earns its joint points independently while seated on a supported receiver. A key left at the wide opening can support the next joint but earns no points itself.
- **Support.** At least one standing tie must carry the gallery. Each higher roof must bear on the one below. A loaded contact must be within 1 mm of both mating planes, measured in each part's local frame. Floor contacts must be within 1 mm of the stone floor height. These checks apply throughout the settling interval.
- **Roof placement.** Each captured corner that carries the gallery contributes one quarter of the placement points for each aligned roof above it. Every intervening sliding key, including the roof's own key, must be locked. A reversed facade loses its own alignment credit while still supporting the parts it carries.

The reference uses eight public synchronized dual YAM joint moves. It grasps each wall by the lintel, slides the ties inward 17 mm, and lifts the roofs by their timberwork or ridge. On its way to the stair the portico briefly touches the river wall, which settles again before either tie is installed. The reference lowers each sliding key into its wide opening and translates the part before release.

## Checks

A successful assembly scored 0.08, 0.16, 0.28, 0.40, 0.56, 0.72, 0.86 and 1.00 after successive releases. The west and east beams carried 0.887 N and 0.888 N in the final interval.

Additional public-motion trials used the same initial scene.

| Assembly attempt | Observation | Progress |
| --- | --- | ---: |
| Lower both ties vertically onto seated gates | Both ties stopped more than 17 mm too high. | 0.16 |
| Position the ties first, then lower the gates | The first gate rested on the shoulders and the next approach displaced the frame. | 0.00 |
| Stand the two gates alone and attempt to stack all roofs | The gallery ended 4.76 mm too low on the two lintels. | 0.16 |
| Omit the river wall, then fit both ties and all four roofs | Both front joints and both keys engaged. The roofs earned half their placement points. | 0.575 |
| Turn both gates 180° in transit, then complete the assembly | The four tongues engaged. Only the gates lost credit. | 0.84 |
| Release the balcony in the wide opening | It rested at the right height, about 22 mm off centre. | 0.56 |
| Lower the balcony directly at the centre | Its foot rested on the cheeks, about 10 mm high. | 0.56 |
| Approach the balcony joint from the left | The foot hit the solid stop and remained on the wrong side of the cheeks. | 0.56 |
| Lower the attic directly at the centre | Its foot also stopped about 10 mm high. The balcony retained credit. | 0.72 |
| Approach the attic joint from the right | The end stop blocked entry. | 0.72 |

On copies of the completed trace, turning the crown 180° retained 1.00. A quarter turn, loss of crown support, gripper contact or 1 mm of final crown motion each yielded 0.86. Removing the west beam's contact with the gallery left both keys locked on a supported stack and reduced the total to 0.775. Removing both beam contacts left only the lower frame's 0.40. Moving the gallery-to-balcony contacts 3 mm off the mating surfaces reduced the score to 0.56. Exchanging the two ties and rotating both 180° retained four real joints while losing 12 points for the misplaced open wall and windowed wall. Shifting the balcony, attic and crown together to the balcony's wide opening retained only the attic's seven joint points above the gallery, for 0.63.

Run `gib check tasks/tengwang_pavilion` and `gib verify tasks/tengwang_pavilion` from the repository root.

## Provenance

An original construction puzzle inspired by the main hall of Tengwang Pavilion in Nanchang and the earlier eight-piece pavilion task in AsPictured. The model is a miniature interpretation. Its proportions and sockets are adapted for the stock grippers. The architectural references were [a view of the main hall](https://commons.wikimedia.org/wiki/File:Pavilion_of_Prince_Teng_3.jpg) and [Shangluo University's description](https://jjc.slxy.edu.cn/info/1992/1941.htm). All geometry and finish textures are generated locally. No photograph or third-party mesh is included.

The five small plaque images are original raster artwork typeset using Noto Serif CJK SC Bold under the SIL Open Font License 1.1. No font software is bundled. The task includes all original geometry generators and the plaque artwork for redistribution with the benchmark.

`assets/rollout-final.png` is the full final frame at 720.945 s of the selected Astra-6.3 High x Codex rollout. It is included only for review.
