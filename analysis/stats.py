"""The statistics of the analysis, each one written out so that it can be read, and checked against R (reference/).

Nothing here knows about the campaign: lists of numbers in, numbers out. analysis.py says what is compared with what.
An infinite value is a number worse than any that could be measured (measures.csv, ADR 0032): it ranks last, ties
with another infinite one, and makes an interval open at that end. Nothing here takes a NaN.
"""
import functools
import itertools
import math
import statistics

import numpy as np
from scipy import stats

ALPHA = 0.05


def ranks(values):
    """The rank of each value, 1 for the smallest; tied values share the mean of their ranks."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    out, i = [0.0] * len(values), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def mann_whitney(x, y):
    """Whether x and y come from the same place, exactly: every way of sharing the pooled values out into two groups
    of their sizes is equally likely if they do, and p is the share of them whose sum of ranks of x is at least as far
    from its mean as the one there is. Ties keep their shared rank (as R's coin does, not R's wilcox.test, which then
    gives up the exact p). w is that sum minus its smallest possible value, R's W; smallest, the least p that groups of
    these sizes can ever give."""
    n, m = len(x), len(y)
    if not n or not m:
        return None
    twice = [round(2 * r) for r in ranks(list(x) + list(y))]             # half ranks, as whole numbers
    mean2 = sum(twice) * n                                             # twice the mean of the sum, times n + m
    observed = abs(sum(twice[:n]) * (n + m) - mean2)
    far = sum(abs(sum(twice[i] for i in group) * (n + m) - mean2) >= observed for group in itertools.combinations(range(n + m), n))
    ways = math.comb(n + m, n)
    return {"p": far / ways, "w": sum(twice[:n]) / 2 - n * (n + 1) / 2, "n": n, "m": m, "smallest": min(1.0, 2 / ways)}


def superiority(x, y):
    """The share of the pairs, one value of each, in which x is larger; a tie counts half."""
    pairs = [(a > b) + (a == b) / 2 for a in x for b in y]
    return sum(pairs) / len(pairs) if pairs else None


@functools.lru_cache
def null_w(n, m):
    """How many of the ways of choosing n ranks out of n + m give each W, with no ties."""
    counts = [0] * (n * m + 1)
    for group in itertools.combinations(range(1, n + m + 1), n):
        counts[sum(group) - n * (n + 1) // 2] += 1
    return counts


def difference(a, b):
    """a − b, with an infinite value that is worse than any: two of them are a tie, a difference of 0."""
    return 0.0 if math.isinf(a) and math.isinf(b) and (a > 0) == (b > 0) else a - b


def middle(values):
    """The median, None if it falls between −∞ and +∞."""
    if not values:
        return None
    found = statistics.median(sorted(values))
    return None if math.isnan(found) else found


def hodges_lehmann(x, y, level=0.95):
    """How much larger x is than y: the median of the differences of every pair, one value of each, and the interval
    of R's wilcox.test with exact=TRUE (R 4.6): from the qu-th smallest difference to the qu-th largest, qu the first W
    whose chance passes half of what is left out. If not even the smallest and the largest differences are enough, the
    interval is the whole line: with 2 against 2, the 95 % says nothing of how much. Exact with no ties; with ties, it
    covers at least as much. coverage is what it really covers, which is more than level."""
    n, m = len(x), len(y)
    if not n or not m:
        return None
    diffs = sorted(difference(a, b) for a in x for b in y)
    counts, ways, half = null_w(n, m), math.comb(n + m, n), (1 - level) / 2
    below, qu = 0, len(counts)
    for q, c in enumerate(counts):
        below += c
        if below / ways >= half:
            qu = q + 1 if below / ways <= half + 1e-14 else q
            break
    if qu == 0:
        return {"estimate": middle(diffs), "low": -math.inf, "high": math.inf, "coverage": 1.0}
    left_out = 2 * sum(counts[:qu]) / ways
    return {"estimate": middle(diffs), "low": diffs[qu - 1], "high": diffs[n * m - qu], "coverage": 1 - left_out}


def interval(values, level=0.90):
    """The mean of values and its interval from Student's t: what TOST needs. None with fewer than two."""
    n = len(values)
    if n < 2 or not all(math.isfinite(v) for v in values):
        return None
    mean, sd = statistics.fmean(values), statistics.stdev(values)
    half = float(stats.t.ppf(1 - (1 - level) / 2, n - 1)) * sd / math.sqrt(n)
    return {"n": n, "mean": mean, "sd": sd, "low": mean - half, "high": mean + half, "df": n - 1}


def tost(values, low, high):
    """Two one-sided tests: whether the mean of values is above low and below high, each at 5 %, which is the same as its
    90 % interval falling between them. p, the larger of the two; outside, whether the whole interval is beyond one
    side, which shows that it is not within them."""
    found = interval(values)
    if found is None:
        return None
    n, mean, sd = found["n"], found["mean"], found["sd"]
    if sd == 0:
        p_low, p_high = float(mean <= low), float(mean >= high)
    else:
        error = sd / math.sqrt(n)
        p_low, p_high = float(stats.t.sf((mean - low) / error, n - 1)), float(stats.t.cdf((mean - high) / error, n - 1))
    return {**found, "p": max(p_low, p_high), "outside": bool(found["low"] >= high or found["high"] <= low)}


def all_inside(values, low, high):
    """The same question with no assumption about the shape: if the middle quotient were at a margin or beyond, each
    one would fall inside with a chance of a half at most. p, the chance of so many inside on each side; with all of
    them inside, a half to the power of how many there are, which needs five to be under 5 %."""
    n = len(values)
    if not n:
        return None
    tail = lambda k: sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n
    under, over = sum(v < high for v in values), sum(v > low for v in values)
    return {"n": n, "inside": sum(low < v < high for v in values), "p": max(tail(under), tail(over))}


def holm(ps):
    """Holm's correction of a family: the smallest p times how many there are, the next times one fewer, never less
    than the one before it, never over 1. None stays None and doesn't count."""
    order = sorted((p, i) for i, p in enumerate(ps) if p is not None)
    out, highest = [None] * len(ps), 0.0
    for j, (p, i) in enumerate(order):
        highest = max(highest, min(1.0, (len(order) - j) * p))
        out[i] = highest
    return out


def spread(values):
    """The median of the values of a scenario, with the smallest and the largest: with five, they hold the true median
    15 times out of 16 (1 − 2/2⁵), with two, half of the times."""
    values = list(values)
    if not values:
        return None
    return {"n": len(values), "median": middle(values), "low": min(values), "high": max(values), "coverage": 1 - 2 * 0.5 ** len(values)}


# The aligned rank transform (Wobbrock and others, 2011; R's ARTool)

EFFECTS = ("security", "resilience", "security:resilience")


def design(rounds, security, resilience):
    """The columns of the model, the round as a block: a constant, one column for each round but the first, and each
    effect as ±1, so that dropping one of them leaves the others where they were."""
    blocks = sorted(set(rounds))
    s, r = np.where(np.asarray(security) == 1, 1.0, -1.0), np.where(np.asarray(resilience) == 1, 1.0, -1.0)
    columns = [np.ones(len(rounds))] + [np.asarray([float(b == k) for b in rounds]) for k in blocks[1:]]
    return np.column_stack(columns), {"security": s, "resilience": r, "security:resilience": s * r}


def anova(y, base, effects):
    """F of each effect, with the block and the other two in the model; with a design in which every round has the four
    scenarios once, what R's aov gives within the rounds of an Error(round) model."""
    y = np.asarray(y, float)
    full = np.column_stack([base, *effects.values()])
    residual = lambda x: float(np.sum((y - x @ np.linalg.lstsq(x, y, rcond=None)[0]) ** 2))
    error, free = residual(full), len(y) - np.linalg.matrix_rank(full)
    out = {}
    for name in effects:
        without = np.column_stack([base, *(v for k, v in effects.items() if k != name)])
        ss = max(residual(without) - error, 0.0)
        f = ss / (error / free) if error > 1e-12 * max(1.0, ss) else math.inf
        out[name] = {"f": f, "df": 1, "df_error": int(free), "p": float(stats.f.sf(f, 1, free)) if math.isfinite(f) else 0.0}
    return out


def art(rounds, security, resilience, y):
    """The two factors and their interaction, without assuming the shape of y. For each effect, y is aligned (what is
    left of it once every cell's mean is taken away, plus the part of that effect alone), ranked, and the ranks go
    through an ANOVA with the round as a block, of which only that effect counts. Only rounds with the four scenarios;
    nothing if a value is infinite (the mean of a cell would be). checks: what ARTool checks of itself, the sum of each
    aligned column and the F of the effects that weren't aligned for, all of which have to be ~0."""
    y = np.asarray(y, float)
    if not np.all(np.isfinite(y)):
        return None
    s, r = np.asarray(security), np.asarray(resilience)
    cells = {(a, b): y[(s == a) & (r == b)].mean() for a in (0, 1) for b in (0, 1)}
    grand = y.mean()
    by_s = {a: y[s == a].mean() for a in (0, 1)}
    by_r = {b: y[r == b].mean() for b in (0, 1)}
    cell = np.array([cells[a, b] for a, b in zip(s, r)])
    alone = {"security": np.array([by_s[a] - grand for a in s]),
             "resilience": np.array([by_r[b] - grand for b in r]),
             "security:resilience": np.array([cells[a, b] - by_s[a] - by_r[b] + grand for a, b in zip(s, r)])}
    base, effects = design(rounds, security, resilience)
    out, sums, others = {}, {}, {}
    for name in EFFECTS:
        aligned = y - cell + alone[name]
        # Rounded before ranking, as ARTool does, so that two values equal but for the last digits are a tie.
        out[name] = anova(stats.rankdata(np.round(aligned, 8)), base, effects)[name]
        sums[name] = float(aligned.sum())
        others[name] = {k: v["f"] for k, v in anova(aligned, base, effects).items() if k != name}
    return {"effects": out, "sums": sums, "others": others, "rounds": len(set(rounds))}
