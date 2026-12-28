import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def prepare_sandbox(out, camera):
    from simple_rua.tools import sandbox

    # The stock sandbox exposes /usr/bin/python3, not the simulator venv.
    lib = subprocess.check_output(
        ["/usr/bin/python3", "-ISB", "-c", "import sys; print('python%d.%d' % sys.version_info[:2])"],
        text=True,
    ).strip()
    target = out / "work/.local/lib" / lib
    target.mkdir(parents=True)
    site = Path(sys.prefix) / "agent-site"
    if not site.is_dir():
        raise RuntimeError("Install the script sandbox dependencies with scripts/setup-agent.sh")
    shutil.copytree(site, out / "obs/.python", copy_function=os.link)
    if camera is not None:
        from gib.stations.calibration import camera_module

        with (out / "obs/.python/camera.py").open("x") as module:
            module.write(camera_module(camera))
    (target / "site-packages").symlink_to("../../../../obs/.python", target_is_directory=True)
    sandbox.check(out)
    check = sandbox.run(
        out,
        """set -e
python3 - <<'PY'
from PIL import Image
import numpy as np
import scipy
from scipy.optimize import linear_sum_assignment
import errno, os, socket
from pathlib import Path
obs = Path(os.environ['OBS'])
for module in (np, scipy, Image):
    if not Path(module.__file__).parent.parent.samefile(obs / '.python'):
        raise RuntimeError(f'Unexpected package source: {module.__file__}')
if scipy.__version__ != '1.17.1' or linear_sum_assignment([[9, 1], [2, 5]])[1].tolist() != [1, 0]:
    raise RuntimeError('SciPy preflight failed')
img = Image.open(obs/'goal.png')
img.crop((0,0,16,16)).save('probe.png')
Path('probe.png').unlink()
for op in (lambda: (obs/'probe').touch(), lambda: Path('../trace').stat() and os.listdir('../trace'), socket.socket):
    try:
        op()
    except OSError as exc:
        if exc.errno not in (errno.EACCES, errno.EPERM, errno.EOPNOTSUPP):
            raise
        continue
    raise RuntimeError('Unexpected sandbox access')
print('numpy', np.__version__, 'scipy', scipy.__version__, 'Pillow', Image.__version__, 'goal', img.size)
PY""",
    )
    (out / "sandbox.json").write_text(json.dumps(check, indent=2))
    if check["exit_code"]:
        raise RuntimeError(check["output"])
