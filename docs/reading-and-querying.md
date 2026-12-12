# Read and query evidence

The query crate analyzes normalized execution events supplied by a caller. It
does not open recorder storage, so the caller can query events from a published
run, an online consumer, or another source. The caller also chooses and owns
the finite event collection being analyzed.

## Query a selection

The [Recording guide](recording.md) explains how to open a published run and
read selected channel records. Pass the normalized event values needed for an
analysis to `glassvm_query::TraceQueryEngine`. Its filters and projections
cover selected events, including control flow and state access.

If a supplied trace is filtered or its coverage is unknown, consecutive
observed instructions need not have executed consecutively. Set the query
engine's coverage setting to describe the input accurately; the default is
unknown. A separate `CapabilityEvidenceView` accepts capability outputs and an
evidence receipt so an analysis can inspect values alongside fulfillment
status.
