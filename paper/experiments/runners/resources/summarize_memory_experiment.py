#!/usr/bin/env python3
"""Validate and summarize the run-length memory/evidence experiment."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if p.name == "experiments")))
import paths as _paths

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

def load_trials(root: Path) -> list[dict]:
    trials = []
    for path in sorted(root.glob("*__*.json")):
        if path.name == "experiment.json":
            continue
        trial = json.loads(path.read_text())
        if trial.get("status") not in ("completed", "resource_limited"):
            raise ValueError(f"trial has unexpected status: {path.name} ({trial.get('status')})")
        trials.append(trial)
    return trials


def repetition_count(metadata: dict, mode: str, frames: int) -> int:
    repetitions = metadata["repetitions"]
    if mode in repetitions and isinstance(repetitions[mode], dict):
        return repetitions[mode][str(frames)]
    return repetitions[str(frames)]


def validate_trials(trials: list[dict], metadata: dict) -> None:
    expected = {
        (machine, mode, frames, repetition)
        for machine in metadata["machines"]
        for mode in metadata["modes"]
        for frames in metadata["frame_limits"]
        for repetition in range(1, repetition_count(metadata, mode, frames) + 1)
    }
    found = set()
    order_indices = set()
    executions: dict[tuple[str, int], set[tuple[int, int, bool, str]]] = defaultdict(set)
    for trial in trials:
        item = trial["trial"]
        key = (item["machine_id"], item["mode"], item["frame_limit"], item["repetition"])
        if key in found:
            raise ValueError(f"duplicate trial identity: {key}")
        found.add(key)
        order_index = trial.get("campaign_order_index")
        if order_index is not None:
            if order_index in order_indices:
                raise ValueError(f"duplicate realized order index: {order_index}")
            if not 1 <= order_index <= metadata["planned_trials"]:
                raise ValueError(f"realized order index outside campaign: {order_index}")
            if trial.get("campaign_trial_count") != metadata["planned_trials"]:
                raise ValueError(f"trial count provenance mismatch: {key}")
            planned = metadata["realized_job_order"][order_index - 1]
            if (planned["machine_id"], planned["mode"], planned["frame_limit"], planned["repetition"]) != key:
                raise ValueError(f"trial disagrees with frozen order manifest: {key}")
            order_indices.add(order_index)
        if trial["status"] == "resource_limited":
            if not trial.get("resource_limit") or not trial.get("resource_monitor"):
                raise ValueError(f"resource-limited trial lacks monitor evidence: {key}")
            continue
        limits = metadata.get("resource_limits")
        if limits:
            peak_rss = trial["memory"]["peak_rss_bytes"]
            wall_seconds = trial["measurement"]["process_wall_seconds"]
            stored_bytes = trial["publication"].get("directory_bytes") or 0
            if peak_rss > limits["max_worker_rss_bytes"]:
                raise ValueError(f"completed trial exceeded worker RSS ceiling: {key}")
            if wall_seconds > limits["max_trial_wall_seconds"]:
                raise ValueError(f"completed trial exceeded wall-time ceiling: {key}")
            if stored_bytes > limits["max_temporary_recorder_tree_bytes"]:
                raise ValueError(f"completed trial exceeded recorder storage ceiling: {key}")
        common = trial["execution"]["common"]
        if common["frames"] != item["frame_limit"]:
            raise ValueError(f"run did not reach its frame target: {key} -> {common['frames']}")
        executions[(item["machine_id"], item["frame_limit"])].add(
            (
                common["frames"],
                common["cycles"],
                common["boot_success"],
                common["termination"],
            )
        )
        if trial["evidence_receipt"]["status"] != "complete":
            raise ValueError(f"evidence fulfillment incomplete: {key}")
        if item["mode"] == "recorder":
            receipt = trial["recorder_receipt"]
            if receipt is None or receipt["status"] != "complete" or not receipt["finalized"]:
                raise ValueError(f"recorder did not finalize: {key}")
            if not trial["publication"]["published"]:
                raise ValueError(f"run was not atomically published: {key}")
        elif trial["recorder_receipt"] is not None or trial["publication"]["published"]:
            raise ValueError(f"non-recorder mode unexpectedly published: {key}")
    missing = expected - found
    unexpected = found - expected
    if missing or unexpected:
        raise ValueError(f"trial matrix mismatch; missing={sorted(missing)}, unexpected={sorted(unexpected)}")
    if order_indices and order_indices != set(range(1, metadata["planned_trials"] + 1)):
        raise ValueError("realized trial order is incomplete or duplicated")
    inconsistent = {key: values for key, values in executions.items() if len(values) != 1}
    if inconsistent:
        raise ValueError(f"execution diverged across observation modes/repetitions: {inconsistent}")


def metric_summary(trials: list[dict]) -> dict:
    groups: dict[tuple[str, str, int], list[dict]] = defaultdict(list)
    for trial in trials:
        item = trial["trial"]
        groups[(item["machine_id"], item["mode"], item["frame_limit"])].append(trial)
    result = {}
    for key, group in sorted(groups.items()):
        machine, mode, frames = key
        group.sort(key=lambda row: row["trial"]["repetition"])
        completed = [row for row in group if row["status"] == "completed"]
        limited = [row for row in group if row["status"] == "resource_limited"]
        rss = [row["memory"]["peak_rss_bytes"] for row in completed]
        wall = [row["measurement"]["process_wall_seconds"] for row in completed]
        logical = [row["evidence_receipt"]["budgets"]["observed_logical_bytes"] for row in completed]
        encoded = [
            row["recorder_receipt"]["encoded_bytes"] if row["recorder_receipt"] else None
            for row in completed
        ]
        result[f"{machine}/{mode}/{frames}"] = {
            "machine_id": machine,
            "mode": mode,
            "frame_limit": frames,
            "attempted_trials": len(group),
            "completed_trials": len(completed),
            "resource_limited_trials": len(limited),
            "peak_rss_bytes_median": statistics.median(rss) if rss else None,
            "peak_rss_bytes_min": min(rss) if rss else None,
            "peak_rss_bytes_max": max(rss) if rss else None,
            "resource_limited_peak_rss_bytes_max": max(
                (row["resource_monitor"]["worker_peak_rss_bytes"] for row in limited),
                default=None,
            ),
            "resource_limit_kinds": sorted(
                {row["resource_limit"]["kind"] for row in limited}
            ),
            "process_wall_seconds_median": statistics.median(wall) if wall else None,
            "evidence_logical_bytes_median": statistics.median(logical) if logical else None,
            "recorder_encoded_bytes_median": statistics.median(
                [value for value in encoded if value is not None]
            ) if any(value is not None for value in encoded) else None,
        }
    return result


def write_plots(root: Path, rows: list[dict], machines: list[str], modes: list[str]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"chip8": "#2563eb", "pico8": "#d97706", "tic80": "#059669"}
    styles = {
        "disabled": "-",
        "events_null": "--",
        "normalizer_null": "-.",
        "retaining": (0, (3, 1, 1, 1)),
        "recorder": ":",
    }
    markers = {"disabled": "o", "events_null": "s", "normalizer_null": "^", "retaining": "P", "recorder": "D"}

    fig, ax = plt.subplots(figsize=(10, 6))
    for machine in machines:
        for mode in modes:
            points = sorted(
                (row for row in rows if row["machine_id"] == machine and row["mode"] == mode
                 and row["peak_rss_bytes_median"] is not None),
                key=lambda row: row["frame_limit"],
            )
            ax.plot(
                [row["frame_limit"] for row in points],
                [row["peak_rss_bytes_median"] / (1024 * 1024) for row in points],
                color=colors[machine], linestyle=styles[mode], marker=markers[mode],
                label=f"{machine} / {mode}",
            )
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Requested frames")
    ax.set_ylabel("Peak process RSS (MiB, median of repetitions)")
    ax.set_title("Peak memory vs run length")
    ax.grid(True, which="both", alpha=0.25)
    ax.legend(ncol=2, fontsize=8)
    fig.tight_layout()
    fig.savefig(root / "memory-vs-run-length.svg")
    plt.close(fig)

    fig, (logical_ax, encoded_ax) = plt.subplots(2, 1, figsize=(10, 9), sharex=True)
    for machine in machines:
        for mode in modes:
            points = sorted(
                (row for row in rows if row["machine_id"] == machine and row["mode"] == mode
                 and row["evidence_logical_bytes_median"] is not None),
                key=lambda row: row["frame_limit"],
            )
            logical_ax.plot(
                [row["frame_limit"] for row in points],
                [row["evidence_logical_bytes_median"] / (1024 * 1024) for row in points],
                color=colors[machine], linestyle=styles[mode], marker=markers[mode],
                label=f"{machine} / {mode}",
            )
            encoded_points = [row for row in points if row["recorder_encoded_bytes_median"] is not None]
            if encoded_points:
                encoded_ax.plot(
                    [row["frame_limit"] for row in encoded_points],
                    [row["recorder_encoded_bytes_median"] / (1024 * 1024) for row in encoded_points],
                    color=colors[machine], linestyle=styles[mode], marker=markers[mode],
                    label=f"{machine} / {mode}",
                )
    for axis in (logical_ax, encoded_ax):
        axis.set_xscale("log")
        axis.set_yscale("symlog", linthresh=1)
        axis.grid(True, which="both", alpha=0.25)
        axis.legend(ncol=2, fontsize=8)
    logical_ax.set_ylabel("Evidence logical bytes (MiB)")
    logical_ax.set_title("Emitted evidence volume (EvidenceReceipt)")
    encoded_ax.set_ylabel("Encoded recorder bytes (MiB)")
    encoded_ax.set_xlabel("Requested frames")
    encoded_ax.set_title("Persisted bytes (RecorderReceipt)")
    fig.suptitle("Evidence volume vs run length")
    fig.tight_layout()
    fig.savefig(root / "evidence-volume-vs-run-length.svg")
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    root = args.data_dir.resolve()
    metadata = json.loads((root / "experiment.json").read_text())
    trials = load_trials(root)
    validate_trials(trials, metadata)
    summary = metric_summary(trials)
    (root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    machines = metadata["machines"]
    modes = metadata["modes"]
    write_plots(root, list(summary.values()), machines, modes)

    lines = [
        "# Run-length memory and evidence summary",
        "",
        "Completed trials reached the requested frame count. Across completed modes, machine results are checked for matching frame/cycle totals, boot outcome, and termination within each machine and run length.",
        "Peak RSS is the per-process Linux `VmHWM`. Repetition counts follow the per-mode schedule in `experiment.json`; resource-limited trials are reported separately and are not plotted as completed target lengths.",
        "Evidence bytes are logical receipt totals. Encoded bytes are reported separately from finalized recorder receipts.",
        "",
        "| Machine | Mode | Frames | Attempts | Completed | Resource-limited | Completed RSS median (MiB) | Limited RSS max (MiB) | Runtime median (s) | Evidence logical (MiB) | Recorder encoded (MiB) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary.values():
        encoded = row["recorder_encoded_bytes_median"]
        encoded_text = f"{encoded / (1024 * 1024):.2f}" if encoded is not None else "—"
        rss = row["peak_rss_bytes_median"]
        rss_text = f"{rss / (1024 * 1024):.2f}" if rss is not None else "—"
        limited_rss = row["resource_limited_peak_rss_bytes_max"]
        limited_rss_text = f"{limited_rss / (1024 * 1024):.2f}" if limited_rss is not None else "—"
        runtime = row["process_wall_seconds_median"]
        runtime_text = f"{runtime:.2f}" if runtime is not None else "—"
        logical = row["evidence_logical_bytes_median"]
        logical_text = f"{logical / (1024 * 1024):.2f}" if logical is not None else "—"
        lines.append(
            f"| {row['machine_id']} | {row['mode']} | {row['frame_limit']:,} | {row['attempted_trials']} | "
            f"{row['completed_trials']} | {row['resource_limited_trials']} | {rss_text} | {limited_rss_text} | {runtime_text} | "
            f"{logical_text} | {encoded_text} |"
        )
    lines.extend(("", "## Figures", "", "- `memory-vs-run-length.svg`", "- `evidence-volume-vs-run-length.svg`", ""))
    lines.extend(("## Interpretation", ""))
    for machine in machines:
        machine_rows = [row for row in summary.values() if row["machine_id"] == machine]
        ranges = []
        for mode in modes:
            mode_rows = sorted(
                (row for row in machine_rows if row["mode"] == mode and row["peak_rss_bytes_median"] is not None),
                key=lambda row: row["frame_limit"],
            )
            if mode_rows:
                low = mode_rows[0]["peak_rss_bytes_median"] / (1024 * 1024)
                high = mode_rows[-1]["peak_rss_bytes_median"] / (1024 * 1024)
                ranges.append((mode, low, high))
        if ranges and all(high <= low * 1.5 for _, low, high in ranges):
            lines.append(
                f"{machine}: peak RSS stayed within approximately 1.5× between the shortest and longest measured runs in every mode. "
                + "; ".join(f"{mode} {low:.2f}→{high:.2f} MiB" for mode, low, high in ranges)
                + "."
            )
        else:
            lines.append(
                f"{machine}: peak RSS grew materially in at least one mode over the measured run lengths; inspect the table and source before making a bounded-memory claim."
            )
        lines.append("")
    if "chip8" in machines:
        lines.extend(
            (
                "The CHIP-8 cleanup removed retained per-frame hash/metric histories and whole-run native event accumulation. Its engine now keeps scalar event counters; selected frame-derived motifs are produced by the online bundle normalizer from requested frame artifacts. The measurement supports bounded observed RSS for these workloads and this host, not a general proof; allocator profiling was unavailable.",
                "",
            )
        )
    lines.extend(
        (
            "Recorder encoded bytes grow with run length and are reported separately from RSS. Resource-limited trials retain their trigger, sampled worker high-water RSS, temporary recorder-tree size, and elapsed time in the raw result, but have no completed execution or evidence receipt. Results are specific to the listed fixtures/configurations and this WSL2 host, not a cross-host benchmark.",
            "",
        )
    )
    (root / "SUMMARY.md").write_text("\n".join(lines))
    print(f"Validated {len(trials)} trials; wrote summary and figures in {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
