"""What each hypothesis compares, and how measures.csv is read: for analysis.py and figures.py."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "campaign"))
import results  # noqa: E402

# Each hypothesis, the experiment that tests it, and its numbers: which one, what it is, and whether it is compared as a
# quotient (how many times) or as a difference (how much more).
TABLES = [
    ("H1", "The security doesn't make the shop slower nor dearer", "e1", [
        ("p95_ms", "slowest pages at the rate of the campaign, ms", "quotient"),
        ("cpu_ms_per_page", "CPU for each page, ms", "quotient"),
        ("throttled_most", "share of the periods in which its limit stopped the container that it stops most", None),
    ]),
    ("H2", "The security stops the intruder", "e3i", [
        ("got_in", "share of the attempts that read the cart", "difference"),
        ("stopped_by_network_policy", "1 if a NetworkPolicy stopped it", None),
    ]),
    ("H3", "The limits protect from a noisy neighbor", "e3n", [
        ("times_slower_p95", "times slower the slowest pages while it was on", "quotient"),
        ("before_p95_ms", "slowest pages before it, ms", None),
        ("while_on_p95_ms", "slowest pages while it was on, ms", None),
        ("neighbor_cpu", "CPU that it used", None),
        ("quiet_throttled_most", "share of the periods in which its limit stopped the container that it stops most, before it", None),
    ]),
    ("H4a", "The resilience shortens the recovery", "e2", [
        ("served_again_s", "seconds until the user is served again", "difference"),
        ("purchases_failed", "purchases that failed", "difference"),
        ("pod_ready_s", "seconds until the new pod is ready", "difference"),
    ]),
    ("H4b", "What the security adds to the recovery", "e2", [
        ("served_again_s", "seconds until the user is served again", "difference"),
        ("pod_ready_s", "seconds until the new pod is ready", "difference"),
        ("kyverno_ms", "milliseconds that Kyverno took with the new pod; nobody asks it in A and C", "difference"),
        ("injection_ms", "milliseconds that istiod took to add its proxy, the same in the four", None),
    ]),
    ("H4c", "The circuit breaker saves purchases in a gray failure", "e2b", [
        ("failed_while_on", "share of the purchases that failed while it was on", "difference"),
        ("served_again_after_end_s", "seconds after its end until the user is served as before", "difference"),
        ("ejected", "replicas that the circuit breaker took out", None),
    ]),
]


def number(value):
    """Short, and as precise as it is worth."""
    if value is None:
        return ""
    return f"{value:.0f}" if abs(value) >= 100 else f"{round(value, 3):.3g}"


class Measures:
    """measures.csv, by experiment, measure, scenario and round."""

    def __init__(self, path):
        self.all = [r for r in results.rows(path) if r["value"] != ""]
        self.rounds = sorted({int(r["round"]) for r in self.all if r["experiment"] != "ref"})

    def of(self, experiment, name, step=""):
        out = {}
        for r in self.all:
            if (r["experiment"], r["measure"], r["step"]) == (experiment, name, step):
                out.setdefault(r["scenario"], {})[int(r["round"])] = float(r["value"])
        return out


def compare(found, more, less, how):
    """Two scenarios, in each round in which there are both."""
    out = {}
    for n in found.get(more, {}):
        if n in found.get(less, {}):
            a, b = found[more][n], found[less][n]
            if how == "difference":
                out[n] = a - b
            elif a and b:
                out[n] = a / b
    return out


def table(head, lines):
    return ["| " + " | ".join(head) + " |", "|" + "|".join([" --- "] + [" ---: "] * (len(head) - 1)) + "|",
            *("| " + " | ".join(line) + " |" for line in lines), ""]
