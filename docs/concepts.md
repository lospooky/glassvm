# Core concepts

GlassVM lets an experiment run machine-specific programs through shared
execution and observation contracts. The machine retains its own semantics;
the caller chooses which evidence to request and what to do with it.

## Machines and callers

A **machine bundle** implements a machine's execution, artifact and input
rules, evidence meanings, and capability normalizers. A Python **provider**
exposes a bundle to the generic facade, which discovers installed providers.
A **caller** selects a machine and supplies an artifact, configuration,
optional input schedule, execution limits, and observation request.

## Preparation and observation

Preparation checks the execution request against the bundle and negotiates
what evidence is available. The prepared execution context describes what will
run; the prepared observation describes what was requested and negotiated.
A required unavailable prerequisite prevents preparation. An optional
capability can instead be reported unavailable.

An **evidence channel** groups evidence by kind, such as normalized events,
native evidence, frames, or snapshots. A **capability** is a named,
requestable result derived by the bundle from evidence or machine state, such
as a visual summary. Capability dependencies can require particular evidence
or other capabilities. See [Observations](observations.md) for the channels,
requests, and budgets.

## Consumption, recording, and outcomes

Consumers receive selected emissions during execution and decide what to
retain. The optional reference recorder writes selected evidence for later
inspection. A slow synchronous consumer can slow execution; incremental
delivery does not limit memory retained by caller code or the size of recorded
data.

The evidence receipt reports request fulfillment, including channel and
capability statuses. The recorder receipt reports persistence. Execution,
evidence fulfillment, Python delivery, recorder finalization, and publication
have separate outcomes. Publication makes a finalized recording available to
the run reader; it does not imply complete evidence fulfillment. A receipt
accounts for what was observed at its reported granularity, not whether an
unobserved behavior occurred.

The reader accesses recorded channels and receipts. The query layer analyzes a
finite event collection supplied by the caller; it does not open recordings
itself. The recorder preserves order within a channel, but it does not provide
a global delivery order across channels.
