#!/usr/bin/env python3
"""Run the frozen three-machine E3 evidence-volume campaign."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if p.name == "experiments")))
import paths as _paths

import argparse
import base64
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RESULT_SCHEMA_VERSION = 1
OBSERVATION_SCHEMA_VERSION = {"major": 2, "minor": 1, "patch": 0}
INPUT_SCHEDULE_SCHEMA = {
    "id": "glassvm.input_schedule",
    "version": {"major": 1, "minor": 0, "patch": 0},
}
CONFIGURATION_SCHEMAS = {
    "chip8": ("chip8.machine_configuration", 2),
    "pico8": ("pico8.machine_configuration", 1),
    "tic80": ("tic80.machine_configuration", 1),
}
MAX_TIC80_ARTIFACT_BYTES = 16 * 1024 * 1024
GLASSVM_ROOT = _paths.REPOSITORY
MACHINE_ROOT = GLASSVM_ROOT.parent / "glassvm-machines"
CAMPAIGN_PATH = Path(__file__).with_name("experiment.toml")
WORKLOADS_PATH = _paths.CONFIG / "workloads.toml"


def package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def command_output(*command: str) -> str:
    try:
        return subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unavailable"


def git_metadata(path: Path) -> dict[str, object]:
    revision = command_output("git", "-C", str(path), "rev-parse", "HEAD")
    status = command_output("git", "-C", str(path), "status", "--porcelain")
    return {"revision": None if revision == "unavailable" else revision, "dirty": bool(status)}


def typed_value(value: object) -> dict[str, object]:
    if value is None:
        return {"Null": None}
    if isinstance(value, bool):
        return {"Bool": value}
    if isinstance(value, int):
        return {"Unsigned" if value >= 0 else "Signed": value}
    if isinstance(value, float):
        return {"Float": value}
    if isinstance(value, str):
        return {"Text": value}
    if isinstance(value, list):
        return {"Array": [typed_value(item) for item in value]}
    if isinstance(value, dict):
        return {"Map": {key: typed_value(item) for key, item in value.items()}}
    raise TypeError(f"unsupported configuration value: {type(value).__name__}")


def machine_configuration(machine: str, values: dict) -> dict:
    schema_id, major = CONFIGURATION_SCHEMAS[machine]
    return {
        "schema": {"id": schema_id, "version": {"major": major, "minor": 0, "patch": 0}},
        "value": {"Map": {key: typed_value(value) for key, value in values.items()}},
    }


def event_kind(value: str) -> object:
    if value.startswith("extension:"):
        return {"extension": value.removeprefix("extension:")}
    return value


def observation_request(arm: dict, workload: dict) -> dict:
    events: object = "all"
    if arm["normalized_events"] == "workload_kinds":
        events = {"kinds": [event_kind(item) for item in workload["normalized_event_kinds"]]}
    elif arm["normalized_events"] != "all":
        raise ValueError(f"unknown normalized event arm: {arm['normalized_events']}")
    return {
        "schema_version": OBSERVATION_SCHEMA_VERSION,
        "guarantee": "summary",
        "normalized_events": {"events": events, "access_detail": "none", "state_diffs": False},
        "capabilities": [],
        "native_evidence": {"enabled": False, "all": False, "kinds": []},
        "frames": {"capture": arm["frames"]},
        "snapshots": {"capture": "none"},
        "input_value_evidence": {"enabled": False},
        "budgets": {},
        "overflow": "fail",
    }


def linux_peak_rss_bytes() -> int | None:
    if platform.system() != "Linux":
        return None
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmHWM:"):
            return int(line.split()[1]) * 1024
    return None


def run_worker(task: dict, output_path: Path) -> dict:
    machine = task["machine_id"]
    artifact = base64.b64decode(task["artifact_b64"], validate=True)
    artifact_sha = hashlib.sha256(artifact).hexdigest()
    if artifact_sha != task["artifact_sha256"]:
        raise ValueError(f"artifact digest mismatch: expected {task['artifact_sha256']}, got {artifact_sha}")

    started_utc = datetime.now(timezone.utc).isoformat()
    process_started = time.perf_counter()
    rss_before = linux_peak_rss_bytes()
    import glassvm

    runtime = glassvm.Runtime.discover()
    providers = json.loads(runtime.bundles())
    provider = next((item for item in providers if item.get("machine_id") == machine), None)
    arm = task["arm"]
    config = machine_configuration(machine, task["configuration"])
    request = observation_request(arm, task["workload"])
    schedule = {"schema": INPUT_SCHEDULE_SCHEMA, "entries": []}
    controls = {"frame_limit": task["frame_limit"], "step_limit": None, "bundle_limits": []}
    row: dict[str, object] = {
        "schema_version": RESULT_SCHEMA_VERSION,
        "trial": {
            "machine_id": machine,
            "entry_id": task["entry_id"],
            "title": task["title"],
            "arm_id": arm["id"],
            "repetition": task["repetition"],
            "order_index": task["order_index"],
            "started_utc": started_utc,
        },
        "source": {
            "cohort_entry": task["cohort_entry"],
            "artifact_sha256": artifact_sha,
            "provider_metadata": provider,
            "glassvm_distribution": package_version("glassvm"),
            "machine_distribution": package_version(f"glassvm-{machine}"),
        },
        "workload": {
            "configuration": task["configuration"],
            "input_schedule": "empty",
            "frame_limit": task["frame_limit"],
            "artifact_bytes": len(artifact),
        },
        "request": {
            "configuration": config,
            "input_schedule": schedule,
            "execution_controls": controls,
            "observation": request,
        },
        "prepared_run_identity_fingerprint": None,
        "prepared_observation_identity": None,
        "outcomes": {},
        "execution_result": None,
        "evidence_receipt": None,
        "recorder_receipt": None,
        "evidence_logical_bytes": None,
        "recorder_logical_bytes": None,
        "recorder_encoded_bytes": None,
        "recorder_directory_bytes": None,
        "memory": {},
        "timing": {},
        "failure": None,
    }
    if provider is None:
        row["outcomes"] = {
            "machine_execution": "not_started",
            "evidence_fulfillment": "not_started",
            "python_sink_delivery": "not_started",
            "recorder_finalization": "not_started",
            "publication": "not_attempted",
        }
        row["failure"] = {"phase": "discovery", "message": "provider not found"}
        return row

    prepare_started = time.perf_counter()
    try:
        prepared = runtime.prepare(
            machine,
            artifact,
            configuration=config,
            input_schedule=schedule,
            execution_controls=controls,
            observation=request,
        )
    except Exception as exc:
        row["outcomes"] = {
            "machine_execution": "not_started",
            "evidence_fulfillment": "not_started",
            "python_sink_delivery": "not_started",
            "recorder_finalization": "not_started",
            "publication": "not_attempted",
        }
        row["failure"] = {"phase": "preparation", "error_type": type(exc).__name__, "message": str(exc)}
        row["timing"] = {"preparation_seconds": time.perf_counter() - prepare_started}
        return row
    prepare_seconds = time.perf_counter() - prepare_started

    with tempfile.TemporaryDirectory(prefix=f"glassvm-e3-{machine}-") as temp:
        run_path = Path(temp) / "published-run"
        execute_started = time.perf_counter()
        try:
            result = prepared.execute(file_recorder=glassvm.FileRecorder(str(run_path)))
        except Exception as exc:
            row["outcomes"] = {
                "machine_execution": "unknown",
                "evidence_fulfillment": "unknown",
                "python_sink_delivery": "unknown",
                "recorder_finalization": "unknown",
                "publication": "unknown",
            }
            row["failure"] = {"phase": "execute_and_publish", "error_type": type(exc).__name__, "message": str(exc)}
            row["timing"] = {
                "preparation_seconds": prepare_seconds,
                "execute_and_publish_seconds": time.perf_counter() - execute_started,
                "process_wall_seconds": time.perf_counter() - process_started,
            }
            return row
        execute_seconds = time.perf_counter() - execute_started
        # Capture this before parsing the recorder manifest, which contains the
        # full PreparedRunIdentity including artifact bytes.
        execution_peak_rss = linux_peak_rss_bytes()

        machine_outcome = result.get("machine_execution")
        evidence_outcome = result.get("evidence_fulfillment")
        delivery_outcome = result.get("python_sink_delivery")
        recorder_outcome = result.get("recorder_finalization")
        publication_outcome = result.get("publication")
        execution = (
            machine_outcome.get("result")
            if isinstance(machine_outcome, dict) and machine_outcome.get("status") == "completed"
            else None
        )
        evidence = evidence_outcome if isinstance(evidence_outcome, dict) else None
        recorder = (
            recorder_outcome.get("result")
            if isinstance(recorder_outcome, dict) and recorder_outcome.get("status") == "finalized"
            else None
        )
        publication = publication_outcome.get("status") if isinstance(publication_outcome, dict) else None
        evidence_bytes = evidence.get("budgets", {}).get("observed_logical_bytes") if evidence else None
        channels = evidence.get("channels", []) if evidence else []
        if evidence_bytes is None and channels:
            evidence_bytes = sum(channel.get("logical_bytes", 0) for channel in channels if channel.get("channel") != "envelope")
        recorder_manifest_path = run_path / "manifest.json"
        recorder_manifest = json.loads(recorder_manifest_path.read_text()) if recorder_manifest_path.exists() else {}
        prepared_identity = recorder_manifest.get("prepared_run_identity")
        identity_bytes = prepared_identity.get("canonical_bytes") if isinstance(prepared_identity, dict) else None
        if not isinstance(identity_bytes, list) or any(not isinstance(byte, int) or byte < 0 or byte > 255 for byte in identity_bytes):
            raise ValueError("recorder manifest is missing canonical PreparedRunIdentity bytes")
        identity_fingerprint = hashlib.sha256(bytes(identity_bytes)).hexdigest()
        directory_bytes = sum(p.stat().st_size for p in run_path.rglob("*") if p.is_file()) if run_path.exists() else None
        row.update(
            {
                "prepared_run_identity_fingerprint": {
                    "algorithm": "sha256",
                    "value": identity_fingerprint,
                    "purpose": "deterministic identity comparison only",
                },
                "prepared_observation_identity": recorder_manifest.get("prepared_observation_id"),
                "outcomes": {
                    "machine_execution": machine_outcome.get("status") if isinstance(machine_outcome, dict) else None,
                    "evidence_fulfillment": evidence.get("status") if evidence else None,
                    "python_sink_delivery": delivery_outcome.get("status") if isinstance(delivery_outcome, dict) else None,
                    "recorder_finalization": recorder_outcome.get("status") if isinstance(recorder_outcome, dict) else None,
                    "publication": publication,
                },
                "execution_result": execution,
                "evidence_receipt": evidence,
                "recorder_receipt": recorder,
                "evidence_logical_bytes": evidence_bytes,
                "recorder_logical_bytes": recorder.get("logical_bytes") if isinstance(recorder, dict) else None,
                "recorder_encoded_bytes": recorder.get("encoded_bytes") if isinstance(recorder, dict) else None,
                "recorder_directory_bytes": directory_bytes,
                "memory": {"peak_rss_bytes": execution_peak_rss, "rss_source": "/proc/self/status:VmHWM", "measurement_valid": execution_peak_rss is not None},
                "timing": {
                    "preparation_seconds": prepare_seconds,
                    "execute_and_publish_seconds": execute_seconds,
                    "process_wall_seconds": time.perf_counter() - process_started,
                    "rss_before_bytes": rss_before,
                },
            }
        )
    return row


def machine_manifests(machine_root: Path, workloads: dict) -> list[dict]:
    selected = {row["machine_id"]: row for row in workloads["workload"]}
    output = []
    for machine in ("chip8", "pico8", "tic80"):
        manifest_path = machine_root / machine / "fixtures/paper/e3/cohort.json"
        manifest = json.loads(manifest_path.read_text())
        entries = manifest.get("members", manifest.get("entries", []))
        if len(entries) != 30:
            raise ValueError(f"{machine} E3 cohort has {len(entries)} entries, expected 30")
        workload = selected[machine]
        for entry in entries:
            entry_id = entry.get("rom_id", entry.get("id"))
            if entry_id is None:
                index = entry.get("cohort_index", entry.get("source_candidate_index"))
                entry_id = f"{machine}-e3-{index:02d}" if index is not None else None
            if entry_id is None:
                raise ValueError(f"missing cohort entry id in {machine} manifest")
            title = entry.get("title", entry.get("name", entry_id))
            expected = entry.get("sha256") or entry.get("tested_artifact_sha256") or entry.get("artifact_sha256")
            if not expected:
                raise ValueError(f"missing artifact digest for {machine}/{entry_id}")
            rel = entry.get("artifact_path")
            if rel:
                path = machine_root / machine / "fixtures" / rel
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest != expected:
                    raise ValueError(f"pinned artifact digest mismatch: {machine}/{entry_id}: {digest} != {expected}")
            elif machine == "tic80" and entry.get("availability") == "metadata_only":
                path = None
            else:
                raise ValueError(f"missing artifact path: {machine}/{entry_id}")
            output.append(
                {
                    "machine_id": machine,
                    "entry_id": entry_id,
                    "title": title,
                    "cohort_entry": entry,
                    "artifact_path": str(path) if path is not None else None,
                    "artifact_sha256": expected,
                    "workload": workload,
                    "configuration": workload["configuration"],
                }
            )
    return output


def fetch_tic80_member(entry: dict) -> bytes:
    url = entry["download_url"]
    if not url.startswith("https://tic80.com/"):
        raise ValueError(f"unexpected TIC-80 artifact URL: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "GlassVM-E3/1.0"})
    with urllib.request.urlopen(request, timeout=45) as response:
        if response.status != 200:
            raise ValueError(f"TIC-80 download returned HTTP {response.status}: {url}")
        chunks = []
        size = 0
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_TIC80_ARTIFACT_BYTES:
                raise ValueError(f"TIC-80 artifact exceeds bundle admission limit: {entry['id']}")
            chunks.append(chunk)
        artifact = b"".join(chunks)
    digest = hashlib.sha256(artifact).hexdigest()
    md5 = hashlib.md5(artifact).hexdigest()
    if digest != entry["sha256"]:
        raise ValueError(f"TIC-80 SHA-256 mismatch for {entry['id']}: {digest}")
    if md5 != entry["catalog_md5"]:
        raise ValueError(f"TIC-80 catalog MD5 mismatch for {entry['id']}: {md5}")
    return artifact


def percentile95(values: list[float]) -> float | None:
    if not values:
        return None
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def summarize(rows: list[dict]) -> dict:
    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        trial = row["trial"]
        groups.setdefault((trial["machine_id"], trial["arm_id"]), []).append(row)
    summary = {"schema_version": RESULT_SCHEMA_VERSION, "trial_count": len(rows), "groups": []}
    complete_statuses = {
        "machine_execution": {"completed"},
        "evidence_fulfillment": {"complete"},
        "python_sink_delivery": {"not_requested"},
        "recorder_finalization": {"finalized"},
        "publication": {"published"},
    }
    for (machine, arm), group in sorted(groups.items()):
        complete = [row for row in group if all(row["outcomes"].get(key) in values for key, values in complete_statuses.items())]
        def stats(field: str, section: str | None = None) -> dict:
            vals = [
                (row.get(section, {}).get(field) if section else row.get(field))
                for row in complete
            ]
            vals = [value for value in vals if isinstance(value, (int, float))]
            return {
                "median": statistics.median(vals) if vals else None,
                "p95": percentile95(vals),
                "max": max(vals) if vals else None,
                "total": sum(vals) if vals else None,
            }
        summary["groups"].append(
            {
                "machine_id": machine,
                "arm_id": arm,
                "trial_count": len(group),
                "complete_count": len(complete),
                "outcomes": [row["outcomes"] for row in group],
                "evidence_logical_bytes": stats("evidence_logical_bytes"),
                "recorder_logical_bytes": stats("recorder_logical_bytes"),
                "recorder_encoded_bytes": stats("recorder_encoded_bytes"),
                "recorder_directory_bytes": stats("recorder_directory_bytes"),
                "peak_rss_bytes": stats("peak_rss_bytes", "memory"),
                "process_wall_seconds": stats("process_wall_seconds", "timing"),
            }
        )
    return summary


def run_phase(args: argparse.Namespace, campaign: dict, entries: list[dict], phase: str) -> None:
    output = args.output_dir.resolve() / phase
    raw_dir = output / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(campaign["run_order_seed"])
    if phase == "pilot":
        groups_to_run = []
        for machine in campaign["machine_ids"]:
            candidate = next(item for item in entries if item["machine_id"] == machine and item["artifact_path"] is not None)
            groups_to_run.append((candidate, [(campaign["arm"][1], 1)]))
    else:
        ordered_entries = list(entries)
        rng.shuffle(ordered_entries)
        groups_to_run = []
        for entry in ordered_entries:
            entry_tasks = []
            for repetition in range(1, campaign["repetitions"] + 1):
                arms = list(campaign["arm"])
                rng.shuffle(arms)
                entry_tasks.extend((arm, repetition) for arm in arms)
            groups_to_run.append((entry, entry_tasks))

    kernel = platform.release()
    proc_version_path = Path("/proc/version")
    proc_version = proc_version_path.read_text(errors="replace") if proc_version_path.exists() else ""
    virtualization = "WSL2" if "microsoft" in (kernel + proc_version).lower() else "not identified"
    host = {
        "system": platform.system(),
        "release": platform.release(),
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "processor": platform.processor(),
        "virtualization": virtualization,
        "logical_cpu_count": os.cpu_count(),
        "python": sys.version,
        "python_implementation": platform.python_implementation(),
        "uv": command_output("uv", "--version"),
        "rustc": command_output("rustc", "--version"),
    }
    tasks_total = sum(len(items) for _, items in groups_to_run)
    task_plan = []
    order_index = 0
    for entry, entry_tasks in groups_to_run:
        for arm, repetition in entry_tasks:
            order_index += 1
            task_plan.append({
                "machine_id": entry["machine_id"], "entry_id": entry["entry_id"],
                "arm_id": arm["id"], "repetition": repetition, "order_index": order_index,
            })
    plan_path = output / "task-plan.json"
    if plan_path.exists() and json.loads(plan_path.read_text()) != task_plan:
        raise SystemExit(f"existing task plan differs from frozen order: {plan_path}")
    plan_path.write_text(json.dumps(task_plan, indent=2, sort_keys=True) + "\n")

    def persist_progress() -> None:
        all_rows = [json.loads(path.read_text()) for path in sorted(raw_dir.glob("*.json"))]
        manifest = {
            "campaign": campaign, "phase": phase, "host": host,
            "resource_ceilings": {
                "trial_seconds": campaign["max_trial_seconds"],
                "peak_rss_bytes": campaign["max_peak_rss_bytes"],
                "recorder_directory_bytes": campaign["max_recorder_directory_bytes"],
                "max_parallel_trials": campaign["max_parallel_trials"],
            },
            "glassvm_checkout": git_metadata(GLASSVM_ROOT),
            "machines_checkout": git_metadata(MACHINE_ROOT),
            "installed_packages": {
                "glassvm": package_version("glassvm"),
                **{f"glassvm-{machine}": package_version(f"glassvm-{machine}") for machine in campaign["machine_ids"]},
            },
            "planned_trial_count": len(task_plan), "trial_count": len(all_rows),
            "trials": [
                {"path": str(path.relative_to(output)), "trial": data.get("trial"),
                 "outcomes": data.get("outcomes"), "failure": data.get("failure"),
                 "resource_ceiling_exceeded": data.get("resource_ceiling_exceeded")}
                for path in sorted(raw_dir.glob("*.json"))
                for data in [json.loads(path.read_text())]
            ],
        }
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        (output / "summary.json").write_text(json.dumps(summarize(all_rows), indent=2, sort_keys=True) + "\n")

    complete_outcomes = {
        "machine_execution": "completed", "evidence_fulfillment": "complete",
        "python_sink_delivery": "not_requested", "recorder_finalization": "finalized",
        "publication": "published",
    }
    index = 0
    for entry, entry_tasks in groups_to_run:
        pending = []
        for arm, repetition in entry_tasks:
            index += 1
            trial_path = raw_dir / f"{entry['machine_id']}__{entry['entry_id']}__{arm['id']}__r{repetition:02d}.json"
            if trial_path.exists():
                saved = json.loads(trial_path.read_text())
                if saved.get("outcomes") != complete_outcomes:
                    raise SystemExit(f"existing trial needs review before continuing: {trial_path}")
                print(f"[{index}/{tasks_total}] {phase} already complete {entry['machine_id']}/{entry['title']}/{arm['id']}/r{repetition}", flush=True)
            else:
                pending.append((arm, repetition, trial_path, index))
        if not pending:
            continue

        artifact = (
            fetch_tic80_member(entry["cohort_entry"])
            if entry["artifact_path"] is None
            else (args.machine_root.resolve() / entry["machine_id"] / "fixtures" / entry["artifact_path"]).read_bytes()
        )
        for arm, repetition, trial_path, order_index in pending:
            task = {
                "machine_id": entry["machine_id"], "entry_id": entry["entry_id"],
                "title": entry["title"], "cohort_entry": entry["cohort_entry"],
                "artifact_b64": base64.b64encode(artifact).decode("ascii"),
                "artifact_sha256": entry["artifact_sha256"], "workload": entry["workload"],
                "configuration": entry["configuration"], "frame_limit": campaign["frame_limit"],
                "arm": arm, "repetition": repetition, "order_index": order_index,
            }
            command = [sys.executable, "-I", str(Path(__file__).resolve()), "--worker", "--output", str(trial_path)]
            started = time.perf_counter()
            try:
                completed = subprocess.run(command, input=json.dumps(task), text=True, capture_output=True,
                                            check=False, timeout=campaign["max_trial_seconds"])
                elapsed = time.perf_counter() - started
                if completed.returncode != 0 or not trial_path.exists():
                    row = {
                        "schema_version": RESULT_SCHEMA_VERSION,
                        "trial": {"machine_id": entry["machine_id"], "entry_id": entry["entry_id"],
                                  "title": entry["title"], "arm_id": arm["id"],
                                  "repetition": repetition, "order_index": order_index},
                        "outcomes": {"machine_execution": "unknown", "evidence_fulfillment": "unknown",
                                     "python_sink_delivery": "unknown", "recorder_finalization": "unknown",
                                     "publication": "unknown"},
                        "failure": {"phase": "worker_process", "returncode": completed.returncode,
                                    "stdout": completed.stdout[-4000:], "stderr": completed.stderr[-4000:]},
                    }
                else:
                    row = json.loads(trial_path.read_text())
                    row.setdefault("timing", {})["worker_process_seconds"] = elapsed
                    row["host"] = host
            except subprocess.TimeoutExpired as exc:
                elapsed = time.perf_counter() - started
                row = {
                    "schema_version": RESULT_SCHEMA_VERSION,
                    "trial": {"machine_id": entry["machine_id"], "entry_id": entry["entry_id"],
                              "title": entry["title"], "arm_id": arm["id"],
                              "repetition": repetition, "order_index": order_index},
                    "outcomes": {"machine_execution": "unknown", "evidence_fulfillment": "unknown",
                                 "python_sink_delivery": "unknown", "recorder_finalization": "unknown",
                                 "publication": "unknown"},
                    "failure": {"phase": "worker_timeout", "timeout_seconds": campaign["max_trial_seconds"],
                                "stdout": str(exc.stdout)[-4000:], "stderr": str(exc.stderr)[-4000:]},
                }
            row.setdefault("timing", {})["worker_process_seconds"] = elapsed
            rss = row.get("memory", {}).get("peak_rss_bytes")
            disk = row.get("recorder_directory_bytes")
            exceeded = {}
            if isinstance(rss, int) and rss > campaign["max_peak_rss_bytes"]:
                exceeded["peak_rss_bytes"] = {"observed": rss, "limit": campaign["max_peak_rss_bytes"]}
            if isinstance(disk, int) and disk > campaign["max_recorder_directory_bytes"]:
                exceeded["recorder_directory_bytes"] = {"observed": disk, "limit": campaign["max_recorder_directory_bytes"]}
            if elapsed > campaign["max_trial_seconds"]:
                exceeded["trial_seconds"] = {"observed": elapsed, "limit": campaign["max_trial_seconds"]}
            row["resource_ceiling_exceeded"] = exceeded or None
            trial_path.write_text(json.dumps(row, indent=2, sort_keys=True) + "\n")
            persist_progress()
            print(f"[{order_index}/{tasks_total}] {phase} {entry['machine_id']}/{entry['title']}/{arm['id']}/r{repetition}: {row.get('outcomes')}", flush=True)
            if exceeded:
                raise SystemExit(f"resource ceiling exceeded; preserved trial: {trial_path}")
            if row.get("outcomes") != complete_outcomes:
                raise SystemExit(f"unexpected trial outcome; preserved trial: {trial_path}")
        del artifact
    persist_progress()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--machine-root", type=Path, default=MACHINE_ROOT)
    parser.add_argument("--campaign", type=Path, default=CAMPAIGN_PATH)
    parser.add_argument("--workloads", type=Path, default=WORKLOADS_PATH)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--phase", choices=("pilot", "campaign"))
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.worker:
        task = json.load(sys.stdin)
        if args.output is None:
            parser.error("--output is required for worker mode")
        row = run_worker(task, args.output)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(row, indent=2, sort_keys=True) + "\n")
        return

    if args.output_dir is None or args.phase is None:
        parser.error("--output-dir and --phase are required outside worker mode")
    campaign = tomllib.loads(args.campaign.read_text())
    workloads = tomllib.loads(args.workloads.read_text())
    expected_python = tuple(int(part) for part in campaign["python_version"].split(".")[:2])
    if sys.version_info[:2] != expected_python:
        raise SystemExit(f"campaign requires Python {campaign['python_version']}.x; running {sys.version_info.major}.{sys.version_info.minor}")
    expected = {"glassvm": campaign["glassvm_distribution"].split("==", 1)[1], **{f"glassvm-{machine}": campaign["machine_distribution_version"] for machine in campaign["machine_ids"]}}
    for name, version in expected.items():
        if package_version(name) != version:
            raise SystemExit(f"expected {name}=={version}, found {package_version(name)!r}")
    entries = machine_manifests(args.machine_root.resolve(), workloads)
    if len(entries) != 90:
        raise SystemExit(f"expected 90 cohort entries, found {len(entries)}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    run_phase(args, campaign, entries, args.phase)


if __name__ == "__main__":
    main()
