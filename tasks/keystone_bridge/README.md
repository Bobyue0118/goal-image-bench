# The boat that built its bridge

Five wooden blocks make a dry arch over a canal. The packet boat serves twice. First its inverted hull carries the two inner stones while the mason fits the key. After the arch takes the load, the same boat returns upright below the road and the red coupe parks above it.

The `centering` image shows the intermediate load-bearing arrangement before closure. The cut of the inverted hull follows the two sloping intrados faces. Its cabin sits on the small timber stand. The `crossing` and `profile` views show one final arrangement. Use the colour sequence, the meeting of the inlaid bands and the gaps above the upright boat to read the shape of the arch. The two road inlays register the width of the car and the alignment of the spans.

## Construction and control

The 436 mm wide plinth, both ramps, green abutments, canal and timber stand form a single stationary bench-mounted assembly. The canal is a solid painted insert. The exposed shoulders at the inner ends of the ramps resist outward thrust. Seven separate rigid bodies move freely under gravity, including five independent arch stones. The two inclined stone joints and the central tapered key transfer the load into the abutments. There are no magnets, inter-body constraints or simulation patches.

The reference uses the standard dual YAM station. It solves the arm kinematics offline and sends six synchronized `move_j` paths. The boat starts on its side. The left hand grasps the paddle box from above and rolls the boat a quarter turn so that its cabin lands on the stand. The arms pick the two splayed springers and then the two haunches in mirrored pairs, rotating each to line up its bearing faces. The left hand presses in the key, approaches horizontally, pinches the paddle box above and below, backs the boat clear and rolls it 180 degrees in free space. The boat lands on the water just forward of the stand. The right hand sets down the coupe.

The visual timber has routed edges and a seeded grain pattern. Collision uses the unrounded convex cuts at their nominal bearing planes. The cabin and paddle box have their own contact hulls. The car is a solid wooden toy with four fixed wheel discs. Each wheel has a separate convex collider. Inlays, hubcaps, windows and thin brass details are cosmetic. They supply no support. The challenge ends with a static display and does not require driving or floating.

## Progress

| Component | Points | Evidence |
|---|---:|---|
| Centering | 15 | 5 for the released inverted boat on the stand and 5 for each released inner stone actually bearing on it |
| Springers | 14 | Both lower stones seated against the fixed bridge |
| Haunches | 16 | Each inner stone in place and bearing on its springer |
| Key | 11 | The centred key in contact with the two supported sides |
| Self-support | 18 | Both load paths complete with no stone bearing on the boat |
| Boat | 13 | Upright on the canal, clear of the arch |
| Car | 13 | Resting on the arch at the crown |

The centering mark uses the best sustained interval of ten consecutive samples. Full credit needs both bearing contacts at once while the arch is open. Once the key bears on both haunches, continued contact between the hull and the arch earns no centering points. The scorer retains points earned while the arch was open. Each other mark uses the weakest of the final thirteen samples, about 0.4 seconds at 30 Hz. An object must remain within 1.5 mm and 2.5 degrees of its terminal pose throughout that window. Gripper-supported pieces receive no placement credit. The scorer tests contact samples carrying at least 0.015 N. Brief contacts between exposures can be missed.

Pose credit is full through 5 mm and 5 degrees, then decreases linearly to zero at 20 mm or 25 degrees. Each side earns its own share. The weaker pose limits credit along a bearing joint. Opposite cuts can trade places with a half-turn about vertical. For each matching pair, the scorer compares the two one-to-one assignments and keeps the higher sum of pose scores. A loose piece passing behind its seated mate no longer changes which side receives credit. The key can face either way and the car can park in either direction. The paddle box of the boat faces the viewer as pictured.

## Checks

Run `gib check tasks/keystone_bridge` and `gib verify tasks/keystone_bridge`. Pass the resulting `reference-1` or `reference-2` directory to `python tasks/keystone_bridge/test_score.py`. The observed incomplete bridge after command four scores 0.56, with the boat still bearing the haunches and no self-support, upright-boat or car credit. Starting the same replay at command five, after the key is seated but before the boat is removed, scores 0.85. That suffix contains no evidence of the boat supporting the open arch. The tests also cover each interchangeable pair, a final-only history and a missing key contact. A single correctly seated lower stone scores 0.07 even when its loose mate has crossed to the same bank.

A gravity-only comparison starts with the `centering` layout and leaves the arms at home. With the boat under the two haunches, each sinks 0.62 mm in one simulated second and both stay in contact with the hull. Repeating with the boat in its initial location, both haunches fall 35.45 mm and lose contact with their springers. Starting instead from `crossing`, all four stone joints and the coupe remain loaded after one second without any load on the boat from the arch.

## Provenance

Adapted from the author's D03 task in the AsPictured assembly collection. This version consolidates the abutments and approach pieces into the mounted base and replaces the lowering wedges with a short stand under the cabin. The design preserves the role of the boat as a removable form. All task geometry, grain and inlays are generated locally by `scene.py` and `workshop.py`. No external textures, meshes, photographs or model-generated images are distributed. The new artwork is contributed for redistribution with this task. The stock station and renderer retain their existing terms as recorded in `THIRD_PARTY.md`.

The review image `assets/rollout-final.png` is the last frame of the locally recorded Astra-6.3 High x Codex evaluation selected in `submission.json`. It is for reviewers only and is excluded from the goal images shown to the model.
