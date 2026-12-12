#!/usr/bin/env python3
"""Compare online Python and Rust-recorder projections over the frozen E7 matrix."""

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
import shutil
import subprocess
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator

from consumers.glass_relay.consumer import schedule as relay_schedule
from runners.observation.run_trial import machine_configuration, observation_request

SCHEMA = "glassvm.paper.e7_fanout_equivalence"
SCHEMA_VERSION = "1.0.0"
MACHINES = ("chip8", "pico8", "tic80")
REPETITIONS = 3
FRAME_LIMIT = 120
ORDER_SEED = 20261115
MAX_BATCH_ITEMS = 32
MAX_BATCH_LOGICAL_BYTES = 256 * 1024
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
CHANNEL_FOR_KIND = {
    "event": "normalized_events",
    "native_evidence": "native_evidence",
    "input_value_evidence": "input_value_evidence",
    "frame": "frames",
    "snapshot": "snapshots",
}
CHANNELS = (
    "normalized_events",
    "native_evidence",
    "input_value_evidence",
    "frames",
    "snapshots",
    "capability_outputs",
)
LIFECYCLE_KINDS = {"run_started", "evidence_receipt", "run_finished"}
HERE = Path(__file__).resolve()
PAPER_ROOT = _paths.EXPERIMENTS
GLASSVM_ROOT = PAPER_ROOT.parents[1]


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


class ProjectionConsumer:
    """Write a selected finite projection for transient channel-by-channel comparison."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        names = (*CHANNELS, "capability_receipts", "lifecycle")
        self.files = {
            name: (directory / f"python-{name}.ndjson").open("w", encoding="utf-8")
            for name in names
        }
        self.counts = {name: 0 for name in names}
        self.batch_count = 0
        self.delivered_items = 0
        self.delivered_logical_bytes = 0
        self.capability_callback_batches = 0
        self.capability_callback_items = 0
        self.capability_callback_logical_bytes = 0
        self.peak_batch_items = 0
        self.peak_batch_logical_bytes = 0
        self.peak_nonsingleton_batch_logical_bytes = 0
        self.peak_singleton_logical_bytes = 0
        self.oversized_singleton_batches = 0

    def _write(self, name: str, value: object) -> None:
        self.files[name].write(canonical_json(value))
        self.files[name].write("\n")
        self.counts[name] += 1

    def emit_batch(self, emissions: list[dict[str, Any]]) -> None:
        if len(emissions) > MAX_BATCH_ITEMS:
            raise ValueError(f"Python bridge exceeded item target: {len(emissions)}")
        encoded_sizes = [
            len(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
            for value in emissions
        ]
        batch_bytes = sum(encoded_sizes)
        if batch_bytes > MAX_BATCH_LOGICAL_BYTES and len(emissions) != 1:
            raise ValueError(
                "Python bridge exceeded byte target with a nonsingleton batch: "
                f"items={len(emissions)} logical_bytes={batch_bytes}"
            )
        if len(emissions) == 1 and batch_bytes > MAX_BATCH_LOGICAL_BYTES:
            self.oversized_singleton_batches += 1
        self.batch_count += 1
        self.delivered_items += len(emissions)
        self.delivered_logical_bytes += batch_bytes
        self.peak_batch_items = max(self.peak_batch_items, len(emissions))
        self.peak_batch_logical_bytes = max(self.peak_batch_logical_bytes, batch_bytes)
        if len(emissions) == 1:
            self.peak_singleton_logical_bytes = max(self.peak_singleton_logical_bytes, batch_bytes)
        else:
            self.peak_nonsingleton_batch_logical_bytes = max(
                self.peak_nonsingleton_batch_logical_bytes, batch_bytes
            )

        for emission in emissions:
            if not isinstance(emission, dict):
                raise TypeError("Python bridge returned a malformed emission")
            kind, record = emission.get("kind"), emission.get("record")
            if not isinstance(record, dict):
                raise ValueError(f"emission {kind!r} has no record object")
            channel = CHANNEL_FOR_KIND.get(kind)
            if channel is not None:
                self._write(channel, record)
            elif kind in LIFECYCLE_KINDS:
                self._write("lifecycle", emission)
            else:
                raise ValueError(f"unrecognized Python emission kind: {kind!r}")

    def record_capability_outputs(self, outputs: list[dict[str, Any]]) -> None:
        self.capability_callback_batches += 1
        for output in outputs:
            self.capability_callback_items += 1
            self.capability_callback_logical_bytes += len(
                json.dumps(output, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            )
            self._write("capability_outputs", output)

    def record_capability_receipts(self, receipts: list[dict[str, Any]]) -> None:
        self.capability_callback_batches += 1
        for receipt in receipts:
            self.capability_callback_items += 1
            self.capability_callback_logical_bytes += len(
                json.dumps(receipt, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            )
            self._write("capability_receipts", receipt)

    def close(self) -> None:
        for file in self.files.values():
            file.close()

    def batch_summary(self) -> dict[str, int]:
        return {
            "emission_batches": self.batch_count,
            "capability_callback_batches": self.capability_callback_batches,
            "batches_delivered": self.batch_count + self.capability_callback_batches,
            "items_delivered": self.delivered_items + self.capability_callback_items,
            "logical_bytes_delivered": (
                self.delivered_logical_bytes + self.capability_callback_logical_bytes
            ),
            "peak_batch_items": self.peak_batch_items,
            "peak_batch_logical_bytes": self.peak_batch_logical_bytes,
            "emission_logical_bytes_delivered": self.delivered_logical_bytes,
            "capability_items_delivered": self.capability_callback_items,
            "capability_logical_bytes_delivered": self.capability_callback_logical_bytes,
            "peak_nonsingleton_batch_logical_bytes": self.peak_nonsingleton_batch_logical_bytes,
            "peak_singleton_logical_bytes": self.peak_singleton_logical_bytes,
            "oversized_singleton_batches": self.oversized_singleton_batches,
        }


def ndjson(path: Path) -> Iterator[object]:
    if not path.exists():
        return
    with path.open(encoding="utf-8") as source:
        for line in source:
            if line.strip():
                yield json.loads(line)


def compare_channel(python_path: Path, rust_records: list[object]) -> tuple[int, str | None]:
    count = 0
    python_records = iter(ndjson(python_path))
    for index, right in enumerate(rust_records):
        try:
            left = next(python_records)
        except StopIteration:
            return count, f"record count differs: Python={count}, Rust={len(rust_records)}"
        count += 1
        if canonical_json(left) != canonical_json(right):
            return count, (
                f"record {index} differs: Python={canonical_json(left)[:500]} "
                f"Rust={canonical_json(right)[:500]}"
            )
    if next(python_records, None) is not None:
        return count + 1, f"record count differs: Python>{count}, Rust={len(rust_records)}"
    return count, None


def assert_equal(label: str, left: object, right: object) -> None:
    if canonical_json(left) != canonical_json(right):
        raise AssertionError(
            f"{label} differs:\nPython: {canonical_json(left)}\nRust:   {canonical_json(right)}"
        )


def git_value(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(path), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def load_machine_inputs(machine: str, machines_root: Path) -> tuple[dict, dict, bytes, dict, dict]:
    workloads = tomllib.loads((PAPER_ROOT / "config/workloads.toml").read_text())["workload"]
    workload = next(row for row in workloads if row["machine_id"] == machine)
    relay = json.loads((PAPER_ROOT / "consumers/glass_relay/experiment.json").read_text())
    binding = next(row for row in relay["machines"] if row["machine_id"] == machine)
    binding["input_schema"] = {
        "id": binding["input_schema"]["id"],
        "version": binding["input_schema"]["version"],
    }
    artifacts = json.loads(
        (machines_root / "conformance/paper/glass_relay/artifacts.json").read_text()
    )
    artifact_spec = next(
        row for row in artifacts["artifacts"]
        if row["machine_id"] == machine and row["variant"] == "reference"
    )
    artifact_path = machines_root / artifact_spec["path"]
    artifact = artifact_path.read_bytes()
    digest = hashlib.sha256(artifact).hexdigest()
    if digest != artifact_spec["sha256"]:
        raise ValueError(f"Relay artifact digest mismatch: {artifact_path}")
    return workload, relay, artifact, binding, artifact_spec


def observation_for(machine: str, request_id: str, workload: dict) -> dict:
    recipes = tomllib.loads(
        (PAPER_ROOT / "config/observation_recipes.toml").read_text()
    )["recipe"]
    if request_id == "mixed_input_value_snapshot":
        recipe = next(row for row in recipes if row["id"] == "mixed")
        observation = observation_request(recipe, workload)
        observation["normalized_events"]["events"] = "all"
        observation["capabilities"].append(
            {"id": f"{machine}.input_summary", "required": True, "parameters": {}}
        )
        observation["input_value_evidence"]["enabled"] = True
        observation["snapshots"]["capture"] = "final"
        return observation
    recipe = next(row for row in recipes if row["id"] == request_id)
    return observation_request(recipe, workload)


def projection_hash(started: dict) -> str:
    identity = started.get("prepared_run_identity")
    canonical_bytes = identity.get("canonical_bytes") if isinstance(identity, dict) else None
    if not isinstance(canonical_bytes, list) or not canonical_bytes:
        raise ValueError("RunStarted omitted canonical PreparedRunIdentity bytes")
    return hashlib.sha256(bytes(canonical_bytes)).hexdigest()


def worker(args: argparse.Namespace) -> dict[str, Any]:
    import glassvm

    work = args.trial_dir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    installed = {name: importlib.metadata.version(name) for name in PACKAGE_VERSIONS}
    if installed != PACKAGE_VERSIONS:
        raise RuntimeError(f"unexpected installed package versions: {installed}")
    machines_root = args.machines_root.resolve()
    workload, relay, artifact, binding, artifact_spec = load_machine_inputs(
        args.machine, machines_root
    )
    configuration = machine_configuration(args.machine, binding["configuration"])
    input_schedule = relay_schedule(relay, binding)
    observation = observation_for(args.machine, args.request_id, workload)
    controls = {"frame_limit": FRAME_LIMIT, "step_limit": None, "bundle_limits": []}

    runtime = glassvm.Runtime.discover()
    provider = next(
        (row for row in json.loads(runtime.bundles()) if row.get("machine_id") == args.machine),
        None,
    )
    if provider is None:
        raise RuntimeError(f"no entry-point-discovered provider for {args.machine}")
    prepared = runtime.prepare(
        args.machine,
        artifact,
        configuration=configuration,
        input_schedule=input_schedule,
        execution_controls=controls,
        observation=observation,
    )

    consumer = ProjectionConsumer(work)
    run_path = work / "published-run"
    result: dict[str, Any]
    try:
        result = prepared.execute(
            sinks=[consumer], file_recorder=glassvm.FileRecorder(str(run_path))
        )
    finally:
        consumer.close()

    outcomes = {
        key: result.get(key, {}).get("status")
        for key in (
            "machine_execution", "evidence_fulfillment", "python_sink_delivery",
            "recorder_finalization", "publication",
        )
    }
    expected_outcomes = {
        "machine_execution": "completed",
        "evidence_fulfillment": "complete",
        "python_sink_delivery": "complete",
        "recorder_finalization": "finalized",
        "publication": "published",
    }
    if outcomes != expected_outcomes:
        raise RuntimeError(f"unexpected E7 outcome tuple: {outcomes}")
    if not result.get("published_run"):
        raise RuntimeError("published run reference is absent after successful publication")

    machine_result = result["machine_execution"].get("result")
    evidence = result["evidence_fulfillment"]
    delivery = result["python_sink_delivery"]
    recorder = result["recorder_finalization"].get("result")
    if not isinstance(machine_result, dict) or not isinstance(evidence, dict):
        raise TypeError("execution result or EvidenceReceipt is malformed")
    if evidence.get("status") != "complete":
        raise ValueError("EvidenceReceipt is not complete")
    batch_summary = consumer.batch_summary()
    bridge_keys = (
        "batches_delivered", "items_delivered", "logical_bytes_delivered",
        "peak_batch_items", "peak_batch_logical_bytes",
    )
    if {key: batch_summary[key] for key in bridge_keys} != {
        key: delivery[key] for key in bridge_keys
    }:
        raise ValueError(
            "Python-observed batch counts/bytes differ from Rust delivery accounting: "
            f"python={batch_summary} rust={delivery}"
        )
    if (
        batch_summary["peak_batch_items"] > MAX_BATCH_ITEMS
        or batch_summary["peak_nonsingleton_batch_logical_bytes"] > MAX_BATCH_LOGICAL_BYTES
    ):
        raise ValueError(f"observed Python bridge batch exceeds frozen bounds: {batch_summary}")

    projection_path = work / "rust-projection.json"
    subprocess.run(
        [str(args.projector.resolve()), str(run_path), str(projection_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    rust = json.loads(projection_path.read_text(encoding="utf-8"))
    python_lifecycle = list(ndjson(work / "python-lifecycle.ndjson"))
    lifecycle_by_kind = {
        item["kind"]: item["record"] for item in python_lifecycle if isinstance(item, dict)
    }
    if set(lifecycle_by_kind) != LIFECYCLE_KINDS or len(python_lifecycle) != 3:
        raise ValueError(f"unexpected lifecycle records: {list(lifecycle_by_kind)}")
    started = lifecycle_by_kind["run_started"]
    manifest = rust["manifest"]

    channel_counts: dict[str, int] = {}
    for channel in CHANNELS:
        count, difference = compare_channel(
            work / f"python-{channel}.ndjson", rust["channels"][channel]
        )
        channel_counts[channel] = count
        if difference:
            raise AssertionError(f"{args.machine}/{args.request_id}/{channel}: {difference}")

    assert_equal("RunStarted run ID", started["run_id"], manifest["run_id"])
    assert_equal("RunStarted machine ID", started["machine_id"], manifest["machine_id"])
    assert_equal(
        "PreparedObservationIdentity", started["prepared_observation_id"],
        manifest["prepared_observation_id"],
    )
    assert_equal(
        "PreparedRunIdentity", started["prepared_run_identity"],
        manifest["prepared_run_identity"],
    )
    assert_equal("resolved observation request", started["observation"], manifest["request"])
    assert_equal("scheduled configuration", started["configuration"], configuration)
    assert_equal("resolved input schedule", started["input_schedule"], input_schedule)
    assert_equal("execution controls", started["execution_controls"], controls)
    assert_equal("EvidenceReceipt emission", lifecycle_by_kind["evidence_receipt"], evidence)
    assert_equal("Rust-decoded EvidenceReceipt", evidence, rust["evidence_receipt"])
    cap_receipts = list(ndjson(work / "python-capability_receipts.ndjson"))
    assert_equal("capability receipts", cap_receipts, evidence["capabilities"])
    assert_equal("RecorderReceipt", recorder, rust["recorder_receipt"])

    finished = lifecycle_by_kind["run_finished"]
    assert_equal("RunFinished common metrics", finished.get("common"), machine_result.get("common"))
    assert_equal("RunFinished optional fault", finished.get("fault"), machine_result.get("fault"))
    common = machine_result.get("common")
    if not isinstance(common, dict) or common.get("frames") != FRAME_LIMIT:
        raise ValueError(f"unexpected machine frame count: {common}")
    if not common.get("boot_success") or machine_result.get("fault") is not None:
        raise ValueError(f"unexpected machine fault or boot outcome: {machine_result}")
    if common.get("termination") != workload["expected_termination"]:
        raise ValueError(
            f"unexpected {args.machine} termination {common.get('termination')!r}; "
            f"expected {workload['expected_termination']!r}"
        )

    identity_hash = projection_hash(started)
    schedule_hash = hashlib.sha256(canonical_json(input_schedule).encode("utf-8")).hexdigest()
    return {
        "trial": {
            "machine_id": args.machine,
            "request_id": args.request_id,
            "repetition": args.repetition,
            "artifact_sha256": artifact_spec["sha256"],
            "frame_limit": FRAME_LIMIT,
            "input_schedule_sha256": schedule_hash,
            "observation_request": observation,
        },
        "provider": provider,
        "packages": installed,
        "prepared_run_identity_sha256": identity_hash,
        "prepared_observation_identity": started["prepared_observation_id"],
        "machine_execution": machine_result,
        "outcomes": outcomes,
        "channel_counts": channel_counts,
        "capability_receipt_count": len(cap_receipts),
        "evidence_receipt": evidence,
        "recorder_receipt": recorder,
        "python_sink_delivery": delivery,
        "batch_observation": batch_summary,
        "comparison": {
            "prepared_run_identity": True,
            "prepared_observation_identity": True,
            "channel_records_in_order": True,
            "capability_outputs": True,
            "capability_receipts": True,
            "evidence_receipt": True,
            "recorder_receipt": True,
            "run_finished": True,
            "publication": True,
        },
    }


def job_order() -> list[dict[str, Any]]:
    recipes = tomllib.loads(
        (PAPER_ROOT / "config/observation_recipes.toml").read_text()
    )["recipe"]
    requests = [row["id"] for row in recipes] + ["mixed_input_value_snapshot"]
    jobs = [
        {"machine_id": machine, "request_id": request, "repetition": repetition}
        for machine in MACHINES
        for request in requests
        for repetition in range(1, REPETITIONS + 1)
    ]
    if len(jobs) != 90 or len({(r["machine_id"], r["request_id"], r["repetition"]) for r in jobs}) != 90:
        raise ValueError(f"frozen E7 matrix must contain 90 unique trials, got {len(jobs)}")
    random.Random(ORDER_SEED).shuffle(jobs)
    return [dict(job, order_index=index) for index, job in enumerate(jobs, 1)]


def verify_repeat_identities(rows: list[dict[str, Any]]) -> None:
    by_machine: dict[str, set[str]] = {machine: set() for machine in MACHINES}
    by_cell: dict[tuple[str, str], set[str]] = {}
    for row in rows:
        trial = row["trial"]
        machine, request = trial["machine_id"], trial["request_id"]
        by_machine[machine].add(row["prepared_run_identity_sha256"])
        by_cell.setdefault((machine, request), set()).add(
            canonical_json(row["prepared_observation_identity"])
        )
    for machine, identities in by_machine.items():
        if len(identities) != 1:
            raise ValueError(f"{machine} has multiple PreparedRunIdentity values: {sorted(identities)}")
    for cell, identities in by_cell.items():
        if len(identities) != 1:
            raise ValueError(f"cell {cell} has multiple PreparedObservationIdentity values")


def check_identity_consistency(
    row: dict[str, Any],
    machine_identities: dict[str, str],
    cell_observation_identities: dict[tuple[str, str], str],
) -> None:
    trial = row["trial"]
    machine, request = trial["machine_id"], trial["request_id"]
    run_identity = row["prepared_run_identity_sha256"]
    observation_identity = canonical_json(row["prepared_observation_identity"])
    previous_run = machine_identities.get(machine)
    if previous_run is not None and previous_run != run_identity:
        raise ValueError(f"{machine} changed PreparedRunIdentity across E7 requests/repetitions")
    cell = (machine, request)
    previous_observation = cell_observation_identities.get(cell)
    if previous_observation is not None and previous_observation != observation_identity:
        raise ValueError(f"cell {cell} changed PreparedObservationIdentity across repetitions")
    machine_identities[machine] = run_identity
    cell_observation_identities[cell] = observation_identity


def run_campaign(args: argparse.Namespace) -> None:
    output = args.output_dir.resolve()
    if output.exists():
        raise FileExistsError(f"refusing to overwrite E7 results at {output}")
    output.mkdir(parents=True)
    trials_dir = output / "trials"
    trials_dir.mkdir()
    machines_root = args.machines_root.resolve()
    projector = args.projector.resolve()
    if not args.python.is_file():
        raise FileNotFoundError(args.python)
    if not projector.is_file():
        raise FileNotFoundError(projector)
    jobs = job_order()
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": "running",
        "started_utc": datetime.now(UTC).isoformat(),
        "planned_trials": len(jobs),
        "completed_trials": 0,
        "order_seed": ORDER_SEED,
        "frame_limit": FRAME_LIMIT,
        "repetitions_per_machine_request": REPETITIONS,
        "worker_concurrency": 1,
        "bridge_batch_targets": {
            "max_items": MAX_BATCH_ITEMS,
            "max_logical_bytes": MAX_BATCH_LOGICAL_BYTES,
        },
        "source": {
            "glassvm_revision": git_value(GLASSVM_ROOT, "rev-parse", "HEAD"),
            "glassvm_tracked_dirty": bool(git_value(GLASSVM_ROOT, "status", "--porcelain", "--untracked-files=no")),
            "machines_revision": git_value(machines_root, "rev-parse", "HEAD"),
            "machines_tracked_dirty": bool(git_value(machines_root, "status", "--porcelain", "--untracked-files=no")),
            "package_build_source_revisions": PACKAGE_BUILD_SOURCE_REVISIONS,
            "packages": PACKAGE_VERSIONS,
            "wheels": WHEELS,
            "projector_sha256": hashlib.sha256(projector.read_bytes()).hexdigest(),
        },
        "host": {"system": platform.platform(), "architecture": platform.machine(), "python": sys.version},
        "realized_job_order": jobs,
        "retention": "successful trial channel projections and recorder trees are deleted after comparison; compact trial rows remain",
    }
    write_json(output / "manifest.json", manifest)
    rows: list[dict[str, Any]] = []
    machine_identities: dict[str, str] = {}
    cell_observation_identities: dict[tuple[str, str], str] = {}
    work_root = output / ".work"
    work_root.mkdir()
    for job in jobs:
        index = job["order_index"]
        stem = f"{index:03d}-{job['machine_id']}-{job['request_id']}-r{job['repetition']}"
        trial_dir = work_root / stem
        command = [
            str(args.python), str(HERE), "--worker",
            "--machine", job["machine_id"], "--request-id", job["request_id"],
            "--repetition", str(job["repetition"]), "--machines-root", str(machines_root),
            "--projector", str(projector), "--trial-dir", str(trial_dir),
        ]
        process = subprocess.run(
            command, capture_output=True, text=True,
            env={**os.environ, "PYTHONHASHSEED": "0"},
        )
        if process.returncode != 0:
            failure = {
                "status": "stopped_on_failure",
                "trial": job,
                "worker_exit_code": process.returncode,
                "stderr_tail": process.stderr[-8000:],
                "stdout_tail": process.stdout[-2000:],
                "preserved_work_directory": str(trial_dir),
            }
            write_json(output / "failure.json", failure)
            manifest.update({"status": "stopped_on_failure", "failed_trial": job})
            write_json(output / "manifest.json", manifest)
            raise RuntimeError(f"E7 stopped at {stem}; preserved {trial_dir}\n{process.stderr[-3000:]}")
        row = json.loads(process.stdout)
        if (
            row["trial"]["machine_id"] != job["machine_id"]
            or row["trial"]["request_id"] != job["request_id"]
            or row["trial"]["repetition"] != job["repetition"]
        ):
            raise RuntimeError(f"worker returned a different trial than scheduled: {row['trial']}")
        try:
            check_identity_consistency(row, machine_identities, cell_observation_identities)
        except Exception as error:
            write_json(trials_dir / f"{stem}.json", row)
            write_json(output / "failure.json", {
                "status": "stopped_on_identity_mismatch",
                "trial": job,
                "error_type": type(error).__name__,
                "message": str(error),
                "preserved_work_directory": str(trial_dir),
            })
            manifest.update({"status": "stopped_on_identity_mismatch", "failed_trial": job})
            write_json(output / "manifest.json", manifest)
            raise RuntimeError(f"E7 stopped at {stem}; preserved {trial_dir}") from error
        write_json(trials_dir / f"{stem}.json", row)
        shutil.rmtree(trial_dir)
        rows.append(row)
        manifest["completed_trials"] += 1
        write_json(output / "manifest.json", manifest)
        print(f"[{len(rows)}/{len(jobs)}] {stem}: matched", flush=True)

    try:
        verify_repeat_identities(rows)
    except Exception as error:
        manifest.update({"status": "stopped_on_identity_mismatch", "identity_failure": str(error)})
        write_json(output / "manifest.json", manifest)
        raise
    shutil.rmtree(work_root)
    manifest.update({
        "status": "complete",
        "completed_utc": datetime.now(UTC).isoformat(),
        "all_trials_equal": True,
        "prepared_run_identity_values_per_machine": {machine: 1 for machine in MACHINES},
        "prepared_observation_identity_values_per_machine_request": 1,
    })
    write_json(output / "manifest.json", manifest)
    print(f"Completed {len(rows)} E7 trials: {output}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--machine", choices=MACHINES)
    parser.add_argument("--request-id")
    parser.add_argument("--repetition", type=int)
    parser.add_argument("--machines-root", type=Path, required=True)
    parser.add_argument("--python", type=Path)
    parser.add_argument("--projector", type=Path, required=True)
    parser.add_argument("--trial-dir", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if args.worker:
        if args.machine is None or args.request_id is None or args.repetition is None or args.trial_dir is None:
            parser.error("worker mode requires machine, request ID, repetition, and trial directory")
        print(json.dumps(worker(args), sort_keys=True, ensure_ascii=False))
    else:
        if args.python is None or args.output_dir is None:
            parser.error("campaign mode requires --python and --output-dir")
        run_campaign(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
