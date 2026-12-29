<h1 align="center">Goal Image Bench</h1>

<p align="center">
  Given a goal image, robots can now take on complex tasks.<br>
  <strong>But where are their limits? And how long would you wait?</strong>
</p>

<p align="center">
  <a href="https://goalimagebench.github.io/">Website</a> &nbsp;·&nbsp;
  <a href="https://goalimagebench.github.io/#leaderboard">Leaderboard</a> &nbsp;·&nbsp;
  <a href="https://github.com/GoalImageBench/goal-image-bench/tree/task/tasks">Tasks</a> &nbsp;·&nbsp;
  <a href="#contribute-a-task">Contribute</a>
</p>

<p align="center">
  <img src="docs/images/readme/hero.webp" width="100%" alt="On the left, a photo of an assembled spice caddy marked goal. On the right, a sped-up recording of GPT-6.3-Astra building it with two robot arms. The evaluation clock runs to 14:55 and progress ends at 0.54.">
</p>

Goal Image Bench evaluates **how far** and **how fast** Robot Use Agents (RUAs) can go, given goal images. The agent sees a picture of the finished result and a live view of the table. It has to work out the steps, control the robot and recover from its own mistakes before time runs out.

## Task samples

<p align="center">
  <a href="https://github.com/GoalImageBench/goal-image-bench/tree/task/tasks/tengwang_pavilion"><img src="docs/images/readme/tengwang-pavilion.webp" width="19%" alt="Tengwang Pavilion"></a>
  <a href="https://github.com/GoalImageBench/goal-image-bench/tree/task/tasks/simplified_watch_assembly"><img src="docs/images/readme/watch.webp" width="19%" alt="Watch assembly"></a>
  <a href="https://github.com/GoalImageBench/goal-image-bench/tree/task/tasks/study_desk"><img src="docs/images/readme/study-desk.webp" width="19%" alt="Study desk"></a>
  <a href="https://github.com/GoalImageBench/goal-image-bench/tree/task/tasks/crossing_marble_run"><img src="docs/images/readme/marble-run.webp" width="19%" alt="Marble run"></a>
  <a href="https://github.com/GoalImageBench/goal-image-bench/tree/task/tasks/spice_caddy"><img src="docs/images/readme/spice-caddy.webp" width="19%" alt="Spice caddy"></a>
</p>

<p align="center">
  More tasks are on the way. <a href="#contribute-a-task"><strong>The next one could be yours.</strong></a>
</p>

A picture can show what is awkward to say, such as which way a gear faces or where a track crosses over itself. Every task runs in simulation with one Franka Panda arm or two YAM arms. [Browse all tasks](https://github.com/GoalImageBench/goal-image-bench/tree/task/tasks).

## How far, and how fast?

A robot that takes an hour to get it right is still hard to live with.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/scoring-dark.webp">
  <img src="docs/images/readme/scoring-light.webp" width="100%" alt="An example run. Progress rises in steps to 0.60, the agent submits early, and the score holds until the time limit. Final progress is 0.60. Efficiency, the share of the area under the curve, is 0.34.">
</picture>

- **Final progress** is the score when the run ends, from 0 to 1.
- **Efficiency** is the share of the chart under the progress curve, so early progress counts for more.
- **Overall** is the average of the two.

## Deployment-aligned timing

**We count only the time that would pass if the robot were deployed in the real world.**

Model thinking, network latency, camera delay and robot motion all count. Simulation speed, rendering and machine load do not.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/timing-dark.webp">
  <img src="docs/images/readme/timing-light.webp" width="100%" alt="An illustrative example of the same run on two computers. The fast computer takes 10.5 seconds and the busy computer takes 47.0 seconds. The deployment time is 9.0 seconds on both.">
</picture>

This principle lets us evaluate long tasks in parallel across many machines while holding every agent to the same real-world clock. Our [evaluation protocol](protocols/deployment-v2.md) defines the rules, and an [early draft of our methodology manuscript](docs/timing.pdf) explains the theory.

## First results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/leaderboard-dark.webp">
  <img src="docs/images/readme/leaderboard-light.webp" width="100%" alt="Overall scores. GPT-6.3-Astra 0.28, Opus-5.6 0.10, DeepSeek-V4.1-Flash 0.02, Gemini-4-Neon 0.01.">
</picture>

Scores are averaged over the five tasks above, with one valid run for each agent on each task. Small gaps between agents may not be meaningful.

<details>
<summary><strong>Scores for each task</strong></summary>

<br>

Each cell shows final progress / efficiency.

| Task | GPT-6.3-Astra (high fast) | Opus-5.6 (high) | DeepSeek-V4.1-Flash (high) | Gemini-4-Neon (high) |
| --- | ---: | ---: | ---: | ---: |
| Tengwang Pavilion | 0.56 / 0.40 | 0.03 / 0.05 | 0.00 / 0.00 | 0.00 / 0.00 |
| Watch assembly | 0.00 / 0.01 | 0.02 / 0.03 | 0.00 / 0.00 | 0.00 / 0.00 |
| Study desk | 0.33 / 0.17 | 0.23 / 0.15 | 0.13 / 0.03 | 0.04 / 0.04 |
| Marble run | 0.36 / 0.15 | 0.20 / 0.09 | 0.00 / 0.00 | 0.00 / 0.00 |
| Spice caddy | 0.54 / 0.33 | 0.17 / 0.05 | 0.00 / 0.03 | 0.00 / 0.00 |

</details>

### Looking finished is not enough

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/comparison-dark.webp">
  <img src="docs/images/readme/comparison-light.webp" width="100%" alt="Three views of the spice caddy. The goal image shows every part seated. GPT-6.3-Astra scores 0.54 with a caddy that looks finished, but its left end board is not fully seated and both red keys are on the table. Opus-5.6 scores 0.17.">
</picture>

The scorer checks where each part rests and what holds it up. The agent never sees these checks.

## Contribute a task

What can you show a robot in a picture that it still struggles to do?

**[Join us as a co-author!](CONTRIBUTING.md#join-us-as-a-co-author)** Submit one or more tasks before **January 18, 2027 at 23:59 AoE** (Anywhere on Earth). If we accept at least one of them, you will be listed as a co-author on the Goal Image Bench paper.

- **The image matters.** The goal is hard to put into words.
- **It can be solved.** Your own solution scores 1.0 twice.
- **It can be measured.** Partial work earns partial credit.
- **It is hard.** Tasks where Astra-6.3 High or Opus-5.6 High scores below 0.4 get priority. Any valid score is welcome.

### Get started

You need Linux x86-64, an NVIDIA RTX GPU, Git, uv and Python 3.12. Building and checking a task requires no model account.

1. [Fork this repository](https://github.com/GoalImageBench/goal-image-bench/fork) with **Copy the `main` branch only** selected.
2. Set up your fork and open an empty station. Replace `YOUR_LOGIN` and `my_task` with your own names.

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

3. Build your task with the [author guide](docs/authoring.md), then follow [CONTRIBUTING.md](CONTRIBUTING.md) to test it and open a pull request to our `task` branch.

The renderer has its own [setup notes and NVIDIA license step](CONTRIBUTING.md#renderer-setup). Use `--station franka` for a single arm.

## Run the benchmark

The `main` branch holds the framework. The [`task` branch](https://github.com/GoalImageBench/goal-image-bench/tree/task) adds every accepted task.

```bash
git clone --single-branch --branch task https://github.com/GoalImageBench/goal-image-bench.git
```

Install it with the steps above, then see [model evaluation](CONTRIBUTING.md#model-evaluation) for the supported agents.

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
