# Interface reference

This is a map of the public interfaces and outcome fields, not a substitute
for versioned schemas or a bundle's machine-specific documentation. Python
request dictionaries must be JSON-compatible and are validated by the
selected provider.

## Python facade

| Interface | Purpose |
| --- | --- |
| `glassvm.Runtime.discover()` | Discover installed providers through Python entry points. |
| `runtime.bundles()` | Return provider metadata as a JSON string. |
| `runtime.prepare(machine_id, artifact, ...)` | Validate a request through a provider and return an in-process prepared handle. |
| `prepared.execute(sinks=..., file_recorder=...)` | Execute, optionally delivering to Python consumers and the reference recorder. |
| `glassvm.FileRecorder(path)` | Request recording to a new destination. |

`prepare` accepts `configuration`, `input_schedule`, `execution_controls`, and
`observation`. Omitted values are passed as null; the provider decides
whether they select defaults or are invalid. See the [Python guide](python.md)
and the [companion machine guides](https://github.com/lospooky/glassvm-machines)
for provider-specific values.

## Observation request

The [runnable example](../examples/chip8_observation.py) shows an explicit
versioned request. Its principal fields select a guarantee, normalized events
and access detail, capabilities, native evidence, frames, snapshots,
input-value evidence, budgets, and an overflow policy. A bundle declares its
supported kinds and capability prerequisites. See [Observations](observations.md)
for how preparation resolves these selections, and the Rust definitions in
[`observation.rs`](../crates/core/src/observation.rs) and
[`observation_contract.rs`](../crates/core/src/observation_contract.rs) for
version-specific fields and validation.

## Result and receipt domains

The Python execution result has independent fields:

| Field | What it reports |
| --- | --- |
| `machine_execution` | Machine completion, failure, or interruption by evidence failure. |
| `evidence_fulfillment` | Evidence receipt, including channel and capability status and budgets. |
| `python_sink_delivery` | Python consumer delivery, including failure and batch counters. |
| `recorder_finalization` | Whether recording was requested and finalized. |
| `publication` | Whether publication was requested, attempted, or completed. |
| `published_run` | Published-run reference when publication produced a handle. |

Evidence receipt status can be `complete`, `incomplete`, or `failed`. Channel
statuses are `complete`, `omitted`, `truncated`, or `failed`; capability
statuses are `fulfilled`, `unavailable`, `failed`, or `incomplete`. A
`complete` channel with zero items does not prove that an unobserved behavior
occurred or did not occur.

Publication can succeed with a warning; inspect its status and any details, as
well as `published_run`, rather than treating a machine completion as proof of
publication. For the exact Rust types, see [`FileRunResult`](../crates/recorder/src/lib.rs)
and [`EvidenceReceipt`](../crates/core/src/observation_contract.rs).

## Rust crates

The public crate entry points are [`glassvm_core`](../crates/core/src/lib.rs),
[`glassvm_normalizer_contract`](../crates/normalizer-contract/src/lib.rs),
[`glassvm_recorder`](../crates/recorder/src/lib.rs),
[`glassvm_query`](../crates/query/src/lib.rs), and
[`glassvm_registry`](../crates/registry/src/lib.rs). Generate local API docs
with `cargo doc --workspace --no-deps --locked`. See
[Bundle authoring](bundle-authoring.md) for the machine-facing interfaces.
