# Goal Image Bench

**Can a robot infer the steps of a task from images of the result?**

Goal Image Bench is a community-built benchmark for robotic manipulation in simulation. An agent sees the initial scene and one or more goal images. It must decide what to move, in what order and how to grasp and release each object.

| Initial scene | Robot solution (4×) | Goal image |
| :---: | :---: | :---: |
| <img src="docs/images/initial.png" width="360" alt="Four loose blocks on a table"> | <img src="docs/images/reference.gif" width="360" alt="A Franka arm places two supports, then a beam and a roof"> | <img src="docs/images/goal.png" width="360" alt="A yellow roof on a blue beam spanning two red supports"> |

How far apart should the red supports stand so the beam stays up when the gripper lets go? The agent has to work this out from the two outer images. The animation shows a scripted reference solution that the evaluator keeps hidden.

[How evaluation works](#how-evaluation-works) · [Contribute a task](#contribute-a-task) · [Author API](docs/authoring.md) · [Submission checklist](CONTRIBUTING.md)

## How evaluation works

- **Observation.** The agent receives ordered goal views, a live view of the starting scene, camera calibration and robot specifications. Additional images can reveal an occluded part or show an intermediate assembly.
- **Action.** The agent uses public robot commands and gets fresh images and robot state after each move. Thinking and motion share an [evaluation clock](protocols/deployment-v1.md). The author sets the deadline. Scripts have a separate audited budget of 2% of that time.
- **Progress.** Each task awards a score from **0 to 1**. Its scorer can inspect object poses and contacts across the episode, including information hidden from the agent. In the example above, placing both supports earns 0.5. Completing the structure earns 1.0.

Both stations use **Newton** for physics and **ViewerRTX** for rendering.

| Station | Robot | Camera observations |
| --- | --- | --- |
| `franka` | One Franka Panda with an 80 mm Panda Hand | External view |
| `dual_yam` | Two I2RT YAM arms | External view and two fixed wrist cameras |

## Contribute a task

We are collecting the first set of tasks. Start from either empty station and design a physical goal that is easy to recognize but hard to achieve. The simulator supports rigid objects, ropes and cloth. The block assembly above is a documentation example.

You choose the scene, goal views, deadline and scoring rules. The benchmark fixes the robots, wrist cameras, renderer and clock. Before submitting, show that your task is both solvable and challenging.

| What to demonstrate | Submission requirement |
| --- | --- |
| A robot can solve it | Your reference solution scores **1.0 twice** using the public robot commands. |
| The score measures progress | A reachable intermediate state earns partial credit. Binary scoring is ineligible. |
| The task challenges the baseline | One valid **Astra High** episode earns **progress ≤ 0.4** before rounding. |

### 1. Preview an empty station

Use Linux x86-64, an NVIDIA RTX GPU with a compatible driver, Git, uv and Python 3.12. Preview and verification require no model account. If you plan to contribute, clone your fork in the first step.

```bash
git clone https://github.com/ru-arcl/goal-image-bench.git
cd goal-image-bench
uv sync --frozen
source .venv/bin/activate
gib doctor
gib new my_task --station dual_yam
gib preview tasks/my_task
```

For a single arm, use `--station franka` instead. Preview prints the image directory under `output/`. The first run may take several minutes to compile shaders.

### 2. Define the goal and the score

Work inside `tasks/my_task/`. The [author API](docs/authoring.md) covers units, camera parameters, scene objects and robot commands.

| File | What to provide |
| --- | --- |
| `task.toml` | Set `time_limit_s` and list the ordered goal labels in `images.goals`. |
| `scene.py` | Implement `setup(label)` for `initial` and every goal. Use the same assets across layouts. You can set a different external camera for each label. |
| `score.py` | Implement `score(record, goals)` and return a dictionary with numeric `progress` in [0, 1]. |
| `reference.py` | Implement `actions()` using only the public robot commands. |
| `README.md` | Explain the physical goal, equivalent solutions, scoring, failure cases and asset permissions. |

If the default rope or cloth simulation cannot capture the behavior your task needs, include a [task-specific Newton patch](docs/architecture.md#a-task-specific-newton-patch). The evaluator applies it only to your task.

### 3. Verify the task

```bash
gib preview tasks/my_task --save
gib check tasks/my_task
gib verify tasks/my_task
```

Preview saves `images/initial.png` and one PNG per goal label. Verification rebuilds every image, checks the live starting frame, runs the reference twice and tests for partial credit. Inspect the videos and test a plausible wrong result against your scorer.

For third-party tasks, start with `gib check`. It reads the package without running task code. Review and isolate unfamiliar Python and physics patches before preview or verification.

### 4. Evaluate and submit

Run the evaluation on your own GPU. Install and authenticate a compatible Codex CLI with access to Astra High. The script sandbox requires Linux Landlock and Python 3.12 at `/usr/bin/python3`.

Set `VERIFY_DIR` to the directory printed by `gib verify`. Run the setup script once per installation. **The evaluation command uses your model quota.**

```bash
bash scripts/setup-agent.sh
gib eval tasks/my_task --verification "$VERIFY_DIR"
```

Astra High runs with Fast off by default. Add `--fast` to enable it. Both modes qualify.

Set `RUN_DIR` to the directory printed by `gib eval`. Review `report.json`, `score.json` and `video/scene.mp4`, then generate the submission index.

```bash
gib pack tasks/my_task --run "$RUN_DIR"
gib check tasks/my_task --submission
```

Open **one pull request per task**. Include only `tasks/my_task/` with its generated `submission.json`. Follow the [submission checklist](CONTRIBUTING.md) and keep raw runs, model traces and credentials out of Git. Maintainers independently verify and rerun accepted tasks.

## Reproduce a result

With the same task revision and saved evaluation directory, you can recompute the score or replay the recorded actions without calling the model.

```bash
gib rescore tasks/my_task --run "$RUN_DIR"
gib replay tasks/my_task --run "$RUN_DIR"
```

[Evaluation protocol](protocols/deployment-v1.md) · [Architecture](docs/architecture.md) · [Review and releases](docs/review.md) · [Asset sources and licenses](THIRD_PARTY.md)
