# Final pinned paper rerun evidence

This directory contains compact records needed to write and check the paper against the completed final-version rerun. It does not contain full emitted evidence, recorder segment trees, staged runs, transient TIC-80 cart bytes, or build products.

## Run identity

- GlassVM Python/Rust distributions: 0.4.0.
- Machine provider distributions: 0.3.4.
- Python: CPython 3.12.
- Host: WSL2 Linux, recorded fully in `paper-run.json`.
- Scheduled campaign: 2,238 trials in 18 stages, all stages complete.
- 19 trials from the first, nonconforming E2 schedule are preserved outside the official stage and excluded.
- E2 contains six resource-limited outcomes. The original run-length matrix contains one resource-limited recorder trial. Resource ceilings are reported as outcomes.

`paper-run.json` records exact package wheel digests, fixture digests, pinned release/source revisions, commands, realized stage execution, and recovery history. Each `trials.jsonl` is a compact projection of trial records retaining IDs, measurements, identities, receipts/outcome domains, and resource-limit facts where applicable. Stage summaries are retained alongside those rows.

## Included evidence

- `01`–`04` and `09`–`16`: selection, memory, sink cost, E3 cohort volume/RSS, CE1, observation dependence, and timing.
- `05`–`08` and `17`–`18`: semantic equivalence, Glass Garden, Glass Relay, E1 failure/accounting cases, E7 channel probes, and fan-out comparisons.
- `08-e1/case-counts/`: compact case trial counts and provenance. `F7-audit.json` records the receipt audit.

The E3 evidence-volume and RSS trial files are separate passes. E7 rows retain comparison predicates and per-channel counts. E1 rows retain scenario-specific outcomes and the protocol dispositions; no recorder or run staging trees are included.

The full run output remains at `/home/spooky/workspace/glassvm-paper-results/0.4.0-0.3.4-final` on the measurement host. These compact records are the committed writing and claim-checking set. Paper tables, figures, and manuscript text have not been regenerated as part of this import.
