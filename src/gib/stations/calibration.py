def camera_module(camera):
    """The sandbox gets only the published calibration and two pure functions."""
    return f'''import numpy as np

K = np.array({camera["K"]})
C = np.array({camera["C"]})
R = np.array({camera["R"]})


def project_xyz(x, y, z):
    """Project a point in table coordinates (metres) to original image pixels."""
    p = K @ R.T @ (np.array([x, y, z]) - C)
    if not np.isfinite(p).all() or p[2] <= 0:
        raise ValueError("Expected a finite point in front of the camera")
    return p[:2] / p[2]


def pixel_to_xy(u, v, z):
    """Intersect a pixel ray with the specified horizontal plane (metres)."""
    ray = R @ np.linalg.solve(K, [u, v, 1])
    if not np.isfinite([*ray, z]).all() or abs(ray[2]) < 1e-9 or (z - C[2]) / ray[2] <= 0:
        raise ValueError("No forward intersection with the specified plane")
    return (C + ray * ((z - C[2]) / ray[2]))[:2]
'''
