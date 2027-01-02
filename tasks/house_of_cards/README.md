# House of cards

Reproduce the freestanding two-tier house with the seven playing cards on the felt.
The live view fixes the location, spacing and outline of the three triangles. It also
shows the face of the card spanning the two lower ridges. The two oblique views
disambiguate left and right slopes, including the two faces partly hidden under the
span. All three views show the same final state.

| Position in the live view | Left slope | Right slope |
| --- | --- | --- |
| Lower left | 7 of hearts | 2 of spades |
| Lower right | 3 of diamonds | 8 of clubs |
| Upper | 9 of spades | 4 of diamonds |

The 5 of hearts spans both lower pairs face up. All six slopes face outwards.
Each ridge runs front to back. The lower ridges are 67 mm apart and the slopes
make a 72° angle with the felt. Swapping two cards can preserve this entire
silhouette while changing the pictured solution.

## Physical setup

The reproducible opening deal scatters the cards face up at seven different yaws.
One short edge of each card rests on the felt. The underside near the other end
rests on the rim of a loose 39 mm × 3.4 mm, 12 g poker chip. This slight incline
gives the jaws access to the thin edges. All seven cards and all seven chips are
independent rigid bodies. The only fixed task object is a felt-covered playing
board measuring 780 × 548 × 12 mm. Its box collider extends all the way down
to the tabletop so dropped cards can settle on the playing surface. The chips
may move freely and their final positions earn no points. The finished house
must support itself on the felt without the chips or the robot.

Each printed card and its matching box collider measure 88.9 × 63.5 × 0.325 mm.
The dimensions follow [poker-size stock](https://www.makeplayingcards.com/design/custom-blank-card-traditional-size.html)
and [a commercial card thickness](https://www.printerstudio.ca/customized/poker_custom_blank_cards.html).
The mass of 1.75 g approximates a 310 g/m² sheet at this area. The simulation
models stiff flat cards with square corners. Paper flex, edge wear and humidity
are outside the model. The stock Newton solver uses compliant contacts, so
small local overlaps on the scale of a card thickness can occur under load.
A card lying completely flat after a drop can be difficult to pick up again.

## Reference and scoring

The public Dual YAM reference uses four synchronized `move_j` commands.
Each row in `assets/trajectory.json` stores six joint angles in radians and one
normalized jaw opening for each arm, left first. The paired grasps rotate two
cards into opposing slopes and release them together. An elevated approach keeps
the second pair clear of the first. The right arm places the span independently.
The two arms then form the upper triangle and return home. The scorer accepts
other construction orders.

Each correctly identified card in a stable structure contributes 1/7.

- The last 16 samples cover about half a second. A card must remain within
  2.5 mm and 2.5° of its terminal pose, with no positive-force contact with a
  chip or robot during that interval.
- Match the final centres within 8 mm and orientations within 8°. A half-turn
  in the card's own plane is equivalent because the indices are two-ended.
  Turning the printed face over is a different outcome.
- Require compressive contact in the final sample and at least 12 of the 16
  samples. Each lower pair must meet at its ridge with both feet on the felt.
  The span needs both standing pairs and load from each side. Both upper feet
  must bear on the span and the upper cards must meet.
- Match physical roles before checking identity. Exchanging two printed cards
  in an otherwise complete structure earns 5/7. A span resting on just one of
  two correctly built lower pairs leaves 4/7. A transient or held pose cannot
  earn full credit.

Run `python -m unittest discover -s tasks/house_of_cards` to check the geometry,
motion format, scoring, release, symmetry and misleading outcomes. Run
`gib verify tasks/house_of_cards --video` for both independent physical trials.

## Asset credits

The card pips, backs, chip patterns and felt artwork are generated locally in
`art.py` using NumPy and Pillow, including Pillow's built-in font for digits.
The only geometry is procedural boxes and cylinders. The textures, geometry
and offline inverse-kinematics waypoints were created for this task and are
distributed with the repository. The product links above supply scale references
only. There are no external scans, product images, downloaded fonts, custom
robot parts or simulator patches.
