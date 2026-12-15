"""Bounded linear blend skinning shared by glTF positions and PBR bases."""
import numpy as np

MAX_BLEND_BYTES = 128 * 1024**2


def blend_skin(matrices, joint_sets, weight_sets):
    mats = np.asarray(matrices, dtype=np.float64)
    if mats.ndim != 3 or mats.shape[1:] != (4, 4) or not len(mats) or not np.isfinite(mats).all():
        raise ValueError('invalid joint matrices')
    if len(joint_sets) != len(weight_sets) or len(joint_sets) not in (1, 2):
        raise ValueError('expected one or two joint/weight sets')
    n = len(joint_sets[0])
    if n < 1 or n * 16 * 8 > MAX_BLEND_BYTES:
        raise ValueError('skin blend exceeds size budget')
    pairs = []
    total = np.zeros(n, dtype=np.float64)
    for joints, weights in zip(joint_sets, weight_sets):
        j = np.asarray(joints)
        w = np.asarray(weights, dtype=np.float64)
        if j.shape != (n, 4) or j.dtype.kind not in 'iu' or np.any(j < 0) or np.any(j >= len(mats)):
            raise ValueError('invalid joint indices')
        if w.shape != (n, 4) or not np.isfinite(w).all() or np.any(w < 0) or np.any(w > 1):
            raise ValueError('invalid joint weights')
        total += w.sum(axis=1)
        pairs.append((j, w))
    if np.any(total <= 0):
        raise ValueError('zero total joint weight')
    out = np.zeros((n, 4, 4), dtype=np.float64)
    # Chunk the gather, never materialize an N x 8 x 4 x 4 tensor.
    for start in range(0, n, 8192):
        end = min(start + 8192, n)
        for j, w in pairs:
            for k in range(4):
                out[start:end] += mats[j[start:end, k]] * (w[start:end, k] / total[start:end])[:, None, None]
    if not np.isfinite(out).all():
        raise ValueError('nonfinite skin blend')
    return out
