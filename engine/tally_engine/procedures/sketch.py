"""The short Python shown under a result: the method in a few lines of
pandas, SciPy and statsmodels, for someone reading along. It is not the
script that repeats a result exactly (../replay.py), so whatever a sketch
leaves out it has to say. Each analysis writes its own lines in res.code;
what every analysis shares is done here."""

from __future__ import annotations

import json
import re

from . import plain_code

EXACT = '# "Copy script" on the result has the full script, which repeats it exactly.'


def literal(v) -> str:
    """A category's code as it is written in the sketch."""
    return repr(v.strftime("%Y-%m-%d") if hasattr(v, "strftime") else plain_code(v))


def target(values, chosen) -> str:
    """The code of the category an analysis counted as the event. chosen: which cases had it."""
    return literal(values[chosen].iloc[0])


def terms(covs: list[str], factors: list[str], against: dict = {}, r: bool = False, together=()) -> str:        # noqa: B006 — read, never written
    """The predictors of a model as a formula has them. against: the group
    each factor's others are compared with, where it is not the first.
    together: pairs whose effects may depend on each other."""
    code = lambda x: re.sub("'", r"\\u0027", json.dumps(v, ensure_ascii=False)) if isinstance(v := plain_code(against[x]), str) else literal(against[x])
    one = lambda x: (f"relevel(factor({x}), ref = {json.dumps(str(plain_code(against[x])), ensure_ascii=False)})" if r else f"C({x}, Treatment({code(x)}))") if x in against else f"{'factor' if r else 'C'}({x})"
    either = lambda x: one(x) if x in factors else x
    return " + ".join(covs + [one(x) for x in factors] + [f"{either(a)}:{either(b)}" for a, b in together])


def clustered(cluster: str | None) -> str:
    """What .fit() takes for standard errors clustered by a variable."""
    return f"cov_type='cluster', cov_kwds={{'groups': pd.factorize(d[{cluster!r}])[0]}}" if cluster else ""


def clustered_sketch(y: str, event: str | None, covs: list[str], factors: list[str], cluster: str, slope: str | None, family: str, against: dict = {}, together=()) -> str:        # noqa: B006 — read, never written
    """A mixed model of a yes-or-no answer or a count, which statsmodels has
    not got by maximum likelihood: the likelihood written out, averaged over
    a grid of what the clusters' own effects might be. In R it is one line."""
    each = {"logit": "y * eta - np.logaddexp(0, eta)", "poisson": "y * eta - np.exp(eta) - gammaln(y + 1)",
            "negbin": "gammaln(y + size) - gammaln(size) - gammaln(y + 1) + size * np.log(size) + y * eta - (y + size) * np.logaddexp(eta, np.log(size))"}[family]
    shape = terms(covs, factors, against, together=together) or "1"
    left = f"({y} == {event})" if event is not None else y
    r = f"{left} ~ {terms(covs, factors, against, r=True, together=together) or "1"} + ({slope or 1} | {cluster}), data = df, "
    r = f"glmmTMB::glmmTMB({r}family = nbinom2)" if family == "negbin" else f"lme4::glmer({r}family = {'binomial' if family == 'logit' else 'poisson'}{'' if slope else ', nAGQ = 25'})"
    return f"""# In R: {r}
import patsy
from scipy import optimize
from scipy.special import gammaln, logsumexp
d = df.dropna(subset={[y] + covs + factors + [cluster]!r}).sort_values({cluster!r}, kind='stable')
X = patsy.dmatrix({shape!r}, d)
y = {f"(d[{y!r}] == {event})" if event is not None else f"d[{y!r}]"}.to_numpy(dtype=float)[:, None]
starts = np.flatnonzero(~d[{cluster!r}].duplicated())
Q, R = np.linalg.qr(np.asarray(X) / np.sqrt(len(d)))  # the predictors made comparable, for the search
Q = Q * np.sqrt(len(d))
x, w = np.polynomial.hermite_e.hermegauss({30 if slope else 80})  # what a cluster's own effect might be, and how likely
""" + (f"""z = d[{slope!r}].to_numpy(dtype=float)
middle, spread = z.mean(), z.std()
z = ((z - middle) / spread)[:, None]
a, b = (g.ravel() for g in np.meshgrid(x, x))
w = np.outer(w, w).ravel()
""" if slope else "") + f"""k = Q.shape[1]
def minus(t):
""" + ("    size = np.exp(t[-1])\n" if family == "negbin" else "") + f"""    eta = Q @ t[:k, None] + {'(t[k] * a + z * (t[k + 1] * a + t[k + 2] * b))' if slope else 't[k] * x'}
    each = np.add.reduceat({each}, starts, axis=0)
    return -np.sum(logsumexp(each + np.log(w / w.sum()), axis=1))
fit = optimize.minimize(minus, np.r_[np.zeros(k), {'0.5, 0, 0.5' if slope else '0.5'}{', 0' if family == 'negbin' else ''}], method='BFGS')
B = np.linalg.solve(R, fit.x[:k])
se = np.sqrt(np.diag(np.linalg.inv(R) @ fit.hess_inv[:k, :k] @ np.linalg.inv(R).T))  # roughly: the search's own estimate
print(pd.DataFrame({{'B': B, 'std. error': se, 'ratio': np.exp(B)}}, index=X.design_info.column_names))
""" + (f"""intercept, effect, own = fit.x[k:k + 3]
print('Std. deviation between clusters of the effect:', np.hypot(effect, own) / spread)
""" if slope else "print('Std. deviation between clusters:', abs(fit.x[k]))\n") + ("print('Theta:', np.exp(fit.x[-1]))\n" if family == "negbin" else "") + """print('Log likelihood:', -fit.fun)
"""


def weight_lines(ctx) -> list[str]:
    """The weight, as every analysis reads it: cases without one are set
    aside, and a frequency weight repeats a case."""
    if not ctx.weight:
        return []
    keep = f"df = df[df[{ctx.weight!r}] > 0]  # cases without a weight are left out"
    if ctx.counted:
        return [keep, f"df = df.loc[df.index.repeat(df[{ctx.weight!r}].astype(int))].reset_index(drop=True)  # each case as many times as its weight says"]
    return [keep, f"w = df[{ctx.weight!r}]  # the weight"]


def finish(proc, ctx, slots: dict, without: list[str], code: str) -> str:
    """The sketch as it is shown: the weight's line only where the weight is
    used, and a note of what the lines leave out. without: what the analysis
    itself says it left out."""
    if ctx is None or not code:
        return code
    shared = weight_lines(ctx)
    own = code
    for opening in ctx.shared.get("openings", []):           # the analysis's own lines are those after code_intro's
        if code.startswith(opening):
            own = code[len(opening):]
            break
    bare = re.sub(r"#.*|'[^'\n]*'", "", own)               # without its comments and names
    missing = list(without)
    uses_w = re.search(r"\bw\b", bare) and not re.search(r"^\s*w = ", own, re.M)
    if ctx.weighted and not (uses_w or re.search(rf"\b{re.escape(ctx.weight)}\b", own)):
        code = code.replace(shared[-1] + "\n", "")
        if proc.weights == "survey":
            missing.insert(0, f"the weight ({ctx.weight})")
    if ctx.complex and proc.weights == "survey":
        missing.append("the sample's strata and clusters")
    named = set(re.findall(r"[A-Za-z_]\w*", own))
    left = [n for n in dict.fromkeys(n for box in slots.values() for n in box) if n not in named]
    if left:
        missing.append(", ".join(left[:6]) + (f" and {len(left) - 6} more" if len(left) > 6 else ""))
    if missing:
        code = code.rstrip("\n") + f"\n\n# Not in these lines: {'; '.join(missing)}.\n{EXACT}\n"
    return code
