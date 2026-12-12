#!/usr/bin/env python3
"""Run the final pinned GlassVM paper experiment sequence.

Run with ``uv run --locked --project paper/experiments --python 3.12 python
paper/experiments/run_paper.py all`` from the GlassVM checkout. The runner uses the
published GlassVM/provider packages for Python trials and the paper checkouts
for experiment fixtures and paper-only Rust examples.
"""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
import hashlib
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import tempfile
import threading
import tomllib
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable

PAPER_ROOT = Path(__file__).resolve().parent
GLASSVM_ROOT = PAPER_ROOT.parents[1]
DEFAULT_MACHINES_ROOT = GLASSVM_ROOT.parent / "glassvm-machines"
DEFAULT_RESULTS_ROOT = (
    GLASSVM_ROOT.parent / "glassvm-paper-results" / "0.4.0-0.3.4-final"
)
EXPERIMENTS = PAPER_ROOT / "runners"
MACHINES = ("chip8", "pico8", "tic80")
GLASSVM_VERSION = "0.4.0"
MACHINE_VERSION = "0.3.4"
PYTHON_VERSION = (3, 12)
EXPECTED_RELEASE_REVISIONS = {
    "glassvm": "b7a95c2019e82eee2508b83128a789b50fa097b2",
    "glassvm-machines": "c10b5359a28fc9966e1c24469b27570da06c77fe",
}
DISTRIBUTION_VERSIONS = {
    "glassvm": GLASSVM_VERSION,
    "glassvm-machines": MACHINE_VERSION,
    **{f"glassvm-{machine}": MACHINE_VERSION for machine in MACHINES},
}

# PyPI wheel identities for CPython 3.12 on the paper's Linux host. These are
# also locked in uv.lock; the Python sink-cost runner checks the four compiled
# facade/provider wheels against these digests.
PINNED_WHEELS = {
    "glassvm": {
        "filename": "glassvm-0.4.0-cp312-cp312-manylinux_2_31_x86_64.whl",
        "sha256": "24edfa265a3bca9fdc74050bf229dbce7d262dce7d316c8739957438bb83926f",
        "url": "https://files.pythonhosted.org/packages/63/17/aa876f7229540ab1c7ee081df322a9b35969d774b88bd808fb12a4389722/glassvm-0.4.0-cp312-cp312-manylinux_2_31_x86_64.whl",
    },
    "glassvm-machines": {
        "filename": "glassvm_machines-0.3.4-py3-none-any.whl",
        "sha256": "4a095a84e1f4d64d22acc243b450bc282b1fe9e0eba369dbb486f1b88613191b",
        "url": "https://files.pythonhosted.org/packages/c9/56/898b3f59c88f36cae7bee2a1a9b0caa463f1fdde3a4896973915a13d1574/glassvm_machines-0.3.4-py3-none-any.whl",
    },
    "glassvm-chip8": {
        "filename": "glassvm_chip8-0.3.4-cp312-cp312-manylinux_2_31_x86_64.whl",
        "sha256": "fb31341ffc46e743de700beb85b20a2fbe120a715999ec43216c851db1ab108a",
        "url": "https://files.pythonhosted.org/packages/98/60/9212ced91f64aeaec2fb916f42b092e84749fb8d2ac5f3bf01a066922975/glassvm_chip8-0.3.4-cp312-cp312-manylinux_2_31_x86_64.whl",
    },
    "glassvm-pico8": {
        "filename": "glassvm_pico8-0.3.4-cp312-cp312-manylinux_2_31_x86_64.whl",
        "sha256": "17ce397d5ae41838a70401852998e1af58ce9978813c23c8437b68ae219534d0",
        "url": "https://files.pythonhosted.org/packages/11/ad/0521233631aba1db3b3ad49811d4cda0deb79c20f35bd694e7a15c059c0b/glassvm_pico8-0.3.4-cp312-cp312-manylinux_2_31_x86_64.whl",
    },
    "glassvm-tic80": {
        "filename": "glassvm_tic80-0.3.4-cp312-cp312-manylinux_2_31_x86_64.whl",
        "sha256": "df88467848fb892b5c47f460c30b2d63eeef6088f788f11eaadb62b60b8c9a81",
        "url": "https://files.pythonhosted.org/packages/e8/62/4ac485c10d12dcc3d3d92856a4424d40e57e848d54466a1c7f043f4bb70d/glassvm_tic80-0.3.4-cp312-cp312-manylinux_2_31_x86_64.whl",
    },
}

STAGES = (
    ("01-observation-matrix", 135),
    ("02-memory-scaling", 120),
    ("03-rust-sink-cost", 27),
    ("04-python-sink-cost", 45),
    ("05-semantic-equivalence", 3),
    ("06-glass-garden", 3),
    ("07-glass-relay", 18),
    ("08-e1", 165),
    ("09-e2", 102),
    ("10-e3-evidence", 540),
    ("11-e3-rss", 540),
    ("12-ce1-five-policy", 135),
    ("13-ce1-p3-p4", 54),
    ("14-e4", 81),
    ("15-e5", 27),
    ("16-e6", 150),
    ("17-e7-support", 3),
    ("18-e7-fanout", 90),
)
SEMANTIC_GROUP = {
    "05-semantic-equivalence",
    "06-glass-garden",
    "07-glass-relay",
    "17-e7-support",
}
STAGE_ENTRYPOINTS = {
    "01-observation-matrix": "run_observation_matrix.py + generate_observation_summary.py",
    "02-memory-scaling": "run_memory_experiment.py + summarize_memory_experiment.py",
    "03-rust-sink-cost": "run_memory_experiment.py + summarize_sink_cost.py",
    "04-python-sink-cost": "run_python_sink_cost.py",
    "05-semantic-equivalence": "run_semantic_equivalence.py",
    "06-glass-garden": "glass_garden.py",
    "07-glass-relay": "consumers/glass_relay/consumer.py",
    "08-e1": "E1 case runners and Rust conformance examples",
    "09-e2": "run_memory_experiment.py + summarize_memory_experiment.py",
    "10-e3-evidence": "runners/cohorts/e3/run_e3.py --phase campaign",
    "11-e3-rss": "runners/cohorts/e3/run_e3.py --phase campaign",
    "12-ce1-five-policy": "glassvm-machines/conformance/paper/ce1/run_ce1.py",
    "13-ce1-p3-p4": "runners/cohorts/ce1/run_matrix.py",
    "14-e4": "run_e4_observation_dependence.py",
    "15-e5": "run_memory_experiment.py + summarize_sink_cost.py",
    "16-e6": "run_python_sink_cost.py",
    "17-e7-support": "probe_e7_channel_support.py",
    "18-e7-fanout": "run_e7_fanout_equivalence.py",
}


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), *args], text=True, stderr=subprocess.DEVNULL
    ).strip()


def source_record(root: Path) -> dict[str, object]:
    status = git(root, "status", "--porcelain", "--untracked-files=no")
    return {
        "revision": git(root, "rev-parse", "HEAD"),
        "branch": git(root, "branch", "--show-current"),
        "tracked_dirty": bool(status),
    }


def verify_release_tags() -> dict[str, str]:
    refs = {
        "glassvm": (GLASSVM_ROOT, "v0.4.0"),
        "glassvm-machines": (DEFAULT_MACHINES_ROOT, "v0.3.4"),
    }
    resolved = {}
    for name, (root, tag) in refs.items():
        commit = git(root, "rev-parse", f"{tag}^{{commit}}")
        if commit != EXPECTED_RELEASE_REVISIONS[name]:
            raise RuntimeError(
                f"{name} {tag} resolves to {commit}, expected "
                f"{EXPECTED_RELEASE_REVISIONS[name]}"
            )
        resolved[name] = commit
    return resolved


def require_pinned_environment() -> dict[str, str]:
    if sys.implementation.name != "cpython" or sys.version_info[:2] != PYTHON_VERSION:
        raise RuntimeError("final paper runs require CPython 3.12")
    installed = {}
    for name, expected in DISTRIBUTION_VERSIONS.items():
        try:
            actual = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError as error:
            raise RuntimeError(f"missing required distribution {name}=={expected}") from error
        if actual != expected:
            raise RuntimeError(f"expected {name}=={expected}, found {actual}")
        installed[name] = actual

    import glassvm

    discovered = {
        item["machine_id"]
        for item in json.loads(glassvm.Runtime.discover().bundles())
    }
    missing = set(MACHINES) - discovered
    if missing:
        raise RuntimeError("missing installed providers: " + ", ".join(sorted(missing)))
    return installed


def verify_local_workload_digests(machines_root: Path) -> dict[str, str]:
    workloads = tomllib.loads((PAPER_ROOT / "config/workloads.toml").read_text())["workload"]
    digests = {}
    for workload in workloads:
        path = machines_root / workload["artifact_path"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != workload["artifact_sha256"]:
            raise RuntimeError(f"fixture digest mismatch: {path}")
        digests[workload["machine_id"]] = digest
    return digests


def shell_command(label: str, argv: list[str], cwd: Path) -> None:
    print(f"\n== {label} ==\n$ {' '.join(map(str, argv))}", flush=True)
    subprocess.run(argv, cwd=cwd, check=True)


def python_script(script: Path, *args: str, cwd: Path = GLASSVM_ROOT) -> None:
    shell_command(script.name, [sys.executable, str(script), *args], cwd)


def require_fresh_stage(path: Path) -> None:
    if path.exists():
        raise RuntimeError(f"stage output already exists; refusing to overwrite: {path}")


def run_observation_matrix(args: argparse.Namespace, output: Path) -> None:
    require_fresh_stage(output)
    python_script(
        EXPERIMENTS / "observation/run_observation_matrix.py",
        "--machines-root", str(args.machines_root),
        "--output-dir", str(output),
        "--repetitions", "5",
        "--frame-limit", "600",
        "--manifest-name", "measurement_manifest.json",
    )
    python_script(
        EXPERIMENTS / "observation/generate_observation_summary.py",
        "--measurement-dir", str(output),
    )


def run_memory_matrix(
    args: argparse.Namespace,
    output: Path,
    *,
    modes: tuple[str, ...],
    seed: int,
    sink_cost_only: bool = False,
    e2: bool = False,
) -> None:
    require_fresh_stage(output)
    argv = [
        sys.executable, str(EXPERIMENTS / "resources/run_memory_experiment.py"),
        "--paper-root", str(PAPER_ROOT),
        "--machines-root", str(args.machines_root),
        "--output-dir", str(output),
        "--mode", modes[0],
    ]
    for mode in modes[1:]:
        argv.extend(("--mode", mode))
    if sink_cost_only:
        argv.extend(("--frames", "60000", "--repetitions", "3"))
    if e2:
        argv.extend(("--seed", str(seed)))
        for schedule in (
            "retaining:600000=1",
            "normalizer_null:600000=3",
            "recorder:600000=3",
        ):
            argv.extend(("--mode-frame-repetitions", schedule))
    elif sink_cost_only:
        argv.extend(("--seed", str(seed)))
    shell_command("Rust memory/lifecycle campaign", argv, GLASSVM_ROOT)
    summarizer = "summarize_sink_cost.py" if sink_cost_only else "summarize_memory_experiment.py"
    python_script(EXPERIMENTS / "resources" / summarizer, "--data-dir", str(output))


def run_python_sink_matrix(
    args: argparse.Namespace,
    output: Path,
    *,
    repetitions: int,
    seed: int,
) -> None:
    require_fresh_stage(output)
    python_script(
        EXPERIMENTS / "resources/run_python_sink_cost.py",
        "--paper-root", str(PAPER_ROOT),
        "--machines-root", str(args.machines_root),
        "--glassvm-root", str(args.glassvm_root),
        "--output-dir", str(output),
        "--frames", "60000",
        "--repetitions", str(repetitions),
        "--order-seed", str(seed),
        "--trial-phase", "measured",
        "--max-worker-rss-mib", "1024",
        "--max-trial-seconds", "600",
        "--max-recorder-storage-mib", "1024",
    )


def run_semantic_equivalence(args: argparse.Namespace, output: Path) -> None:
    require_fresh_stage(output)
    python_script(
        EXPERIMENTS / "comparisons/run_semantic_equivalence.py",
        "--glassvm-root", str(args.glassvm_root),
        "--machines-root", str(args.machines_root),
        "--output", str(output),
        "--frames", "600",
    )


def run_garden(args: argparse.Namespace, output: Path) -> None:
    require_fresh_stage(output)
    python_script(
        PAPER_ROOT / "consumers/glass_garden.py",
        "--machines-root", str(args.machines_root),
        "--output-dir", str(output),
    )


def run_relay(args: argparse.Namespace, output: Path) -> None:
    require_fresh_stage(output)
    python_script(
        PAPER_ROOT / "consumers/glass_relay/consumer.py",
        "--machines-root", str(args.machines_root),
        "--output-dir", str(output),
    )


def run_python_case(name: str, script_name: str, case_root: Path, expected: int) -> None:
    output = case_root / name
    require_fresh_stage(output)
    python_script(EXPERIMENTS / "failures" / script_name, "--output-dir", str(output))
    rows = [p for p in output.glob("*.json") if p.name not in {"manifest.json", "partial.json"}]
    if len(rows) != expected:
        raise RuntimeError(f"{name}: expected {expected} trial rows, found {len(rows)}")


def cargo_target_dir(manifest_path: Path, cwd: Path) -> Path:
    raw = subprocess.check_output(
        ["cargo", "metadata", "--format-version", "1", "--no-deps", "--manifest-path", str(manifest_path)],
        cwd=cwd,
        text=True,
    )
    return Path(json.loads(raw)["target_directory"])


def rust_example_binary(machines_root: Path, name: str) -> Path:
    manifest = machines_root / "conformance/Cargo.toml"
    target = cargo_target_dir(manifest, machines_root)
    return target / "debug/examples" / name


def build_e1_examples(machines_root: Path) -> None:
    shell_command(
        "build E1 Rust examples",
        [
            "cargo", "build", "--locked", "--manifest-path",
            str(machines_root / "conformance/Cargo.toml"), "--examples",
        ],
        machines_root,
    )


def run_rust_case(
    machines_root: Path,
    case_root: Path,
    case: str,
    example: str,
    expected: int,
    arguments: Callable[[str, int, Path], list[str]],
) -> None:
    case_dir = case_root / case
    case_dir.mkdir(parents=True, exist_ok=False)
    binary = rust_example_binary(machines_root, example)
    rows = []
    for machine in MACHINES:
        for repetition in range(1, expected // len(MACHINES) + 1):
            trial_dir = case_dir / f"{machine}-r{repetition:02d}"
            trial_dir.mkdir()
            argv = [str(binary), *arguments(machine, repetition, trial_dir)]
            print(f"\n== {case} {machine} repetition {repetition} ==\n$ {' '.join(argv)}", flush=True)
            process = subprocess.run(argv, cwd=machines_root, text=True, capture_output=True)
            if process.returncode != 0:
                write_json(trial_dir / "failure.json", {
                    "returncode": process.returncode,
                    "stdout": process.stdout,
                    "stderr": process.stderr,
                    "command": argv,
                })
                raise RuntimeError(f"{case} failed for {machine} repetition {repetition}")
            try:
                record = json.loads(process.stdout)
            except json.JSONDecodeError as error:
                raise RuntimeError(f"{case} emitted invalid JSON for {machine} r{repetition}") from error
            write_json(trial_dir / "trial.json", {
                "case": case,
                "machine": machine,
                "repetition": repetition,
                "record": record,
                "stderr": process.stderr,
            })
            rows.append({"machine": machine, "repetition": repetition, "record": record})
    if len(rows) != expected:
        raise RuntimeError(f"{case}: expected {expected} launches, found {len(rows)}")
    write_json(case_dir / "manifest.json", {"case": case, "trials": expected, "rows": rows})


def run_e1(args: argparse.Namespace, output: Path) -> None:
    require_fresh_stage(output)
    output.mkdir(parents=True)
    # Case order is frozen. Each case runner stops at its first unexpected row.
    run_python_case("F1", "run_e1_f1_repaired.py", output, 30)
    run_python_case("F2", "run_e1_f2.py", output, 9)
    build_e1_examples(args.machines_root)
    run_rust_case(
        args.machines_root, output, "F2-D", "e1_dependency_closure", 9,
        lambda machine, repetition, trial: [machine],
    )
    run_python_case("F3", "run_e1_f3.py", output, 27)
    run_rust_case(
        args.machines_root, output, "F4", "e1_rust_sink_failure", 9,
        lambda machine, repetition, trial: [machine],
    )
    run_python_case("F5", "run_e1_f5.py", output, 9)
    run_python_case("F6", "run_e1_f6.py", output, 18)
    python_script(
        EXPERIMENTS / "failures/check_e1_f7.py",
        "--source-dir", str(output / "F6"),
        "--output", str(output / "F7-audit.json"),
    )
    run_python_case("F8-C", "run_e1_f8c.py", output, 9)
    run_rust_case(
        args.machines_root, output, "F8-W", "e1_recorder_write_failure", 9,
        lambda machine, repetition, trial: [machine, str(trial / "published")],
    )
    run_python_case("F8-F", "run_e1_f8f.py", output, 9)
    run_python_case("F8-P", "run_e1_f8p.py", output, 9)
    run_python_case("F9", "run_e1_f9_repaired.py", output, 9)
    run_python_case("F10", "run_e1_f10.py", output, 9)
    write_json(output / "manifest.json", {
        "stage": "E1",
        "ordered_cases": ["F1", "F2", "F2-D", "F3", "F4", "F5", "F6", "F8-C", "F8-W", "F8-F", "F8-P", "F9", "F10"],
        "scheduled_launches": 165,
        "F7": "audit of the nine F6 allow_incomplete trials; no new launch",
    })


def run_e3(args: argparse.Namespace, output: Path) -> None:
    require_fresh_stage(output)
    python_script(
        EXPERIMENTS / "cohorts/e3/run_e3.py",
        "--machine-root", str(args.machines_root),
        "--campaign", str(EXPERIMENTS / "cohorts/e3/experiment.toml"),
        "--workloads", str(PAPER_ROOT / "config/workloads.toml"),
        "--output-dir", str(output),
        "--phase", "campaign",
    )


def run_ce1(args: argparse.Namespace, output: Path) -> None:
    script = args.machines_root / "conformance/paper/ce1/run_ce1.py"
    require_fresh_stage(output)
    python_script(script, "--output-dir", str(output), cwd=args.machines_root)


def run_ce1_p3_p4(args: argparse.Namespace, output: Path) -> None:
    require_fresh_stage(output)
    python_script(
        EXPERIMENTS / "cohorts/ce1/run_matrix.py",
        "--output-dir", str(output),
        "--machines-root", str(args.machines_root),
    )


def run_e4(args: argparse.Namespace, output: Path) -> None:
    require_fresh_stage(output)
    python_script(
        EXPERIMENTS / "comparisons/run_e4_observation_dependence.py",
        "--machines-root", str(args.machines_root),
        "--python", sys.executable,
        "--output-dir", str(output),
    )


def run_e7_support(args: argparse.Namespace, output: Path) -> None:
    require_fresh_stage(output)
    python_script(
        EXPERIMENTS / "comparisons/probe_e7_channel_support.py",
        "--machines-root", str(args.machines_root),
        "--python", sys.executable,
        "--output-dir", str(output),
    )


def run_e7_fanout(args: argparse.Namespace, output: Path) -> None:
    require_fresh_stage(output)
    shell_command(
        "build E7 Rust projection reader",
        ["cargo", "build", "--locked", "-p", "glassvm_recorder", "--example", "project_reference_run"],
        args.glassvm_root,
    )
    projector = args.glassvm_root / "target/debug/examples/project_reference_run"
    if not projector.is_file():
        raise RuntimeError(f"Rust projection reader was not built: {projector}")
    python_script(
        EXPERIMENTS / "comparisons/run_e7_fanout_equivalence.py",
        "--python", sys.executable,
        "--machines-root", str(args.machines_root),
        "--projector", str(projector),
        "--output-dir", str(output),
    )


def run_tables() -> None:
    python_script(PAPER_ROOT.parent / "scripts/generate_heterogeneity.py", cwd=GLASSVM_ROOT)


def host_record() -> dict[str, object]:
    return {
        "platform": platform.platform(),
        "python": sys.version,
        "processor": platform.processor(),
        "logical_cpu_count": os.cpu_count(),
        "uv": subprocess.check_output(["uv", "--version"], text=True).strip(),
        "cargo": subprocess.check_output(["cargo", "--version"], text=True).strip(),
        "rustc": subprocess.check_output(["rustc", "--version"], text=True).strip(),
    }


def invoke_stage(
    name: str,
    expected_trials: int,
    output: Path,
    callback: Callable[[], None],
    manifest: dict,
    manifest_path: Path,
    manifest_lock: threading.Lock,
) -> None:
    with manifest_lock:
        entry = {
            "name": name,
            "entrypoint": STAGE_ENTRYPOINTS[name],
            "expected_trials": expected_trials,
            "output_directory": str(output.relative_to(manifest_path.parent)),
            "status": "running",
            "started_utc": datetime.now(UTC).isoformat(),
        }
        manifest["stages"].append(entry)
        write_json(manifest_path, manifest)
    try:
        callback()
    except Exception as error:
        with manifest_lock:
            entry.update({"status": "failed", "error": str(error), "finished_utc": datetime.now(UTC).isoformat()})
            write_json(manifest_path, manifest)
        raise
    with manifest_lock:
        entry.update({"status": "complete", "finished_utc": datetime.now(UTC).isoformat()})
        write_json(manifest_path, manifest)


def run_semantic_group(
    jobs: list[tuple[str, int, Path, Callable[[], None]]],
    manifest: dict,
    manifest_path: Path,
    lock: threading.Lock,
) -> None:
    pending = iter(jobs)
    active: dict[Future, tuple[str, int, Path, Callable[[], None]]] = {}
    failure: BaseException | None = None
    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="glassvm-semantic") as pool:
        def fill() -> None:
            while failure is None and len(active) < 3:
                try:
                    job = next(pending)
                except StopIteration:
                    return
                future = pool.submit(
                    invoke_stage, *job, manifest, manifest_path, lock
                )
                active[future] = job

        fill()
        while active:
            done, _ = wait(active, return_when=FIRST_COMPLETED)
            for future in done:
                active.pop(future)
                try:
                    future.result()
                except BaseException as error:
                    failure = failure or error
            if failure is None:
                fill()
        if failure is not None:
            raise RuntimeError(
                "semantic stage failed; no queued semantic stage was started"
            ) from failure


def run_all(args: argparse.Namespace) -> None:
    if args.glassvm_root != GLASSVM_ROOT:
        raise RuntimeError("run the full sequence from this GlassVM checkout")
    if args.machines_root != DEFAULT_MACHINES_ROOT:
        raise RuntimeError(
            "the E1 case runners use the workspace sibling glassvm-machines checkout"
        )
    if args.results_root.exists() and any(args.results_root.iterdir()):
        raise RuntimeError(f"results root must be empty: {args.results_root}")
    for name, root in (("GlassVM", args.glassvm_root), ("glassvm-machines", args.machines_root)):
        try:
            args.results_root.relative_to(root)
        except ValueError:
            continue
        raise RuntimeError(f"results must be outside the {name} checkout: {root}")
    args.results_root.mkdir(parents=True, exist_ok=True)

    for name, root in (("GlassVM", args.glassvm_root), ("glassvm-machines", args.machines_root)):
        if git(root, "status", "--porcelain", "--untracked-files=no"):
            raise RuntimeError(f"{name} has tracked changes; commit them before final runs")
    release_tags = verify_release_tags()
    installed = require_pinned_environment()
    fixture_digests = verify_local_workload_digests(args.machines_root)
    lock_path = PAPER_ROOT / "uv.lock"
    lock_digest = hashlib.sha256(lock_path.read_bytes()).hexdigest()

    manifest = {
        "schema": "glassvm.final_paper_run",
        "schema_version": "1.0.0",
        "status": "running",
        "started_utc": datetime.now(UTC).isoformat(),
        "invocation": sys.argv,
        "run_identity": {
            "glassvm_version": GLASSVM_VERSION,
            "machines_version": MACHINE_VERSION,
            "release_tags": release_tags,
            "expected_release_revisions": EXPECTED_RELEASE_REVISIONS,
            "python": f"{PYTHON_VERSION[0]}.{PYTHON_VERSION[1]}",
        },
        "experiment_environment": {
            "installed_distributions": installed,
            "pypi_wheels": PINNED_WHEELS,
            "uv_lock_sha256": lock_digest,
            "lockfile": str(lock_path),
        },
        "paper_harness_sources": {
            "glassvm_checkout": source_record(args.glassvm_root),
            "machines_checkout": source_record(args.machines_root),
        },
        "host": host_record(),
        "fixtures": fixture_digests,
        "expected_total_trials": 2238,
        "stage_schedule": [{"name": name, "expected_trials": count} for name, count in STAGES],
        "stages": [],
    }
    manifest_path = args.results_root / "paper-run.json"
    write_json(manifest_path, manifest)
    lock = threading.Lock()
    stage_paths = {name: args.results_root / name for name, _ in STAGES}
    callbacks: dict[str, Callable[[], None]] = {
        "01-observation-matrix": lambda: run_observation_matrix(args, stage_paths["01-observation-matrix"]),
        "02-memory-scaling": lambda: run_memory_matrix(args, stage_paths["02-memory-scaling"], modes=("disabled", "events_null", "normalizer_null", "recorder"), seed=20261009),
        "03-rust-sink-cost": lambda: run_memory_matrix(args, stage_paths["03-rust-sink-cost"], modes=("disabled", "normalizer_null", "recorder"), seed=20261009, sink_cost_only=True),
        "04-python-sink-cost": lambda: run_python_sink_matrix(args, stage_paths["04-python-sink-cost"], repetitions=3, seed=20261108),
        "05-semantic-equivalence": lambda: run_semantic_equivalence(args, stage_paths["05-semantic-equivalence"]),
        "06-glass-garden": lambda: run_garden(args, stage_paths["06-glass-garden"]),
        "07-glass-relay": lambda: run_relay(args, stage_paths["07-glass-relay"]),
        "08-e1": lambda: run_e1(args, stage_paths["08-e1"]),
        "09-e2": lambda: run_memory_matrix(args, stage_paths["09-e2"], modes=("retaining", "normalizer_null", "recorder"), seed=20261114, e2=True),
        "10-e3-evidence": lambda: run_e3(args, stage_paths["10-e3-evidence"]),
        "11-e3-rss": lambda: run_e3(args, stage_paths["11-e3-rss"]),
        "12-ce1-five-policy": lambda: run_ce1(args, stage_paths["12-ce1-five-policy"]),
        "13-ce1-p3-p4": lambda: run_ce1_p3_p4(args, stage_paths["13-ce1-p3-p4"]),
        "14-e4": lambda: run_e4(args, stage_paths["14-e4"]),
        "15-e5": lambda: run_memory_matrix(args, stage_paths["15-e5"], modes=("disabled", "normalizer_null", "recorder"), seed=20261108, sink_cost_only=True),
        "16-e6": lambda: run_python_sink_matrix(args, stage_paths["16-e6"], repetitions=10, seed=20261108),
        "17-e7-support": lambda: run_e7_support(args, stage_paths["17-e7-support"]),
        "18-e7-fanout": lambda: run_e7_fanout(args, stage_paths["18-e7-fanout"]),
    }
    expected_by_name = dict(STAGES)

    try:
        # Measurement stages remain isolated and serial.
        for name, _ in STAGES[:4]:
            invoke_stage(name, expected_by_name[name], stage_paths[name], callbacks[name], manifest, manifest_path, lock)

        semantic_jobs = [
            (name, expected_by_name[name], stage_paths[name], callbacks[name])
            for name, _ in STAGES if name in SEMANTIC_GROUP
        ]
        run_semantic_group(semantic_jobs, manifest, manifest_path, lock)

        # Continue at E1, then all measurement stages in their frozen order.
        # Stage 17 (E7 support) already ran in the semantic group above.
        for name, _ in STAGES[7:16]:
            invoke_stage(name, expected_by_name[name], stage_paths[name], callbacks[name], manifest, manifest_path, lock)
        invoke_stage("18-e7-fanout", expected_by_name["18-e7-fanout"], stage_paths["18-e7-fanout"], callbacks["18-e7-fanout"], manifest, manifest_path, lock)

        run_tables()
        recorded = sum(entry["expected_trials"] for entry in STAGES)
        if recorded != 2238:
            raise RuntimeError(f"internal trial schedule totals {recorded}, expected 2238")
        manifest.update({
            "status": "complete",
            "completed_utc": datetime.now(UTC).isoformat(),
            "completed_trial_count": recorded,
            "generated_tables": "complete",
        })
        write_json(manifest_path, manifest)
    except Exception as error:
        manifest.update({"status": "failed", "failed_utc": datetime.now(UTC).isoformat(), "failure": str(error)})
        write_json(manifest_path, manifest)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("all",))
    parser.add_argument("--glassvm-root", type=Path, default=GLASSVM_ROOT)
    parser.add_argument("--machines-root", type=Path, default=DEFAULT_MACHINES_ROOT)
    parser.add_argument("--results-root", type=Path, default=DEFAULT_RESULTS_ROOT)
    args = parser.parse_args()
    args.glassvm_root = args.glassvm_root.resolve()
    args.machines_root = args.machines_root.resolve()
    args.results_root = args.results_root.resolve()
    try:
        run_all(args)
    except (OSError, RuntimeError, subprocess.CalledProcessError, ValueError) as error:
        print(f"final paper run stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
