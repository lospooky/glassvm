# Run-length memory and evidence summary

Completed trials reached the requested frame count. Across completed modes, machine results are checked for matching frame/cycle totals, boot outcome, and termination within each machine and run length.
Peak RSS is the per-process Linux `VmHWM`. Repetition counts follow the per-mode schedule in `experiment.json`; resource-limited trials are reported separately and are not plotted as completed target lengths.
Evidence bytes are logical receipt totals. Encoded bytes are reported separately from finalized recorder receipts.

| Machine | Mode | Frames | Attempts | Completed | Resource-limited | Completed RSS median (MiB) | Limited RSS max (MiB) | Runtime median (s) | Evidence logical (MiB) | Recorder encoded (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| chip8 | disabled | 600 | 3 | 3 | 0 | 5.23 | — | 0.05 | 0.00 | — |
| chip8 | disabled | 6,000 | 3 | 3 | 0 | 5.28 | — | 0.05 | 0.00 | — |
| chip8 | disabled | 60,000 | 3 | 3 | 0 | 5.28 | — | 0.10 | 0.00 | — |
| chip8 | disabled | 600,000 | 1 | 1 | 0 | 5.25 | — | 0.75 | 0.00 | — |
| chip8 | events_null | 600 | 3 | 3 | 0 | 5.32 | — | 0.10 | 1.40 | — |
| chip8 | events_null | 6,000 | 3 | 3 | 0 | 5.27 | — | 0.60 | 14.12 | — |
| chip8 | events_null | 60,000 | 3 | 3 | 0 | 5.27 | — | 5.57 | 142.43 | — |
| chip8 | events_null | 600,000 | 1 | 1 | 0 | 5.30 | — | 55.86 | 1436.59 | — |
| chip8 | normalizer_null | 600 | 3 | 3 | 0 | 5.27 | — | 0.10 | 1.67 | — |
| chip8 | normalizer_null | 6,000 | 3 | 3 | 0 | 5.22 | — | 0.65 | 16.88 | — |
| chip8 | normalizer_null | 60,000 | 3 | 3 | 0 | 5.27 | — | 6.42 | 170.28 | — |
| chip8 | normalizer_null | 600,000 | 1 | 1 | 0 | 5.28 | — | 63.93 | 1717.34 | — |
| chip8 | recorder | 600 | 3 | 3 | 0 | 6.40 | — | 0.25 | 1.67 | 1.33 |
| chip8 | recorder | 6,000 | 3 | 3 | 0 | 6.28 | — | 1.78 | 16.88 | 13.37 |
| chip8 | recorder | 60,000 | 3 | 3 | 0 | 6.36 | — | 17.04 | 170.28 | 135.36 |
| chip8 | recorder | 600,000 | 1 | 0 | 1 | — | 6.45 | — | — | — |
| pico8 | disabled | 600 | 3 | 3 | 0 | 5.32 | — | 0.15 | 0.00 | — |
| pico8 | disabled | 6,000 | 3 | 3 | 0 | 5.37 | — | 1.46 | 0.00 | — |
| pico8 | disabled | 60,000 | 3 | 3 | 0 | 5.40 | — | 14.60 | 0.00 | — |
| pico8 | disabled | 600,000 | 1 | 1 | 0 | 5.34 | — | 143.99 | 0.00 | — |
| pico8 | events_null | 600 | 3 | 3 | 0 | 5.36 | — | 0.20 | 0.49 | — |
| pico8 | events_null | 6,000 | 3 | 3 | 0 | 5.59 | — | 1.56 | 4.99 | — |
| pico8 | events_null | 60,000 | 3 | 3 | 0 | 5.61 | — | 15.21 | 50.47 | — |
| pico8 | events_null | 600,000 | 1 | 1 | 0 | 5.61 | — | 149.71 | 510.43 | — |
| pico8 | normalizer_null | 600 | 3 | 3 | 0 | 5.32 | — | 0.20 | 0.77 | — |
| pico8 | normalizer_null | 6,000 | 3 | 3 | 0 | 5.59 | — | 1.71 | 7.83 | — |
| pico8 | normalizer_null | 60,000 | 3 | 3 | 0 | 5.64 | — | 16.96 | 79.07 | — |
| pico8 | normalizer_null | 600,000 | 1 | 1 | 0 | 5.60 | — | 166.49 | 798.75 | — |
| pico8 | recorder | 600 | 3 | 3 | 0 | 6.59 | — | 0.45 | 0.77 | 0.63 |
| pico8 | recorder | 6,000 | 3 | 3 | 0 | 6.88 | — | 2.43 | 7.83 | 6.32 |
| pico8 | recorder | 60,000 | 3 | 3 | 0 | 6.90 | — | 22.39 | 79.07 | 63.56 |
| pico8 | recorder | 600,000 | 1 | 1 | 0 | 6.80 | — | 226.29 | 798.75 | 646.61 |
| tic80 | disabled | 600 | 3 | 3 | 0 | 5.20 | — | 0.05 | 0.00 | — |
| tic80 | disabled | 6,000 | 3 | 3 | 0 | 5.23 | — | 0.45 | 0.00 | — |
| tic80 | disabled | 60,000 | 3 | 3 | 0 | 5.23 | — | 4.26 | 0.00 | — |
| tic80 | disabled | 600,000 | 1 | 1 | 0 | 5.10 | — | 43.33 | 0.00 | — |
| tic80 | events_null | 600 | 3 | 3 | 0 | 5.19 | — | 0.10 | 0.74 | — |
| tic80 | events_null | 6,000 | 3 | 3 | 0 | 5.19 | — | 0.55 | 7.50 | — |
| tic80 | events_null | 60,000 | 3 | 3 | 0 | 5.41 | — | 5.17 | 75.84 | — |
| tic80 | events_null | 600,000 | 1 | 1 | 0 | 5.37 | — | 51.73 | 767.03 | — |
| tic80 | normalizer_null | 600 | 3 | 3 | 0 | 5.45 | — | 0.15 | 1.01 | — |
| tic80 | normalizer_null | 6,000 | 3 | 3 | 0 | 5.53 | — | 1.31 | 10.24 | — |
| tic80 | normalizer_null | 60,000 | 3 | 3 | 0 | 5.56 | — | 13.10 | 103.48 | — |
| tic80 | normalizer_null | 600,000 | 1 | 1 | 0 | 5.55 | — | 130.39 | 1045.63 | — |
| tic80 | recorder | 600 | 3 | 3 | 0 | 6.43 | — | 0.35 | 1.01 | 0.81 |
| tic80 | recorder | 6,000 | 3 | 3 | 0 | 6.69 | — | 2.13 | 10.24 | 8.20 |
| tic80 | recorder | 60,000 | 3 | 3 | 0 | 6.53 | — | 20.20 | 103.48 | 82.56 |
| tic80 | recorder | 600,000 | 1 | 1 | 0 | 6.74 | — | 200.20 | 1045.63 | 840.21 |

## Figures

- `memory-vs-run-length.svg`
- `evidence-volume-vs-run-length.svg`

## Interpretation

chip8: peak RSS stayed within approximately 1.5× between the shortest and longest measured runs in every mode. disabled 5.23→5.25 MiB; events_null 5.32→5.30 MiB; normalizer_null 5.27→5.28 MiB; recorder 6.40→6.36 MiB.

pico8: peak RSS stayed within approximately 1.5× between the shortest and longest measured runs in every mode. disabled 5.32→5.34 MiB; events_null 5.36→5.61 MiB; normalizer_null 5.32→5.60 MiB; recorder 6.59→6.80 MiB.

tic80: peak RSS stayed within approximately 1.5× between the shortest and longest measured runs in every mode. disabled 5.20→5.10 MiB; events_null 5.19→5.37 MiB; normalizer_null 5.45→5.55 MiB; recorder 6.43→6.74 MiB.

The CHIP-8 cleanup removed retained per-frame hash/metric histories and whole-run native event accumulation. Its engine now keeps scalar event counters; selected frame-derived motifs are produced by the online bundle normalizer from requested frame artifacts. The measurement supports bounded observed RSS for these workloads and this host, not a general proof; allocator profiling was unavailable.

Recorder encoded bytes grow with run length and are reported separately from RSS. Resource-limited trials retain their trigger, sampled worker high-water RSS, temporary recorder-tree size, and elapsed time in the raw result, but have no completed execution or evidence receipt. Results are specific to the listed fixtures/configurations and this WSL2 host, not a cross-host benchmark.
