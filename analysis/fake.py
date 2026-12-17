"""Campaigns that never happened, whose answer is known: what check.py gives the analysis to see whether it finds it.

A number of a scenario in a round is its centre, moved by the round (the same for every scenario of that round: the
hours, the machines) and by a noise of its own (the deployment). On the logarithm for the numbers that are compared
as quotients, so that a spread of 0.03 is 3 %; as it is for the others, never under 0 nor, for a share, over 1. The
spreads of PILOT are those of the pilot (docs/notas/pilot.md): the same scenario moves ~3 % from round to round, and
the quotient of a round ~1.7 %, which is two noises of 1.2 %.
"""
import copy
import math
import random

from results import MEASURES, write

FACTORS = {"a0": (0, 0, 0), "a": (1, 0, 0), "b": (1, 1, 0), "c": (1, 0, 1), "c-prime": (1, 0, 1), "d": (1, 1, 1)}   # mesh, security, resilience


def number(centres, rounds=0.0, noise=0.0, log=True, share=False):
    """How a number is drawn: its centre in each scenario (math.inf, worse than any), the spread of the round and the
    noise of each run."""
    return {"centres": dict(centres), "rounds": rounds, "noise": noise, "log": log, "share": share}


PILOT = {
    ("e1", "p95_ms"): number({"a0": 15.1, "a": 37.3, "b": 37.3 * 1.03, "c": 36.8, "d": 36.8 * 1.03}, 0.031, 0.012),
    ("e1", "cpu_ms_per_page"): number({"a0": 21.1, "a": 36.5, "b": 36.5 * 0.98, "c": 41.7, "d": 41.7 * 0.97}, 0.031, 0.012),
    ("e3i", "got_in"): number({"a": 1, "b": 0, "c": 1, "d": 0}, log=False, share=True),
    ("e3i", "attempts"): number({"a": 10, "b": 10, "c": 10, "d": 10}, log=False),
    ("e3n", "times_slower_p95"): number({"a": 7.9, "b": 1.0, "c": 5.3, "d": 1.03}, 0.03, 0.05),
    ("e2", "served_again_s"): number({"a": 3.6, "b": 4.0, "c": 0, "d": 0}, 0.1, 0.3, log=False),
    ("e2", "pod_ready_s"): number({"a": 3, "b": 3, "c": 4.5, "d": 4.5}, 0.1, 0.5, log=False),
    ("e2", "kyverno_ms"): number({"a": 0, "b": 6, "c": 0, "d": 5}, 0, 1.0, log=False),
    ("e2b", "failed_while_on"): number({"a": 1, "b": 1, "c": 0.11, "c-prime": 0.84, "d": 0.15}, 0.01, 0.02, log=False, share=True),
}


def pilot(**changes):
    """PILOT with some numbers changed: changes[(experiment, measure)] replaces the whole number, or updates its centres
    if it is a dict of them."""
    out = copy.deepcopy(PILOT)
    for key, change in changes.items():
        key = tuple(key.split(":")) if isinstance(key, str) else key
        if "centres" in change:
            out[key] = change
        else:
            out[key]["centres"].update(change)
    return out


def draw(spec, rounds=5, sessions=(3, 2), seed=0, missing=(), fixed=()):
    """The rows of measures.csv of a campaign drawn from spec. missing: (experiment, scenario, round) of runs that aren't;
    fixed: (experiment, measure, scenario, round, value), a value put by hand."""
    chance, out, position = random.Random(seed), [], 0
    session_of = [s for s, n in enumerate(sessions, 1) for _ in range(n)]
    put = {(e, m, s, r): v for e, m, s, r, v in fixed}
    for r in range(1, rounds + 1):
        for (experiment, measure), n in spec.items():
            move = chance.gauss(0, n["rounds"]) if n["rounds"] else 0.0
            for scenario, centre in n["centres"].items():
                position += 1
                if (experiment, scenario, r) in missing:
                    continue
                noise = chance.gauss(0, n["noise"]) if n["noise"] else 0.0
                if (experiment, measure, scenario, r) in put:
                    value = put[experiment, measure, scenario, r]
                elif math.isinf(centre):
                    value = centre
                elif n["log"]:
                    value = centre * math.exp(move + noise)
                else:
                    value = max(0.0, centre + (move + noise if centre else 0.0))
                    value = min(value, 1.0) if n["share"] else value
                mesh, security, resilience = FACTORS[scenario]
                out.append({"session": session_of[r - 1] if r <= len(session_of) else len(sessions), "round": r, "position": position,
                            "run": f"r{r}-{experiment}-{scenario}", "experiment": experiment, "scenario": scenario, "mesh": mesh,
                            "security": security, "resilience": resilience, "measure": measure, "step": "", "value": round(value, 6)})
    return out


def save(path, rows):
    write(path, MEASURES, rows)
    return path
