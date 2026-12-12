#!/usr/bin/env python3
"""Generate Section 5 figures from the final GlassVM 0.4.0 paper run."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

MACHINES = ("chip8", "pico8", "tic80")
LABELS = {"chip8": "CHIP-8", "pico8": "PICO-8", "tic80": "TIC-80"}
COLORS = {"chip8": "#3569a8", "pico8": "#d17a22", "tic80": "#258778"}
REQUEST_COLORS = ("#9199a1", "#7487b7", "#344a83", "#79aaa5", "#286d69")
FRAME_LIMITS = (600, 6_000, 60_000, 600_000)
MIB = 2**20


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save(fig: plt.Figure, output: Path, stem: str) -> None:
    fig.savefig(output / f"{stem}.pdf", bbox_inches="tight", metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(output / f"{stem}.png", dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def plot_ce1(root: Path, output: Path) -> None:
    summary = load(root / "12-ce1-five-policy/summary.json")
    if summary["trial_count"] != 135 or summary["expected_trial_count"] != 135:
        raise ValueError("Unexpected observation-policy comparison size")
    request_types = (
        ("disabled", "Off"),
        ("selected_events_hashes", "S+H"),
        ("all_events_hashes", "A+H"),
        ("selected_events_full_frames", "S+F"),
        ("all_events_full_frames", "A+F"),
    )
    groups = {(g["machine_id"], g["policy_id"]): g for g in summary["groups"]}
    expected = {(m, request_type) for m in MACHINES for request_type, _ in request_types}
    if set(groups) != expected or any(g["completed_count"] != 9 for g in groups.values()):
        raise ValueError("The observation-policy comparison has incomplete groups")

    fig, axes = plt.subplots(1, 3, figsize=(7.2, 3.35), sharey=True, layout="constrained")
    x = np.arange(len(request_types))
    for ax, machine in zip(axes, MACHINES):
        values = [groups[(machine, request_type)]["evidence_logical_bytes"]["median"] / MIB for request_type, _ in request_types]
        bars = ax.bar(x, values, width=0.68, color=REQUEST_COLORS, edgecolor="white", linewidth=0.6, zorder=3)
        for bar in (bars[3], bars[4]):
            bar.set_hatch("///")
            bar.set_edgecolor("#e8f1ef")
            bar.set_linewidth(0.6)
        ax.set_yscale("symlog", linthresh=1, linscale=1)
        ax.set_ylim(0, 500)
        ax.set_yticks([0, 1, 10, 100], ["0", "1", "10", "100"])
        ax.set_xticks(x, [label for _, label in request_types], fontsize=9)
        ax.tick_params(axis="y", labelsize=9)
        ax.set_title(LABELS[machine], fontsize=10, pad=7)
        ax.grid(axis="y", which="major", color="#d8dee8", linewidth=0.65, alpha=0.75)
        ax.grid(axis="y", which="minor", color="#e9edf2", linewidth=0.4, alpha=0.45)
        ax.set_axisbelow(True)
        for bar, value in zip(bars, values):
            if value == 0:
                ax.scatter(bar.get_x() + bar.get_width()/2, 0, marker="D", s=18,
                           facecolor="white", edgecolor=bar.get_facecolor(),
                           linewidth=1.1, zorder=5)
            ax.annotate(f"{value:.3g}", (bar.get_x() + bar.get_width()/2, value), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9)
    axes[0].set_ylabel("Median logical evidence per run (MiB)")
    save(fig, output, "section5_observation_policy_volume")


def plot_e2(root: Path, output: Path) -> None:
    from matplotlib.lines import Line2D

    summary = load(root / "09-e2/summary.json")
    styles = {
        "normalizer_null": ("#344a83", "o", "-", "Reduce"),
        "recorder": ("#286d69", "s", "-", "Record"),
        "retaining": ("#717783", "^", "-", "Retain"),
    }
    fig, axes = plt.subplots(3, 2, figsize=(7.1, 7.0), sharex=True)
    fig.subplots_adjust(left=0.13, right=0.98, top=0.79, bottom=0.10, hspace=0.35, wspace=0.48)
    for row_index, machine in enumerate(MACHINES):
        rss, volume = axes[row_index]
        for mode, (color, marker, line, _) in styles.items():
            rows = [(frames, summary.get(f"{machine}/{mode}/{frames}")) for frames in FRAME_LIMITS]
            rows = [(frames, row) for frames, row in rows if row and row["completed_trials"] > 0
                    and not (mode == "retaining" and frames == 600_000)]
            if not rows:
                continue
            xs = np.array([frames for frames, _ in rows])
            ys = np.array([row["peak_rss_bytes_median"] / MIB for _, row in rows])
            lows = np.array([row["peak_rss_bytes_min"] / MIB for _, row in rows])
            highs = np.array([row["peak_rss_bytes_max"] / MIB for _, row in rows])
            rss.errorbar(xs, ys, yerr=np.vstack((ys - lows, highs - ys)), color=color,
                         marker=marker, linestyle=line, linewidth=1.35, markersize=4,
                         capsize=2, zorder=3)
        # The marker denotes the configured ceiling, not a measured endpoint.
        rss.scatter([600_000], [1024], marker="x", color="#b45b3e", s=30, zorder=4)
        records = [(frames, summary.get(f"{machine}/recorder/{frames}")) for frames in FRAME_LIMITS]
        records = [(frames, row) for frames, row in records if row and row["completed_trials"] > 0]
        xs = [frames for frames, _ in records]
        for field, marker, line in (("evidence_logical_bytes_median", "o", "-"),
                                    ("recorder_encoded_bytes_median", "s", "--")):
            volume.plot(xs, [row[field] / MIB for _, row in records], color="#286d69",
                        marker=marker, linestyle=line, linewidth=1.25, markersize=4, zorder=3)
        if machine == "chip8":
            # The ceiling applies to total temporary storage, not either series.
            volume.scatter([600_000], [1024], marker="x", color="#b45b3e", s=30, zorder=4)
        rss.set_ylabel(f"{LABELS[machine]}\nPeak RSS (MiB)", fontsize=9.5)
        volume.set_ylabel("Evidence (MiB)", fontsize=9.5)
        for ax in (rss, volume):
            ax.set_xscale("log")
            ax.set_yscale("log")
            ax.set_xlim(480, 850_000)
            ax.set_xticks(FRAME_LIMITS, ["600", "6k", "60k", "600k"])
            ax.tick_params(labelsize=9.5)
            ax.grid(axis="y", which="major", color="#d8dee8", linewidth=0.6)
            ax.set_axisbelow(True)
            ax.spines[["top", "right"]].set_visible(False)
        rss.set_ylim(2.5, 1500)
        rss.set_yticks([5, 10, 100, 1000], ["5", "10", "100", "1,000"])
        volume.set_ylim(0.5, 1600)
        volume.set_yticks([1, 10, 100, 1000], ["1", "10", "100", "1,000"])
    axes[0, 0].set_title("Process memory", fontsize=10, fontweight="bold", loc="left", pad=9)
    axes[0, 1].set_title("Recorder evidence", fontsize=10, fontweight="bold", loc="left", pad=9)
    for ax in axes[-1]:
        ax.set_xlabel("Requested frames", fontsize=9.5)
    memory_handles = [Line2D([], [], color=c, marker=m, linestyle=l, linewidth=1.3, markersize=4, label=label)
                      for c, m, l, label in styles.values()]
    memory_handles.append(Line2D([], [], color="#b45b3e", marker="x", linestyle="none", markersize=5, label="RSS limit"))
    volume_handles = [Line2D([], [], color="#286d69", marker="o", linestyle="-", markersize=4, label="Logical evidence"),
                      Line2D([], [], color="#286d69", marker="s", linestyle="--", markersize=4, label="Encoded blocks"),
                      Line2D([], [], color="#b45b3e", marker="x", linestyle="none", markersize=5, label="Storage limit (total)")]
    axes[0, 0].legend(handles=memory_handles, loc="lower left", bbox_to_anchor=(-0.02, 1.20),
                      ncol=2, frameon=False, fontsize=9, columnspacing=0.7, handlelength=1.2)
    axes[0, 1].legend(handles=volume_handles, loc="lower left", bbox_to_anchor=(-0.02, 1.20),
                      ncol=2, frameon=False, fontsize=9, columnspacing=0.7, handlelength=1.2)
    save(fig, output, "section5_memory_and_recorder_volume")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent.parent / "manuscript/generated")
    args = parser.parse_args()
    root = args.results_dir.resolve()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    plot_ce1(root, output)
    plot_e2(root, output)
    print(f"Wrote Section 5 PDF and PNG figures to {output}")


if __name__ == "__main__":
    main()
