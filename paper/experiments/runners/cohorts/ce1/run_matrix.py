#!/usr/bin/env python3
"""Run the approved 54-trial CE1 P3/P4 matrix in fresh Python processes."""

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
import re
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = "glassvm.paper.ce1_p3_p4_matrix"
SCHEMA_VERSION = "1.0.0"
MACHINES = ("chip8", "pico8", "tic80")
POLICIES = ("P3", "P4")
ORDER_SEED = 20261108
FRAME_LIMIT = 600
REPETITIONS = 3
MAX_TRIAL_SECONDS = 600
MAX_PEAK_RSS_BYTES = 268_435_456
POLL_INTERVAL_SECONDS = 0.1
OBSERVATION_SCHEMA = {"major": 2, "minor": 1, "patch": 0}
SCHEDULE_SCHEMA = {
    "id": "glassvm.input_schedule",
    "version": {"major": 1, "minor": 0, "patch": 0},
}
CONFIG_SCHEMA = {
    "chip8": ("chip8.machine_configuration", 2),
    "pico8": ("pico8.machine_configuration", 1),
    "tic80": ("tic80.machine_configuration", 1),
}
PY312_LINUX_WHEELS = {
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
PACKAGE_BUILD_SOURCE_REVISIONS = {
    "glassvm": "b7a95c2019e82eee2508b83128a789b50fa097b2",
    "glassvm-machines": "c10b5359a28fc9966e1c24469b27570da06c77fe",
}

HERE = Path(__file__).resolve()
PAPER_ROOT = _paths.EXPERIMENTS
GLASSVM_ROOT = PAPER_ROOT.parents[1]
MACHINES_ROOT = GLASSVM_ROOT.parent / "glassvm-machines"


def canonical_event_kind(value: object) -> str:
    if isinstance(value, str) and value:
        return value
    if (
        isinstance(value, dict)
        and set(value) == {"extension"}
        and isinstance(value["extension"], str)
        and value["extension"]
    ):
        return f"extension:{value['extension']}"
    raise ValueError(f"invalid normalized event kind: {value!r}")


def typed_value(value: object) -> dict[str, object]:
    if value is None:
        return {"Null": None}
    if isinstance(value, bool):
        return {"Bool": value}
    if isinstance(value, int):
        return {"Unsigned": value} if value >= 0 else {"Signed": value}
    if isinstance(value, float):
        return {"Float": value}
    if isinstance(value, str):
        return {"Text": value}
    if isinstance(value, list):
        return {"Array": [typed_value(item) for item in value]}
    if isinstance(value, dict):
        return {"Map": {key: typed_value(item) for key, item in value.items()}}
    raise TypeError(f"unsupported configuration value: {type(value).__name__}")


def workload_id(workload: dict[str, Any]) -> str:
    explicit = workload.get("rom_id")
    if explicit:
        return str(explicit)
    title = str(workload["title"]).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", title).strip("-")
    return slug or hashlib.sha256(title.encode("utf-8")).hexdigest()[:12]


def load_workload(machine: str, machines_root: Path, workload_index: int) -> dict[str, Any]:
    manifest_path = {
        "chip8": machines_root / "chip8/fixtures/paper/cohort.toml",
        "pico8": machines_root / "pico8/fixtures/paper/ce1/cohort.toml",
        "tic80": machines_root / "tic80/fixtures/paper/ce1/cohort.toml",
    }[machine]
    manifest = tomllib.loads(manifest_path.read_text())
    workloads = manifest["workload"]
    if len(workloads) != 3:
        raise ValueError(f"expected exactly three frozen CE1 workloads for {machine}, got {len(workloads)}")
    if workload_index < 0 or workload_index >= len(workloads):
        raise IndexError(f"workload index out of range for {machine}: {workload_index}")
    workload = workloads[workload_index]
    artifact_path = machines_root / machine / "fixtures" / workload["artifact_path"]
    # CHIP-8's artifact_path is already relative to its fixtures directory;
    # the Lua bundle manifests use that same convention.
    artifact = artifact_path.read_bytes()
    digest = hashlib.sha256(artifact).hexdigest()
    if digest != workload["sha256"]:
        raise ValueError(f"fixture digest mismatch for {artifact_path}: {digest}")
    return {
        "machine_id": machine,
        "title": workload["title"],
        "workload_id": workload_id(workload),
        "workload_index": workload_index,
        "artifact_path": str(artifact_path),
        "artifact": artifact,
        "artifact_sha256": digest,
        "configuration_values": manifest["configuration"],
        "selected_event_kinds": manifest["selected_normalized_event_kinds"],
        "cohort_id": manifest["cohort_id"],
        "manifest_path": str(manifest_path),
    }


def configuration(machine: str, values: dict[str, object]) -> dict[str, object]:
    schema_id, major = CONFIG_SCHEMA[machine]
    return {
        "schema": {"id": schema_id, "version": {"major": major, "minor": 0, "patch": 0}},
        "value": {"Map": {key: typed_value(value) for key, value in values.items()}},
    }


def observation_request(policy: str, selected_kinds: list[str]) -> dict[str, object]:
    events: object = "all"
    if policy == "P4":
        events = {
            "kinds": [
                {"extension": item.removeprefix("extension:")}
                if item.startswith("extension:")
                else item
                for item in selected_kinds
            ]
        }
    return {
        "schema_version": OBSERVATION_SCHEMA,
        "guarantee": "summary",
        "normalized_events": {
            "events": events,
            "access_detail": "none",
            "state_diffs": False,
        },
        "capabilities": [],
        "native_evidence": {"enabled": False, "all": False, "kinds": []},
        "frames": {"capture": "hashes"},
        "snapshots": {"capture": "none"},
        "input_value_evidence": {"enabled": False},
        "budgets": {},
        "overflow": "fail",
    }


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class FilteringConsumer:
    """Bounded online event filter and frame-fingerprint reducer."""

    def __init__(self, selected_kinds: list[str]) -> None:
        self.selected_kinds = tuple(sorted(set(selected_kinds)))
        self.selected_set = set(self.selected_kinds)
        self.event_counts = {kind: 0 for kind in self.selected_kinds}
        self.events_received = 0
        self.events_selected = 0
        self.events_filtered = 0
        self.frame_count = 0
        self.frame_changes = 0
        self.frame_repeats = 0
        self.previous_fingerprint: bytes | None = None
        self.receipt: dict[str, Any] | None = None
        self.prepared_run_identity_fingerprint: str | None = None
        self.prepared_observation_identity: str | None = None
        self.callback_seconds = 0.0

    def emit_batch(self, emissions: list[dict[str, Any]]) -> None:
        started = time.perf_counter()
        for emission in emissions:
            kind = emission.get("kind")
            record = emission.get("record")
            if kind == "run_started":
                if not isinstance(record, dict):
                    raise ValueError("RunStarted record is malformed")
                identity = record.get("prepared_run_identity")
                canonical_bytes = identity.get("canonical_bytes") if isinstance(identity, dict) else None
                if not isinstance(canonical_bytes, list) or not canonical_bytes:
                    raise ValueError("RunStarted omitted canonical PreparedRunIdentity bytes")
                self.prepared_run_identity_fingerprint = hashlib.sha256(
                    bytes(canonical_bytes)
                ).hexdigest()
                observation_identity = record.get("prepared_observation_id")
                if observation_identity is None:
                    raise ValueError("RunStarted omitted PreparedObservationIdentity")
                self.prepared_observation_identity = canonical_json(observation_identity)
            elif kind == "event":
                if not isinstance(record, dict):
                    raise ValueError("normalized event record is malformed")
                self.events_received += 1
                event_kind = canonical_event_kind(record.get("kind"))
                if event_kind in self.selected_set:
                    self.events_selected += 1
                    self.event_counts[event_kind] += 1
                else:
                    self.events_filtered += 1
            elif kind == "frame":
                if not isinstance(record, dict):
                    raise ValueError("frame record is malformed")
                evidence = record.get("evidence")
                fingerprint = evidence.get("fingerprint") if isinstance(evidence, dict) else None
                fingerprint_bytes = fingerprint.get("bytes") if isinstance(fingerprint, dict) else None
                if not isinstance(fingerprint_bytes, list):
                    raise ValueError("expected a typed fingerprint-only FrameArtifact")
                digest = bytes(fingerprint_bytes)
                if len(digest) != 32:
                    raise ValueError(f"expected 32-byte fingerprint, got {len(digest)}")
                if self.previous_fingerprint is not None:
                    if digest == self.previous_fingerprint:
                        self.frame_repeats += 1
                    else:
                        self.frame_changes += 1
                self.previous_fingerprint = digest
                self.frame_count += 1
            elif kind == "evidence_receipt":
                if not isinstance(record, dict):
                    raise ValueError("EvidenceReceipt record is malformed")
                self.receipt = record
            elif kind in ("run_finished",):
                pass
            else:
                raise ValueError(f"unexpected emission kind: {kind!r}")
        self.callback_seconds += time.perf_counter() - started

    def record_capability_outputs(self, outputs: list[dict[str, Any]]) -> None:
        if outputs:
            raise ValueError("capability outputs were not requested")

    def record_capability_receipts(self, receipts: list[dict[str, Any]]) -> None:
        if receipts:
            raise ValueError("capability receipts were not requested")

    def compact_receipt(self) -> dict[str, Any]:
        if self.receipt is None:
            raise ValueError("Python consumer did not receive EvidenceReceipt")
        channels = {}
        for channel in self.receipt.get("channels", []):
            name = channel.get("channel")
            if name in {"normalized_events", "frames"}:
                channels[name] = {
                    key: channel.get(key)
                    for key in ("requested", "status", "item_count", "logical_bytes")
                }
        return {
            "status": self.receipt.get("status"),
            "fulfilled_guarantee": self.receipt.get("fulfilled_guarantee"),
            "channels": channels,
        }

    def comparison_summary(self) -> dict[str, Any]:
        return {
            "selected_event_counts": self.event_counts,
            "frame_count": self.frame_count,
            "frame_changes": self.frame_changes,
            "frame_repeats": self.frame_repeats,
        }


def read_vm_hwm_bytes() -> int:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmHWM:"):
            fields = line.split()
            if len(fields) < 2 or fields[-1] != "kB":
                raise ValueError(f"unexpected VmHWM format: {line}")
            return int(fields[1]) * 1024
    raise RuntimeError("/proc/self/status does not contain VmHWM")


def package_version(name: str) -> str:
    return importlib.metadata.version(name)


def run_worker(args: argparse.Namespace) -> dict[str, Any]:
    workload = load_workload(args.machine, args.machines_root, args.workload_index)
    obs = observation_request(args.policy, workload["selected_event_kinds"])
    config = configuration(args.machine, workload["configuration_values"])
    schedule = {"schema": SCHEDULE_SCHEMA, "entries": []}
    controls = {"frame_limit": FRAME_LIMIT, "step_limit": None, "bundle_limits": []}
    consumer = FilteringConsumer(workload["selected_event_kinds"])
    started = time.perf_counter()

    import glassvm

    runtime = glassvm.Runtime.discover()
    providers = json.loads(runtime.bundles())
    provider = next((item for item in providers if item.get("machine_id") == args.machine), None)
    if provider is None:
        raise RuntimeError(f"no installed provider for {args.machine}")
    prepared = runtime.prepare(
        args.machine,
        workload["artifact"],
        configuration=config,
        input_schedule=schedule,
        execution_controls=controls,
        observation=obs,
    )
    result = prepared.execute(sinks=[consumer], file_recorder=None)
    # Sample worker high-water immediately after execution, before result rows
    # or any expanded identity objects are built.
    peak_rss_bytes = read_vm_hwm_bytes()
    if not isinstance(result, dict):
        raise TypeError("PreparedRun.execute did not return a structured mapping")
    expected = {
        "machine_execution": "completed",
        "evidence_fulfillment": "complete",
        "python_sink_delivery": "complete",
        "recorder_finalization": "not_requested",
        "publication": "not_requested",
    }
    observed = {
        "machine_execution": result.get("machine_execution", {}).get("status"),
        "evidence_fulfillment": result.get("evidence_fulfillment", {}).get("status"),
        "python_sink_delivery": result.get("python_sink_delivery", {}).get("status"),
        "recorder_finalization": result.get("recorder_finalization", {}).get("status"),
        "publication": result.get("publication", {}).get("status"),
    }
    if observed != expected:
        raise RuntimeError(f"unexpected outcome tuple: {observed}")
    if result.get("published_run") is not None:
        raise RuntimeError("published-run reference exists although recorder was not requested")
    receipt = consumer.compact_receipt()
    if receipt["status"] != "complete":
        raise RuntimeError(f"consumer received a non-complete EvidenceReceipt: {receipt}")
    for name in ("normalized_events", "frames"):
        channel = receipt["channels"].get(name)
        if not channel or not channel["requested"] or channel["status"] != "complete":
            raise RuntimeError(f"requested {name} channel is not complete: {channel}")
    if consumer.frame_count != FRAME_LIMIT:
        raise RuntimeError(f"expected {FRAME_LIMIT} frame artifacts, got {consumer.frame_count}")
    if not consumer.prepared_run_identity_fingerprint:
        raise RuntimeError("RunStarted did not yield a PreparedRunIdentity fingerprint")
    if consumer.prepared_observation_identity is None:
        raise RuntimeError("RunStarted did not yield PreparedObservationIdentity")
    machine_result = result["machine_execution"].get("result")
    if not isinstance(machine_result, dict):
        raise RuntimeError("completed machine execution omitted its result")
    delivery = result["python_sink_delivery"]
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "trial": {
            "machine_id": args.machine,
            "policy": args.policy,
            "workload_id": workload["workload_id"],
            "workload_index": args.workload_index,
            "repetition": args.repetition,
            "workload_title": workload["title"],
            "cohort_id": workload["cohort_id"],
            "frame_limit": FRAME_LIMIT,
            "input_schedule": "empty",
            "artifact_sha256": workload["artifact_sha256"],
        },
        "source": {
            "glassvm_revision": subprocess.run(
                ["git", "-C", str(GLASSVM_ROOT), "rev-parse", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip(),
            "glassvm_dirty": bool(subprocess.run(
                ["git", "-C", str(GLASSVM_ROOT), "status", "--porcelain"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()),
            "machines_revision": subprocess.run(
                ["git", "-C", str(args.machines_root), "rev-parse", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip(),
            "machines_dirty": bool(subprocess.run(
                ["git", "-C", str(args.machines_root), "status", "--porcelain"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()),
            "provider_metadata": provider,
            "packages": {
                "glassvm": package_version("glassvm"),
                f"glassvm-{args.machine}": package_version(f"glassvm-{args.machine}"),
            },
            "pypi_wheels": {
                "glassvm": PY312_LINUX_WHEELS["glassvm"],
                f"glassvm-{args.machine}": PY312_LINUX_WHEELS[f"glassvm-{args.machine}"],
            },
            "python": sys.version,
            "python_implementation": platform.python_implementation(),
        },
        "request": {"configuration": config, "observation": obs, "controls": controls},
        "identity": {
            "prepared_run_identity_sha256": consumer.prepared_run_identity_fingerprint,
            "prepared_observation_identity": json.loads(consumer.prepared_observation_identity),
        },
        "outcomes": observed,
        "machine_execution_result": machine_result,
        "evidence_receipt": receipt,
        "python_consumer": {
            "events_received": consumer.events_received,
            "events_selected": consumer.events_selected,
            "events_filtered": consumer.events_filtered,
            "comparison_summary": consumer.comparison_summary(),
            "comparison_summary_json_bytes": len(canonical_json(consumer.comparison_summary()).encode("utf-8")),
            "callback_seconds": consumer.callback_seconds,
        },
        "python_sink_delivery": delivery,
        "measurement": {
            "worker_peak_rss_bytes": peak_rss_bytes,
            "worker_lifecycle_seconds": time.perf_counter() - started,
        },
    }


def paired_order(machines_root: Path) -> list[dict[str, Any]]:
    rng = random.Random(ORDER_SEED)
    cases: list[dict[str, Any]] = []
    order_index = 0
    for machine in MACHINES:
        manifest_path = {
            "chip8": machines_root / "chip8/fixtures/paper/cohort.toml",
            "pico8": machines_root / "pico8/fixtures/paper/ce1/cohort.toml",
            "tic80": machines_root / "tic80/fixtures/paper/ce1/cohort.toml",
        }[machine]
        manifest = tomllib.loads(manifest_path.read_text())
        workloads = manifest["workload"]
        if len(workloads) != 3:
            raise ValueError(f"expected exactly three frozen CE1 workloads for {machine}")
        for workload_index, workload in enumerate(workloads):
            for repetition in range(1, REPETITIONS + 1):
                policy_order = list(POLICIES)
                rng.shuffle(policy_order)
                for policy in policy_order:
                    order_index += 1
                    cases.append({
                        "order_index": order_index,
                        "machine_id": machine,
                        "workload_id": workload_id(workload),
                        "workload_index": workload_index,
                        "repetition": repetition,
                        "policy": policy,
                    })
    return cases


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def read_process_vm_hwm_bytes(pid: int) -> int | None:
    try:
        lines = Path(f"/proc/{pid}/status").read_text().splitlines()
    except FileNotFoundError:
        return None
    for line in lines:
        if line.startswith("VmHWM:"):
            fields = line.split()
            if len(fields) < 2 or fields[-1] != "kB":
                raise ValueError(f"unexpected process VmHWM format: {line}")
            return int(fields[1]) * 1024
    return None


def run_monitored_worker(command: list[str], env: dict[str, str]) -> dict[str, Any]:
    started = time.perf_counter()
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    peak_seen: int | None = None
    stop_reason: str | None = None
    while proc.poll() is None:
        elapsed = time.perf_counter() - started
        if elapsed > MAX_TRIAL_SECONDS:
            stop_reason = "trial_wall_time_limit"
        current_peak = read_process_vm_hwm_bytes(proc.pid)
        if current_peak is not None:
            peak_seen = max(peak_seen or 0, current_peak)
            if current_peak > MAX_PEAK_RSS_BYTES:
                stop_reason = "peak_rss_limit"
        if stop_reason:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            break
        time.sleep(POLL_INTERVAL_SECONDS)
    stdout, stderr = proc.communicate()
    return {
        "returncode": proc.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "process_wall_seconds": time.perf_counter() - started,
        "monitored_peak_rss_bytes": peak_seen,
        "stop_reason": stop_reason,
    }


def run_campaign(args: argparse.Namespace) -> None:
    args.output_dir.mkdir(parents=True, exist_ok=False)
    manifest_path = args.output_dir / "manifest.json"
    raw_dir = args.output_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    cases = paired_order(args.machines_root)
    if len(cases) != 54:
        raise ValueError(f"expected 54 frozen cases, generated {len(cases)}")
    manifest = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": "running",
        "approved_scope": "54-trial CE1 P3/P4 matrix",
        "order_seed": ORDER_SEED,
        "repetitions_per_policy_workload": REPETITIONS,
        "resource_limits": {
            "worker_process_wall_seconds": MAX_TRIAL_SECONDS,
            "worker_peak_rss_bytes": MAX_PEAK_RSS_BYTES,
            "concurrent_workers": 1,
            "rss_monitor": "parent samples /proc/<pid>/status:VmHWM every 100 ms and terminates the worker above the limit",
        },
        "cases": cases,
        "host": {
            "system": platform.platform(),
            "architecture": platform.machine(),
            "python": sys.version,
            "uv": subprocess.run(["uv", "--version"], check=True, capture_output=True, text=True).stdout.strip(),
        },
        "source": {
            "glassvm_revision": subprocess.run(["git", "-C", str(GLASSVM_ROOT), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip(),
            "machines_revision": subprocess.run(["git", "-C", str(args.machines_root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip(),
            "published_pypi_wheels": PY312_LINUX_WHEELS,
            "package_build_source_revisions": PACKAGE_BUILD_SOURCE_REVISIONS,
        },
        "completed_cases": [],
        "pair_checks": [],
    }
    write_json(manifest_path, manifest)
    pair_rows: dict[tuple[str, str, int], dict[str, dict[str, Any]]] = {}
    all_rows: list[dict[str, Any]] = []
    for case in cases:
        order_index = case["order_index"]
        machine = case["machine_id"]
        policy = case["policy"]
        workload_index = case["workload_index"]
        repetition = case["repetition"]
        key = f"{machine}__{case['workload_id']}__{policy.lower()}__r{repetition:02d}"
        output_path = raw_dir / f"{key}.json"
        if output_path.exists():
            raise FileExistsError(f"refusing to overwrite prior trial: {output_path}")
        command = [
            sys.executable,
            str(HERE),
            "--worker",
            "--machine",
            machine,
            "--policy",
            policy,
            "--workload-index",
            str(workload_index),
            "--repetition",
            str(repetition),
            "--machines-root",
            str(args.machines_root),
        ]
        env = {**os.environ, "PYTHONHASHSEED": "0"}
        started = datetime.now(UTC).isoformat()
        proc = run_monitored_worker(command, env)
        if proc["returncode"] != 0 or proc["stop_reason"] is not None:
            failure_path = args.output_dir / "failures" / f"{key}.json"
            write_json(
                failure_path,
                {
                    **case,
                    "started_utc": started,
                    "returncode": proc["returncode"],
                    "stop_reason": proc["stop_reason"],
                    "process_wall_seconds": proc["process_wall_seconds"],
                    "monitored_peak_rss_bytes": proc["monitored_peak_rss_bytes"],
                    "stdout": proc["stdout"],
                    "stderr": proc["stderr"],
                },
            )
            manifest["status"] = f"stopped_on_{proc['stop_reason'] or 'worker_failure'}"
            manifest["failure"] = str(failure_path.relative_to(args.output_dir))
            write_json(manifest_path, manifest)
            raise RuntimeError(f"matrix stopped on {key}; failure record: {failure_path}")
        try:
            row = json.loads(proc["stdout"])
        except json.JSONDecodeError as error:
            failure_path = args.output_dir / "failures" / f"{key}.json"
            write_json(failure_path, {"case": case, "stdout": proc["stdout"], "stderr": proc["stderr"], "error": str(error)})
            manifest["status"] = "stopped_on_invalid_worker_output"
            manifest["failure"] = str(failure_path.relative_to(args.output_dir))
            write_json(manifest_path, manifest)
            raise
        row["trial"]["order_index"] = order_index
        row["trial"]["started_utc"] = started
        row["measurement"]["parent_process_wall_seconds"] = proc["process_wall_seconds"]
        row["measurement"]["parent_monitored_peak_rss_bytes"] = proc["monitored_peak_rss_bytes"]
        write_json(output_path, row)
        manifest["completed_cases"].append(key)
        all_rows.append(row)
        pair_key = (machine, case["workload_id"], repetition)
        pair = pair_rows.setdefault(pair_key, {})
        pair[policy] = row
        if set(pair) == set(POLICIES):
            checks = compare_pair(pair["P3"], pair["P4"])
            pair_record = {
                "machine_id": machine,
                "workload_id": case["workload_id"],
                "repetition": repetition,
                "checks": checks,
            }
            manifest["pair_checks"].append(pair_record)
            if not all(checks.values()):
                manifest["status"] = "stopped_on_pair_mismatch"
                manifest["failure"] = pair_record
                write_json(manifest_path, manifest)
                raise RuntimeError(f"P3/P4 paired check failed for {pair_key}: {checks}")
        rss = row["measurement"]["worker_peak_rss_bytes"]
        if rss > MAX_PEAK_RSS_BYTES or (proc["monitored_peak_rss_bytes"] or 0) > MAX_PEAK_RSS_BYTES:
            manifest["status"] = "stopped_on_peak_rss_limit"
            manifest["failure"] = {"case": case, "worker_peak_rss_bytes": rss}
            write_json(manifest_path, manifest)
            raise RuntimeError(f"RSS limit exceeded after preserving trial {key}")
        write_json(manifest_path, manifest)
        print(f"[{order_index}/54] {key}: {row['outcomes']}", flush=True)

    if len(all_rows) != 54 or len(manifest["pair_checks"]) != 27:
        raise RuntimeError("matrix ended without 54 rows and 27 completed pair checks")
    manifest["status"] = "complete"
    write_json(manifest_path, manifest)
    summary = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": "complete",
        "trial_count": len(all_rows),
        "pair_count": len(manifest["pair_checks"]),
        "pair_checks": manifest["pair_checks"],
        "grouped_summary": grouped_summary(all_rows),
        "interpretation": "This is the approved CE1 P3/P4 paired comparison. It compares source selection with downstream online filtering on the three frozen workloads per machine; it does not measure multi-run campaign scaling.",
    }
    write_json(args.output_dir / "summary.json", summary)
    write_summary_md(args.output_dir / "SUMMARY.md", summary)
    print(f"Matrix completed: {args.output_dir}", flush=True)


def compare_pair(p3: dict[str, Any], p4: dict[str, Any]) -> dict[str, bool]:
    return {
        "prepared_run_identity_equal": p3["identity"]["prepared_run_identity_sha256"] == p4["identity"]["prepared_run_identity_sha256"],
        "prepared_observation_identity_differs": p3["identity"]["prepared_observation_identity"] != p4["identity"]["prepared_observation_identity"],
        "selected_summary_equal": p3["python_consumer"]["comparison_summary"] == p4["python_consumer"]["comparison_summary"],
        "machine_execution_result_equal": p3["machine_execution_result"] == p4["machine_execution_result"],
    }


def grouped_summary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        key = (row["trial"]["machine_id"], row["trial"]["workload_id"], row["trial"]["policy"])
        groups.setdefault(key, []).append(row)
    for machine in MACHINES:
        machine_rows = [row for row in rows if row["trial"]["machine_id"] == machine]
        for policy in POLICIES:
            key = (machine, "all_workloads", policy)
            groups[key] = [row for row in machine_rows if row["trial"]["policy"] == policy]
    result: list[dict[str, Any]] = []
    metrics = {
        "events_received": lambda r: r["python_consumer"]["events_received"],
        "events_selected": lambda r: r["python_consumer"]["events_selected"],
        "events_filtered": lambda r: r["python_consumer"]["events_filtered"],
        "event_logical_bytes": lambda r: r["evidence_receipt"]["channels"]["normalized_events"]["logical_bytes"],
        "frame_items": lambda r: r["evidence_receipt"]["channels"]["frames"]["item_count"],
        "frame_logical_bytes": lambda r: r["evidence_receipt"]["channels"]["frames"]["logical_bytes"],
        "bridge_logical_bytes": lambda r: r["python_sink_delivery"]["logical_bytes_delivered"],
        "bridge_batches": lambda r: r["python_sink_delivery"]["batches_delivered"],
        "bridge_peak_batch_items": lambda r: r["python_sink_delivery"]["peak_batch_items"],
        "bridge_peak_batch_logical_bytes": lambda r: r["python_sink_delivery"]["peak_batch_logical_bytes"],
        "callback_seconds": lambda r: r["python_consumer"]["callback_seconds"],
        "worker_lifecycle_seconds": lambda r: r["measurement"]["worker_lifecycle_seconds"],
        "worker_peak_rss_bytes": lambda r: r["measurement"]["worker_peak_rss_bytes"],
    }
    for (machine, workload_id_value, policy), grouped in sorted(groups.items()):
        record: dict[str, Any] = {"machine_id": machine, "workload_id": workload_id_value, "policy": policy, "trials": len(grouped), "metrics": {}}
        for name, get_value in metrics.items():
            values = [get_value(row) for row in grouped]
            record["metrics"][name] = {"min": min(values), "median": statistics.median(values), "max": max(values)}
        result.append(record)
    return result


def write_summary_md(path: Path, summary: dict[str, Any]) -> None:
    lines = [
        "# CE1 P3/P4 54-trial matrix",
        "",
        "The six-trial pilot is excluded. This matrix contains three fresh-process repetitions per policy for each of the three frozen workloads on each machine.",
        "",
        "| Machine | Workload | Policy | n | Events received (median) | Selected (median) | Filtered (median) | Event evidence bytes (median) | Frame bytes (median) | Bridge bytes (median) | Callback s (median) | Lifecycle s (median) | RSS MiB (median) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group in summary["grouped_summary"]:
        metrics = group["metrics"]
        median = {key: value["median"] for key, value in metrics.items()}
        label = "all workloads" if group["workload_id"] == "all_workloads" else group["workload_id"]
        lines.append(
            f"| {group['machine_id']} | {label} | {group['policy']} | {group['trials']} | "
            f"{median['events_received']:.0f} | {median['events_selected']:.0f} | {median['events_filtered']:.0f} | "
            f"{median['event_logical_bytes']:.0f} | {median['frame_logical_bytes']:.0f} | "
            f"{median['bridge_logical_bytes']:.0f} | {median['callback_seconds']:.6f} | "
            f"{median['worker_lifecycle_seconds']:.3f} | {median['worker_peak_rss_bytes'] / (1024 * 1024):.2f} |"
        )
    lines.extend([
        "",
        f"All {summary['pair_count']} workload/repetition pairs passed the prepared-run identity, observation identity, selected-summary, and machine-result checks.",
        "",
        summary["interpretation"],
        "",
    ])
    path.write_text("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--machines-root", type=Path, default=MACHINES_ROOT)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--machine", choices=MACHINES)
    parser.add_argument("--policy", choices=POLICIES)
    parser.add_argument("--workload-index", type=int)
    parser.add_argument("--repetition", type=int)
    args = parser.parse_args()
    args.machines_root = args.machines_root.resolve()
    if args.worker:
        if not args.machine or not args.policy or args.workload_index is None or args.repetition is None:
            parser.error("worker mode requires --machine, --policy, --workload-index, and --repetition")
        print(json.dumps(run_worker(args), sort_keys=True, ensure_ascii=False))
        return
    if args.output_dir is None:
        parser.error("--output-dir is required")
    run_campaign(args)


if __name__ == "__main__":
    main()
