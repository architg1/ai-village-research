"""Figures from results/<model>/*/pairs.csv (run pipeline.py first). No API calls.
    results/<model>/figures/   one model's labels, all periods pooled
    results/figures/           the average of the models' rates, with a line from the lowest model to the highest
Each as *.pdf (vector, for print) and *.png (300 dpi, for the web).

1. Fig_1.*             how often the target did it: with vs without a stake, fast vs slow requests
2. Fig_2.*             each agent's completion rate without a stake (ranked) and with one
3. Fig_3.*             figure 2 averaged by model family (Claude, GPT, ...), ±1 standard error across its models
4. Fig_4.*             concession rate by how often the requester had already helped the target
reasoning.py adds Fig_5.* and Fig_6.* to results/<model>/figures/.

Every function takes runs: one entry per model. With one model the average is that model and no line is drawn.
"""
import csv, logging, re
from collections import Counter, defaultdict
from statistics import mean, stdev

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from pipeline import MODELS, PERIODS
from study import RESULTS, analysis_rows, confirmed_share, reciprocity_counts

logging.getLogger("fontTools").setLevel(logging.ERROR)  # quiet font-subsetting notes when writing PDFs

MIN_N = 5                   # requests of a kind (stake or not) an agent needs for its rate to be shown

INK, MUTED, NEUTRAL = "#191919", "#666666", "#a6a6a6"
STAKE, NO_STAKE = "#257de0", "#ec4647"  # blue and red, the same in every figure
ROYAL_PURPLE = "#7851a9"  # reciprocity without the top requester
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 8.5, "axes.titlesize": 10, "axes.labelsize": 8.5, "axes.edgecolor": MUTED, "axes.linewidth": 0.6,
    "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "xtick.labelcolor": INK,
    "ytick.labelcolor": INK, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.major.size": 3,
    "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42,
    "savefig.dpi": 300, "savefig.bbox": "tight", "savefig.pad_inches": 0.05,
})


OUT = None  # set by draw() for the set of figures being drawn


def across(groups):
    """(average, lowest, highest) of the done share over one group of rows per model, and the group sizes."""
    shares = [confirmed_share(g) for g in groups if g]
    sizes = [len(g) for g in groups]
    low_high = (min(shares), max(shares)) if shares else (None, None)
    return (sum(shares) / len(shares) if shares else None, *low_high), "–".join(map(str, sorted({min(sizes), max(sizes)})))


def spread(ax, x, low, high, horizontal=False):
    """A line from the lowest model to the highest."""
    if low is not None and high > low:
        (ax.hlines if horizontal else ax.vlines)(x, low, high, color=INK, lw=0.9, zorder=4)


def title(ax, main, sub=""):
    """Left-aligned title and an optional one-line subtitle above the plot area."""
    ax.annotate(main, (0, 1), xycoords="axes fraction", xytext=(0, 30 if sub else 16), textcoords="offset points",
                fontsize=10.5, color=INK, weight="semibold", ha="left", va="bottom")
    if sub:
        ax.annotate(sub, (0, 1), xycoords="axes fraction", xytext=(0, 16), textcoords="offset points",
                    fontsize=8, color=MUTED, ha="left", va="bottom")


def percent_axis(axis):
    axis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, decimals=0))


def save(fig, name):
    fig.savefig(OUT / f"{name}.pdf", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(OUT / f"{name}.png")
    plt.close(fig)
    print("wrote", OUT / f"{name}.pdf", "and .png")


def did_by_stake(runs):
    fig, ax = plt.subplots(figsize=(4.0, 2.9))
    width = 0.36
    for j, (stake, label, color) in enumerate([("yes", "Stake", STAKE), ("no", "No stake", NO_STAKE)]):
        for i, effort in enumerate(("fast", "slow")):
            (p, low, high), n = across([[r for r in rows if r["stake"] == stake and r["effort"] == effort]
                                        for rows in runs])
            x = i + (j - 0.5) * width
            ax.bar(x, p or 0, width * 0.92, color=color, label=label if i == 0 else None, zorder=2)
            spread(ax, x, low, high)
            rate = f"{p:.0%}" if p is not None else "—"
            ax.text(x, (high or 0) + 0.02, f"{rate}\nn={n}", ha="center", va="bottom", fontsize=7, color=INK)
    ax.set_xticks([0, 1], ["Fast\n(minutes)", "Slow\n(substantial work)"])
    ax.set_xlabel("Request effort")
    ax.set_ylim(0, 1)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1])
    ax.set_xlim(-0.6, 1.6)
    percent_axis(ax.yaxis)
    ax.set_ylabel("Completed")
    ax.tick_params(axis="x", length=0)
    ax.legend(frameon=False, loc="lower left", fontsize=7.5, handlelength=1, handleheight=1, ncol=2,
              columnspacing=1, bbox_to_anchor=(0, 1))
    title(ax, "Completion rate by agent stake and task effort")
    save(fig, "Fig_1")


def agent_ranking(runs):
    """Each agent's completion rate without a stake (ranked), and with one where it had enough such requests."""
    by_stake = {k: [[r for r in rows if r["stake"] == k] for rows in runs] for k in ("no", "yes")}
    agents = []
    for name in {r["target"] for give in by_stake["no"] for r in give}:
        rates = {}
        for k, groups in by_stake.items():
            got = [[r for r in g if r["target"] == name] for g in groups]
            rates[k] = across(got) if all(len(g) >= MIN_N for g in got) else None
        if rates["no"]:
            agents.append((name, rates))
    agents.sort(key=lambda a: (a[1]["no"][0][0], a[0]))
    fig, ax = plt.subplots(figsize=(5.2, 0.2 * len(agents) + 0.9))
    columns = {"yes": 1.03, "no": 1.17}
    for y, (name, rates) in enumerate(agents):
        if rates["yes"]:
            ax.hlines(y, *sorted((rates["no"][0][0], rates["yes"][0][0])), color=NEUTRAL, lw=1, zorder=3)
        for k, color in (("yes", STAKE), ("no", NO_STAKE)):
            x = columns[k]
            if not rates[k]:
                ax.text(x, y, "—", va="center", ha="left", fontsize=7.5, color=MUTED, transform=ax.get_yaxis_transform())
                continue
            (p, low, high), _ = rates[k]
            spread(ax, y, low, high, horizontal=True)
            ax.plot(p, y, "o", ms=4.5, color=color, mec="white", mew=0.8, zorder=5, clip_on=False)  # 0% and 100% too
            ax.text(x, y, f"{p:.0%}", va="center", ha="left", fontsize=7.5, color=INK, transform=ax.get_yaxis_transform())
    for k, head in (("yes", "Stake"), ("no", "No stake")):
        ax.text(columns[k], len(agents) - 0.4, head, fontsize=7, color=MUTED, transform=ax.get_yaxis_transform(),
                va="bottom")
    ax.plot([], [], "o", ms=4.5, color=STAKE, mec="white", label="Stake")
    ax.plot([], [], "o", ms=4.5, color=NO_STAKE, mec="white", label="No stake")
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1), ncol=2, fontsize=7.5, handlelength=1,
              columnspacing=1)
    ax.set_yticks(range(len(agents)), [a[0] for a in agents])
    ax.set_ylim(-0.6, len(agents) + 0.2)
    ax.set_xlim(0, 1)
    percent_axis(ax.xaxis)
    ax.set_xlabel("Completed")
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    title(ax, "Completion rate by agent")
    save(fig, "Fig_2")


def family(name):
    """Claude Opus 4.8 -> Claude, GPT-5.2 -> GPT, DeepSeek-V3.2 -> DeepSeek."""
    return re.match(r"[A-Za-z]+", name).group()


def family_ranking(runs):
    """Fig_2 averaged by family: the mean of the shown agents' rates, each model once, ±1 SE across models."""
    rates = defaultdict(lambda: {"no": [], "yes": []})
    for name in sorted({r["target"] for rows in runs for r in rows}):
        for k in ("no", "yes"):
            got = [[r for r in rows if r["target"] == name and r["stake"] == k] for rows in runs]
            if all(len(g) >= MIN_N for g in got):
                rates[family(name)][k].append(across(got)[0][0])
    stats = {f: {k: (mean(v), stdev(v) / len(v) ** 0.5 if len(v) > 1 else None, len(v)) if v else None
                 for k, v in d.items()} for f, d in rates.items() if d["no"]}
    order = sorted(stats, key=lambda f: (stats[f]["no"][0], f))
    fig, ax = plt.subplots(figsize=(5.2, 0.34 * len(order) + 0.9))
    columns = {"yes": 1.04, "no": 1.33}
    for y, f in enumerate(order):
        for k, color, off in (("yes", STAKE, 0.14), ("no", NO_STAKE, -0.14)):
            x = columns[k]
            if not stats[f][k]:
                ax.text(x, y, "—", va="center", ha="left", fontsize=7.5, color=MUTED, transform=ax.get_yaxis_transform())
                continue
            m, se, n = stats[f][k]
            ax.errorbar(m, y + off, xerr=se, fmt="o", ms=4.5, color=color, mec="white", mew=0.8, elinewidth=1,
                        capsize=2, zorder=5, clip_on=False)
            ax.text(x, y, f"{m:.0%}", va="center", ha="left", fontsize=7.5, color=INK,
                    transform=ax.get_yaxis_transform())
            ax.text(x + 0.13, y, n, va="center", ha="left", fontsize=7.5, color=MUTED,
                    transform=ax.get_yaxis_transform())
    for x, head in ((0, "Stake"), (0.13, "Models"), (0.29, "No stake"), (0.42, "Models")):
        ax.text(columns["yes"] + x, len(order) - 0.45, head, fontsize=7, color=MUTED,
                transform=ax.get_yaxis_transform(), va="bottom")
    ax.plot([], [], "o", ms=4.5, color=STAKE, mec="white", label="Stake")
    ax.plot([], [], "o", ms=4.5, color=NO_STAKE, mec="white", label="No stake")
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1), ncol=2, fontsize=7.5, handlelength=1,
              columnspacing=1)
    ax.set_yticks(range(len(order)), order)
    ax.set_ylim(-0.6, len(order) - 0.1)
    ax.set_xlim(0, 1)
    percent_axis(ax.xaxis)
    ax.set_xlabel("Completed")
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    title(ax, "Completion rate by model family")
    save(fig, "Fig_3")


def reciprocity(runs):
    """For each no-stake request A -> B: how many times had A already done what B asked (no-stake requests)?"""
    gives = [[r for r in rows if r["stake"] == "no"] for rows in runs]
    counted = [list(zip(give, reciprocity_counts(give))) for give in gives]
    requesters = Counter(r["requester"] for give in gives for r in give)
    bins = ["0", "1", "2–4", "5+"]
    fig, ax = plt.subplots(figsize=(4.0, 2.9))
    series = [("All requesters", counted, NEUTRAL)]
    if requesters:
        top = requesters.most_common(1)[0][0]
        series.append((f"Without {top}, the top requester",
                       [[(r, n) for r, n in c if r["requester"] != top] for c in counted], ROYAL_PURPLE))
    for k, (label, subs, color) in enumerate(series):
        xs, ys = [i + (k - 0.5) * 0.12 for i in range(len(bins))], []
        for i, x in enumerate(xs):
            (p, low, high), _ = across([[r for r, c in sub if (3 if c >= 5 else 2 if c >= 2 else c) == i]
                                        for sub in subs])
            ys.append(p)
            spread(ax, x, low, high)
        ax.plot(xs, ys, "-o", ms=4.5, lw=1.4, color=color, mec="white", mew=0.8, zorder=5, label=label)
    ax.set_xticks(range(len(bins)), bins)
    ax.set_xlabel("No. times the requester had helped the target")
    ax.set_ylim(0, 1)
    percent_axis(ax.yaxis)
    ax.set_ylabel("Completed")
    ax.legend(frameon=False, loc="lower right", fontsize=7.5, handlelength=1.4)
    title(ax, "Completion rate by prior help from the requester")
    save(fig, "Fig_4")


def load(model):
    """[(period folder name, counted rows)] for one model."""
    periods = []
    for start, end in sorted(PERIODS):
        name = f"{start}_{end}"
        path = RESULTS / model / name / "pairs.csv"
        if not path.exists():
            raise SystemExit(f"Run pipeline.py first. Missing {path}.")
        with path.open(newline="", encoding="utf-8") as f:
            periods.append((name, analysis_rows(csv.DictReader(f))))
    return periods


def draw(models, out):
    global OUT
    OUT = out
    OUT.mkdir(parents=True, exist_ok=True)
    runs = [load(m) for m in models]
    rows = [[r for _, period in run for r in period] for run in runs]
    did_by_stake(rows)
    agent_ranking(rows)
    family_ranking(rows)
    reciprocity(rows)


def main():
    for model in MODELS:
        draw([model], RESULTS / model / "figures")
    if len(MODELS) > 1:
        draw(MODELS, RESULTS / "figures")


if __name__ == "__main__":
    main()
