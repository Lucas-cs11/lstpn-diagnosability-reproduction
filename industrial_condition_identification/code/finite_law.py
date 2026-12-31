"""Finite class-conditional triangular kernels and lattice observation probabilities."""
import numpy as np
from fractions import Fraction as Q

def cdf(x, l, m, h):
    with np.errstate(divide='ignore', invalid='ignore'):
        left = (x - l) ** 2 / np.maximum((h - l) * (m - l), 1e-300)
        right = 1 - (h - x) ** 2 / np.maximum((h - l) * (h - m), 1e-300)
    return np.where(x <= l, 0, np.where(x >= h, 1, np.where(x <= m, left, right)))

def atom_mass(X, atoms):
    X = np.asarray(X, float)
    cent = np.array(atoms['centers'])
    lo = np.array(atoms['lo'])
    hi = np.array(atoms['hi'])
    x = X[:, None, :]
    q = np.prod(np.clip(cdf(x + 0.5, lo, cent, hi) - cdf(x - 0.5, lo, cent, hi), 0, 1), axis=2)
    U = np.array(atoms['background_upper'])
    a = np.maximum(X - 0.5, 0)
    b = np.minimum(X + 0.5, U)
    bg = np.prod(np.maximum(0, b - a) / U, axis=1)
    return np.column_stack([q, bg])

def dictionary(X, y):
    X = np.asarray(X, int)
    y = np.asarray(y, int)
    n = len(X)
    d = X.shape[1]
    lo = np.empty_like(X)
    hi = np.empty_like(X)
    proposals = []
    for mult in [0.5, 1, 2, 4]:
        cls_specs = []
        for cls in [0, 1]:
            ids = np.flatnonzero(y == cls)
            xx = X[ids]
            h = np.maximum(1, np.ceil(1.06 * np.std(xx, axis=0, ddof=1) * len(xx) ** (-1 / (d + 4))))
            h = np.maximum(1, np.ceil(h * mult)).astype(int)
            cls_specs.append(dict(centers=xx.tolist(), lo=np.maximum(0, xx - h).tolist(), hi=(xx + h).tolist(), background_upper=[1] * d))
        losses = []
        for cls in [0, 1]:
            xx = X[y == cls]
            logs = []
            for k in [0, 1]:
                q = atom_mass(xx, cls_specs[k])[:, :len(cls_specs[k]['centers'])]
                if cls == k:
                    np.fill_diagonal(q, 0)
                mass = q.sum(axis=1) / (q.shape[1] - (cls == k))
                logs.append(mass)
            p = logs[cls] / np.maximum(logs[0] + logs[1], 1e-300)
            losses.append(float(np.mean(-np.log(np.maximum(p, 1e-300)))))
        proposals.append((float(np.mean(losses)), mult, cls_specs))
    best = min(proposals, key=lambda z: (z[0], z[1]))
    selected = best[1]
    for cls in [0, 1]:
        ids = np.flatnonzero(y == cls)
        lo[ids] = best[2][cls]['lo']
        hi[ids] = best[2][cls]['hi']
    U = np.maximum(2 * np.max(X, axis=0) + 1, np.max(hi, axis=0))
    return dict(centers=X.tolist(), lo=lo.tolist(), hi=hi.tolist(), background_upper=U.tolist(), center_labels=y.tolist(), selected_original_multiplier=selected)

def predict(X, model):
    q = atom_mass(X, model['atoms'])
    w = np.array([[float(Q(v)) for v in cls] for cls in model['weights']])
    mass = q @ w.T
    total = mass.sum(axis=1)
    valid = total > 0
    p = np.full(len(q), np.nan)
    p[valid] = mass[valid, 1] / total[valid]
    return (p, mass)
