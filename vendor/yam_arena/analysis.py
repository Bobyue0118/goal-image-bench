"""Read the station covers."""
import struct
from pathlib import Path
import numpy as np

def read_stl(path: Path) -> np.ndarray:
    """Triangles (n, 3, 3) from a binary or ASCII STL."""
    data = path.read_bytes()
    if data[:5] == b"solid" and b"facet" in data[:400]:
        lines = data.decode().splitlines()
        verts = [list(map(float, line.split()[1:4])) for line in lines if line.strip().startswith("vertex")]
        return np.array(verts).reshape(-1, 3, 3)
    (n,) = struct.unpack("<I", data[80:84])
    rec = np.frombuffer(data[84 : 84 + n * 50], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    return rec["v"].astype(float)
