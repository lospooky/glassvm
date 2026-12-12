# Contributing to GlassVM

GlassVM's shared Rust contracts and Python facade live here. Machine bundles,
providers, and machine-specific fixtures live in [glassvm-machines](https://github.com/lospooky/glassvm-machines).
Begin with [the documentation index](docs/README.md) and [architecture](docs/architecture.md).

## Development setup

Install a Rust toolchain supporting edition 2024 and Python 3.12 or newer.
From the repository root:

```sh
cargo fmt --all -- --check
cargo test --workspace --locked --no-fail-fast
```

To build the facade in a virtual environment:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install maturin
cd python/facade
maturin develop
```

Install compatible providers separately; the facade has no built-in machine.
The [Python guide](docs/python.md) describes discovery and consumer behavior.
The companion repository documents how to build and validate its providers.

## Making changes

Keep machine-specific behavior and interpretation in bundles. Changes to a
shared request, capability, evidence channel, or receipt should preserve the
versioned contract or explicitly update its compatibility handling. Test
preparation, execution, and the affected outcome domains; update examples and
guides when observable behavior changes. For a new machine, start with
[Bundle authoring](docs/bundle-authoring.md) and the existing companion bundles.

Follow the self-contained [Getting started](docs/getting-started.md) example
against an installed compatible provider when changing the facade or Python
delivery. Its recording option exercises finalization and publication; use a
fresh destination for each recorded run.
