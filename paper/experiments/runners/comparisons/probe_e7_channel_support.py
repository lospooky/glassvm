#!/usr/bin/env python3
"""Verify E7's combined input/value/snapshot observation on each bundle."""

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
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

from consumers.glass_relay.consumer import schedule as relay_schedule
from runners.observation.run_trial import machine_configuration, observation_request

SCHEMA = "glassvm.paper.e7_channel_support"
SCHEMA_VERSION = "1.0.0"
MACHINES = ("chip8", "pico8", "tic80")
FRAME_LIMIT = 120
PACKAGE_VERSIONS = {
    "glassvm": "0.4.0",
    "glassvm-chip8": "0.3.4",
    "glassvm-pico8": "0.3.4",
    "glassvm-tic80": "0.3.4",
}
HERE = Path(__file__).resolve()
PAPER_ROOT = _paths.EXPERIMENTS
GLASSVM_ROOT = PAPER_ROOT.parents[1]


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


class SupportSink:
    """Count and validate selected channel facts without retaining histories."""

    def __init__(
        self,
        machine: str,
        binding: dict[str, Any],
        frame_limit: int,
        expected_capabilities: set[str],
    ) -> None:
        self.machine = machine
        self.binding = binding
        self.frame_limit = frame_limit
        self.expected_capabilities = expected_capabilities
        self.started: dict[str, Any] | None = None
        self.receipt: dict[str, Any] | None = None
        self.finished: dict[str, Any] | None = None
        self.events = 0
        self.input_applied = 0
        self.input_values = 0
        self.native = 0
        self.frames = 0
        self.snapshots: list[dict[str, Any]] = []
        self.output_ids: list[str] = []
        self.capability_receipts: list[dict[str, Any]] = []

    def emit_batch(self, emissions: list[dict[str, Any]]) -> None:
        for emission in emissions:
            kind, record = emission.get("kind"), emission.get("record")
            if not isinstance(record, dict):
                raise ValueError(f"malformed {kind!r} emission")
            if kind == "run_started":
                identity = record.get("prepared_run_identity")
                raw = identity.get("canonical_bytes") if isinstance(identity, dict) else None
                if not isinstance(raw, list) or not raw:
                    raise ValueError("RunStarted omitted canonical PreparedRunIdentity bytes")
                self.started = {
                    "run_id": record.get("run_id"),
                    "prepared_run_identity_sha256": hashlib.sha256(bytes(raw)).hexdigest(),
                    "prepared_observation_identity": record.get("prepared_observation_id"),
                }
            elif kind == "event":
                self.events += 1
                if record.get("kind") == "input_applied":
                    fact = record.get("extensions", {}).get("glassvm.input_applied")
                    if not isinstance(fact, dict):
                        raise ValueError("InputApplied event omitted its typed fact")
                    source = fact.get("source")
                    coordinate = fact.get("application_coordinate")
                    ordinal = source.get("ordinal") if isinstance(source, dict) else None
                    frame = (
                        coordinate.get("value", {}).get("frame")
                        if isinstance(coordinate, dict)
                        else None
                    )
                    if (
                        source.get("kind") != "scheduled"
                        or ordinal != self.input_applied
                        or fact.get("input_id") != self.binding["input_id"]
                        or fact.get("input_schema") != self.binding["input_schema"]
                        or frame != self.input_applied
                        or record.get("frame") != frame
                    ):
                        raise ValueError(f"unexpected InputApplied fact at ordinal {self.input_applied}")
                    self.input_applied += 1
            elif kind == "input_value_evidence":
                source = record.get("source")
                coordinate = record.get("application_coordinate")
                payload = record.get("payload")
                ordinal = source.get("ordinal") if isinstance(source, dict) else None
                frame = (
                    coordinate.get("value", {}).get("frame")
                    if isinstance(coordinate, dict)
                    else None
                )
                if (
                    source.get("kind") != "scheduled"
                    or ordinal != self.input_values
                    or record.get("input_id") != self.binding["input_id"]
                    or record.get("input_schema") != self.binding["input_schema"]
                    or not isinstance(payload, dict)
                    or payload.get("schema") != self.binding["input_schema"]
                    or frame != ordinal
                ):
                    raise ValueError(f"unexpected input-value record at ordinal {self.input_values}")
                self.input_values += 1
            elif kind == "native_evidence":
                self.native += 1
            elif kind == "frame":
                frame = record.get("frame")
                evidence = record.get("evidence")
                fingerprint = evidence.get("fingerprint") if isinstance(evidence, dict) else None
                raw = fingerprint.get("bytes") if isinstance(fingerprint, dict) else None
                if frame != self.frames or not isinstance(raw, list) or len(raw) != 32:
                    raise ValueError(f"unexpected frame-fingerprint artifact at frame {self.frames}")
                self.frames += 1
            elif kind == "snapshot":
                self.snapshots.append({
                    "state_schema": record.get("state_schema"),
                    "byte_len": record.get("byte_len"),
                    "digest": record.get("digest"),
                })
            elif kind == "evidence_receipt":
                self.receipt = record
            elif kind == "run_finished":
                self.finished = {
                    "common": record.get("common"),
                    "fault": record.get("fault"),
                }
            else:
                raise ValueError(f"unexpected emission kind: {kind!r}")

    def record_capability_outputs(self, outputs: list[dict[str, Any]]) -> None:
        for output in outputs:
            schema = output.get("schema")
            capability_id = schema.get("id") if isinstance(schema, dict) else None
            if not isinstance(capability_id, str):
                raise ValueError("capability output omitted its canonical ID")
            self.output_ids.append(capability_id)

    def record_capability_receipts(self, receipts: list[dict[str, Any]]) -> None:
        self.capability_receipts.extend(receipts)

    def result(self, outcomes: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
        if self.started is None or self.receipt is None or self.finished is None:
            raise ValueError("missing RunStarted, EvidenceReceipt, or RunFinished")
        if self.receipt != evidence:
            raise ValueError("EvidenceReceipt emission differs from returned fulfillment")
        if self.receipt.get("status") != "complete":
            raise ValueError(f"incomplete EvidenceReceipt: {self.receipt}")
        if self.events == 0 or self.input_applied != self.frame_limit:
            raise ValueError(f"expected {self.frame_limit} InputApplied events, got {self.input_applied}")
        if self.input_values != self.frame_limit:
            raise ValueError(f"expected {self.frame_limit} input values, got {self.input_values}")
        if self.frames != self.frame_limit:
            raise ValueError(f"expected {self.frame_limit} frame artifacts, got {self.frames}")
        if len(self.snapshots) != 1:
            raise ValueError(f"expected one final snapshot, got {len(self.snapshots)}")
        if self.native == 0:
            raise ValueError("requested native evidence emitted no records")

        channel_rows = self.receipt.get("channels")
        if not isinstance(channel_rows, list):
            raise ValueError("EvidenceReceipt omitted channel records")
        channels = {row.get("channel"): row for row in channel_rows}
        counts = {
            "normalized_events": self.events,
            "native_evidence": self.native,
            "input_value_evidence": self.input_values,
            "frames": self.frames,
            "snapshots": len(self.snapshots),
        }
        for channel, count in counts.items():
            receipt = channels.get(channel)
            if not isinstance(receipt, dict) or receipt.get("item_count") != count:
                raise ValueError(f"{channel} emitted {count} but its receipt says {receipt}")
            if receipt.get("requested") is not True or receipt.get("status") != "complete":
                raise ValueError(f"{channel} receipt is not complete: {receipt}")

        receipt_caps = {row.get("id"): row for row in self.receipt.get("capabilities", [])}
        if (
            set(self.output_ids) != self.expected_capabilities
            or set(receipt_caps) != self.expected_capabilities
        ):
            raise ValueError(
                f"expected capability outputs and receipts {sorted(self.expected_capabilities)}, "
                f"got outputs={self.output_ids}, receipts={sorted(receipt_caps)}"
            )
        if any(row.get("status") != "fulfilled" for row in receipt_caps.values()):
            raise ValueError(f"a requested capability was not fulfilled: {receipt_caps}")
        if self.capability_receipts != self.receipt.get("capabilities", []):
            raise ValueError("capability-receipt callback differs from EvidenceReceipt capabilities")
        if self.finished != {
            "common": outcomes.get("result", {}).get("common"),
            "fault": outcomes.get("result", {}).get("fault"),
        }:
            raise ValueError("RunFinished differs from returned machine execution result")

        return {
            "prepared_run_identity_sha256": self.started["prepared_run_identity_sha256"],
            "prepared_observation_identity": self.started["prepared_observation_identity"],
            "machine_execution": self.finished,
            "channel_counts": counts,
            "capability_output_ids": sorted(self.output_ids),
            "capability_receipts": sorted(
                ({"id": key, "status": value.get("status")} for key, value in receipt_caps.items()),
                key=lambda row: row["id"],
            ),
            "evidence_receipt": self.receipt,
            "snapshots": self.snapshots,
            "outcomes": outcomes,
        }


def git_value(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(path), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def run_one(machine: str, machines_root: Path) -> dict[str, Any]:
    import glassvm

    machine_root = machines_root.resolve()
    experiment = json.loads(
        (PAPER_ROOT / "consumers/glass_relay/experiment.json").read_text()
    )
    binding = next(row for row in experiment["machines"] if row["machine_id"] == machine)
    artifact_manifest = json.loads(
        (machine_root / "conformance/paper/glass_relay/artifacts.json").read_text()
    )
    artifact_record = next(
        row for row in artifact_manifest["artifacts"]
        if row["machine_id"] == machine and row["variant"] == "reference"
    )
    artifact_path = machine_root / artifact_record["path"]
    artifact = artifact_path.read_bytes()
    artifact_digest = hashlib.sha256(artifact).hexdigest()
    if artifact_digest != artifact_record["sha256"]:
        raise ValueError(f"Relay artifact digest mismatch: {artifact_path}")
    binding["input_schema"] = {"id": binding["input_schema"]["id"], "version": binding["input_schema"]["version"]}
    configuration = machine_configuration(machine, binding["configuration"])
    input_schedule = relay_schedule(experiment, binding)
    workload = next(
        row for row in tomllib.loads((PAPER_ROOT / "config/workloads.toml").read_text())["workload"]
        if row["machine_id"] == machine
    )
    recipe = next(
        row for row in tomllib.loads((PAPER_ROOT / "config/observation_recipes.toml").read_text())["recipe"]
        if row["id"] == "mixed"
    )
    observation = observation_request(recipe, workload)
    observation["normalized_events"]["events"] = "all"
    observation["capabilities"].append({
        "id": f"{machine}.input_summary",
        "required": True,
        "parameters": {},
    })
    observation["input_value_evidence"]["enabled"] = True
    observation["snapshots"]["capture"] = "final"
    controls = {"frame_limit": FRAME_LIMIT, "step_limit": None, "bundle_limits": []}
    expected_capabilities = {workload["capability"], f"{machine}.input_summary"}

    installed_versions = {name: importlib.metadata.version(name) for name in PACKAGE_VERSIONS}
    if installed_versions != PACKAGE_VERSIONS:
        raise RuntimeError(f"unexpected package versions: {installed_versions}")
    runtime = glassvm.Runtime.discover()
    provider_rows = json.loads(runtime.bundles())
    provider = next((row for row in provider_rows if row.get("machine_id") == machine), None)
    if provider is None:
        raise RuntimeError(f"no entry-point-discovered provider for {machine}")
    prepared = runtime.prepare(
        machine,
        artifact,
        configuration=configuration,
        input_schedule=input_schedule,
        execution_controls=controls,
        observation=observation,
    )
    sink = SupportSink(machine, binding, FRAME_LIMIT, expected_capabilities)
    result = prepared.execute(sinks=[sink], file_recorder=None)
    outcomes = {
        "machine_execution": result.get("machine_execution", {}).get("status"),
        "evidence_fulfillment": result.get("evidence_fulfillment", {}).get("status"),
        "python_sink_delivery": result.get("python_sink_delivery", {}).get("status"),
        "recorder_finalization": result.get("recorder_finalization", {}).get("status"),
        "publication": result.get("publication", {}).get("status"),
    }
    if outcomes != {
        "machine_execution": "completed",
        "evidence_fulfillment": "complete",
        "python_sink_delivery": "complete",
        "recorder_finalization": "not_requested",
        "publication": "not_requested",
    }:
        raise RuntimeError(f"unexpected E7 support outcome tuple: {outcomes}")
    if result.get("published_run") is not None:
        raise RuntimeError("unexpected published-run reference without a recorder")
    machine_outcome = result["machine_execution"].get("result")
    evidence = result["evidence_fulfillment"]
    if not isinstance(machine_outcome, dict) or not isinstance(evidence, dict):
        raise RuntimeError("machine result or evidence receipt is malformed")
    compact = sink.result({**outcomes, "result": machine_outcome}, evidence)
    return {
        "machine_id": machine,
        "artifact_path": artifact_record["path"],
        "artifact_sha256": artifact_digest,
        "configuration": configuration,
        "input_schedule_sha256": hashlib.sha256(
            json.dumps(input_schedule, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "observation": observation,
        "execution_controls": controls,
        "packages": installed_versions,
        "provider": provider,
        "support_result": compact,
    }


def run_campaign(args: argparse.Namespace) -> None:
    output = args.output_dir.resolve()
    if output.exists():
        raise FileExistsError(f"refusing to overwrite E7 support output: {output}")
    output.mkdir(parents=True)
    machines_root = args.machines_root.resolve()
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": "running",
        "planned_probes": len(MACHINES),
        "completed_probes": 0,
        "frame_limit": FRAME_LIMIT,
        "source": {
            "glassvm_revision": git_value(GLASSVM_ROOT, "rev-parse", "HEAD"),
            "glassvm_tracked_dirty": bool(git_value(GLASSVM_ROOT, "status", "--porcelain", "--untracked-files=no")),
            "machines_revision": git_value(machines_root, "rev-parse", "HEAD"),
            "machines_tracked_dirty": bool(git_value(machines_root, "status", "--porcelain", "--untracked-files=no")),
        },
        "host": {"system": platform.platform(), "architecture": platform.machine(), "python": sys.version},
        "results": [],
    }
    write_json(output / "manifest.json", manifest)
    for machine in MACHINES:
        try:
            process = subprocess.run(
                [
                    str(args.python), str(HERE), "--worker", "--machine", machine,
                    "--machines-root", str(machines_root),
                ],
                check=False,
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONHASHSEED": "0"},
            )
            if process.returncode != 0:
                raise RuntimeError(
                    f"worker failed with exit {process.returncode}: {process.stderr[-5000:]}"
                )
            row = json.loads(process.stdout)
        except Exception as error:
            write_json(output / "failure.json", {
                "machine_id": machine,
                "phase": "preparation_or_execution",
                "error_type": type(error).__name__,
                "message": str(error),
            })
            manifest["status"] = "stopped_on_failure"
            write_json(output / "manifest.json", manifest)
            raise
        write_json(output / f"{machine}.json", row)
        manifest["results"].append({
            "machine_id": machine,
            "artifact_sha256": row["artifact_sha256"],
            "outcomes": row["support_result"]["outcomes"],
            "channel_counts": row["support_result"]["channel_counts"],
        })
        manifest["completed_probes"] += 1
        write_json(output / "manifest.json", manifest)
        print(f"[{manifest['completed_probes']}/{len(MACHINES)}] {machine}: supported", flush=True)
    manifest["status"] = "complete"
    write_json(output / "manifest.json", manifest)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--machine", choices=MACHINES)
    parser.add_argument("--python", type=Path)
    parser.add_argument("--machines-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if args.worker:
        if args.machine is None:
            parser.error("worker mode requires --machine")
        print(json.dumps(run_one(args.machine, args.machines_root.resolve()), sort_keys=True))
    else:
        if args.python is None or args.output_dir is None:
            parser.error("campaign mode requires --python and --output-dir")
        if not args.python.is_file():
            parser.error(f"worker Python executable does not exist: {args.python}")
        run_campaign(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
