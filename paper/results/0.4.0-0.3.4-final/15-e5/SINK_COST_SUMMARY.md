# Rust sink-cost decomposition

Three repetitions at a fixed 60,000-frame workload per machine.
Lifecycle time includes machine execution plus the selected sink path; the recorder row includes finalization and publication.
The NullSink and recorder rows use identical configuration, schedule, controls, and observation request.
Process wall time is reported separately and includes process startup, preparation, and post-publication directory-size measurement.
Source checkouts recorded clean: no (exploratory; regenerate from clean pinned revisions before paper use).

| Machine | Disabled (s) | Observation + NullSink (s) | Recorder (s) | Observation delta (s, %) | Recorder delta vs NullSink (s, %) | Recorder delta vs disabled (s, %) | Evidence logical (MiB) | Recorder encoded (MiB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| chip8 | 0.074 | 6.391 | 16.628 | +6.318, +8584.6% | +10.237, +160.2% | +16.555, +22494.4% | 170.28 | 135.36 |
| pico8 | 14.363 | 16.971 | 22.204 | +2.608, +18.2% | +5.233, +30.8% | +7.841, +54.6% | 79.07 | 63.56 |
| tic80 | 4.309 | 12.906 | 20.427 | +8.597, +199.5% | +7.521, +58.3% | +16.118, +374.0% | 103.48 | 82.56 |

Process-wall medians (seconds; includes startup, preparation, and post-publication directory-size measurement):

| Machine | Disabled | Observation + NullSink | Recorder |
|---|---:|---:|---:|
| chip8 | 0.10 | 6.42 | 16.65 |
| pico8 | 14.41 | 17.01 | 22.23 |
| tic80 | 4.32 | 12.94 | 20.48 |

These are workload- and host-specific medians, not universal overhead factors. The disabled-to-NullSink contrast includes event/frame production and online normalization, while the NullSink-to-recorder contrast estimates the incremental recorder lifecycle cost. Percentages with a very small disabled baseline should be read with their absolute deltas. Recorder encoded volume is storage output, not process memory.
