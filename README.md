# GlassVM

GlassVM provides machine-neutral contracts for running machine bundles and
selecting the evidence a run should produce. A bundle supplies the machine's
semantics; GlassVM provides shared execution, input, observation, and evidence
interfaces.

Machine implementations are maintained in the separate
[`glassvm-machines`](https://github.com/lospooky/glassvm-machines) repository.
This repository contains the shared Rust crates and a Python facade that finds
installed bundles through Python entry points.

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

For installation and a complete runnable CHIP-8 example that selects evidence
and can optionally record a run, see the
[getting-started guide](docs/getting-started.md). Provider packages and their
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
