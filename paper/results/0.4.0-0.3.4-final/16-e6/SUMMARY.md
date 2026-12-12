# Python consumer sink-cost experiment

This is a host/workload-specific end-to-end lifecycle comparison. The
`observed_no_external_sink` row is not a direct `NullSink` microbenchmark;
the public provider lifecycle still applies the shared budgeted bridge.
Recorder rows include finalization and atomic publication.

| Machine | Mode | Lifecycle median [IQR] s | Paired Δ vs observed median [IQR] s | RSS median MiB | Python batches / items / logical MiB | Recorder encoded MiB | Delta vs observed (%) |
|---|---|---:|---:|---:|---:|---:|---:|
| chip8 | observation_disabled | 0.081 [0.081, 0.083] | -6.444 [-6.460, -6.402] | 30.15 | — | — | -98.8% |
| chip8 | observed_no_external_sink | 6.526 [6.483, 6.543] | — | 30.30 | — | — | 0.0% |
| chip8 | python_consumer | 8.253 [8.180, 8.311] | 1.741 [1.635, 1.783] | 30.79 | 9909.0 / 316927.0 / 174.84 | — | 26.5% |
| chip8 | rust_recorder | 16.809 [16.619, 16.878] | 10.236 [10.076, 10.378] | 30.67 | — | 131.74 | 157.6% |
| chip8 | python_consumer_and_rust_recorder | 18.914 [18.772, 19.024] | 12.396 [12.296, 12.497] | 31.11 | 9909.0 / 316927.0 / 174.84 | 131.74 | 189.8% |
| pico8 | observation_disabled | 13.723 [13.664, 13.736] | -2.216 [-2.716, -1.970] | 29.94 | — | — | -14.3% |
| pico8 | observed_no_external_sink | 16.007 [15.769, 16.333] | — | 30.28 | — | — | 0.0% |
| pico8 | python_consumer | 16.912 [16.818, 16.993] | 0.982 [0.545, 1.081] | 30.94 | 5630.0 / 180005.0 / 81.76 | — | 5.7% |
| pico8 | rust_recorder | 21.481 [21.271, 21.664] | 5.493 [4.947, 5.748] | 31.51 | — | 61.50 | 34.2% |
| pico8 | python_consumer_and_rust_recorder | 22.238 [22.010, 22.425] | 6.183 [5.731, 6.574] | 32.07 | 5630.0 / 180005.0 / 81.76 | 61.50 | 38.9% |
| tic80 | observation_disabled | 4.015 [3.981, 4.040] | -8.560 [-8.623, -8.529] | 29.58 | — | — | -68.1% |
| tic80 | observed_no_external_sink | 12.578 [12.553, 12.651] | — | 29.97 | — | — | 0.0% |
| tic80 | python_consumer | 13.896 [13.794, 13.936] | 1.288 [1.235, 1.347] | 30.44 | 7505.0 / 240005.0 / 106.99 | — | 10.5% |
| tic80 | rust_recorder | 19.830 [19.691, 19.934] | 7.248 [7.102, 7.340] | 30.69 | — | 79.81 | 57.7% |
| tic80 | python_consumer_and_rust_recorder | 21.426 [21.347, 21.483] | 8.871 [8.738, 8.888] | 31.24 | 7505.0 / 240005.0 / 106.99 | 79.81 | 70.3% |

Raw trials record per-run batch/item/logical-byte counts, peak bounded
batch size, RSS high-water where available, receipts, provider metadata,
and both checkout revisions. Paired deltas use matching machine and
repetition IDs against `observed_no_external_sink`; this is a
host/workload-specific end-to-end comparison, not a universal sink cost.
Regenerate from clean pinned builds before
using these values as paper evidence.
