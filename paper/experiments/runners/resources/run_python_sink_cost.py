#!/usr/bin/env python3
"""Measure the public Python consumer path with isolated provider processes."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if p.name == "experiments")))
import paths as _paths

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import random
import resource
import shutil
import stat
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

from runners.observation.run_trial import (
    directory_bytes,
    machine_configuration,
    observation_request,
)

MODES = (
    "observation_disabled",
    "observed_no_external_sink",
    "python_consumer",
    "rust_recorder",
    "python_consumer_and_rust_recorder",
)
PACKAGE_VERSIONS = {
    "glassvm": "0.4.0",
    "glassvm-chip8": "0.3.4",
    "glassvm-pico8": "0.3.4",
    "glassvm-tic80": "0.3.4",
}
PACKAGE_BUILD_SOURCE_REVISIONS = {
    "glassvm": "b7a95c2019e82eee2508b83128a789b50fa097b2",
    "glassvm-machines": "c10b5359a28fc9966e1c24469b27570da06c77fe",
}
WHEELS = {
    "glassvm": {
        "filename": "glassvm-0.4.0-cp312-cp312-manylinux_2_31_x86_64.whl",
        "sha256": "24edfa265a3bca9fdc74050bf229dbce7d262dce7d316c8739957438bb83926f",
    },
    "glassvm-chip8": {
        "filename": "glassvm_chip8-0.3.4-cp312-cp312-manylinux_2_31_x86_64.whl",
        "sha256": "fb31341ffc46e743de700beb85b20a2fbe120a715999ec43216c851db1ab108a",
    },
    "glassvm-pico8": {
        "filename": "glassvm_pico8-0.3.4-cp312-cp312-manylinux_2_31_x86_64.whl",
        "sha256": "17ce397d5ae41838a70401852998e1af58ce9978813c23c8437b68ae219534d0",
    },
    "glassvm-tic80": {
        "filename": "glassvm_tic80-0.3.4-cp312-cp312-manylinux_2_31_x86_64.whl",
        "sha256": "df88467848fb892b5c47f460c30b2d63eeef6088f788f11eaadb62b60b8c9a81",
    },
}


def host_load_context() -> dict:
    try:
        load_average = list(os.getloadavg())
    except (AttributeError, OSError):
        load_average = None
    try:
        allowed_cpus = sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        allowed_cpus = None
    return {
        "captured_utc": datetime.now(UTC).isoformat(),
        "load_average_1_5_15": load_average,
        "allowed_cpu_ids": allowed_cpus,
    }


def worker_peak_rss_bytes(pid: int) -> int | None:
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return None
    for line in status.splitlines():
        if line.startswith("VmHWM:"):
            return int(line.split()[1]) * 1024
    return None


def monitored_directory_bytes(root: Path) -> int:
    """Sample a live directory without failing when a recorder rotates a file."""
    total = 0
    pending = [root]
    while pending:
        current = pending.pop()
        try:
            entries = os.scandir(current)
        except FileNotFoundError:
            continue
        with entries:
            for entry in entries:
                try:
                    info = entry.stat(follow_symlinks=False)
                except FileNotFoundError:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    pending.append(Path(entry.path))
                elif stat.S_ISREG(info.st_mode):
                    total += info.st_size
    return total


def checkout_metadata(path: Path) -> dict:
    def git(*args: str) -> str | None:
        try:
            return subprocess.check_output(
                ["git", "-C", str(path), *args], text=True, stderr=subprocess.DEVNULL
            ).strip()
        except (OSError, subprocess.CalledProcessError):
            return None

    entries = git("status", "--porcelain", "--untracked-files=all") or ""
    lines = entries.splitlines()
    return {
        "revision": git("rev-parse", "HEAD"),
        "branch": git("branch", "--show-current"),
        "exact_tag": git("describe", "--tags", "--exact-match"),
        "tracked_dirty": any(not line.startswith("??") for line in lines),
        "untracked_entry_count": sum(line.startswith("??") for line in lines),
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_wheels(wheel_dir: Path) -> dict:
    found = {}
    for package, expected in WHEELS.items():
        path = wheel_dir / expected["filename"]
        actual = sha256_file(path)
        if actual != expected["sha256"]:
            raise ValueError(f"wheel digest mismatch for {package}: {actual}")
        found[package] = {**expected, "path_name": path.name, "verified_sha256": actual}
    return found


def write_json_atomic(path: Path, value: dict) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def run_bounded_worker(
    command: list[str],
    recorder_root: Path | None,
    *,
    max_rss_bytes: int,
    max_wall_seconds: int,
    max_recorder_bytes: int,
    poll_interval_seconds: float,
) -> tuple[subprocess.Popen, str, str, dict]:
    started = time.monotonic()
    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    peak_rss = 0
    peak_storage = 0
    limit = None
    try:
        while process.poll() is None:
            peak_rss = max(peak_rss, worker_peak_rss_bytes(process.pid) or 0)
            storage = monitored_directory_bytes(recorder_root) if recorder_root is not None else 0
            peak_storage = max(peak_storage, storage)
            elapsed = time.monotonic() - started
            if peak_rss > max_rss_bytes:
                limit = {"kind": "worker_peak_rss", "limit_bytes": max_rss_bytes, "observed_bytes": peak_rss}
            elif recorder_root is not None and storage > max_recorder_bytes:
                limit = {"kind": "temporary_recorder_storage", "limit_bytes": max_recorder_bytes, "observed_bytes": storage}
            elif elapsed > max_wall_seconds:
                limit = {"kind": "wall_time", "limit_seconds": max_wall_seconds, "observed_seconds": elapsed}
            if limit is not None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                break
            time.sleep(poll_interval_seconds)
    except BaseException:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        process.communicate()
        raise
    stdout, stderr = process.communicate()
    elapsed = time.monotonic() - started
    peak_rss = max(peak_rss, worker_peak_rss_bytes(process.pid) or 0)
    final_storage = monitored_directory_bytes(recorder_root) if recorder_root is not None else 0
    peak_storage = max(peak_storage, final_storage)
    if limit is None:
        if peak_rss > max_rss_bytes:
            limit = {"kind": "worker_peak_rss_after_exit", "limit_bytes": max_rss_bytes, "observed_bytes": peak_rss}
        elif recorder_root is not None and peak_storage > max_recorder_bytes:
            limit = {"kind": "temporary_recorder_storage_after_exit", "limit_bytes": max_recorder_bytes, "observed_bytes": peak_storage}
        elif elapsed > max_wall_seconds:
            limit = {"kind": "wall_time_after_exit", "limit_seconds": max_wall_seconds, "observed_seconds": elapsed}
    return process, stdout, stderr, {
        "peak_rss_bytes": peak_rss,
        "peak_recorder_tree_bytes": peak_storage,
        "process_wall_seconds": elapsed,
        "poll_interval_seconds": poll_interval_seconds,
        "resource_limit": limit,
    }


class CountingConsumer:
    """Count callback delivery without retaining emissions or capability data."""

    def __init__(self) -> None:
        self.batch_count = 0
        self.item_count = 0
        self.capability_output_count = 0
        self.capability_receipt_count = 0
        self.run_started: dict | None = None

    def emit_batch(self, emissions: list[dict]) -> None:
        self.batch_count += 1
        self.item_count += len(emissions)
        if self.run_started is None:
            self.run_started = next(
                (
                    item["record"]
                    for item in emissions
                    if item.get("kind") == "run_started"
                ),
                None,
            )

    def record_capability_outputs(self, outputs: list[dict]) -> None:
        self.capability_output_count += len(outputs)

    def record_capability_receipts(self, receipts: list[dict]) -> None:
        self.capability_receipt_count += len(receipts)


def load_workload(paper_root: Path, machines_root: Path, machine_id: str) -> dict:
    data = tomllib.loads((paper_root / "config/workloads.toml").read_text())
    workload = next(
        (item for item in data["workload"] if item["machine_id"] == machine_id), None
    )
    if workload is None:
        raise ValueError(f"no paper workload is declared for {machine_id!r}")
    artifact_path = machines_root / workload["artifact_path"]
    artifact = artifact_path.read_bytes()
    digest = hashlib.sha256(artifact).hexdigest()
    if digest != workload["artifact_sha256"]:
        raise ValueError(f"fixture hash mismatch for {artifact_path}: {digest}")
    return {**workload, "artifact": artifact, "artifact_digest": digest}


def run_worker(args: argparse.Namespace) -> dict:
    paper_root = args.paper_root.resolve()
    machines_root = args.machines_root.resolve()
    workload = load_workload(paper_root, machines_root, args.machine)
    installed_packages = {
        name: importlib.metadata.version(name) for name in PACKAGE_VERSIONS
    }
    if installed_packages != PACKAGE_VERSIONS:
        raise RuntimeError(f"unexpected installed package versions: {installed_packages}")
    recipes = tomllib.loads(
        (paper_root / "config/observation_recipes.toml").read_text()
    )["recipe"]
    recipe_id = (
        "disabled" if args.mode == "observation_disabled" else "visual_capability"
    )
    recipe = next(item for item in recipes if item["id"] == recipe_id)
    request_observation = observation_request(recipe, workload)
    schedule = {
        "schema": {
            "id": "glassvm.input_schedule",
            "version": {"major": 1, "minor": 0, "patch": 0},
        },
        "entries": [],
    }
    controls = {"frame_limit": args.frames, "step_limit": None, "bundle_limits": []}
    configuration = machine_configuration(args.machine, workload["configuration"])
    started = datetime.now(UTC).isoformat()
    host_before = host_load_context()
    process_start = time.perf_counter()
    rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    import glassvm

    runtime = glassvm.Runtime.discover()
    providers = json.loads(runtime.bundles())
    provider = next(
        (item for item in providers if item["machine_id"] == args.machine), None
    )
    if provider is None:
        raise RuntimeError(f"no installed provider for {args.machine!r}")
    if provider.get("distribution") != f"glassvm-{args.machine}":
        raise RuntimeError(f"provider distribution mismatch: {provider}")
    if provider.get("protocol") != "glassvm.python_bundle" or provider.get(
        "protocol_version"
    ) != {"major": 2, "minor": 0, "patch": 0}:
        raise RuntimeError(f"provider protocol mismatch: {provider}")
    prepare_start = time.perf_counter()
    prepared = runtime.prepare(
        args.machine,
        workload["artifact"],
        configuration=configuration,
        input_schedule=schedule,
        execution_controls=controls,
        observation=request_observation,
    )
    prepare_seconds = time.perf_counter() - prepare_start
    consumer = (
        CountingConsumer()
        if args.mode in ("python_consumer", "python_consumer_and_rust_recorder")
        else None
    )
    uses_recorder = args.mode in (
        "rust_recorder",
        "python_consumer_and_rust_recorder",
    )

    def execute(file_recorder):
        return prepared.execute(
            sinks=[consumer] if consumer is not None else None,
            file_recorder=file_recorder,
        )

    run_path = None
    run_directory_size = None
    if uses_recorder:
        if args.recorder_path:
            run_path = Path(args.recorder_path).resolve()
            run_path.parent.mkdir(parents=True, exist_ok=True)
            execute_start = time.perf_counter()
            result = execute(glassvm.FileRecorder(str(run_path)))
            execute_seconds = time.perf_counter() - execute_start
            run_directory_size = directory_bytes(run_path) if run_path.exists() else None
            manifest_path = run_path / "manifest.json"
            recorder_manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
        else:
            with tempfile.TemporaryDirectory(prefix=f"glassvm-python-sink-{args.machine}-") as temporary:
                run_path = Path(temporary) / "published-run"
                execute_start = time.perf_counter()
                result = execute(glassvm.FileRecorder(str(run_path)))
                execute_seconds = time.perf_counter() - execute_start
                run_directory_size = directory_bytes(run_path) if run_path.exists() else None
                manifest_path = run_path / "manifest.json"
                recorder_manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
    else:
        execute_start = time.perf_counter()
        result = execute(None)
        execute_seconds = time.perf_counter() - execute_start
        recorder_manifest = None

    if not isinstance(result, dict):
        raise TypeError("PreparedRun.execute did not return a structured mapping")
    recorder_outcome = result["recorder_finalization"]
    recorder_receipt = (
        recorder_outcome.get("result")
        if recorder_outcome.get("status") == "finalized"
        else None
    )
    sink_outcome = result["python_sink_delivery"]
    if consumer is not None and sink_outcome["status"] != "complete":
        raise RuntimeError(f"Python consumer delivery failed: {sink_outcome}")
    if uses_recorder and result["publication"]["status"] != "published":
        raise RuntimeError(f"reference recorder did not publish: {result}")

    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {
        "schema": "glassvm.paper_python_sink_trial",
        "schema_version": "1.0.0",
        "trial": {
            "machine_id": args.machine,
            "mode": args.mode,
            "repetition": args.repetition,
            "frame_limit": args.frames,
            "started_utc": started,
            "phase": args.trial_phase,
        },
        "source": {
            "glassvm": checkout_metadata(args.glassvm_root.resolve()),
            "machines": checkout_metadata(machines_root),
            "packages": installed_packages,
            "provider": provider,
            "artifact_sha256": workload["artifact_digest"],
        },
        "request": {
            "configuration": configuration,
            "input_schedule": schedule,
            "execution_controls": controls,
            "observation": request_observation,
        },
        "identity": {
            "run_id": (
                consumer.run_started.get("run_id")
                if consumer is not None and consumer.run_started
                else (recorder_manifest or {}).get("run_id")
            ),
            "prepared_observation_id": (
                consumer.run_started.get("prepared_observation_id")
                if consumer is not None and consumer.run_started
                else (recorder_manifest or {}).get("prepared_observation_id")
            ),
        },
        "execution": result["machine_execution"],
        "evidence_fulfillment": result["evidence_fulfillment"],
        "python_sink_delivery": sink_outcome,
        "python_consumer_counts": (
            {
                "batches": consumer.batch_count,
                "items": consumer.item_count,
                "capability_outputs": consumer.capability_output_count,
                "capability_receipts": consumer.capability_receipt_count,
            }
            if consumer is not None
            else None
        ),
        "recorder_finalization": recorder_outcome,
        "recorder_receipt": recorder_receipt,
        "publication": {
            "status": result["publication"]["status"],
            "published": result["published_run"] is not None,
            "run_directory_bytes": run_directory_size,
        },
        "timing": {
            "preparation_seconds": prepare_seconds,
            "execute_lifecycle_seconds": execute_seconds,
            "process_seconds": time.perf_counter() - process_start,
        },
        "memory": {
            "peak_rss_bytes": int(peak_rss * 1024)
            if platform.system() == "Linux"
            else None,
            "peak_rss_native_value": peak_rss,
            "peak_rss_native_unit": "KiB" if platform.system() == "Linux" else None,
            "rss_before_native_value": rss_before,
            "allocator_high_water_bytes": None,
        },
        "host_load_context": {
            "before": host_before,
            "after": host_load_context(),
        },
    }


def summarize(trials: list[dict]) -> dict:
    summary = {}
    for machine in sorted({row["trial"]["machine_id"] for row in trials}):
        selected = [row for row in trials if row["trial"]["machine_id"] == machine]
        by_repetition: dict[int, dict[str, dict]] = {}
        for row in selected:
            by_repetition.setdefault(row["trial"]["repetition"], {})[
                row["trial"]["mode"]
            ] = row
        for repetition, modes in by_repetition.items():
            observed = {
                name: row
                for name, row in modes.items()
                if name != "observation_disabled"
            }
            reference = modes.get("observed_no_external_sink")
            if reference is None:
                raise ValueError(
                    f"{machine} repetition {repetition} lacks the observed reference"
                )
            for name, row in modes.items():
                machine_result = row["execution"].get("result", {})
                reference_result = reference["execution"].get("result", {})
                if row["execution"].get("status") != reference["execution"].get(
                    "status"
                ) or machine_result.get("common") != reference_result.get("common"):
                    raise ValueError(
                        f"{machine} repetition {repetition} execution differs in {name}"
                    )
            for name, row in observed.items():
                machine_result = row["execution"].get("result", {})
                reference_result = reference["execution"].get("result", {})
                if row["request"] != reference["request"]:
                    raise ValueError(
                        f"{machine} repetition {repetition} observed request differs in {name}"
                    )
                if row["evidence_fulfillment"] != reference["evidence_fulfillment"]:
                    raise ValueError(
                        f"{machine} repetition {repetition} evidence receipt differs in {name}"
                    )
                if machine_result.get("capabilities") != reference_result.get(
                    "capabilities"
                ):
                    raise ValueError(
                        f"{machine} repetition {repetition} capability output differs in {name}"
                    )
            observation_ids = {
                json.dumps(row["identity"]["prepared_observation_id"], sort_keys=True)
                for row in observed.values()
                if row["identity"]["prepared_observation_id"] is not None
            }
            if len(observation_ids) > 1:
                raise ValueError(
                    f"{machine} repetition {repetition} prepared-observation identity differs"
                )
            run_ids = {
                row["identity"]["run_id"]
                for row in modes.values()
                if row["identity"]["run_id"] is not None
            }
            if len(run_ids) > 1:
                raise ValueError(
                    f"{machine} repetition {repetition} run identity differs"
                )
        reference = median(
            row["timing"]["execute_lifecycle_seconds"]
            for row in selected
            if row["trial"]["mode"] == "observed_no_external_sink"
        )
        summary[machine] = {}
        for mode in MODES:
            group = [
                row
                for row in selected
                if row["trial"]["mode"] == mode
            ]
            if not group:
                continue
            values = [row["timing"]["execute_lifecycle_seconds"] for row in group]
            current = median(values)
            q1, q3 = (
                statistics.quantiles(values, n=4, method="inclusive")[0::2]
                if len(values) > 1
                else (values[0], values[0])
            )
            rss_values = [row["memory"]["peak_rss_bytes"] for row in group if row["memory"]["peak_rss_bytes"] is not None]
            delivery = [
                row["python_sink_delivery"]
                for row in group
                if row["python_sink_delivery"].get("status") == "complete"
            ]
            recorder_bytes = [
                row["recorder_receipt"]["encoded_bytes"]
                for row in group
                if row.get("recorder_receipt")
            ]
            paired_deltas = []
            if mode != "observed_no_external_sink":
                for row in group:
                    reference_row = by_repetition[row["trial"]["repetition"]][
                        "observed_no_external_sink"
                    ]
                    paired_deltas.append(
                        row["timing"]["execute_lifecycle_seconds"]
                        - reference_row["timing"]["execute_lifecycle_seconds"]
                    )
            if paired_deltas:
                paired_q1, paired_q3 = (
                    statistics.quantiles(paired_deltas, n=4, method="inclusive")[0::2]
                    if len(paired_deltas) > 1
                    else (paired_deltas[0], paired_deltas[0])
                )
                paired_delta_summary = {
                    "n": len(paired_deltas),
                    "median_seconds": median(paired_deltas),
                    "iqr_seconds": [paired_q1, paired_q3],
                    "range_seconds": [min(paired_deltas), max(paired_deltas)],
                }
            else:
                paired_delta_summary = None
            summary[machine][mode] = {
                "median_execute_lifecycle_seconds": current,
                "lifecycle_iqr_seconds": [q1, q3],
                "paired_delta_vs_observed_no_external_sink": paired_delta_summary,
                "median_delta_vs_observed_no_external_sink_seconds": current
                - reference,
                "relative_delta_percent_vs_observed_no_external_sink": (
                    (current - reference) / reference * 100 if reference else None
                ),
                "peak_rss_bytes_median": median(rss_values) if rss_values else None,
                "python_delivery_medians": (
                    {
                        key: median(item[key] for item in delivery)
                        for key in (
                            "batches_delivered",
                            "items_delivered",
                            "logical_bytes_delivered",
                            "peak_batch_items",
                            "peak_batch_logical_bytes",
                        )
                    }
                    if delivery
                    else None
                ),
                "recorder_encoded_bytes_median": median(recorder_bytes) if recorder_bytes else None,
            }
    return summary


def load_existing_trials(
    output_dir: Path,
    machines: list[str],
    modes: list[str],
    frames: int,
    repetitions: int,
    phase: str,
) -> list[dict]:
    raw_dir = output_dir / "raw"
    trials = [
        json.loads(path.read_text())
        for path in sorted(raw_dir.glob("*.json"))
    ]
    expected = {
        (machine, mode, repetition)
        for machine in machines
        for mode in modes
        for repetition in range(1, repetitions + 1)
    }
    actual = [
        (
            trial["trial"]["machine_id"],
            trial["trial"]["mode"],
            trial["trial"]["repetition"],
        )
        for trial in trials
    ]
    if len(actual) != len(set(actual)):
        raise ValueError("existing raw trials contain duplicate matrix coordinates")
    if set(actual) != expected:
        missing = sorted(expected - set(actual))
        unexpected = sorted(set(actual) - expected)
        raise ValueError(
            f"existing raw trial matrix is incomplete or mismatched; "
            f"missing={missing}, unexpected={unexpected}"
        )
    wrong_frames = [
        trial["trial"]
        for trial in trials
        if trial["trial"]["frame_limit"] != frames
    ]
    if wrong_frames:
        raise ValueError(f"existing raw trials have a different frame limit: {wrong_frames}")
    wrong_phase = [
        trial["trial"] for trial in trials if trial["trial"].get("phase") != phase
    ]
    if wrong_phase:
        raise ValueError(f"existing raw trials have a different phase: {wrong_phase}")
    return trials


def write_results(args: argparse.Namespace, trials: list[dict]) -> None:
    summary = summarize(trials)
    source = {
        name: trials[0]["source"][name]
        for name in ("glassvm", "machines", "packages")
    }
    for trial in trials[1:]:
        if any(trial["source"][name] != source[name] for name in source):
            raise ValueError("raw trials were collected from different source coordinates")
    manifest = {
        "schema": "glassvm.paper_python_sink_manifest",
        "schema_version": "1.1.0",
        "created_utc": datetime.now(UTC).isoformat(),
        "policy": {
            "independent_process_per_trial": True,
            "frame_limit": args.frames,
            "repetitions": args.repetitions,
            "modes": args.modes,
            "machines": args.machines,
            "order_seed": args.order_seed,
            "phase": args.trial_phase,
            "consumer_retains_emissions": False,
            "max_worker_rss_bytes": args.max_worker_rss_mib * 1024 * 1024,
            "max_trial_wall_seconds": args.max_trial_seconds,
            "max_recorder_tree_bytes": args.max_recorder_storage_mib * 1024 * 1024,
            "trial_concurrency": 1,
            "cpu_affinity": "inherit scheduler affinity; do not pin",
            "background_load": "captured before and after each trial; no post hoc threshold",
        },
        "host": {
            "system": platform.platform(),
            "architecture": platform.machine(),
            "processor": platform.processor(),
            "python": sys.version,
        },
        "source": source,
        "package_build_source_revisions": PACKAGE_BUILD_SOURCE_REVISIONS,
        "wheel_artifacts": args.verified_wheels,
        "realized_order": args.realized_order,
        "trial_count": len(trials),
    }
    write_json_atomic(args.output_dir / "manifest.json", manifest)
    write_json_atomic(args.output_dir / "summary.json", summary)
    lines = [
        "# Python consumer sink-cost experiment",
        "",
        "This is a host/workload-specific end-to-end lifecycle comparison. The",
        "`observed_no_external_sink` row is not a direct `NullSink` microbenchmark;",
        "the public provider lifecycle still applies the shared budgeted bridge.",
        "Recorder rows include finalization and atomic publication.",
        "",
        "| Machine | Mode | Lifecycle median [IQR] s | Paired Δ vs observed median [IQR] s | RSS median MiB | Python batches / items / logical MiB | Recorder encoded MiB | Delta vs observed (%) |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for machine, rows in summary.items():
        for mode, values in rows.items():
            delivery = values["python_delivery_medians"]
            delivery_text = (
                f"{delivery['batches_delivered']:.1f} / {delivery['items_delivered']:.1f} / "
                f"{delivery['logical_bytes_delivered'] / (1024 * 1024):.2f}"
                if delivery
                else "—"
            )
            rss = values["peak_rss_bytes_median"]
            rss_text = f"{rss / (1024 * 1024):.2f}" if rss is not None else "—"
            recorder = values["recorder_encoded_bytes_median"]
            recorder_text = f"{recorder / (1024 * 1024):.2f}" if recorder is not None else "—"
            q1, q3 = values["lifecycle_iqr_seconds"]
            paired = values["paired_delta_vs_observed_no_external_sink"]
            paired_text = (
                f"{paired['median_seconds']:.3f} "
                f"[{paired['iqr_seconds'][0]:.3f}, {paired['iqr_seconds'][1]:.3f}]"
                if paired
                else "—"
            )
            lines.append(
                f"| {machine} | {mode} | {values['median_execute_lifecycle_seconds']:.3f} "
                f"[{q1:.3f}, {q3:.3f}] | {paired_text} | {rss_text} | {delivery_text} | {recorder_text} | "
                f"{values['relative_delta_percent_vs_observed_no_external_sink']:.1f}% |"
            )
    lines.extend(
        [
            "",
            "Raw trials record per-run batch/item/logical-byte counts, peak bounded",
            "batch size, RSS high-water where available, receipts, provider metadata,",
            "and both checkout revisions. Paired deltas use matching machine and",
            "repetition IDs against `observed_no_external_sink`; this is a",
            "host/workload-specific end-to-end comparison, not a universal sink cost.",
            "Regenerate from clean pinned builds before",
            "using these values as paper evidence.",
            "",
        ]
    )
    (args.output_dir / "SUMMARY.md").write_text("\n".join(lines))
    print(f"Wrote Python sink-cost results to {args.output_dir}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--paper-root", type=Path, default=_paths.EXPERIMENTS
    )
    parser.add_argument(
        "--machines-root",
        type=Path,
        default=_paths.REPOSITORY.parent / "glassvm-machines",
    )
    parser.add_argument(
        "--glassvm-root", type=Path, default=_paths.REPOSITORY
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--frames", type=int, default=60_000)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--machines", nargs="*", default=["chip8", "pico8", "tic80"])
    parser.add_argument("--modes", nargs="*", choices=MODES, default=list(MODES))
    parser.add_argument("--order-seed", type=int, default=20261108)
    parser.add_argument("--trial-phase", choices=("warmup", "measured"), default="measured")
    parser.add_argument("--wheel-dir", type=Path)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument(
        "--summarize-existing",
        action="store_true",
        help="validate and summarize a complete existing raw-trial matrix",
    )
    parser.add_argument("--machine")
    parser.add_argument("--mode", choices=MODES)
    parser.add_argument("--repetition", type=int)
    parser.add_argument("--recorder-path", type=Path)
    parser.add_argument("--max-worker-rss-mib", type=int, default=1024)
    parser.add_argument("--max-trial-seconds", type=int, default=600)
    parser.add_argument("--max-recorder-storage-mib", type=int, default=1024)
    parser.add_argument("--monitor-interval-ms", type=int, default=50)
    args = parser.parse_args()
    if args.worker:
        trial = run_worker(args)
        print(json.dumps(trial, sort_keys=True))
        return 0
    if min(args.frames, args.repetitions, args.max_worker_rss_mib, args.max_trial_seconds,
           args.max_recorder_storage_mib, args.monitor_interval_ms) < 1:
        parser.error("frame/repetition/resource settings must be positive")
    if "observed_no_external_sink" not in args.modes:
        parser.error(
            "--modes must include observed_no_external_sink as the comparison reference"
        )
    args.verified_wheels = (
        verify_wheels(args.wheel_dir.resolve())
        if args.wheel_dir is not None
        else {
            name: {**wheel, "verification": "pinned in paper/experiments/uv.lock"}
            for name, wheel in WHEELS.items()
        }
    )
    checkout_sources = {
        "glassvm": checkout_metadata(args.glassvm_root.resolve()),
        "machines": checkout_metadata(args.machines_root.resolve()),
    }
    tracked_dirty = [name for name, info in checkout_sources.items() if info["tracked_dirty"]]
    if tracked_dirty:
        raise ValueError(f"tracked source changes prevent a pinned E6 run: {tracked_dirty}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.summarize_existing:
        trials = load_existing_trials(
            args.output_dir,
            args.machines,
            args.modes,
            args.frames,
            args.repetitions,
            args.trial_phase,
        )
        campaign_path = args.output_dir / "campaign.json"
        campaign = json.loads(campaign_path.read_text()) if campaign_path.exists() else {}
        args.realized_order = campaign.get("realized_order", [])
        write_results(args, trials)
        return 0
    if any(args.output_dir.iterdir()):
        raise ValueError("output directory must be empty; use a fresh path")
    cases = [
        (machine, mode, repetition)
        for machine in args.machines
        for mode in args.modes
        for repetition in range(1, args.repetitions + 1)
    ]
    random.Random(args.order_seed).shuffle(cases)
    args.realized_order = [
        {
            "order_index": index,
            "machine_id": machine,
            "mode": mode,
            "repetition": repetition,
            "frame_limit": args.frames,
            "phase": args.trial_phase,
        }
        for index, (machine, mode, repetition) in enumerate(cases, start=1)
    ]
    campaign = {
        "schema": "glassvm.paper_python_sink_campaign",
        "schema_version": "1.0.0",
        "policy": {
            "phase": args.trial_phase,
            "frames": args.frames,
            "repetitions": args.repetitions,
            "modes": args.modes,
            "machines": args.machines,
            "order_seed": args.order_seed,
            "cpu_affinity": "inherit scheduler affinity; do not pin",
            "background_load": "captured before and after each trial; no post hoc threshold",
            "serial": True,
            "resource_limits": {
                "worker_rss_bytes": args.max_worker_rss_mib * 1024 * 1024,
                "wall_seconds": args.max_trial_seconds,
                "recorder_tree_bytes": args.max_recorder_storage_mib * 1024 * 1024,
                "poll_interval_ms": args.monitor_interval_ms,
            },
        },
        "host": {
            "system": platform.platform(),
            "architecture": platform.machine(),
            "processor": platform.processor(),
            "python": sys.version,
        },
        "packages": PACKAGE_VERSIONS,
        "package_build_source_revisions": PACKAGE_BUILD_SOURCE_REVISIONS,
        "wheel_artifacts": args.verified_wheels,
        "source_checkouts": {
            "glassvm": checkout_metadata(args.glassvm_root.resolve()),
            "machines": checkout_metadata(args.machines_root.resolve()),
        },
        "realized_order": args.realized_order,
        "planned_trials": len(cases),
        "attempted_trials": 0,
        "completed_trials": 0,
        "aborted_reason": None,
    }
    write_json_atomic(args.output_dir / "campaign.json", campaign)
    trials = []
    for index, (machine, mode, repetition) in enumerate(cases, start=1):
        name = f"{machine}__{mode}__{args.frames}__r{repetition}.json"
        output = args.output_dir / "raw" / name
        output.parent.mkdir(parents=True, exist_ok=True)
        recorder_temp = (
            Path(tempfile.mkdtemp(prefix=f"glassvm-e6-{machine}-"))
            if mode in ("rust_recorder", "python_consumer_and_rust_recorder")
            else None
        )
        recorder_path = (
            recorder_temp / "published-run" if recorder_temp is not None else None
        )
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker",
            "--paper-root",
            str(args.paper_root.resolve()),
            "--machines-root",
            str(args.machines_root.resolve()),
            "--glassvm-root",
            str(args.glassvm_root.resolve()),
            "--output-dir",
            str(args.output_dir.resolve()),
            "--frames",
            str(args.frames),
            "--machine",
            machine,
            "--mode",
            mode,
            "--repetition",
            str(repetition),
            "--trial-phase",
            args.trial_phase,
        ]
        if recorder_path is not None:
            command.extend(("--recorder-path", str(recorder_path)))
        host_before = host_load_context()
        started = time.perf_counter()
        try:
            process, stdout, stderr, monitor = run_bounded_worker(
                command,
                recorder_temp,
                max_rss_bytes=args.max_worker_rss_mib * 1024 * 1024,
                max_wall_seconds=args.max_trial_seconds,
                max_recorder_bytes=args.max_recorder_storage_mib * 1024 * 1024,
                poll_interval_seconds=args.monitor_interval_ms / 1000,
            )
        except Exception as error:
            process, stdout, stderr = None, "", ""
            monitor = {"harness_error": f"{type(error).__name__}: {error}"}
        host_after = host_load_context()
        if monitor.get("harness_error"):
            trial = {
                "schema": "glassvm.paper_python_sink_trial",
                "schema_version": "1.1.0",
                "status": "harness_error",
                "trial": {
                    "machine_id": machine,
                    "mode": mode,
                    "repetition": repetition,
                    "frame_limit": args.frames,
                    "phase": args.trial_phase,
                },
                "error": monitor["harness_error"],
                "host_load_context": {"before": host_before, "after": host_after},
            }
        elif monitor["resource_limit"] is not None:
            trial = {
                "schema": "glassvm.paper_python_sink_trial",
                "schema_version": "1.1.0",
                "status": "resource_limited",
                "trial": {
                    "machine_id": machine,
                    "mode": mode,
                    "repetition": repetition,
                    "frame_limit": args.frames,
                    "phase": args.trial_phase,
                },
                "resource_limit": monitor["resource_limit"],
                "resource_monitor": monitor,
                "host_load_context": {"before": host_before, "after": host_after},
                "stderr_tail": stderr[-4000:],
            }
        elif process is None or process.returncode != 0:
            trial = {
                "schema": "glassvm.paper_python_sink_trial",
                "schema_version": "1.1.0",
                "status": "failed",
                "trial": {
                    "machine_id": machine,
                    "mode": mode,
                    "repetition": repetition,
                    "frame_limit": args.frames,
                    "phase": args.trial_phase,
                },
                "exit_code": process.returncode if process is not None else None,
                "resource_monitor": monitor,
                "host_load_context": {"before": host_before, "after": host_after},
                "stderr": stderr,
                "stdout_tail": stdout[-4000:],
            }
        else:
            try:
                trial = json.loads(stdout)
                trial["status"] = "completed"
                trial["campaign_order_index"] = index
                trial["campaign_trial_count"] = len(cases)
                trial["host_load_context"] = {"before": host_before, "after": host_after}
                trial["resource_monitor"] = monitor
                expected_contract = []
                if trial.get("execution", {}).get("status") != "completed":
                    expected_contract.append("machine execution did not complete")
                common = trial.get("execution", {}).get("result", {}).get("common", {})
                if common.get("frames") != args.frames:
                    expected_contract.append("machine did not reach the requested frame limit")
                if trial.get("evidence_fulfillment", {}).get("status") != "complete":
                    expected_contract.append("evidence fulfillment is incomplete")
                uses_python = mode in ("python_consumer", "python_consumer_and_rust_recorder")
                expected_sink_status = "complete" if uses_python else "not_requested"
                if trial.get("python_sink_delivery", {}).get("status") != expected_sink_status:
                    expected_contract.append("Python sink delivery status is unexpected")
                uses_recorder = mode in ("rust_recorder", "python_consumer_and_rust_recorder")
                if uses_recorder:
                    recorder_ok = trial.get("recorder_finalization", {}).get("status") == "finalized"
                    publication_ok = trial.get("publication", {}).get("status") == "published"
                    if not recorder_ok or not publication_ok:
                        expected_contract.append("recorder finalization/publication did not complete")
                elif trial.get("recorder_finalization", {}).get("status") != "not_requested":
                    expected_contract.append("recorder was unexpectedly requested")
                if expected_contract:
                    trial["status"] = "unexpected_outcome"
                    trial["outcome_errors"] = expected_contract
                own_rss = trial.get("memory", {}).get("peak_rss_bytes")
                if own_rss is not None and own_rss > args.max_worker_rss_mib * 1024 * 1024:
                    trial["status"] = "resource_ceiling_violation"
                    trial["resource_limit"] = {
                        "kind": "worker_reported_peak_rss_after_exit",
                        "limit_bytes": args.max_worker_rss_mib * 1024 * 1024,
                        "observed_bytes": own_rss,
                    }
            except json.JSONDecodeError as error:
                trial = {
                    "schema": "glassvm.paper_python_sink_trial",
                    "schema_version": "1.1.0",
                    "status": "invalid_output",
                    "trial": {
                        "machine_id": machine,
                        "mode": mode,
                        "repetition": repetition,
                        "frame_limit": args.frames,
                        "phase": args.trial_phase,
                    },
                    "error": str(error),
                    "stdout_tail": stdout[-4000:],
                    "stderr_tail": stderr[-4000:],
                    "host_load_context": {"before": host_before, "after": host_after},
                }
        trial["campaign_order_index"] = index
        trial["campaign_trial_count"] = len(cases)
        if recorder_temp is not None:
            if trial["status"] == "completed":
                shutil.rmtree(recorder_temp)
                if recorder_temp.exists():
                    raise RuntimeError(f"temporary recorder directory was not removed: {recorder_temp}")
            else:
                diagnostic = args.output_dir / "diagnostics" / Path(name).stem
                diagnostic.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(recorder_temp), diagnostic)
                trial["recorder_diagnostic_path"] = str(diagnostic.relative_to(args.output_dir))
        write_json_atomic(output, trial)
        if trial["status"] == "completed":
            trials.append(trial)
            campaign["completed_trials"] += 1
        campaign["attempted_trials"] += 1
        if trial["status"] != "completed":
            campaign["aborted_reason"] = f"{name}: {trial['status']}"
            write_json_atomic(args.output_dir / "campaign.json", campaign)
            print(f"Stopped at {index}/{len(cases)}: {campaign['aborted_reason']}", flush=True)
            return 1
        write_json_atomic(args.output_dir / "campaign.json", campaign)
        print(json.dumps({"index": index, "total": len(cases), "trial": name,
                          "seconds": round(time.perf_counter() - started, 3),
                          "status": trial["status"]}), flush=True)
    write_results(args, trials)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
