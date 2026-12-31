"""Full-variable weighted projected optimization for finite class-conditional laws."""
import numpy as np
from fractions import Fraction as Q
import time
import finite_law as H

def inputs(X, y):
    X = np.asarray(X)
    y = np.asarray(y)
    if X.ndim != 2 or X.shape[1] not in (1, 4) or X.dtype.kind not in 'iu' or np.any(X < 0):
        raise ValueError('integer feature matrix required')
    if y.shape != (len(X),) or y.dtype.kind not in 'iu' or (not np.all(np.isin(y, [0, 1]))) or (min(np.bincount(y, minlength=2)) < 2):
        raise ValueError('need both classes with >=2 observations')
    return (X.astype(np.int64), y.astype(np.int64))

class FullObjective:

    def __init__(self, X, y, atoms, regularization, group=True, chunk=32):
        X, y = inputs(X, y)
        n = len(y)
        if not np.isfinite(regularization) or regularization <= 0:
            raise ValueError('positive regularization required')
        self.X = X
        self.y = y
        self.n = n
        self.reg = float(regularization)
        self.atoms = atoms
        self.w = 0.95 / (2 * np.bincount(y)[y])
        self.s = 1 / (2 * np.bincount(y)[y])
        for k in ('lo', 'hi', 'centers'):
            if len(atoms[k]) != n:
                raise ValueError('atom shape')
        if atoms['centers'] != X.tolist() or atoms['center_labels'] != y.tolist():
            raise ValueError('record identity')
        keys = [(tuple(X[i]), int(y[i]), tuple(atoms['lo'][i]), tuple(atoms['hi'][i]), float(self.w[i])) for i in range(n)]
        gmap = {}
        reps = []
        inv = []
        for i, k in enumerate(keys):
            if not group:
                k = (i, k)
            if k not in gmap:
                gmap[k] = len(reps)
                reps.append(i)
            inv.append(gmap[k])
        self.inv = np.asarray(inv)
        self.reps = np.asarray(reps)
        self.G = len(reps)
        a = {k: [atoms[k][i] for i in reps] for k in ('centers', 'lo', 'hi')}
        a['background_upper'] = atoms['background_upper']
        self.K = np.empty((self.G, self.G))
        self.b = np.empty(self.G)
        for i in range(0, self.G, chunk):
            mass = H.atom_mass(X[self.reps[i:i + chunk]], a)
            self.K[i:i + chunk, :] = mass[:, :-1]
            self.b[i:i + chunk] = mass[:, -1]
        self.diag = self.K.diagonal()[self.inv] * self.w
        self.total_group = np.bincount(self.inv, weights=self.w, minlength=self.G)

    def evaluate(self, theta):
        x = np.asarray(theta, dtype=float)
        if x.shape != (self.n,) or not np.all(np.isfinite(x)):
            raise ValueError('bad theta')
        A = np.bincount(self.inv, weights=self.w * x, minlength=self.G)
        B = np.bincount(self.inv, weights=self.w * (1 - x), minlength=self.G)
        m1 = (self.K @ A + 0.025 * self.b)[self.inv] - self.diag * x
        m0 = (self.K @ B + 0.025 * self.b)[self.inv] - self.diag * (1 - x)
        z1 = 0.5 - self.w * x
        z0 = 0.5 - self.w * (1 - x)
        if np.any(np.minimum.reduce([m1, m0, z1, z0]) <= 0):
            raise FloatingPointError('nonpositive leave-one mass')
        eta = np.log(m1) - np.log(m0) - np.log(z1) + np.log(z0)
        p = 1 / (1 + np.exp(-eta))
        loss = np.dot(self.s, np.logaddexp(0, eta) - self.y * eta) + self.reg * np.dot(self.w, (x - self.y) ** 2)
        r = self.s * (p - self.y)
        u = r * (1 / m1 + 1 / m0)
        grad = self.w * (self.K.T @ np.bincount(self.inv, weights=u, minlength=self.G))[self.inv] - self.diag * u + r * self.w * (1 / z1 + 1 / z0) + 2 * self.reg * self.w * (x - self.y)
        if not np.isfinite(loss) or not np.all(np.isfinite(grad)):
            raise FloatingPointError('nonfinite objective')
        return (float(loss), grad)

def project(v, w, target=0.475):
    v = np.asarray(v, float)
    w = np.asarray(w, float)
    if v.shape != w.shape or not np.all(np.isfinite(v)) or (not np.all(w > 0)) or (not 0 < target < w.sum()):
        raise ValueError('invalid weighted projection')
    lo = float(np.min(v) - 1)
    hi = float(np.max(v))
    for _ in range(70):
        mid = (lo + hi) * 0.5
        if np.dot(w, np.clip(v - mid, 0, 1)) > target:
            lo = mid
        else:
            hi = mid
    out = np.clip(v - (lo + hi) * 0.5, 0, 1)
    if abs(np.dot(w, out) - target) > 1e-12:
        raise FloatingPointError('projection residual')
    return out

def stationarity(x, g, w):
    pg = x - project(x - g / w, w)
    return (float(np.max(np.abs(pg))), float(np.sqrt(np.dot(w, pg ** 2))), float(abs(np.dot(w, x) - 0.475)))

def optimize(obj, *, maxiter=2000, tol=1e-06, deadline_s=None, callback=None):
    if type(maxiter) != int or not 0 <= maxiter <= 2000 or tol != 1e-06 or (deadline_s is not None and deadline_s < 0):
        raise ValueError('unsupported optimizer parameters')
    start = time.monotonic()
    x = obj.y.astype(float)
    F, g = obj.evaluate(x)
    alpha = 1.0
    hist = [F]
    status = 'ITERATION_LIMIT'
    for k in range(maxiter + 1):
        res = stationarity(x, g, obj.w)
        if res[0] <= tol and res[2] <= 1e-12:
            status = 'STATIONARY'
            break
        if deadline_s is not None and time.monotonic() - start >= deadline_s:
            status = 'TIME_LIMIT'
            break
        if k == maxiter:
            break
        accepted = False
        step = alpha
        for _ in range(60):
            if deadline_s is not None and time.monotonic() - start >= deadline_s:
                break
            z = project(x - step * g / obj.w, obj.w)
            d = z - x
            if np.dot(g, d) >= 0:
                break
            Fz, gz = obj.evaluate(z)
            if Fz <= F + 0.0001 * np.dot(g, d):
                x, F, g = (z, Fz, gz)
                hist.append(F)
                alpha = min(64.0, 2 * step)
                accepted = True
                if callback:
                    callback(dict(iteration=k + 1, objective=F, step=step, stationarity=stationarity(x, g, obj.w)))
                break
            step *= 0.5
        if not accepted:
            status = 'TIME_LIMIT' if deadline_s is not None and time.monotonic() - start >= deadline_s else 'LINE_SEARCH_STOP'
            break
    res = stationarity(x, g, obj.w)
    return dict(theta=x, status=status, iterations=len(hist) - 1, objective=F, pg_inf=res[0], pg_D=res[1], constraint=res[2], history=hist, wall_s=time.monotonic() - start)

def rationalize(obj, result):
    if result['status'] != 'STATIONARY':
        raise RuntimeError('optimization did not converge: ' + result['status'])
    x = np.asarray(result['theta'], dtype=float)
    if x.shape != (obj.n,) or not np.all(np.isfinite(x)) or np.any(x < 0) or np.any(x > 1):
        raise ValueError('invalid theta certificate')
    F, g = obj.evaluate(x)
    cert = stationarity(x, g, obj.w)
    if not np.isfinite(result['objective']) or abs(F - result['objective']) > 1e-10 or cert[0] > 1e-06 or (cert[2] > 1e-12):
        raise ValueError('excessive full-variable stationarity residual')
    theta = np.r_[x, 0.5]
    y = obj.y
    n = obj.n
    wf = [Q(19, 20) / int(2 * np.sum(y == v)) for v in y] + [Q(1, 20)]
    tf = [Q(int(np.rint(v * 1000000)), 1000000) for v in theta]
    tf[-1] = Q(1, 2)
    raw = [[a * (1 - t if cls == 0 else t) for a, t in zip(wf, tf)] for cls in [0, 1]]
    den = [sum(z) for z in raw]
    weights = [[v / den[cls] for v in raw[cls]] for cls in [0, 1]]
    assert all((sum(c) == 1 and min(c) >= 0 for c in weights))
    model = dict(atoms=obj.atoms, weights=[[str(v) for v in c] for c in weights], theta=[str(v) for v in tf], regularization=obj.reg, variant='main', optimization={k: v for k, v in result.items() if k not in ('theta', 'history')}, gradient_check_max_abs_error=None, class_mass_before_rational_renormalization=[str(z) for z in den], prior_h1='1/2', scope='fitted finite support completed-cohort law only', optimizer='full-variable weighted projected Armijo', stationarity_recheck=dict(objective=F, pg_inf=cert[0], pg_D=cert[1], constraint=cert[2]))
    m1 = (obj.K @ np.bincount(obj.inv, weights=obj.w * result['theta'], minlength=obj.G) + 0.025 * obj.b)[obj.inv]
    m0 = (obj.K @ np.bincount(obj.inv, weights=obj.w * (1 - result['theta']), minlength=obj.G) + 0.025 * obj.b)[obj.inv]
    pp = np.concatenate([H.predict(obj.X[i:i + 64], model)[0] for i in range(0, obj.n, 64)])
    before = m1 / (m0 + m1)
    model['rationalization_training_max_posterior_difference'] = float(np.max(np.abs(pp - before)))
    if model['rationalization_training_max_posterior_difference'] >= 3e-06:
        raise RuntimeError('rationalization tolerance exceeded')
    return model
