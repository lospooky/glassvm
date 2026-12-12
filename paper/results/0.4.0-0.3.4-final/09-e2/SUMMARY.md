# Run-length memory and evidence summary

Completed trials reached the requested frame count. Across completed modes, machine results are checked for matching frame/cycle totals, boot outcome, and termination within each machine and run length.
Peak RSS is the per-process Linux `VmHWM`. Repetition counts follow the per-mode schedule in `experiment.json`; resource-limited trials are reported separately and are not plotted as completed target lengths.
Evidence bytes are logical receipt totals. Encoded bytes are reported separately from finalized recorder receipts.

| Machine | Mode | Frames | Attempts | Completed | Resource-limited | Completed RSS median (MiB) | Limited RSS max (MiB) | Runtime median (s) | Evidence logical (MiB) | Recorder encoded (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| chip8 | normalizer_null | 600 | 3 | 3 | 0 | 5.30 | — | 0.10 | 1.67 | — |
| chip8 | normalizer_null | 6,000 | 3 | 3 | 0 | 5.24 | — | 0.65 | 16.88 | — |
| chip8 | normalizer_null | 60,000 | 3 | 3 | 0 | 5.24 | — | 6.42 | 170.28 | — |
| chip8 | normalizer_null | 600,000 | 3 | 3 | 0 | 5.28 | — | 63.48 | 1717.34 | — |
| chip8 | recorder | 600 | 3 | 3 | 0 | 6.22 | — | 0.25 | 1.67 | 1.33 |
| chip8 | recorder | 6,000 | 3 | 3 | 0 | 6.59 | — | 1.73 | 16.88 | 13.37 |
| chip8 | recorder | 60,000 | 3 | 3 | 0 | 6.39 | — | 16.71 | 170.28 | 135.36 |
| chip8 | recorder | 600,000 | 3 | 0 | 3 | — | 6.32 | — | — | — |
| chip8 | retaining | 600 | 3 | 3 | 0 | 10.94 | — | 0.10 | 1.67 | — |
| chip8 | retaining | 6,000 | 3 | 3 | 0 | 62.13 | — | 0.70 | 16.88 | — |
| chip8 | retaining | 60,000 | 3 | 3 | 0 | 579.79 | — | 6.83 | 170.28 | — |
| chip8 | retaining | 600,000 | 1 | 0 | 1 | — | 1024.10 | — | — | — |
| pico8 | normalizer_null | 600 | 3 | 3 | 0 | 5.39 | — | 0.20 | 0.77 | — |
| pico8 | normalizer_null | 6,000 | 3 | 3 | 0 | 5.59 | — | 1.71 | 7.83 | — |
| pico8 | normalizer_null | 60,000 | 3 | 3 | 0 | 5.60 | — | 16.82 | 79.07 | — |
| pico8 | normalizer_null | 600,000 | 3 | 3 | 0 | 5.64 | — | 166.53 | 798.75 | — |
| pico8 | recorder | 600 | 3 | 3 | 0 | 6.57 | — | 0.45 | 0.77 | 0.63 |
| pico8 | recorder | 6,000 | 3 | 3 | 0 | 6.92 | — | 2.43 | 7.83 | 6.32 |
| pico8 | recorder | 60,000 | 3 | 3 | 0 | 6.82 | — | 22.32 | 79.07 | 63.56 |
| pico8 | recorder | 600,000 | 3 | 3 | 0 | 6.90 | — | 224.51 | 798.75 | 646.61 |
| pico8 | retaining | 600 | 3 | 3 | 0 | 9.08 | — | 0.20 | 0.77 | — |
| pico8 | retaining | 6,000 | 3 | 3 | 0 | 42.75 | — | 1.76 | 7.83 | — |
| pico8 | retaining | 60,000 | 3 | 3 | 0 | 381.47 | — | 17.27 | 79.07 | — |
| pico8 | retaining | 600,000 | 1 | 0 | 1 | — | 1024.34 | — | — | — |
| tic80 | normalizer_null | 600 | 3 | 3 | 0 | 5.39 | — | 0.15 | 1.01 | — |
| tic80 | normalizer_null | 6,000 | 3 | 3 | 0 | 5.41 | — | 1.30 | 10.24 | — |
| tic80 | normalizer_null | 60,000 | 3 | 3 | 0 | 5.39 | — | 12.89 | 103.48 | — |
| tic80 | normalizer_null | 600,000 | 3 | 3 | 0 | 5.51 | — | 128.49 | 1045.63 | — |
| tic80 | recorder | 600 | 3 | 3 | 0 | 6.44 | — | 0.35 | 1.01 | 0.81 |
| tic80 | recorder | 6,000 | 3 | 3 | 0 | 6.72 | — | 2.13 | 10.24 | 8.20 |
| tic80 | recorder | 60,000 | 3 | 3 | 0 | 6.44 | — | 19.82 | 103.48 | 82.56 |
| tic80 | recorder | 600,000 | 3 | 3 | 0 | 6.47 | — | 199.97 | 1045.63 | 840.21 |
| tic80 | retaining | 600 | 3 | 3 | 0 | 11.01 | — | 0.15 | 1.01 | — |
| tic80 | retaining | 6,000 | 3 | 3 | 0 | 61.02 | — | 1.41 | 10.24 | — |
| tic80 | retaining | 60,000 | 3 | 3 | 0 | 565.03 | — | 13.80 | 103.48 | — |
| tic80 | retaining | 600,000 | 1 | 0 | 1 | — | 1024.40 | — | — | — |

## Figures

- `memory-vs-run-length.svg`
- `evidence-volume-vs-run-length.svg`

## Interpretation

chip8: peak RSS grew materially in at least one mode over the measured run lengths; inspect the table and source before making a bounded-memory claim.

pico8: peak RSS grew materially in at least one mode over the measured run lengths; inspect the table and source before making a bounded-memory claim.

tic80: peak RSS grew materially in at least one mode over the measured run lengths; inspect the table and source before making a bounded-memory claim.

The CHIP-8 cleanup removed retained per-frame hash/metric histories and whole-run native event accumulation. Its engine now keeps scalar event counters; selected frame-derived motifs are produced by the online bundle normalizer from requested frame artifacts. The measurement supports bounded observed RSS for these workloads and this host, not a general proof; allocator profiling was unavailable.

Recorder encoded bytes grow with run length and are reported separately from RSS. Resource-limited trials retain their trigger, sampled worker high-water RSS, temporary recorder-tree size, and elapsed time in the raw result, but have no completed execution or evidence receipt. Results are specific to the listed fixtures/configurations and this WSL2 host, not a cross-host benchmark.
