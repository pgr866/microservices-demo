"""The figures of the analysis: for each hypothesis, the value of each scenario in each round, a dot each, and its
median as a short line. For H1, also the quotient of each round, with the margin. Static SVG, one colour: the
scenario is the position, not the colour, and the axes say what each dot is."""
import math

import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402
import tables  # noqa: E402

DOT, INK, SOFT, GRID, BAND = "#257de0", "#191919", "#666666", "#e6e6e6", "#efefef"
ORDER = ["a0", "a", "b", "c", "c-prime", "d"]
plt.rcParams.update({"font.size": 9, "axes.edgecolor": SOFT, "axes.labelcolor": SOFT, "xtick.color": SOFT, "ytick.color": SOFT,
                     "axes.spines.top": False, "axes.spines.right": False, "svg.fonttype": "none", "svg.hashsalt": "analysis"})


def name(scenario):
    return scenario.upper().replace("-PRIME", "′")


def panel(axes, groups, title, zero=True):
    """Dots of each group, its median as a line; an infinite value as a triangle at the top, marked ∞."""
    finite = [v for values in groups.values() for v in values if math.isfinite(v)]
    top = max(finite) * 1.15 if finite and max(finite) > 0 else 1
    for i, values in enumerate(groups.values()):
        shown = [v if math.isfinite(v) else top for v in values]
        spread = [i + (k - (len(values) - 1) / 2) * 0.08 for k in range(len(values))]
        axes.plot([x for x, v in zip(spread, values) if math.isfinite(v)], [s for s, v in zip(shown, values) if math.isfinite(v)], "o",
                  color=DOT, markersize=7, markeredgecolor="white", markeredgewidth=1.5, zorder=3)
        if any(not math.isfinite(v) for v in values):
            axes.plot([x for x, v in zip(spread, values) if not math.isfinite(v)], [top] * sum(not math.isfinite(v) for v in values), "^",
                      color=DOT, markersize=8, markeredgecolor="white", markeredgewidth=1.5, zorder=3)
            axes.annotate("∞", (i, top), textcoords="offset points", xytext=(8, -3), color=INK)
        if values:
            ordered = sorted(values)
            middle = ordered[len(ordered) // 2] if len(ordered) % 2 else (ordered[len(ordered) // 2 - 1] + ordered[len(ordered) // 2]) / 2
            if math.isfinite(middle):
                axes.plot([i - 0.25, i + 0.25], [middle, middle], color=INK, linewidth=2, zorder=2)
    axes.set_xticks(range(len(groups)), list(groups))
    axes.set_xlim(-0.6, len(groups) - 0.4)
    axes.set_title(title, loc="left", color=INK, fontsize=9)
    axes.grid(axis="y", color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    if zero and finite and min(finite) >= 0:
        axes.set_ylim(bottom=0)


def draw(campaign, families, what, where):
    """An SVG for each hypothesis that has numbers, in where: families and what, those of analysis.py."""
    drawn = []
    for hypothesis, claim, _, comparisons in families:
        measures = list(dict.fromkeys((c[0], c[1]) for c in comparisons))
        panels = []
        for experiment, measure in measures:
            found = campaign.of(experiment, measure)
            if found:
                groups = {name(s): list(found[s].values()) for s in ORDER if s in found}
                panels.append((groups, what.get(measure, measure), ""))
        if hypothesis == "H1":
            for experiment, measure in measures:
                found = campaign.of(experiment, measure)
                groups = {f"{name(m)} / {name(less)}": list(tables.compare(found, m, less, "quotient").values())
                          for m, less in (("b", "a"), ("d", "c"))}
                if any(groups.values()):
                    panels.append((groups, f"{what.get(measure, measure).split(',')[0]}: the quotient of each round", "band"))
        if not panels:
            continue
        figure, axes = plt.subplots(1, len(panels), figsize=(max(3.2 * len(panels), 6.4), 3.2), squeeze=False)
        for a, (groups, title, kind) in zip(axes[0], panels):
            if kind == "band":
                a.axhspan(0.90, 1.10, color=BAND, zorder=0)
                a.axhline(1, color=SOFT, linewidth=0.8, zorder=1)
            panel(a, groups, "\n".join(_wrap(title)), zero=kind != "band")
            if kind == "band":
                a.set_ylim(min(0.85, a.get_ylim()[0]), max(1.15, a.get_ylim()[1]))
                a.annotate("margin", (len(groups) - 0.45, 1.10), textcoords="offset points", xytext=(-2, -10), color=SOFT, ha="right")
        figure.suptitle(f"{hypothesis}. {claim}", x=0.01, ha="left", color=INK, fontsize=10)
        figure.tight_layout()
        figure.savefig(where / f"{hypothesis}.svg", metadata={"Date": None})
        plt.close(figure)
        drawn.append(hypothesis)
    return drawn


def _wrap(text, width=38):
    words, lines = text.split(), [""]
    for w in words:
        if len(lines[-1]) + len(w) + 1 > width:
            lines.append(w)
        else:
            lines[-1] = f"{lines[-1]} {w}".strip()
    return lines
