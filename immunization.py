"""
Workstream F: targeted versus random immunization.

Train ("immunize") k users before a phishing outbreak, chosen by one of
Sean's four centrality measures (src/centrality.py) or at random, then run
Zhihan's SIR model (src/sir_sis.py, simulate()) and record how many users
are ever infected. Same model, same tau, same graph as Sections 2.4 and 2.5.

Design choices (state these in Section 3.2):
  - Patient zero is drawn only from untrained users with out-degree > 0.
    181 people send no internal mail, so seeding one of them ends the
    outbreak at 1 by construction (PLAN.md, workstream F note).
  - Outbreaks are bimodal (fizzle or take off), so besides the mean we
    report P(large outbreak), using Zhihan's 10% definition, and the mean
    size given a large outbreak.
  - 1,000 runs per point for every strategy (400 for the beta check).
    Run r uses the same RNG seeds for every strategy (common random
    numbers), so all strategies share the k=0 point and differences come
    from who is trained, not from luck. Random is the noisiest strategy;
    its 95% CI is still about +/-17 users at 1,000 runs.

Outputs:
  analysis/figures/immunization.png         headline figure, Section 3.2
  analysis/figures/immunization_beta.png    robustness check across beta
  analysis/immunization_results.csv         one row per run
  analysis/immunization_summary.csv         mean, 95% CI, P(large), size|large
  analysis/immunization_summary.txt         the numbers quoted in the report

Run from the repo root:  python3 src/immunization.py
"""

from pathlib import Path
import random
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from sir_sis import simulate, TAU  # noqa: E402

GRAPH_FILE = ROOT / "data" / "email-eu-core.gml"
FIGS = ROOT / "analysis" / "figures"
OUT = ROOT / "analysis"

BETA = 0.05            # main setting: well above the 2.5 threshold (0.010-0.015)
BETA_CHECK = [0.02, 0.05, 0.10]
K_VALUES = [0, 10, 20, 30, 40, 50, 60, 80, 100]
HEADLINE_K = 50        # ~5% of the organization
RUNS_TARGETED = 1000
RUNS_RANDOM = 1000
RUNS_CHECK = 400
STEPS = 60             # longer than 2.5's 40 so slowed outbreaks can finish
LARGE = 0.10           # large outbreak = at least 10% of users (as in 2.5)
SEED = 427

STRATEGIES = ["random", "in_degree", "out_degree", "betweenness", "pagerank"]
LABELS = {"random": "Random", "in_degree": "In-degree",
          "out_degree": "Out-degree", "betweenness": "Betweenness",
          "pagerank": "PageRank"}
COLORS = {"random": "#7f7f7f", "in_degree": "#17becf",
          "out_degree": "#1f77b4", "betweenness": "#d62728",
          "pagerank": "#2ca02c"}


def rankings(G):
    """Full node ranking for each measure, best first, ties broken by id."""
    scores = {
        "in_degree": dict(G.in_degree()),
        "out_degree": dict(G.out_degree()),
        "betweenness": nx.betweenness_centrality(G, normalized=True),
        "pagerank": nx.pagerank(G),
    }
    return {m: sorted(G, key=lambda v: (-s[v], str(v)))
            for m, s in scores.items()}


def trained_set(strategy, k, ranks, nodes, rng):
    if k == 0:
        return set()
    if strategy == "random":
        return set(rng.sample(nodes, k))
    return set(ranks[strategy][:k])


def one_run(G, strategy, k, beta, run, ranks, nodes, senders):
    rng = random.Random(f"{SEED}-{beta}-{k}-{run}")
    immune = trained_set(strategy, k, ranks, nodes, rng)
    seeds = [v for v in senders if v not in immune]
    p0 = seeds[random.Random(f"{SEED}-seed-{beta}-{k}-{run}").randrange(len(seeds))]
    res = simulate(G, model="SIR", beta=beta, tau=TAU, steps=STEPS,
                   seed=SEED * 100000 + run, initial_infected=[p0],
                   immune_nodes=immune)
    return res["ever_infected"]


def sweep(G, beta, k_values, runs_t, runs_r, ranks, nodes, senders):
    rows = []
    n = G.number_of_nodes()
    for s in STRATEGIES:
        runs = runs_r if s == "random" else runs_t
        for k in k_values:
            for r in range(runs):
                ever = one_run(G, s, k, beta, r, ranks, nodes, senders)
                rows.append({"strategy": s, "beta": beta, "k": k, "run": r,
                             "ever_infected": ever, "share": ever / n,
                             "large": ever >= LARGE * n})
        print(f"  beta={beta} {LABELS[s]} done", flush=True)
    return pd.DataFrame(rows)


def summarise(df):
    g = df.groupby(["beta", "strategy", "k"])
    s = g.agg(mean=("ever_infected", "mean"), sd=("ever_infected", "std"),
              runs=("ever_infected", "size"),
              p_large=("large", "mean")).reset_index()
    s["ci95"] = 1.96 * s["sd"] / np.sqrt(s["runs"])
    big = df[df.large].groupby(["beta", "strategy", "k"]).ever_infected.mean()
    s["size_if_large"] = [big.get(t, np.nan)
                          for t in zip(s.beta, s.strategy, s.k)]
    rand = s[s.strategy == "random"].set_index(["beta", "k"])["mean"]
    s["cut_vs_random"] = 1 - s["mean"] / [rand[(b, k)] for b, k in zip(s.beta, s.k)]
    return s


def plot_main(s, n):
    d = s[s.beta == BETA]
    fig, ax = plt.subplots(figsize=(6.4, 4))
    for st in STRATEGIES:
        x = d[d.strategy == st].sort_values("k")
        ax.errorbar(x.k, x["mean"], yerr=x.ci95, label=LABELS[st],
                    color=COLORS[st], marker="o", ms=4, capsize=2,
                    ls="--" if st == "random" else "-",
                    lw=2 if st == "random" else 1.5)
    ax.set_xlabel("Users trained before the outbreak (k)")
    ax.set_ylabel("Users ever infected (mean)")
    ax.set_title(f"Targeted vs random training (SIR, β={BETA}, τ={TAU})")
    ax.set_ylim(bottom=0)
    sec = ax.secondary_yaxis("right", functions=(lambda y: y / n * 100,
                                                 lambda p: p * n / 100))
    sec.set_ylabel("% of organization")
    ax.grid(alpha=.3)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGS / "immunization.png", dpi=200)
    plt.close(fig)


def plot_beta(s):
    d = s[s.k == HEADLINE_K]
    fig, ax = plt.subplots(figsize=(6.4, 4))
    for st in STRATEGIES:
        x = d[d.strategy == st].sort_values("beta")
        ax.plot(x.beta, x["mean"], marker="o", label=LABELS[st],
                color=COLORS[st], ls="--" if st == "random" else "-")
    ax.set_xlabel("Transmission probability β")
    ax.set_ylabel("Users ever infected (mean)")
    ax.set_title(f"Robustness across β (k={HEADLINE_K} trained)")
    ax.grid(alpha=.3)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGS / "immunization_beta.png", dpi=200)
    plt.close(fig)


def write_summary(s, n, senders):
    lines = [f"Immunization results (SIR, tau={TAU}, steps={STEPS}, "
             f"n={n}; patient zero drawn from {len(senders)} users with "
             f"out-degree > 0)", ""]
    for beta in sorted(s.beta.unique()):
        d = s[s.beta == beta]
        lines.append(f"== beta = {beta} ==")
        lines.append(f"{'strategy':<12}" + "".join(f"{'k=' + str(k):>9}"
                     for k in sorted(d.k.unique())))
        for st in STRATEGIES:
            x = d[d.strategy == st].sort_values("k")
            lines.append(f"{LABELS[st]:<12}" +
                         "".join(f"{m:>9.1f}" for m in x["mean"]))
        h = d[d.k == HEADLINE_K].set_index("strategy")
        lines.append(f"-- at k={HEADLINE_K} --")
        for st in STRATEGIES:
            r = h.loc[st]
            lines.append(
                f"{LABELS[st]:<12} mean {r['mean']:6.1f} ±{r.ci95:4.1f} "
                f"({r['mean'] / n:5.1%})  cut vs random {r.cut_vs_random:6.1%}  "
                f"P(large) {r.p_large:5.1%}  size|large {r.size_if_large:6.1f}  "
                f"runs {int(r.runs)}")
        lines.append("")
    text = "\n".join(lines)
    (OUT / "immunization_summary.txt").write_text(text + "\n")
    print(text)


def main():
    G = nx.read_gml(GRAPH_FILE)
    if not G.is_directed():
        raise ValueError("Expected a directed email graph")
    n = G.number_of_nodes()
    FIGS.mkdir(parents=True, exist_ok=True)
    nodes = sorted(G, key=str)
    senders = [v for v in nodes if G.out_degree(v) > 0]
    ranks = rankings(G)
    print(f"{n} nodes, {G.number_of_edges()} edges, {len(senders)} senders")

    frames = [sweep(G, BETA, K_VALUES, RUNS_TARGETED, RUNS_RANDOM,
                    ranks, nodes, senders)]
    for b in BETA_CHECK:
        if b != BETA:
            frames.append(sweep(G, b, [0, HEADLINE_K], RUNS_CHECK,
                                RUNS_CHECK, ranks, nodes, senders))
    df = pd.concat(frames, ignore_index=True)
    df.to_csv(OUT / "immunization_results.csv", index=False)
    s = summarise(df)
    s.to_csv(OUT / "immunization_summary.csv", index=False)
    plot_main(s, n)
    plot_beta(s)
    write_summary(s, n, senders)


if __name__ == "__main__":
    main()
