# Goal Image Bench

A local benchmark for physical manipulation from visual goals. A task supplies the initial scene, one or more ordered goal views, a robot solution and a progress function. An evaluator reconstructs every view in Newton, runs a robot under a shared clock and saves evidence for independent review.

This checkout starts with empty stations. It includes no benchmark tasks, task generator, model weights, shared GPU queue or hosted service.

## Install

Use a Linux x86-64 workstation with an NVIDIA RTX GPU, a compatible driver, Git, uv and Python 3.12. The current script sandbox uses Linux Landlock and /usr/bin/python3 at version 3.12. Run commands from the repository root.

```sh
uv sync --frozen
source .venv/bin/activate
gib doctor
```

**Newton + ViewerRTX is required for both stations and all cameras.** The lockfile pins the renderer dependencies. A missing RTX runtime stops the run. There is no alternative rendering backend. The first preview can take several minutes to compile Warp kernels and shaders. Each invocation prints the absolute path of its working directory under `output/`.

## Start with a bare table

```sh
gib new my_task --station dual_yam
gib preview tasks/my_task
```

Choose `--station franka` for a single Panda arm with the standard 80 mm Franka Hand. The new directory contains a manifest, an empty `images/` directory and a `scene.py` that returns an empty scene. Preview works before you have chosen the task or goals.

## Run a reviewed task

```sh
gib check tasks/my_task
gib verify tasks/my_task
```

Check reads package data without executing task Python. Verify executes local code, compares every PNG with a fresh rendering and runs the robot reference twice. It exercises partial scoring and produces a video per run. No model account is needed for either command.

Read and isolate third-party Python and physics patches before execution. A subprocess shares its host user's privileges. The restricted model tools do not sandbox the contributor's code.

## Evaluate locally

Install a compatible Codex CLI and authenticate with your own access to Astra High. Set up the restricted script interpreter once after installation.

```sh
bash scripts/setup-agent.sh
gib eval tasks/my_task --verification "$VERIFY_DIR"
```

Set `VERIFY_DIR` to the printed verification directory. Omitting the option performs verification first. The CLI rebuilds every image even with a prior report. The command starts one billable run. It uses High reasoning and leaves Fast off by default. Add `--fast` to request Fast. Only a valid Astra High run qualifies for submission. A different bundled Codex model may be selected with `--model` for local comparisons where the same tool and timing evidence is available.

The resulting folder contains `report.json`, `score.json`, `timing.json`, `script_audit.json`, `video/scene.mp4` and local records. Keep private traces and credentials outside Git. To recompute a score or rerun recorded actions without calling a model, set `RUN_DIR` to that folder and use

```sh
gib rescore tasks/my_task --run "$RUN_DIR"
gib replay tasks/my_task --run "$RUN_DIR"
```

See [contributing](CONTRIBUTING.md), [the author API](docs/authoring.md), [the protocol](protocols/deployment-v1.md), [architecture](docs/architecture.md), [review and releases](docs/review.md) and [third-party sources](THIRD_PARTY.md).
