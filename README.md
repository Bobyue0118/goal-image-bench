<h1 align="center">Goal Image Bench</h1>

<p align="center">
  Given a goal image, Robot Use Agents (RUAs) can now accomplish complex, long-horizon manipulation tasks.<br>
  <strong>But where are their limits?</strong><br>
  <strong>And how long would it take them to complete these tasks in the real world?</strong>
</p>

**Goal Image Bench** is a community-built benchmark for robotic manipulation in simulation. We measure how much of a visual goal an agent can achieve and how long a person would have to wait.

[Browse the tasks](https://github.com/GoalImageBench/goal-image-bench/tree/task/tasks) · [Contribute a task](#contribute-a-task) · [Author guide](docs/authoring.md) · [Evaluation protocol](protocols/deployment-v2.md)

**Contributing a task?** [Fork this repository](https://github.com/GoalImageBench/goal-image-bench/fork) with **Copy the `main` branch only** selected. Build your task on a new branch in your fork, then open a pull request against **`GoalImageBench/goal-image-bench:task`**.

The default `main` branch contains the framework and empty robot stations. The [`task` branch](https://github.com/GoalImageBench/goal-image-bench/tree/task) includes the framework and all accepted tasks. To run the benchmark locally, clone that branch with its history.

```bash
git clone --single-branch --branch task https://github.com/GoalImageBench/goal-image-bench.git
```

## From a picture to a plan

Imagine showing a robot a photo of your desk and asking it to *put everything back like this*. The picture tells it which way the notebook should face, where the cables belong and how much space to leave for writing. Swap in a photo of the same desk set up for a video call, and the robot has a different job.

The hard part is working backward from the result. A part that belongs at the top of an assembly may have to come off first to make room underneath. Pulling one end of a cable can undo a loop the robot just made. The agent has to choose a sequence of grasps, watch what actually moves and recover when a step goes wrong.

Each task starts with a live camera view and one or more goal images. The agent controls a simulated robot and receives updated images and robot state as it acts. A second angle can reveal a hidden connection.

**Can the agent infer the missing steps from the finished object alone?** We can test this by keeping the starting scene and final goal fixed, then repeating the task with an extra image of an intermediate step.

## How long would you wait?

If your meeting starts in five minutes, a perfectly arranged desk after ten minutes is still too late.

Each task has a deadline and a **progress score from 0 to 1**. Together, progress and elapsed time tell us how far the robot got before the deadline and how quickly it finished when it succeeded. The scorer can inspect physical state and contact history hidden from the agent, so it can distinguish a stable assembly from one the gripper is still holding up.

We estimate how long a person would wait for a real robot using a shared [evaluation clock](protocols/deployment-v2.md) in simulation. Model reasoning, camera feedback and robot motion all take time. The clock counts overlapping work once and excludes delays from running the simulator.

## Contribute a task

What can you show a robot in a picture that it still struggles to do? We’d love to build Goal Image Bench with you!

**[Join us as a co-author!](CONTRIBUTING.md#join-us-as-a-co-author)** Submit one or more tasks via pull requests to the `task` branch before **January 18, 2027 at 23:59 AoE** (Anywhere on Earth).

**If we accept at least one of those tasks, you’ll be listed as a co-author on the Goal Image Bench paper.**

Start with an empty station and design your own scene, goal images, deadline and scoring rules.

| Station | Robot | Cameras |
| --- | --- | --- |
| `franka` | One Franka Panda with an 80 mm Panda Hand | External view |
| `dual_yam` | Two I2RT YAM arms | External view and two fixed wrist cameras |

Both stations use **Newton** for physics and **Isaac Sim RTX** for rendering. Keep the station cameras fixed for the initial scene and raw observations. Goal images can use separate external views. You can work with rigid objects, ropes and cloth. If your task needs different rope or cloth dynamics, you can include a [task-specific Newton patch](docs/architecture.md#a-task-specific-newton-patch).

### What makes a good task?

- **The image matters.** The goal shows a shape, arrangement or spatial relationship that would be difficult to specify precisely in words alone.
- **The scale makes sense.** Use plausible real-world dimensions. If you enlarge or shrink objects beyond that range, [prefix the task ID with `simplified_`](CONTRIBUTING.md#asset-scale-and-task-names) and explain why.
- **The robot can solve it.** Your reference solution scores **1.0 twice** using only public robot commands.
- **Progress is measurable.** A reachable intermediate state earns meaningful partial credit.

For your PR, run **Astra-6.3 High x Codex** or **Opus-5.6 High x Claude Code** once and report the unrounded progress score. **Any valid score is welcome.** When deciding which tasks to accept, reviewers give priority to tasks where either model scores **below 0.4**.

[View the full submission checklist](CONTRIBUTING.md#checklist-before-submission) · [Check current model support](CONTRIBUTING.md#model-evaluation)

### Get started

Use Linux x86-64, an NVIDIA RTX GPU with a compatible driver, Git, uv and Python 3.12. The renderer runs in a separate Python 3.11 environment. See [renderer setup](CONTRIBUTING.md#renderer-setup) for the NVIDIA license step or to reuse an existing installation. Preview and verification require no model account.

After [forking only `main`](https://github.com/GoalImageBench/goal-image-bench/fork), replace `YOUR_LOGIN` with your GitHub username and `my_task` with a [unique task ID](CONTRIBUTING.md#submit-one-task). Clone your fork to avoid downloading the existing task assets.

```bash
git clone --single-branch --branch main https://github.com/YOUR_LOGIN/goal-image-bench.git
cd goal-image-bench
git switch -c my_task
uv sync --frozen
uv venv --python 3.11 .venv-isaac
uv pip install --python .venv-isaac/bin/python --extra-index-url https://pypi.nvidia.com \
  'isaacsim[all,extscache]==5.0.0.0'
uv pip install --python .venv-isaac/bin/python 'warp-lang==1.8.1'
source .venv/bin/activate
gib doctor
gib new my_task --name "Assemble a wooden toy" --station dual_yam
gib preview tasks/my_task
```

Choose a unique lowercase snake_case ID for the folder and a descriptive `--name` for readers. Use `--station franka` for a single arm. The first preview may take a few minutes to compile shaders.

Follow the [author guide](docs/authoring.md) to implement your task. Include the initial image and every goal image alongside the code that reproduces them. Once you’ve verified your task and run one model, push your branch to your fork and open [one pull request per task](CONTRIBUTING.md#submit-a-pull-request) with **`task`** as the upstream base. Maintainers independently verify and rerun tasks before publishing results.

<details>
<summary><strong>Verify, evaluate and submit</strong></summary>

For third-party tasks, start with `gib check`. It reads the package without running task code. Review and isolate unfamiliar Python and physics patches before preview or verification.

```bash
gib preview tasks/my_task --save
gib check tasks/my_task
gib verify tasks/my_task
```

Verification rebuilds the images, checks the live starting frame, runs the reference twice and tests for partial credit. Inspect the videos and test a plausible wrong result against your scorer.

Install [Codex or Claude Code](CONTRIBUTING.md#model-evaluation). Evaluation runs locally on your GPU and uses your model quota. The script sandbox requires Linux Landlock and Python 3.12 at `/usr/bin/python3`. Set `VERIFY_DIR` to the folder printed by `gib verify`. Run the setup script once, then commit your task before evaluation.

```bash
bash scripts/setup-agent.sh
git add tasks/my_task
git commit -m "Prepare my_task for evaluation"
gib eval tasks/my_task --profile astra-high --verification "$VERIFY_DIR"
```

Use `--profile opus-high` for Claude Code. The [model evaluation guide](CONTRIBUTING.md#model-evaluation) lists all seven CLIs. The [Harness Adapter specification](docs/harness-adapter.md) explains the timing evidence required for each one.

Select one valid Astra or Opus run and set `EVAL_ID` to its folder name under `output/`. Report its score from `submission.json` in your PR.

```bash
gib submit tasks/my_task --eval "$EVAL_ID"
gib check tasks/my_task --submission
git add tasks/my_task
git commit -m "Submit my_task with its selected evaluation"
git push -u origin my_task
gh pr create --repo GoalImageBench/goal-image-bench --base task --head YOUR_LOGIN:my_task
```

You can keep improving the task after the evaluation. The selected run stays tied to its Git commit. The reference and image checks apply to the task you submit. Keep that commit in the PR history and include only `tasks/my_task/` with its images, `task.toml` and generated `submission.json`. Keep videos and raw runs local.

</details>

<details>
<summary><strong>Replay or rescore a saved run</strong></summary>

Check out the commit recorded in `evaluation.json` and set `RUN_DIR` to the saved evaluation directory. Neither command calls the model.

```bash
gib rescore tasks/my_task --run "$RUN_DIR"
gib replay tasks/my_task --run "$RUN_DIR"
```

</details>

## Citation

If you use Goal Image Bench in your research, please cite this repository.

```bibtex
@misc{goalimagebench2026,
  title  = {{Goal Image Bench}},
  author = {{Goal Image Bench Authors}},
  year   = {2026},
  url    = {https://github.com/GoalImageBench/goal-image-bench}
}
```

[Architecture](docs/architecture.md) · [Review and releases](docs/review.md) · [MIT License](LICENSE) · [Asset sources and licenses](THIRD_PARTY.md)
