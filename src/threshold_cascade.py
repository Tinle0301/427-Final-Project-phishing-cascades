
from pathlib import Path
import random
import math

import networkx as nx
import numpy as np
import matplotlib.pyplot as plt


# Project folders
ROOT = Path(__file__).resolve().parent.parent
GRAPH_FILE = ROOT / "data" / "email-eu-core.gml"
OUTPUT = ROOT / "analysis" / "figures"


# Simulation settings
THRESHOLDS = [0.05, 0.10, 0.20, 0.30, 0.40, 0.50]
SEED_FRACTION = 0.05
STEPS = 20
RUNS = 100
SEED = 42


# Simulate one threshold cascade
def simulate_threshold(G, q=0.2, steps=40,
                       seed=42, initial_seeds=None):

    if not 0 <= q <= 1:
        raise ValueError("Threshold must be between 0 and 1")

    rng = random.Random(seed)
    nodes = sorted(G.nodes(), key=str)

    # Select initial users who forward the message
    if initial_seeds is None:
        seed_count = max(1, round(len(nodes) * SEED_FRACTION))
        initial_seeds = rng.sample(nodes, seed_count)

    active = set(initial_seeds)

    if not active.issubset(set(nodes)):
        raise ValueError("Invalid initial seed nodes")

    # Track the number of users who have forwarded
    history = [len(active)]

    for step in range(steps):

        new_active = set()

        for node in nodes:

            if node in active:
                continue

            # Find users who can send emails to this person
            neighbors = list(G.predecessors(node))

            if not neighbors:
                continue

            # Count how many incoming neighbors have forwarded
            active_neighbors = sum(
                1 for neighbor in neighbors
                if neighbor in active
            )

            fraction = active_neighbors / len(neighbors)

            # Activate only when enough neighbors have forwarded
            if active_neighbors > 0 and fraction >= q:
                new_active.add(node)

        # Stop if no new users forward the message
        if not new_active:
            break

        # Update all users at the same time
        active.update(new_active)
        history.append(len(active))

    # Fill remaining time steps
    while len(history) < steps + 1:
        history.append(len(active))

    return {
        "history": history,
        "final_size": len(active),
        "additional_reached": len(active) - len(initial_seeds)
    }


# Repeat experiments for each threshold
def run_experiments(G):

    print("\nRunning Threshold Cascade simulation...")

    results = {}

    for q in THRESHOLDS:

        curves = []
        final_sizes = []
        additional_sizes = []

        for run in range(RUNS):

            result = simulate_threshold(
                G,
                q=q,
                steps=STEPS,
                seed=SEED + run
            )

            curves.append(result["history"])
            final_sizes.append(result["final_size"])
            additional_sizes.append(result["additional_reached"])

        results[q] = {
            "curve": np.mean(curves, axis=0),
            "mean_size": np.mean(final_sizes),
            "mean_additional": np.mean(additional_sizes)
        }

        print(
            f"q={q:.2f} | "
            f"mean final reached={results[q]['mean_size']:.1f} | "
            f"mean additional reached="
            f"{results[q]['mean_additional']:.1f}"
        )

    return results


# Plot cascade growth over time
def plot_curves(results):

    plt.figure(figsize=(10, 6))

    for q, data in results.items():

        plt.plot(
            range(STEPS + 1),
            data["curve"],
            label=f"q = {q}",
            linewidth=2
        )

    plt.xlabel("Time Step")
    plt.ylabel("Average Cumulative Active Users")
    plt.title("Threshold Cascade Spread Over Time")
    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout()

    plt.savefig(
        OUTPUT / "threshold_cascade_curves.png",
        dpi=300
    )
    plt.close()

    print("Saved:", OUTPUT / "threshold_cascade_curves.png")


# Plot final cascade size for each threshold
def plot_final_size(results):

    thresholds = list(results.keys())

    final_sizes = [
        results[q]["mean_size"]
        for q in thresholds
    ]

    plt.figure(figsize=(10, 6))

    plt.bar(
        [str(q) for q in thresholds],
        final_sizes
    )

    plt.xlabel("Threshold (q)")
    plt.ylabel("Mean Final Users Reached")
    plt.title("Threshold Cascade: Final Spread Size")
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()

    plt.savefig(
        OUTPUT / "threshold_cascade_final.png",
        dpi=300
    )
    plt.close()

    print("Saved:", OUTPUT / "threshold_cascade_final.png")


def main():

    OUTPUT.mkdir(parents=True, exist_ok=True)

    if not GRAPH_FILE.exists():
        print("Graph file not found:", GRAPH_FILE)
        print("Run: python3 src/build_graph.py")
        return

    G = nx.read_gml(GRAPH_FILE)

    if not G.is_directed():
        raise ValueError("Expected a directed email graph")

    print("Network loaded")
    print("Nodes:", G.number_of_nodes())
    print("Edges:", G.number_of_edges())

    print("Initial seed fraction:", SEED_FRACTION)
    print("Runs per threshold:", RUNS)

    results = run_experiments(G)

    plot_curves(results)
    plot_final_size(results)

    print("\nAll threshold cascade simulations completed!")


if __name__ == "__main__":
    main()
