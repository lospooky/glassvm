# GlassVM documentation

These guides describe the shared GlassVM source and public interfaces. Machine
specific behavior and artifact requirements belong with each bundle in the
[`glassvm-machines`](https://github.com/lospooky/glassvm-machines) repository.

## Start here

- [Getting started](getting-started.md) — install a provider and run a complete example.
- [Architecture](architecture.md) — crate responsibilities, bundle boundaries,
  and the execution lifecycle.

## Use GlassVM

- [Python](python.md) — provider discovery, preparation, consumers, and execution.
- [Observations and inputs](observations.md) — typed inputs, requests, channels,
  capabilities, receipts, and budgets.
- [Recording](recording.md) — retained evidence, publication, and reading runs.
- [Reading and querying evidence](reading-and-querying.md) — analyze a selected
  collection of execution events.

## Extend GlassVM

- [Bundle authoring](bundle-authoring.md) — implement the Rust interfaces for
  a machine bundle.

## Reference and maintenance

- [Interface reference](reference.md) — public fields, statuses, and Rust entry points.
- [Contributing](../CONTRIBUTING.md) — development setup and contribution workflow.
- [Release guide](maintainers/releasing.md) — package ownership and release steps.
- [Runnable examples](examples/README.md) — a small Python consumer that
  processes selected evidence online and can optionally record the run.

## Where to look in the source

| Topic | Source |
| --- | --- |
| Machine and emulator contracts | `crates/core/src/bundle.rs`, `crates/core/src/lib.rs` |
| Requests and observation negotiation | `crates/core/src/observation.rs`, `crates/core/src/observation_contract.rs` |
| Normalizer and capability types | `crates/core/src/normalizer.rs`, `crates/normalizer-contract/src/lib.rs` |
| File format and run publication | `crates/recorder/src/lib.rs` |
| Event projections | `crates/query/src/lib.rs` |
| Python facade and provider protocol | `python/facade/src/lib.rs` |
