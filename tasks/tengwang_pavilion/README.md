# Tengwang Pavilion

Build a small architectural model on a stepped stone display base. The main view shows the complete model. The joinery view shows how the two notched gate walls and the two transverse galleries meet at the corners. The rear view shows the last open socket before the double eave is complete.

Eight removable sections sit on a 222 × 158 mm dais with a central stair. From the stair, the doorway faces forward. A single diamond marks each end of the open west wall, two diamonds mark the windowed east wall. The pediment and the inscriptions on the upper storeys face the stair. The paired ridge ornaments are symmetric. The assignment and orientation of the sections matter even where the joints have the same dimensions.

## Construction

The fixed display base has a pair of raised floor stops and an outer balustrade. The gate walls straddle the stops. The side walls have raised ends which fill the open laps at either end of each gate. The lowest roof spans the four walls, closing the tops of those laps. Each eaved section has a tapered 6 mm underside key and an open rectangular seat for the next section. The smaller top roof closes the last seat. The model uses gravity, bearing surfaces and friction. There are no attachments or changes to the station.

The sections weigh 21–69 g, representing hollow timber miniatures. Solid backing pieces provide the mass distribution. Convex collision pieces follow the mating surfaces, grips and main architectural volumes. Fine latticework, ornaments and individual tile rolls share their parent structure's motion. Their carving and the sweep of the roof corners are simplified for contact. The keyed sections rest directly on their tenons in the initial layout.

## Scoring and reproduction

The last 0.4 seconds must show a settled, released result. A section must be within 4.5 mm horizontally, 2.5 mm vertically and 4° in orientation, with at most 1.5° tilt. During this interval the section must stay within 0.8 mm and 1° of its terminal pose. It must bear on the dais or the appropriate section immediately below it, with no robot support. The crown accepts rotations of 0° and 180° about the vertical. Each section earns its own points regardless of the order of construction.

| Sections | Points per section |
|---|---:|
| River wall and portico | 8 |
| West and east cross ties | 12 |
| First and second roof galleries | 16 |
| Attic and crown | 14 |

The reference uses only public synchronized dual YAM joint moves. It grasps the gate lintels, then the side walls, then each roof by its upper timberwork or ridge. Pauses let the arms stop above the joints and the fingers clear the shoulders. A public-motion negative control interchanged just the two gate walls. Both stood upright, with the river wall at y = −174.14 mm and the portico at y = −86.18 mm. The result scored 0.00. Seating the same walls correctly scored 0.16. Fitting both cross ties brought the score to 0.40.

Separate scoring tests modified copies of the recorded observations. A 180° turn of the crown kept full credit. A 90° turn, missing crown support, an unreleased crown or 1 mm of crown motion in the final interval each reduced the total to 0.86.

Run `gib check tasks/tengwang_pavilion` and `gib verify tasks/tengwang_pavilion` from the repository root.

## Provenance

An original construction puzzle inspired by the main hall of Tengwang Pavilion in Nanchang and the earlier eight-piece pavilion task in AsPictured. The model is a miniature interpretation. Its proportions and sockets are adapted for the stock grippers. The architectural references were [a view of the main hall](https://commons.wikimedia.org/wiki/File:Pavilion_of_Prince_Teng_3.jpg) and [Shangluo University's description](https://jjc.slxy.edu.cn/info/1992/1941.htm). All geometry and finish textures are generated locally. No photograph or third-party mesh is included.

The five small plaque images are original raster artwork typeset using Noto Serif CJK SC Bold under the SIL Open Font License 1.1. No font software is bundled. The task includes all original geometry generators and the plaque artwork for redistribution with the benchmark.
