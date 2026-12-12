# Python consumer sink-cost experiment

This is a host/workload-specific end-to-end lifecycle comparison. The
`observed_no_external_sink` row is not a direct `NullSink` microbenchmark;
the public provider lifecycle still applies the shared budgeted bridge.
Recorder rows include finalization and atomic publication.

| Machine | Mode | Lifecycle median [IQR] s | Paired Δ vs observed median [IQR] s | RSS median MiB | Python batches / items / logical MiB | Recorder encoded MiB | Delta vs observed (%) |
|---|---|---:|---:|---:|---:|---:|---:|
| chip8 | observation_disabled | 0.081 [0.080, 0.082] | -6.216 [-6.227, -6.144] | 30.12 | — | — | -98.7% |
| chip8 | observed_no_external_sink | 6.299 [6.225, 6.309] | — | 30.29 | — | — | 0.0% |
| chip8 | python_consumer | 8.236 [8.164, 8.282] | 2.029 [1.900, 2.057] | 30.72 | 9909.0 / 316927.0 / 174.84 | — | 30.8% |
| chip8 | rust_recorder | 16.964 [16.871, 17.119] | 10.665 [10.646, 10.810] | 30.61 | — | 131.74 | 169.3% |
| chip8 | python_consumer_and_rust_recorder | 18.836 [18.698, 18.941] | 12.516 [12.463, 12.631] | 31.20 | 9909.0 / 316927.0 / 174.84 | 131.74 | 199.1% |
| pico8 | observation_disabled | 13.947 [13.829, 14.331] | -1.847 [-2.079, -1.520] | 29.95 | — | — | -12.3% |
| pico8 | observed_no_external_sink | 15.908 [15.851, 15.965] | — | 30.28 | — | — | 0.0% |
| pico8 | python_consumer | 17.022 [17.010, 17.053] | 1.089 [1.076, 1.159] | 31.00 | 5630.0 / 180005.0 / 81.76 | — | 7.0% |
| pico8 | rust_recorder | 21.350 [21.230, 21.445] | 5.556 [5.322, 5.594] | 31.62 | — | 61.50 | 34.2% |
| pico8 | python_consumer_and_rust_recorder | 22.471 [22.103, 22.618] | 6.564 [6.252, 6.653] | 32.15 | 5630.0 / 180005.0 / 81.76 | 61.50 | 41.3% |
| tic80 | observation_disabled | 4.039 [4.018, 4.055] | -8.651 [-8.705, -8.637] | 29.48 | — | — | -68.2% |
| tic80 | observed_no_external_sink | 12.721 [12.692, 12.737] | — | 29.94 | — | — | 0.0% |
| tic80 | python_consumer | 13.921 [13.876, 13.943] | 1.167 [1.139, 1.235] | 30.51 | 7505.0 / 240005.0 / 106.99 | — | 9.4% |
| tic80 | rust_recorder | 19.763 [19.649, 19.847] | 7.042 [6.957, 7.109] | 30.68 | — | 79.81 | 55.4% |
| tic80 | python_consumer_and_rust_recorder | 21.148 [21.147, 21.188] | 8.482 [8.438, 8.494] | 31.08 | 7505.0 / 240005.0 / 106.99 | 79.81 | 66.3% |

Raw trials record per-run batch/item/logical-byte counts, peak bounded
batch size, RSS high-water where available, receipts, provider metadata,
and both checkout revisions. Paired deltas use matching machine and
repetition IDs against `observed_no_external_sink`; this is a
host/workload-specific end-to-end comparison, not a universal sink cost.
Regenerate from clean pinned builds before
using these values as paper evidence.
