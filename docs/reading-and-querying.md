# Read and query evidence

A published recording contains the selected evidence and separate evidence and
recorder receipts. The Rust recorder library reads that storage; the query crate
analyzes event values that a caller supplies. The query layer does not open run
directories or infer a global order across evidence channels.

## Open a recorded run

First create a recording with the [getting-started example](getting-started.md):

```sh
python examples/chip8_observation.py --record runs/example-001
```

From the repository root, the Rust projection example can decode the published
run to JSON:

```sh
cargo run --locked -p glassvm_recorder --example project_reference_run -- \
  runs/example-001 /tmp/glassvm-projection.json
```

The JSON contains the manifest, both receipts, and decoded channel records.
This example materializes every recorded channel in memory: for large runs,
write a reader that selects only the channels and records needed. The Python
facade does not itself parse the reference recording format.

In Rust, `PublishedFileRun::open` opens a published run and provides its
manifest, receipts, and channel segment paths. `FileSegmentReader` reads
records from a segment. See the [projection example](../crates/recorder/examples/project_reference_run.rs)
and [Recording](recording.md) for the concrete API and publication lifecycle.

## Query a selection

Construct `glassvm_query::TraceQueryEngine` with a finite vector of normalized
`ExecutionEvent` values from a reader, an online consumer, or another source.
Its filters and projections describe selected events, including control flow
and state access. The caller owns the selection and its memory use.

If the supplied trace is filtered or its coverage is unknown, consecutive
observed instructions need not have executed consecutively. Use the query
engine's coverage setting accurately; the default is unknown. A separate
`CapabilityEvidenceView` accepts capability outputs and an evidence receipt so
an analysis can inspect values alongside fulfillment status.
