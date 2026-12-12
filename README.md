# GlassVM

[![CI](https://github.com/lospooky/glassvm/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/lospooky/glassvm/actions/workflows/ci.yml?query=branch%3Amain)
[![PyPI](https://img.shields.io/pypi/v/glassvm?label=PyPI%20glassvm)](https://pypi.org/project/glassvm/)
[![crates.io](https://img.shields.io/crates/v/glassvm_core?label=crates.io%20glassvm_core)](https://crates.io/crates/glassvm_core)
[![License](https://img.shields.io/badge/license-BSD--3--Clause-blue)](LICENSE)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25104904.svg)](https://doi.org/10.5281/zenodo.25104904)

GlassVM provides machine-neutral contracts for running machine bundles and
selecting the evidence a run should produce. A bundle supplies the machine's
semantics; GlassVM provides shared execution, input, observation, and evidence
interfaces.

Machine implementations are maintained in the separate
[`glassvm-machines`](https://github.com/lospooky/glassvm-machines) repository.
This repository contains the shared Rust crates and a Python facade that finds
installed bundles through Python entry points.

## How it works

A caller selects a machine bundle and prepares a program, its execution
conditions, and an observation request. The bundle supplies the machine's
behavior and evidence semantics; GlassVM negotiates the request and delivers
selected evidence to consumers or an optional recorder. The resulting evidence
receipt reports what was requested and fulfilled.

## What is in this repository

| Path | Purpose |
| --- | --- |
| `crates/core` | Machine, execution, input, observation, event, and evidence contracts. |
| `crates/normalizer-contract` | Shared capability and normalizer catalog types. |
| `crates/recorder` | Bounded file recording and run publication. |
| `crates/query` | In-memory projections over caller-supplied execution events. |
| `crates/registry` | Explicit Rust registration and validation of machine bundles. |
| `python/facade` | Python runtime for discovering and calling installed bundle providers. |

GlassVM does not include a built-in machine implementation. The generic Python
facade can be installed without any providers; install a compatible bundle
provider separately to execute a machine.

## Getting started

Install the CHIP-8 provider with Python 3.12 or newer:

```bash
python -m pip install 'glassvm-machines[chip8]'
```

Run a small program and inspect its execution and evidence outcomes:

```python
import glassvm

runtime = glassvm.Runtime.discover()
program = bytes.fromhex("600170011202")  # Set V0, increment it, and loop.
run = runtime.prepare(
    "chip8", program,
    execution_controls={"frame_limit": 60, "step_limit": None, "bundle_limits": []},
)
result = run.execute()
print(result["machine_execution"]["status"])
print(result["evidence_fulfillment"]["status"])
```

This example runs without an explicit observation request. For a complete
example that selects evidence, consumes it online, and can record a run, see
the [getting-started guide](docs/getting-started.md). Provider packages and their
machine-specific artifact requirements are documented in the
[`glassvm-machines` repository](https://github.com/lospooky/glassvm-machines).

## Build and development

The Rust workspace requires a Rust toolchain that supports edition 2024.

```bash
cargo test --workspace --locked --no-fail-fast
```

Build the Python extension from this checkout with Python 3.12 or newer:

```bash
cd python/facade
python -m venv .venv
. .venv/bin/activate
python -m pip install maturin
maturin develop
```

The base facade has no providers by itself. Provider installation is a
separate step.

## Documentation

Start at the [documentation index](docs/README.md). For development and
contributions, see [CONTRIBUTING.md](CONTRIBUTING.md). Release history is in
[CHANGELOG.md](CHANGELOG.md).

## Citation

To cite the software, use the [GlassVM 0.4.0 Zenodo archive](https://doi.org/10.5281/zenodo.25104904).
