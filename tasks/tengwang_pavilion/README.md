# Tengwang Pavilion

Assemble eight loose timber sections on a stepped stone base. The stair defines the front. The portico, pediment and inscriptions face the stair. A single diamond marks each end of the open west wall. Two diamonds mark each end of the windowed east wall.

## Reading the photographs

The initial photograph, the live observations and the last goal share the standard dual YAM camera calibration. Both wrist views retain their original positions and full frames.

1. **Goal 1 (intermediate) — Joinery.** Both gates and both side walls sit on the stone. Four horizontal tongues lock the corners. The two raised beams remain exposed. The upper sections are still loose.
2. **Goal 2 — Pavilion.** The close view shows the finished model, including the facades that the eaves hide from above.
3. **Goal 3 — Observe.** The same finished model appears in the standard observation view. The stone steps, roof outlines and ridge establish position and orientation on the table.

## Construction

The assembled tabletop model spans 278 × 242 × 232 mm including the projecting stairs. The timber building above the platform measures 240 × 185 × 206 mm. The eight loose modules weigh 41–135 g each and 549 g together. For comparison, Halom lists its [Yueyang Tower wooden kit](https://halombooknook.com/products/halom-cozy-tea-library-diy-book-nook-copy) at 252 × 240 × 255 mm assembled. The sections and joints in this task are an original design.

The platform is 277.5 × 197.5 mm. Two stops and a carved balustrade stand above its 26.25 mm floor. Each end of each gate has a 17.5 mm high mortise open at the side. A side wall carries two 7.5 mm thick tongues and their raised shoulders. Both tongues must slide under the cheeks of the gates together. Each reaches 11.875 mm under its cheek at the nominal seat. The upper cheek blocks lowering the wall from above. The sill blocks lowering the gate over the tongue.

A 5 mm high beam on each side wall carries the gallery. The gallery has a tapered underside plug. The balcony and attic each carry an integral T-shaped key that projects 12.5 mm below the roof. Its 5 mm thick foot fits through a wide opening. The narrow neck slides between two overhanging cheeks. A stop limits travel to 5 mm beyond the centre. Each pocket is 15 mm deep. A seated foot extends 6.25 mm beneath each cheek with 3.75 mm of vertical clearance.

| Upper part | Foot length × width | Throat width | Nominal entry offset from the receiver centre | Slide |
| --- | --- | --- | --- | --- |
| Balcony | 25 × 35 mm | 22.5 mm | 27.5 mm to the right | Left |
| Attic | 17.5 × 30 mm | 17.5 mm | 20.625 mm to the left | Right |

The crown closes a rectangular seat. Gravity, bearing surfaces and friction hold the model together. The shape generators use a common drawing unit of 1.25 mm for all solid, collision and visible geometry. The mass of each module follows its volume. Its solid backing determines its inertia. Convex collision pieces follow the grips, mating surfaces and main architectural volumes. Carvings, latticework and tile rolls are simplified for contact.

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

- **Cross ties.** The tie and the gate must both stand on the stone floor. Each tongue and socket counts once. The scorer locates the facing ends in the parts' local frames, including on a reversed gate. Two samples 15 mm apart on the tongue must reach at least 6.25 mm under the cheek, with room for the full thickness inside the slot. The shoulder must stay outside the cheek, allowing 0.625 mm for contact compliance.
- **Sliding keys.** Each foot must lie between the lip and pocket floor, allowing 0.625 mm of compliance at the floor. Both flanges must extend at least 1.25 mm beneath their respective cheeks across a 10 mm span. Each key earns its joint points independently while seated on a supported receiver. A key left at the wide opening can support the next joint but earns no points itself.
- **Support.** At least one standing tie must carry the gallery. Each higher roof must bear on the one below. A loaded contact must be within 1 mm of both mating planes, measured in each part's local frame. Floor contacts must be within 1 mm of the stone floor height. These checks apply throughout the settling interval.
- **Roof placement.** Each captured corner that carries the gallery contributes one quarter of the placement points for each aligned roof above it. Every intervening sliding key, including the roof's own key, must be locked. A reversed facade loses its own alignment credit while still supporting the parts it carries.

The reference uses eight synchronized dual YAM moves. The robot grasps both gates by their lintels and slides each cross tie 21.25 mm inward. It opens its jaws to 86 mm around the 70 mm wide gallery grip. The upper sections approach from the sides to clear the roofs. Tilting the wrist about the closing axis lets the gripper reach the highest seat. The part stays upright during the approach.

## Checks

Starting with eight loose pieces, the CPU reference earned 0.08, 0.16, 0.28, 0.40, 0.56, 0.72, 0.86 and 1.00 after successive releases. Both side walls bore the gallery, carrying 1.729 N and 1.739 N through the final interval. The grippers had been clear for 3.57 seconds at the end.

Lowering both side walls vertically onto the gates left just the two gates credited at 0.16. Each wall stopped above the floor. With both ties missing, the roof rested on the gates and the score remained 0.16. In separate tests from the settled lower assemblies, vertical placement and entry from the closed side both left the balcony uncredited at 0.56 and the attic uncredited at 0.72.

On copies of the completed record, moving the west beam contact 3 mm off its bearing surface reduced progress to 0.775. Moving both support contacts left 0.40. Moving the gallery-to-balcony, balcony-to-attic or attic-to-crown contacts individually off their surfaces gave 0.56, 0.72 and 0.86 respectively.

Run `gib check tasks/tengwang_pavilion` and `gib verify tasks/tengwang_pavilion` from the repository root.

## Provenance

An original construction puzzle inspired by the main hall of Tengwang Pavilion in Nanchang and the earlier eight-piece pavilion task in AsPictured. The model is a miniature interpretation. Its proportions and sockets are adapted for the stock grippers. The architectural references were [a view of the main hall](https://commons.wikimedia.org/wiki/File:Pavilion_of_Prince_Teng_3.jpg) and [Shangluo University's description](https://jjc.slxy.edu.cn/info/1992/1941.htm). All geometry and finish textures are generated locally. No photograph or third-party mesh is included.

The five small plaque images are original raster artwork typeset using Noto Serif CJK SC Bold under the SIL Open Font License 1.1. No font software is bundled. The task includes all original geometry generators and the plaque artwork for redistribution with the benchmark.

The review image in `assets/rollout-final.png` is the full final frame of the selected Astra-6.3 High x Codex episode. It is excluded from the task inputs.
