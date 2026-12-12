#!/usr/bin/env python3
"""Compare reported machine outcomes across observation contracts."""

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
import subprocess
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from runners.observation.run_trial import machine_configuration, observation_request

SCHEMA = "glassvm.paper.e4_observation_dependence"
SCHEMA_VERSION = "1.0.0"
MACHINES = ("chip8", "pico8", "tic80")
REPETITIONS = 3
FRAME_LIMIT = 600
ORDER_SEED = 20261108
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

HERE = Path(__file__).resolve()
PAPER_ROOT = _paths.EXPERIMENTS
GLASSVM_ROOT = PAPER_ROOT.parents[1]


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    os.replace(temporary, path)


class ExecutionProjectionSink:
    """Keep run provenance and bounded frame-fingerprint projection only."""

    def __init__(self, frame_capture: str) -> None:
        self.frame_capture = frame_capture
        self.prepared_run_identity_sha256: str | None = None
        self.prepared_observation_identity: object | None = None
        self.evidence_receipt: dict[str, Any] | None = None
        self.run_finished_projection: dict[str, Any] | None = None
        self.frame_count = 0
        self.frame_projection = hashlib.sha256()
        if frame_capture == "hashes":
            self.frame_projection.update(b"glassvm.e4.frame-fingerprints.v1\0")
        self.capability_output_count = 0
        self.capability_receipt_count = 0

    def emit_batch(self, emissions: list[dict[str, Any]]) -> None:
        for emission in emissions:
            kind = emission.get("kind")
            record = emission.get("record")
            if not isinstance(record, dict):
                raise ValueError(f"malformed {kind!r} emission record")
            if kind == "run_started":
                identity = record.get("prepared_run_identity")
                canonical_bytes = identity.get("canonical_bytes") if isinstance(identity, dict) else None
                if not isinstance(canonical_bytes, list) or not canonical_bytes:
                    raise ValueError("RunStarted omitted canonical PreparedRunIdentity bytes")
                self.prepared_run_identity_sha256 = hashlib.sha256(
                    bytes(canonical_bytes)
                ).hexdigest()
                self.prepared_observation_identity = record.get("prepared_observation_id")
                if self.prepared_observation_identity is None:
                    raise ValueError("RunStarted omitted PreparedObservationIdentity")
            elif kind == "frame":
                self.frame_count += 1
                frame_index = record.get("frame")
                if not isinstance(frame_index, int) or frame_index < 0:
                    raise ValueError("FrameArtifact omitted its semantic frame coordinate")
                evidence = record.get("evidence")
                if not isinstance(evidence, dict):
                    raise ValueError("FrameArtifact omitted typed evidence")
                if self.frame_capture == "hashes":
                    fingerprint = evidence.get("fingerprint")
                    values = fingerprint.get("bytes") if isinstance(fingerprint, dict) else None
                    if not isinstance(values, list) or len(values) != 32:
                        raise ValueError("hash capture did not emit a 32-byte frame fingerprint")
                    self.frame_projection.update(frame_index.to_bytes(8, "big"))
                    self.frame_projection.update(bytes(values))
                elif self.frame_capture == "full" and not isinstance(evidence.get("full"), dict):
                    raise ValueError("full-frame capture emitted a non-full artifact")
                elif self.frame_capture == "none":
                    raise ValueError("unrequested frame artifact was emitted")
            elif kind == "evidence_receipt":
                self.evidence_receipt = record
            elif kind == "run_finished":
                common = record.get("common")
                if not isinstance(common, dict):
                    raise ValueError("RunFinished omitted common execution metrics")
                self.run_finished_projection = {
                    "common": common,
                    "fault": record.get("fault"),
                }

    def record_capability_outputs(self, outputs: list[dict[str, Any]]) -> None:
        self.capability_output_count += len(outputs)

    def record_capability_receipts(self, receipts: list[dict[str, Any]]) -> None:
        self.capability_receipt_count += len(receipts)

    def summary(self) -> dict[str, Any]:
        return {
            "frame_capture": self.frame_capture,
            "frame_count": self.frame_count,
            "frame_fingerprint_projection_sha256": (
                self.frame_projection.hexdigest() if self.frame_capture == "hashes" else None
            ),
            "capability_output_count": self.capability_output_count,
            "capability_receipt_count": self.capability_receipt_count,
        }


def load_inputs(machine: str, recipe_id: str, machines_root: Path) -> tuple[dict[str, Any], dict[str, Any], bytes]:
    workloads = tomllib.loads((PAPER_ROOT / "config/workloads.toml").read_text())["workload"]
    workload = next(row for row in workloads if row["machine_id"] == machine)
    recipes = tomllib.loads((PAPER_ROOT / "config/observation_recipes.toml").read_text())["recipe"]
    recipe = next(row for row in recipes if row["id"] == recipe_id)
    artifact_path = machines_root / workload["artifact_path"]
    artifact = artifact_path.read_bytes()
    digest = hashlib.sha256(artifact).hexdigest()
    if digest != workload["artifact_sha256"]:
        raise ValueError(f"fixture hash mismatch for {artifact_path}: {digest}")
    return workload, recipe, artifact


def worker(args: argparse.Namespace) -> dict[str, Any]:
    import glassvm

    machines_root = args.machines_root.resolve()
    workload, recipe, artifact = load_inputs(args.machine, args.recipe, machines_root)
    config = machine_configuration(args.machine, workload["configuration"])
    schedule = {
        "schema": {"id": "glassvm.input_schedule", "version": {"major": 1, "minor": 0, "patch": 0}},
        "entries": [],
    }
    controls = {"frame_limit": FRAME_LIMIT, "step_limit": None, "bundle_limits": []}
    request = observation_request(recipe, workload)
    sink = ExecutionProjectionSink(recipe["frames"])
    runtime = glassvm.Runtime.discover()
    providers = json.loads(runtime.bundles())
    provider = next((row for row in providers if row.get("machine_id") == args.machine), None)
    if provider is None:
        raise RuntimeError(f"no installed entry-point provider for {args.machine}")
    installed_versions = {
        name: importlib.metadata.version(name)
        for name in PACKAGE_VERSIONS
    }
    if installed_versions != PACKAGE_VERSIONS:
        raise RuntimeError(f"unexpected installed package versions: {installed_versions}")
    prepared = runtime.prepare(
        args.machine,
        artifact,
        configuration=config,
        input_schedule=schedule,
        execution_controls=controls,
        observation=request,
    )
    result = prepared.execute(sinks=[sink], file_recorder=None)
    if not isinstance(result, dict):
        raise TypeError("PreparedRun.execute did not return a structured result")
    outcomes = {
        "machine_execution": result.get("machine_execution", {}).get("status"),
        "evidence_fulfillment": result.get("evidence_fulfillment", {}).get("status"),
        "python_sink_delivery": result.get("python_sink_delivery", {}).get("status"),
        "recorder_finalization": result.get("recorder_finalization", {}).get("status"),
        "publication": result.get("publication", {}).get("status"),
    }
    expected = {
        "machine_execution": "completed",
        "evidence_fulfillment": "complete",
        "python_sink_delivery": "complete",
        "recorder_finalization": "not_requested",
        "publication": "not_requested",
    }
    if outcomes != expected:
        raise RuntimeError(f"unexpected E4 outcome tuple: {outcomes}")
    if result.get("published_run") is not None:
        raise RuntimeError("published-run reference exists although recorder was not requested")
    machine_outcome = result["machine_execution"].get("result")
    if not isinstance(machine_outcome, dict):
        raise RuntimeError("completed machine execution omitted RunResult")
    execution_projection = {
        "common": machine_outcome.get("common"),
        "fault": machine_outcome.get("fault"),
    }
    if execution_projection["common"] != (
        sink.run_finished_projection or {}
    ).get("common"):
        raise RuntimeError("returned RunResult differs from RunFinished common metrics")
    if execution_projection["fault"] != (sink.run_finished_projection or {}).get("fault"):
        raise RuntimeError("returned RunResult differs from RunFinished machine fault")
    if sink.prepared_run_identity_sha256 is None or sink.evidence_receipt is None:
        raise RuntimeError("required RunStarted identity or EvidenceReceipt was not emitted")
    if sink.evidence_receipt != result.get("evidence_fulfillment"):
        raise RuntimeError("EvidenceReceipt emission differs from returned fulfillment")
    if sink.evidence_receipt.get("status") != "complete":
        raise RuntimeError(f"EvidenceReceipt is not complete: {sink.evidence_receipt}")
    channels = sink.evidence_receipt.get("channels")
    if not isinstance(channels, list):
        raise RuntimeError("EvidenceReceipt omitted its channel accounting list")
    frame_receipt = next(
        (channel for channel in channels if channel.get("channel") == "frames"), None
    )
    if recipe["frames"] != "none":
        if not isinstance(frame_receipt, dict):
            raise RuntimeError("requested frame channel is absent from EvidenceReceipt")
        if frame_receipt.get("requested") is not True or frame_receipt.get("status") != "complete":
            raise RuntimeError(f"requested frame channel is incomplete: {frame_receipt}")
        if frame_receipt.get("item_count") != sink.frame_count:
            raise RuntimeError("frame emission count differs from EvidenceReceipt frame count")
    elif sink.frame_count != 0:
        raise RuntimeError("frame artifacts arrived although capture mode was None")
    expected_frames = execution_projection["common"]["frames"] if recipe["frames"] != "none" else 0
    if sink.frame_count != expected_frames:
        raise RuntimeError(
            f"frame artifact count {sink.frame_count} differs from requested run frames {expected_frames}"
        )

    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "trial": {
            "machine_id": args.machine,
            "recipe_id": args.recipe,
            "repetition": args.repetition,
            "frame_limit": FRAME_LIMIT,
            "artifact_sha256": workload["artifact_sha256"],
            "input_schedule": "empty",
        },
        "environment": {
            "packages": installed_versions,
            "provider": provider,
            "python": sys.version,
            "python_implementation": platform.python_implementation(),
        },
        "request": {
            "configuration": config,
            "input_schedule": schedule,
            "execution_controls": controls,
            "observation": request,
        },
        "identity": {
            "prepared_run_identity_sha256": sink.prepared_run_identity_sha256,
            "prepared_observation_identity": sink.prepared_observation_identity,
        },
        "outcomes": outcomes,
        "execution_projection": execution_projection,
        "evidence_receipt": sink.evidence_receipt,
        "consumer_projection": sink.summary(),
    }


def git_value(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(path), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def schedule() -> list[dict[str, Any]]:
    recipe_rows = tomllib.loads(
        (PAPER_ROOT / "config/observation_recipes.toml").read_text()
    )["recipe"]
    rng = random.Random(ORDER_SEED)
    jobs = [
        {"machine_id": machine, "recipe_id": recipe["id"], "repetition": rep}
        for machine in MACHINES
        for recipe in recipe_rows
        for rep in range(1, REPETITIONS + 1)
    ]
    rng.shuffle(jobs)
    return [{"order_index": index, **job} for index, job in enumerate(jobs, 1)]


def compare(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) != len(MACHINES) * 9 * REPETITIONS:
        raise ValueError(f"expected 81 E4 rows, found {len(rows)}")
    by_machine: dict[str, list[dict[str, Any]]] = {machine: [] for machine in MACHINES}
    for row in rows:
        by_machine[row["trial"]["machine_id"]].append(row)
    report: dict[str, Any] = {"machines": {}}
    for machine, machine_rows in by_machine.items():
        if len(machine_rows) != 9 * REPETITIONS:
            raise ValueError(f"expected 27 trials for {machine}, found {len(machine_rows)}")
        identity_values = sorted({row["identity"]["prepared_run_identity_sha256"] for row in machine_rows})
        if len(identity_values) != 1:
            raise ValueError(
                f"PreparedRunIdentity differs across observation recipes for {machine}: {identity_values}"
            )
        result_values = sorted({canonical_json(row["execution_projection"]) for row in machine_rows})
        observation_identity_values = {
            canonical_json(row["identity"]["prepared_observation_identity"])
            for row in machine_rows
        }
        if len(observation_identity_values) != 9:
            raise ValueError(
                f"expected nine distinct PreparedObservationIdentity values for {machine}, "
                f"found {len(observation_identity_values)}"
            )
        hash_projection_values = sorted({
            row["consumer_projection"]["frame_fingerprint_projection_sha256"]
            for row in machine_rows
            if row["consumer_projection"]["frame_capture"] == "hashes"
        })
        per_recipe = {}
        for recipe in sorted({row["trial"]["recipe_id"] for row in machine_rows}):
            selected = [row for row in machine_rows if row["trial"]["recipe_id"] == recipe]
            if len(selected) != REPETITIONS:
                raise ValueError(
                    f"expected {REPETITIONS} repetitions for {machine}/{recipe}, found {len(selected)}"
                )
            recipe_run_identities = {
                row["identity"]["prepared_run_identity_sha256"] for row in selected
            }
            if len(recipe_run_identities) != 1:
                raise ValueError(f"PreparedRunIdentity changed across repetitions for {machine}/{recipe}")
            recipe_observation_identities = {
                canonical_json(row["identity"]["prepared_observation_identity"])
                for row in selected
            }
            if len(recipe_observation_identities) != 1:
                raise ValueError(
                    f"PreparedObservationIdentity changed across repetitions for {machine}/{recipe}"
                )
            per_recipe[recipe] = {
                "repetitions": len(selected),
                "prepared_run_identity_count": len({row["identity"]["prepared_run_identity_sha256"] for row in selected}),
                "prepared_observation_identity_count": len({canonical_json(row["identity"]["prepared_observation_identity"]) for row in selected}),
                "execution_projection_count": len({canonical_json(row["execution_projection"]) for row in selected}),
                "frame_fingerprint_projection_count": len({row["consumer_projection"]["frame_fingerprint_projection_sha256"] for row in selected if row["consumer_projection"]["frame_capture"] == "hashes"}),
            }
        report["machines"][machine] = {
            "trials": len(machine_rows),
            "prepared_run_identity_count_across_recipes": len(identity_values),
            "prepared_observation_identity_count_across_recipes": len(observation_identity_values),
            "execution_projection_count_across_recipes": len(result_values),
            "frame_fingerprint_projection_count_across_hash_recipes": len(hash_projection_values),
            "recipes": per_recipe,
        }
    return report


def run_campaign(args: argparse.Namespace) -> None:
    output = args.output_dir.resolve()
    if output.exists():
        raise FileExistsError(f"refusing to overwrite E4 results: {output}")
    output.mkdir(parents=True)
    raw_dir = output / "raw"
    raw_dir.mkdir()
    machines_root = args.machines_root.resolve()
    expected_versions = PACKAGE_VERSIONS
    jobs = schedule()
    if len(jobs) != 81 or len({(job["machine_id"], job["recipe_id"], job["repetition"]) for job in jobs}) != 81:
        raise ValueError(f"E4 schedule must contain 81 unique cells; got {len(jobs)}")
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": "running",
        "started_utc": datetime.now(UTC).isoformat(),
        "planned_trials": len(jobs),
        "completed_trials": 0,
        "order_seed": ORDER_SEED,
        "frame_limit": FRAME_LIMIT,
        "repetitions_per_machine_recipe": REPETITIONS,
        "worker_concurrency": 1,
        "source": {
            "glassvm_revision": git_value(GLASSVM_ROOT, "rev-parse", "HEAD"),
            "glassvm_tracked_dirty": bool(git_value(GLASSVM_ROOT, "status", "--porcelain", "--untracked-files=no")),
            "machines_revision": git_value(machines_root, "rev-parse", "HEAD"),
            "machines_tracked_dirty": bool(git_value(machines_root, "status", "--porcelain", "--untracked-files=no")),
            "packages": expected_versions,
            "package_build_source_revisions": PACKAGE_BUILD_SOURCE_REVISIONS,
            "wheels": WHEELS,
        },
        "host": {
            "system": platform.platform(),
            "architecture": platform.machine(),
            "python": sys.version,
        },
        "realized_job_order": jobs,
    }
    write_json(output / "experiment.json", manifest)
    rows: list[dict[str, Any]] = []
    for job in jobs:
        key = f"{job['order_index']:03d}__{job['machine_id']}__{job['recipe_id']}__r{job['repetition']}"
        row_path = raw_dir / f"{key}.json"
        command = [
            str(args.python), str(HERE), "--worker",
            "--machine", job["machine_id"], "--recipe", job["recipe_id"],
            "--repetition", str(job["repetition"]), "--machines-root", str(machines_root),
        ]
        process = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": "0"},
        )
        if process.returncode != 0:
            failure = {
                **job,
                "returncode": process.returncode,
                "stdout_tail": process.stdout[-4000:],
                "stderr_tail": process.stderr[-4000:],
            }
            write_json(output / "failure.json", failure)
            manifest["status"] = "stopped_on_worker_failure"
            manifest["completed_trials"] = len(rows)
            write_json(output / "experiment.json", manifest)
            raise RuntimeError(f"E4 stopped at {key}; see {output / 'failure.json'}")
        try:
            row = json.loads(process.stdout)
        except json.JSONDecodeError as error:
            write_json(output / "failure.json", {**job, "stdout_tail": process.stdout[-4000:], "stderr_tail": process.stderr[-4000:]})
            raise RuntimeError(f"worker emitted invalid JSON at {key}") from error
        row["campaign_order_index"] = job["order_index"]
        row["campaign_trial_count"] = len(jobs)
        write_json(row_path, row)
        rows.append(row)
        manifest["completed_trials"] = len(rows)
        write_json(output / "experiment.json", manifest)
        print(
            f"[{len(rows)}/{len(jobs)}] {job['machine_id']} {job['recipe_id']} "
            f"r{job['repetition']}: complete",
            flush=True,
        )

    report = compare(rows)
    manifest["status"] = "complete"
    manifest["finished_utc"] = datetime.now(UTC).isoformat()
    write_json(output / "experiment.json", manifest)
    write_json(output / "comparison.json", report)
    write_summary(output / "SUMMARY.md", report, len(rows))


def write_summary(path: Path, report: dict[str, Any], trial_count: int) -> None:
    lines = [
        "# E4 observation-dependence results",
        "",
        f"Completed trials: {trial_count}/81.",
        "",
        "| Machine | Trials | PreparedRunIdentity values | Reported execution projections | Frame-hash projections |",
        "|---|---:|---:|---:|---:|",
    ]
    for machine, row in report["machines"].items():
        lines.append(
            f"| {machine} | {row['trials']} | {row['prepared_run_identity_count_across_recipes']} | "
            f"{row['execution_projection_count_across_recipes']} | "
            f"{row['frame_fingerprint_projection_count_across_hash_recipes']} |"
        )
    lines.extend([
        "",
        "An identity count of one indicates that the same prepared execution was",
        "used across the compared observation contracts. Execution-projection",
        "counts above one identify observation-dependent differences in common",
        "machine metrics or the machine-fault value. Frame-hash projection counts",
        "compare only recipes that requested fingerprint-only frame artifacts.",
        "These comparisons do not establish equality of complete machine state;",
        "the current result contract exposes no observation-independent final-state digest.",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--machine")
    parser.add_argument("--recipe")
    parser.add_argument("--repetition", type=int)
    parser.add_argument("--machines-root", type=Path, default=GLASSVM_ROOT.parent / "glassvm-machines")
    parser.add_argument("--python", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if args.worker:
        if not args.machine or not args.recipe or args.repetition is None:
            parser.error("worker mode requires machine, recipe, and repetition")
        print(json.dumps(worker(args), sort_keys=True, ensure_ascii=False))
        return 0
    if args.python is None or args.output_dir is None:
        parser.error("campaign mode requires --python and --output-dir")
    if not args.python.is_file():
        parser.error(f"worker Python executable does not exist: {args.python}")
    run_campaign(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
