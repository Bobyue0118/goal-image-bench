# Submit one task

Use your own RTX GPU and model quota. Both stations require Newton physics and Isaac Sim RTX rendering, including the YAM wrist cameras. Start with either station and design the task freely. Keep all changes in one folder under `tasks/`. Each PR has its own scene, assets, images, scoring code, solution and optional Newton patch. The repository builds its task list by scanning folders.

## What to include

| Path inside the task | Purpose |
|---|---|
| `task.toml` | Folder ID, version, station, positive time limit in seconds, ordered goal labels |
| `scene.py` | Implement `setup(label)` for initial and every declared label |
| `images/initial.png` | Initial frame in the live camera configuration |
| `images/<label>.png` | One RGB PNG per declared goal in the specified order |
| `score.py` | Define fractional progress over privileged state and history |
| `reference.py` | Solve the task through the public robot motion interface |
| `README.md` | Explain intent, what the images specify, stage credit, equivalences, failure cases, known limitations and asset permissions |
| `submission.json` | Generated evidence index for a qualifying model evaluation |
| `assets/` | Local task resources when needed |
| `sim/changes.patch`, `sim/reason.md` | Only when the default Newton behavior needs a task-specific change |

The author sets the time limit for everyone. Use the same assets across views. The initial external calibration drives live observations. Goal views may show different configurations or details with independent external calibrations. Both YAM wrist mounts are fixed. Neither station accepts wrist overrides. See [authoring](docs/authoring.md) for signatures and units.

## Renderer setup

Follow the installation steps in the README from the checkout root. Newton uses Python 3.12. The headless renderer requires Python 3.11 with Isaac Sim 5.0.0.0, its extension cache and Warp 1.8.1. Keep those packages separate from Newton's Warp install. If you already have that environment, set `GIB_ISAAC_PYTHON` to its absolute Python executable path and skip creating `.venv-isaac`. The default GPU is device 0. Use `GIB_ISAAC_GPU` to select a different Kit device.

Review the NVIDIA Omniverse license before running the renderer. If you accept its terms, set `OMNI_KIT_ACCEPT_EULA=YES` in your shell for headless execution. Run `gib doctor` to check package versions and `gib preview` to test rendering on your GPU. A failed capture leaves Isaac and Kit logs in the output directory under `renderer/`.

Regenerate images and verification evidence from older renderers before submitting. Compare the new PNGs before using `--save --replace`.

## Local workflow

After implementing the scene and declaring the labels, write the actual submission PNGs and test your scorer and solution.

```sh
gib preview tasks/my_task --save
gib check tasks/my_task
gib verify tasks/my_task
```

Use `--save --replace` to explicitly replace existing PNGs. Without `--save`, preview writes only to the output directory. Look at the rebuilt images, the reference videos and the privileged records. Check at least one visually plausible incorrect result. Explain how the score treats it. A 0/1 scorer is ineligible. Verification needs a reachable partial score and two full scores. Submit a real robot solution even if you used direct object manipulation during development.

Set `VERIFY_DIR` to the successful verification folder. The next command spends your quota.

```sh
gib eval tasks/my_task --verification "$VERIFY_DIR"
```

A single valid Astra High episode must earn **progress ≤ 0.4** before rounding. Fast is optional. Results measure progress in that episode. No success-rate calculation is involved. Script execution has a separate audited budget of 2% of the declared task time. Infrastructure errors, missing telemetry and invalid episodes cannot be submitted as zero progress. Disclose additional attempts to the reviewers.

Set `RUN_DIR` to the printed model evaluation folder.

```sh
gib pack tasks/my_task --run "$RUN_DIR"
gib check tasks/my_task --submission
```

Open a PR containing only the task folder. Include links to the reviewed reference and agent videos if you have a place to share them. Keep raw evidence locally for review. Never include private model logs, credentials, raw working directories or personal machine paths. Changing the goal order, PNGs, physics, scorer, assets or other executable inputs invalidates the previous evidence. Bump the task version for updates. Maintainers independently verify and rerun accepted tasks.
