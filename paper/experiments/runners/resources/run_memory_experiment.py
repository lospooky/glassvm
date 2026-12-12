#!/usr/bin/env python3
"""Measure memory and evidence-volume scaling across isolated GlassVM runs."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if p.name == "experiments")))
import paths as _paths

import argparse
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from runners.observation.run_trial import machine_configuration

MACHINES = ("chip8", "pico8", "tic80")
MODES = ("disabled", "events_null", "normalizer_null", "retaining", "recorder")
DEFAULT_LENGTHS = (600, 6_000, 60_000, 600_000)
DEFAULT_REPETITIONS = {600: 3, 6_000: 3, 60_000: 3, 600_000: 1}


def load_manifest(paper_root: Path, machines_root: Path) -> dict[str, dict]:
    manifest = tomllib.loads((paper_root / "config/workloads.toml").read_text())
    result = {}
    for workload in manifest["workload"]:
        if workload["machine_id"] not in MACHINES:
            continue
        path = machines_root / workload["artifact_path"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != workload["artifact_sha256"]:
            raise ValueError(f"fixture hash mismatch for {path}: {digest}")
        result[workload["machine_id"]] = workload
    missing = set(MACHINES) - result.keys()
    if missing:
        raise ValueError(f"workload manifest missing machines: {sorted(missing)}")
    return result


def git_value(path: Path, *args: str) -> str | None:
    try:
        return subprocess.check_output(
            ["git", "-C", str(path), *args], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def git_source(path: Path) -> dict[str, object]:
    status = git_value(path, "status", "--porcelain", "--untracked-files=all")
    entries = status.splitlines() if status else []
    tracked_dirty = any(not line.startswith("??") for line in entries)
    untracked_entry_count = sum(line.startswith("??") for line in entries)
    return {
        "revision": git_value(path, "rev-parse", "HEAD"),
        "exact_tag": git_value(path, "describe", "--tags", "--exact-match"),
        "dirty": bool(entries),
        "tracked_dirty": tracked_dirty,
        "untracked_entry_count": untracked_entry_count,
    }


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def host_load_context() -> dict[str, object]:
    try:
        load_average = list(os.getloadavg())
    except (AttributeError, OSError):
        load_average = None
    try:
        allowed_cpus = sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        allowed_cpus = None
    return {
        "captured_utc": datetime.now(timezone.utc).isoformat(),
        "load_average_1_5_15": load_average,
        "allowed_cpu_ids": allowed_cpus,
    }


def locked_glassvm_crates(lock_path: Path) -> list[dict[str, str]]:
    lock = tomllib.loads(lock_path.read_text())
    return [
        {"name": package["name"], "version": package["version"], "source": package.get("source", "workspace")}
        for package in lock.get("package", [])
        if package["name"].startswith("glassvm_")
    ]


def write_json_atomic(path: Path, value: dict) -> None:
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w") as target:
        target.write(json.dumps(value, indent=2) + "\n")
        target.flush()
        os.fsync(target.fileno())
    temporary.replace(path)


def worker_peak_rss_bytes(pid: int) -> int | None:
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return None
    for line in status.splitlines():
        if line.startswith("VmHWM:"):
            value = line.split()[1]
            return int(value) * 1024
    return None


def directory_bytes(root: Path | None) -> int:
    if root is None or not root.exists():
        return 0
    total = 0
    for path in root.rglob("*"):
        try:
            if path.is_file():
                total += path.stat().st_size
        except FileNotFoundError:
            continue
    return total


def run_bounded_trial(
    command: list[str],
    *,
    max_worker_rss_bytes: int,
    max_wall_seconds: int,
    recorder_root: Path | None,
    max_recorder_storage_bytes: int,
    monitor_interval_seconds: float,
) -> tuple[subprocess.CompletedProcess, dict]:
    started = time.monotonic()
    process = subprocess.Popen(
        command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    peak_rss = 0
    peak_recorder_bytes = 0
    limit = None
    while process.poll() is None:
        observed_rss = worker_peak_rss_bytes(process.pid) or 0
        peak_rss = max(peak_rss, observed_rss)
        observed_recorder_bytes = directory_bytes(recorder_root)
        peak_recorder_bytes = max(peak_recorder_bytes, observed_recorder_bytes)
        elapsed = time.monotonic() - started
        if observed_rss > max_worker_rss_bytes:
            limit = {
                "kind": "worker_peak_rss",
                "limit_bytes": max_worker_rss_bytes,
                "observed_bytes": observed_rss,
            }
        elif recorder_root is not None and observed_recorder_bytes > max_recorder_storage_bytes:
            limit = {
                "kind": "temporary_recorder_storage",
                "limit_bytes": max_recorder_storage_bytes,
                "observed_bytes": observed_recorder_bytes,
            }
        elif elapsed > max_wall_seconds:
            limit = {
                "kind": "wall_time",
                "limit_seconds": max_wall_seconds,
                "observed_seconds": elapsed,
            }
        if limit is not None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            break
        time.sleep(monitor_interval_seconds)

    stdout, stderr = process.communicate()
    final_recorder_bytes = directory_bytes(recorder_root)
    peak_recorder_bytes = max(peak_recorder_bytes, final_recorder_bytes)
    elapsed = time.monotonic() - started
    monitoring = {
        "worker_peak_rss_bytes": peak_rss,
        "temporary_recorder_tree_bytes": peak_recorder_bytes,
        "process_wall_seconds": elapsed,
        "poll_interval_seconds": monitor_interval_seconds,
    }
    if limit is None:
        if peak_recorder_bytes > max_recorder_storage_bytes:
            limit = {
                "kind": "temporary_recorder_storage_exceeded_after_exit",
                "limit_bytes": max_recorder_storage_bytes,
                "observed_bytes": peak_recorder_bytes,
            }
        elif peak_rss > max_worker_rss_bytes:
            limit = {
                "kind": "worker_peak_rss_exceeded_after_exit",
                "limit_bytes": max_worker_rss_bytes,
                "observed_bytes": peak_rss,
            }
        elif elapsed > max_wall_seconds:
            limit = {
                "kind": "wall_time_exceeded_after_exit",
                "limit_seconds": max_wall_seconds,
                "observed_seconds": elapsed,
            }
    return (
        subprocess.CompletedProcess(command, process.returncode, stdout, stderr),
        {"monitoring": monitoring, "resource_limit": limit},
    )


def build_repetition_schedule(
    modes: tuple[str, ...],
    lengths: tuple[int, ...],
    repetitions: int | None,
    overrides: list[str],
) -> dict[str, dict[str, int]]:
    schedule = {
        mode: {
            str(length): repetitions or DEFAULT_REPETITIONS.get(length, 3)
            for length in lengths
        }
        for mode in modes
    }
    seen = set()
    for item in overrides:
        try:
            cell, count_text = item.split("=", 1)
            mode, frame_text = cell.split(":", 1)
            frame = int(frame_text)
            count = int(count_text)
        except ValueError as error:
            raise ValueError(
                "--mode-frame-repetitions must use MODE:FRAMES=COUNT"
            ) from error
        key = (mode, str(frame))
        if mode not in schedule or str(frame) not in schedule[mode]:
            raise ValueError(f"repetition override is outside the selected matrix: {item}")
        if key in seen or count < 1:
            raise ValueError(f"duplicate or non-positive repetition override: {item}")
        seen.add(key)
        schedule[mode][str(frame)] = count
    return schedule


def build_trial_binary(conformance_root: Path) -> Path:
    completed = subprocess.run(
        [
            "cargo",
            "build",
            "--release",
            "--locked",
            "--example",
            "paper_memory_trial",
            "--message-format=json",
        ],
        cwd=conformance_root,
        text=True,
        capture_output=True,
        check=False,
    )
    artifacts = []
    diagnostics = []
    for line in completed.stdout.splitlines():
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if message.get("reason") == "compiler-message":
            rendered = message.get("message", {}).get("rendered")
            if rendered:
                diagnostics.append(rendered)
        if message.get("reason") != "compiler-artifact":
            continue
        target = message.get("target", {})
        executable = message.get("executable")
        if (
            target.get("name") == "paper_memory_trial"
            and "example" in target.get("kind", [])
            and executable
        ):
            artifacts.append(Path(executable).resolve())

    if completed.returncode != 0:
        if completed.stderr:
            sys.stderr.write(completed.stderr)
        for diagnostic in diagnostics:
            sys.stderr.write(diagnostic)
        raise RuntimeError(
            f"Cargo failed to build paper_memory_trial (exit {completed.returncode})"
        )
    artifacts = list(dict.fromkeys(artifacts))
    if len(artifacts) != 1:
        raise RuntimeError(
            "Cargo did not report exactly one paper_memory_trial executable "
            f"(found {len(artifacts)})"
        )
    binary = artifacts[0]
    if not binary.is_file():
        raise FileNotFoundError(f"Cargo-reported trial executable does not exist: {binary}")
    return binary


def typed_request_value(mode: str, workload: dict) -> tuple[list[object], str]:
    event_kinds = [
        {"extension": value.removeprefix("extension:")}
        if value.startswith("extension:")
        else value
        for value in workload["normalized_event_kinds"]
    ]
    capability = workload["capability"]
    if mode in ("disabled", "events_null"):
        event_kinds = [] if mode == "disabled" else event_kinds
    return event_kinds, capability


def trial_command(
    binary: Path,
    machines_root: Path,
    workload: dict,
    mode: str,
    frame_limit: int,
    repetition: int,
    recorder_path: Path | None,
) -> list[str]:
    config = machine_configuration(workload["machine_id"], workload["configuration"])
    event_kinds, capability = typed_request_value(mode, workload)
    command = [
        str(binary),
        "--machine", workload["machine_id"],
        "--mode", mode,
        "--frame-limit", str(frame_limit),
        "--repetition", str(repetition),
        "--artifact", str(machines_root / workload["artifact_path"]),
        "--configuration-json", json.dumps(config, separators=(",", ":")),
        "--event-kinds-json", json.dumps(event_kinds, separators=(",", ":")),
        "--capability", capability,
    ]
    if recorder_path is not None:
        command.extend(("--output-path", str(recorder_path)))
    return command


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paper-root", type=Path, default=_paths.EXPERIMENTS)
    parser.add_argument("--machines-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--frames", type=int, nargs="+")
    parser.add_argument("--repetitions", type=int)
    parser.add_argument(
        "--mode-frame-repetitions",
        action="append",
        default=[],
        metavar="MODE:FRAMES=COUNT",
    )
    parser.add_argument("--machine", choices=MACHINES, action="append")
    parser.add_argument("--mode", choices=MODES, action="append")
    parser.add_argument("--seed", type=int, default=20261009)
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--require-clean", action="store_true")
    parser.add_argument("--require-tracked-clean", action="store_true")
    parser.add_argument("--expected-glassvm-revision")
    parser.add_argument("--expected-machines-revision")
    parser.add_argument("--max-worker-rss-mib", type=int, default=1024)
    parser.add_argument("--max-trial-seconds", type=int, default=600)
    parser.add_argument("--max-recorder-storage-mib", type=int, default=1024)
    parser.add_argument("--monitor-interval-ms", type=int, default=50)
    args = parser.parse_args()
    if args.repetitions is not None and args.repetitions < 1:
        raise ValueError("--repetitions must be positive")
    if min(
        args.max_worker_rss_mib,
        args.max_trial_seconds,
        args.max_recorder_storage_mib,
        args.monitor_interval_ms,
    ) < 1:
        raise ValueError("resource limits and monitoring interval must be positive")

    paper_root = args.paper_root.resolve()
    machines_root = args.machines_root.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    conformance_root = machines_root / "conformance"
    glassvm_root = paper_root.parents[1]
    glassvm_source = git_source(glassvm_root)
    machines_source = git_source(machines_root)
    if args.require_clean:
        if args.skip_build:
            raise ValueError("--require-clean requires building the trial binary in this invocation")
        if not args.expected_glassvm_revision or not args.expected_machines_revision:
            raise ValueError(
                "--require-clean requires --expected-glassvm-revision and "
                "--expected-machines-revision"
            )
        if glassvm_source["dirty"] or machines_source["dirty"]:
            raise ValueError("--require-clean needs clean GlassVM and glassvm-machines checkouts")
        for name, source, expected, root in (
            ("GlassVM", glassvm_source, args.expected_glassvm_revision, glassvm_root),
            ("glassvm-machines", machines_source, args.expected_machines_revision, machines_root),
        ):
            expected_revision = git_value(root, "rev-parse", f"{expected}^{{commit}}")
            if not expected_revision or expected_revision != source["revision"]:
                raise ValueError(
                    f"{name} HEAD {source['revision']} does not match expected revision {expected}"
                )
        for label, output in (("GlassVM", glassvm_root), ("glassvm-machines", machines_root)):
            try:
                output_dir.relative_to(output)
            except ValueError:
                continue
            raise ValueError(
                f"--require-clean output directory must be outside the {label} checkout"
            )
    if args.require_tracked_clean:
        if args.require_clean:
            raise ValueError("choose either --require-clean or --require-tracked-clean")
        if args.skip_build:
            raise ValueError("--require-tracked-clean requires building the trial binary in this invocation")
        if not args.expected_glassvm_revision or not args.expected_machines_revision:
            raise ValueError(
                "--require-tracked-clean requires --expected-glassvm-revision and "
                "--expected-machines-revision"
            )
        for name, source, expected, root in (
            ("GlassVM", glassvm_source, args.expected_glassvm_revision, glassvm_root),
            ("glassvm-machines", machines_source, args.expected_machines_revision, machines_root),
        ):
            expected_revision = git_value(root, "rev-parse", f"{expected}^{{commit}}")
            if not expected_revision or expected_revision != source["revision"]:
                raise ValueError(
                    f"{name} HEAD {source['revision']} does not match expected revision {expected}"
                )
            if source["tracked_dirty"]:
                raise ValueError(f"{name} has tracked modifications")
        for label, output in (("GlassVM", glassvm_root), ("glassvm-machines", machines_root)):
            try:
                output_dir.relative_to(output)
            except ValueError:
                continue
            raise ValueError(
                f"--require-tracked-clean output directory must be outside the {label} checkout"
            )
    if args.skip_build:
        if args.binary is None:
            raise ValueError("--skip-build requires an explicit --binary path")
        binary = args.binary.resolve()
    else:
        if args.binary is not None:
            raise ValueError("--binary may only be used together with --skip-build")
        binary = build_trial_binary(conformance_root)
    if not binary.is_file():
        raise FileNotFoundError(f"trial binary does not exist: {binary}")

    if args.require_clean:
        # Building may create ignored files, but must not change tracked or untracked source.
        if git_source(glassvm_root)["dirty"] or git_source(machines_root)["dirty"]:
            raise ValueError("a checkout became dirty while building the trial binary")
    if args.require_tracked_clean:
        if git_source(glassvm_root)["tracked_dirty"] or git_source(machines_root)["tracked_dirty"]:
            raise ValueError("a checkout gained tracked modifications while building the trial binary")

    workloads = load_manifest(paper_root, machines_root)
    lengths = tuple(args.frames or DEFAULT_LENGTHS)
    machines = tuple(args.machine or MACHINES)
    modes = tuple(args.mode or MODES)
    if any(length < 1 for length in lengths):
        raise ValueError("frame limits must be positive")
    if len(set(lengths)) != len(lengths) or len(set(machines)) != len(machines) or len(set(modes)) != len(modes):
        raise ValueError("selected machines, modes, and frame limits must not contain duplicates")
    repetitions_by_mode = build_repetition_schedule(
        modes, lengths, args.repetitions, args.mode_frame_repetitions
    )
    jobs = []
    for machine in machines:
        for mode in modes:
            for frames in lengths:
                repetitions = repetitions_by_mode[mode][str(frames)]
                for repetition in range(1, repetitions + 1):
                    jobs.append((machine, mode, frames, repetition))
    random.Random(args.seed).shuffle(jobs)

    metadata_path = output_dir / "experiment.json"
    prior_metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
    if not metadata_path.exists() and any(output_dir.glob("*__*.json")):
        raise ValueError(
            "output directory has trial files but no experiment manifest; "
            "use a fresh output directory"
        )
    cargo_lock_path = machines_root / "Cargo.lock"
    metadata = {
        "schema": "glassvm.paper_memory_experiment",
        "schema_version": "1.1.0",
        "started_utc": prior_metadata.get("started_utc", datetime.now(timezone.utc).isoformat()),
        "machines": machines,
        "modes": modes,
        "frame_limits": lengths,
        "repetitions": repetitions_by_mode,
        "planned_trials": len(jobs),
        "randomized_job_order_seed": args.seed,
        "realized_job_order": [
            {
                "order_index": index,
                "machine_id": machine,
                "mode": mode,
                "frame_limit": frames,
                "repetition": repetition,
            }
            for index, (machine, mode, frames, repetition) in enumerate(jobs, start=1)
        ],
        "trial_policy": {
            "warmups": 0,
            "workers_at_a_time": 1,
            "cpu_affinity": "inherit scheduler affinity; do not pin",
            "background_load": "capture host load average and allowed CPUs before and after each trial; do not exclude trials by a load threshold",
            "recorder_cleanup": "remove each per-trial temporary tree after recording its final metrics",
            "campaign_order": "randomized jobs identified by campaign_order_index in each trial record",
        },
        "source": {
            "glassvm": glassvm_source,
            "machines": machines_source,
            "rustc": subprocess.check_output(["rustc", "--version"], text=True).strip(),
            "cargo": subprocess.check_output(["cargo", "--version"], text=True).strip(),
            "machines_cargo_lock_sha256": file_sha256(machines_root / "Cargo.lock"),
            "locked_glassvm_crates": locked_glassvm_crates(cargo_lock_path),
            "trial_binary_sha256": file_sha256(binary),
            "trial_binary_origin": (
                "explicit_binary" if args.skip_build else "cargo_compiler_artifact"
            ),
            "host_system": platform.platform(),
            "host_machine": platform.machine(),
            "host_processor": platform.processor(),
            "python": sys.version,
        },
        "workloads": {
            machine: {
                "artifact_path": workload["artifact_path"],
                "artifact_sha256": workload["artifact_sha256"],
                "configuration": workload["configuration"],
                "input_schedule": "empty",
                "normalized_event_kinds": workload["normalized_event_kinds"],
                "capability": workload["capability"],
            }
            for machine, workload in workloads.items()
        },
        "recorder_limits": {
            "max_block_logical_bytes": 1_048_576,
            "max_segment_records": 256,
            "max_segment_logical_bytes": 2_097_152,
            "max_buffered_bytes_per_channel": 1_048_576,
        },
        "resource_limits": {
            "max_worker_rss_bytes": args.max_worker_rss_mib * 1024 * 1024,
            "max_trial_wall_seconds": args.max_trial_seconds,
            "max_temporary_recorder_tree_bytes": args.max_recorder_storage_mib * 1024 * 1024,
            "monitor_interval_ms": args.monitor_interval_ms,
            "recorder_storage_measurement": "sum of regular-file sizes under the trial temporary directory",
            "trial_concurrency": 1,
        },
    }
    immutable_keys = (
        "schema",
        "schema_version",
        "machines",
        "modes",
        "frame_limits",
        "repetitions",
        "planned_trials",
        "realized_job_order",
        "trial_policy",
        "resource_limits",
        "randomized_job_order_seed",
        "source",
        "workloads",
        "recorder_limits",
    )
    if prior_metadata:
        mismatches = [
            key for key in immutable_keys if prior_metadata.get(key) != metadata.get(key)
        ]
        if mismatches:
            raise ValueError(
                "existing output belongs to a different source or trial matrix; "
                f"use a fresh output directory (mismatches: {', '.join(mismatches)})"
            )
    if prior_metadata:
        metadata["started_utc"] = prior_metadata.get(
            "started_utc", metadata["started_utc"]
        )
        metadata["resumed_utc"] = datetime.now(timezone.utc).isoformat()

    expected_paths = {
        output_dir / f"{machine}__{mode}__{frames}__r{repetition}.json"
        for machine, mode, frames, repetition in jobs
    }
    stale_paths = {
        path
        for path in output_dir.glob("*__*.json")
        if path.name != "experiment.json" and path not in expected_paths
    }
    if stale_paths:
        raise ValueError(
            "output directory contains trial files outside this matrix; use a fresh "
            f"output directory: {', '.join(sorted(path.name for path in stale_paths))}"
        )
    write_json_atomic(metadata_path, metadata)

    def update_progress(finished: bool = False) -> None:
        statuses = {
            path.name: json.loads(path.read_text()).get("status")
            for path in expected_paths
            if path.exists()
        }
        metadata["attempted_trials"] = len(statuses)
        metadata["completed_trials"] = sum(status == "completed" for status in statuses.values())
        metadata["resource_limited_trials"] = sum(
            status == "resource_limited" for status in statuses.values()
        )
        metadata["failed_trials"] = sum(
            status not in ("completed", "resource_limited") for status in statuses.values()
        )
        metadata["not_started_trials"] = len(expected_paths) - len(statuses)
        if finished:
            metadata["finished_utc"] = datetime.now(timezone.utc).isoformat()
        write_json_atomic(metadata_path, metadata)

    abort_reason = None
    max_worker_rss_bytes = args.max_worker_rss_mib * 1024 * 1024
    max_recorder_storage_bytes = args.max_recorder_storage_mib * 1024 * 1024
    for index, (machine, mode, frames, repetition) in enumerate(jobs, start=1):
        result_path = output_dir / f"{machine}__{mode}__{frames}__r{repetition}.json"
        if result_path.exists():
            previous = json.loads(result_path.read_text())
            previous_trial = previous.get("trial", {})
            expected_trial = {
                "machine_id": machine,
                "mode": mode,
                "frame_limit": frames,
                "repetition": repetition,
            }
            actual_trial = {key: previous_trial.get(key) for key in expected_trial}
            if actual_trial != expected_trial:
                raise ValueError(f"trial file identity mismatch: {result_path.name}")
            if previous.get("status") in ("completed", "resource_limited"):
                if previous.get("campaign_order_index") != index:
                    raise ValueError(f"trial order mismatch: {result_path.name}")
                continue
            raise ValueError(
                f"prior unexpected outcome is preserved at {result_path}; use a fresh output directory after resolving it"
            )
        run_dir = None
        try:
            host_before = host_load_context()
            if mode == "recorder":
                run_dir = tempfile.TemporaryDirectory(prefix="glassvm-paper-memory-")
                recorder_path = Path(run_dir.name) / "published-run"
            else:
                recorder_path = None
            command = trial_command(
                binary, machines_root, workloads[machine], mode, frames, repetition, recorder_path
            )
            completed, monitor = run_bounded_trial(
                command,
                max_worker_rss_bytes=max_worker_rss_bytes,
                max_wall_seconds=args.max_trial_seconds,
                recorder_root=Path(run_dir.name) if run_dir is not None else None,
                max_recorder_storage_bytes=max_recorder_storage_bytes,
                monitor_interval_seconds=args.monitor_interval_ms / 1000,
            )
            wall_seconds = monitor["monitoring"]["process_wall_seconds"]
            if monitor["resource_limit"] is not None:
                resource_limit = monitor["resource_limit"]
                is_post_exit_violation = resource_limit["kind"].endswith("_after_exit")
                result = {
                    "status": (
                        "resource_ceiling_violation"
                        if is_post_exit_violation
                        else "resource_limited"
                    ),
                    "trial": {
                        "machine_id": machine,
                        "mode": mode,
                        "frame_limit": frames,
                        "repetition": repetition,
                    },
                    "measurement": {"process_wall_seconds": wall_seconds},
                    "resource_monitor": monitor["monitoring"],
                    "resource_limit": resource_limit,
                    "exit_code": completed.returncode,
                    "stderr_tail": completed.stderr[-4000:],
                    "stdout_tail": completed.stdout[-4000:],
                    "campaign_order_index": index,
                    "campaign_trial_count": len(jobs),
                }
                if is_post_exit_violation and completed.returncode == 0:
                    try:
                        result["completed_result"] = json.loads(completed.stdout)
                    except json.JSONDecodeError:
                        pass
            elif completed.returncode == 0:
                try:
                    result = json.loads(completed.stdout)
                    result["measurement"] = {"process_wall_seconds": wall_seconds}
                    result["resource_monitor"] = monitor["monitoring"]
                    result["status"] = "completed"
                    result["campaign_order_index"] = index
                    result["campaign_trial_count"] = len(jobs)
                    reported_peak_rss = result.get("memory", {}).get("peak_rss_bytes")
                    if reported_peak_rss is not None and reported_peak_rss > max_worker_rss_bytes:
                        result = {
                            "status": "resource_ceiling_violation",
                            "trial": result.get("trial"),
                            "campaign_order_index": index,
                            "campaign_trial_count": len(jobs),
                            "resource_limit": {
                                "kind": "worker_peak_rss_exceeded_after_completion",
                                "limit_bytes": max_worker_rss_bytes,
                                "observed_bytes": reported_peak_rss,
                            },
                            "completed_result": result,
                            "resource_monitor": monitor["monitoring"],
                        }
                except json.JSONDecodeError as error:
                    result = {
                        "status": "invalid_output",
                        "error": str(error),
                        "stdout": completed.stdout[-4000:],
                        "trial": {
                            "machine_id": machine,
                            "mode": mode,
                            "frame_limit": frames,
                            "repetition": repetition,
                        },
                        "campaign_order_index": index,
                        "campaign_trial_count": len(jobs),
                    }
            else:
                result = {
                    "status": "failed",
                    "exit_code": completed.returncode,
                    "stderr": completed.stderr,
                    "stdout": completed.stdout,
                    "measurement": {"process_wall_seconds": wall_seconds},
                    "trial": {"machine_id": machine, "mode": mode, "frame_limit": frames, "repetition": repetition},
                    "campaign_order_index": index,
                    "campaign_trial_count": len(jobs),
                }
            result["host_load_context"] = {
                "before": host_before,
                "after": host_load_context(),
            }
            write_json_atomic(result_path, result)
            update_progress()
            print(f"[{index}/{len(jobs)}] {machine} {mode} {frames} r{repetition}: {result['status']} ({wall_seconds:.2f}s)", flush=True)
            if result["status"] in ("failed", "invalid_output", "resource_ceiling_violation"):
                abort_reason = f"unexpected trial outcome in {result_path.name}: {result['status']}"
                break
        finally:
            if run_dir is not None:
                temporary_root = Path(run_dir.name)
                run_dir.cleanup()
                if temporary_root.exists():
                    raise RuntimeError(f"temporary recorder directory was not removed: {temporary_root}")

    metadata["aborted_on_unexpected_trial"] = abort_reason
    update_progress(finished=True)
    return 1 if metadata["failed_trials"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
