# Review and releases

## Pull requests

The task workflow checks one changed task directory using the base revision of the validator. It reads metadata, image structure and the submission evidence index. The job does not import task Python, run a model, install task-specific dependencies or provision a GPU.

1. Review the images, goal order, asset provenance and the task's purpose. Check whether a person can infer the scored relationships from the supplied pictures.
2. Inspect the contributor's scene, reference, scorer and any simulator patch. Check hulls against visible geometry, contacts and friction, rigid part connectivity, gravity after release, collision shortcuts, equivalent solutions, partial credit, score reversibility and misleading wrong states. Require a reason for every physics change. Compare patched and unpatched behavior under fixed actions and with the flexible objects removed.
3. Check out the exact PR state on an isolated GPU host. Run `gib check tasks/<id> --submission` and `gib verify tasks/<id>`. Inspect the image comparisons, videos, score components and partial case. An invalid execution is a failed check.
4. Keep private run records separate from the public PR. Review the author's single qualifying Astra High result and request clarifications on extra attempts. Rerun under maintainer control before publishing benchmark scores.

## Freeze and evaluate a release

Only put reviewed folders in the release root. Run `gib freeze --root tasks` to write a manifest to the new output directory. Store reviewed manifests in `releases/` and tag the corresponding checkout to preserve all task files and the environment lock. A manifest references those files by digest.

```sh
gib suite releases/<version>.json --root tasks
```

Replace the placeholder with a release file. The suite command uses the operator's GPU and model quota. It checks the frozen platform and every task digest before invoking a model. It starts a separate process for each task and records a local results index after each episode. This keeps task patches independent. Run separate commands on separate hosts or GPUs for independent tasks. The one-off eval command also works without a release manifest. No maintainer service allocates compute.

## Test the software

```sh
uv sync --frozen
source .venv/bin/activate
python -m unittest discover -s tests
SIMPLE_RUA_CODEX_FIXTURE=1 python -m unittest discover -s tests
```

The optional fixture uses an installed Codex CLI with a loopback server and an isolated home. It does not contact a paid provider. It exercises actual MCP transport and telemetry. For a GPU check, install the separate Isaac environment and run `GIB_TEST_ISAAC=1 python -m unittest discover -s tests -p test_isaac.py`. This validates the camera projection, rope and cloth in the first frame after a rewind. In a fresh repository, preview both empty stations. In a task checkout, run verify for each reviewed task.
