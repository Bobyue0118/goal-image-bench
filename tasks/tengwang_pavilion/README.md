# Tengwang Pavilion

Build a small architectural model on a stepped stone display base. The main view shows the complete model. In the mortises view, the east cross tie is seated and the west tie stands 15 mm outside its final position. The joinery view shows all four corners engaged. The rear view shows the last open socket before the double eave is complete.

Eight removable sections sit on a 222 × 158 mm dais with a central stair. From the stair, the doorway faces forward. A single diamond marks each end of the open west wall. Two diamonds mark the windowed east wall. The pediment and the inscriptions on the upper storeys face the stair. The paired ridge ornaments are symmetric. The assignment and orientation of the sections matter even where the joints have the same dimensions.

## Construction

The fixed display base has a pair of raised floor stops and an outer balustrade. The gate walls straddle the stops. Each end of a gate has a 14 mm high slot open to the side. Each cross tie has two 6 mm thick horizontal tongues with raised outer shoulders. Slide the tongues under the upper cheeks of the two gates together. At the nominal seat each tongue extends 9.5 mm under a cheek. The cheek blocks vertical placement of the tongue, and the bottom sill blocks vertical placement of the gate over the tongue.

A 4 mm high cedar beam on each cross tie carries the lowest roof. If the ties are missing, the roof falls to the lower gate lintels. Each eaved section has a tapered 6 mm underside key and an open rectangular seat for the next section. The smaller top roof closes the last seat. The model uses gravity, bearing surfaces and friction. There are no attachments or changes to the station.

The sections weigh 21–69 g, representing hollow timber miniatures. Solid backing pieces provide the mass distribution. Convex collision pieces follow the mating surfaces, grips and main architectural volumes. Fine latticework, ornaments and individual tile rolls share their parent structure's motion. Their carving and the sweep of the roof corners are simplified for contact. The keyed sections rest directly on their tenons in the initial layout.

## Scoring and reproduction

The last 0.4 seconds must show a settled, released result. A section must be within 4.5 mm horizontally, 2.5 mm vertically and 4° in orientation, with at most 1.5° tilt. During this interval the section must stay within 0.8 mm and 1° of its terminal pose. It must bear on the dais or the appropriate section immediately below it, with no robot support. The crown accepts rotations of 0° and 180° about the vertical. The order of construction is free. A contact counts above 0.005 N.

| Sections | Points per section |
|---|---:|
| River wall and portico | 8 |
| West and east cross ties | 6 per seated end, up to 12 each |
| First and second roof galleries | 16 |
| Attic and crown | 14 |

A tie earns credit at each end where its tongue is captured by a settled gate. Two samples 12 mm apart on the tongue must reach at least 5 mm under the upper cheek. Their midline must fit inside the slot with room for both halves of the tongue. The raised shoulder must remain outside the cheek, allowing 0.5 mm for contact compliance. These tests use the measured relative poses in every frame of the settling interval.

Each corner contributes a quarter of the available points for each roof it supports. The corner must stay engaged, its beam must bear on the first roof, and each successive roof must retain contact with the level below. Holding a section interrupts this support chain. Each section is also checked against its own pictured pose. An orientation error on an upper facade loses the points for that facade while allowing credit for other correctly placed sections still supported by the frame.

The reference uses eight public synchronized dual YAM joint moves. It grasps the gate lintels, lowers the cross ties outside the cheeks and slides each tie inward before letting go. It lifts each roof by its timberwork or ridge. Pauses let the arms stop above the joints and the fingers clear the shoulders.

## Checks

A successful assembly scored 0.08, 0.16, 0.28, 0.40, 0.56, 0.72, 0.86 and 1.00 after successive releases. The two beams carried 0.889 N and 0.887 N in the final interval.

Four additional public-motion tests used the same scene.

| Assembly attempt | Observation | Progress |
|---|---|---:|
| Lower both ties vertically onto seated gates | Both ties stopped more than 17 mm too high. | 0.16 |
| Position the ties first, then lower the gates onto them | The first gate rested on top of the shoulders. The next approach displaced the frame. | 0.00 |
| Stand the gates alone and stack all four roofs on them | The stack was stable. Its lowest roof was 4.76 mm below the target. | 0.16 |
| Leave out the river wall, then fit both ties and all four roofs | Both front joints engaged. Each roof earned half credit. | 0.50 |

Additional tests changed copies of the completed trace. Turning the crown 180° retained 1.00. A quarter turn, lost crown support, gripper contact or 1 mm of final crown motion each yielded 0.86. Removing the contact between the west beam and the lowest roof left the four joints intact and reduced the total to 0.70.

Run `gib check tasks/tengwang_pavilion` and `gib verify tasks/tengwang_pavilion` from the repository root.

## Provenance

An original construction puzzle inspired by the main hall of Tengwang Pavilion in Nanchang and the earlier eight-piece pavilion task in AsPictured. The model is a miniature interpretation. Its proportions and sockets are adapted for the stock grippers. The architectural references were [a view of the main hall](https://commons.wikimedia.org/wiki/File:Pavilion_of_Prince_Teng_3.jpg) and [Shangluo University's description](https://jjc.slxy.edu.cn/info/1992/1941.htm). All geometry and finish textures are generated locally. No photograph or third-party mesh is included.

The five small plaque images are original raster artwork typeset using Noto Serif CJK SC Bold under the SIL Open Font License 1.1. No font software is bundled. The task includes all original geometry generators and the plaque artwork for redistribution with the benchmark.
