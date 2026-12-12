# Rust sink-cost decomposition

Three repetitions at a fixed 60,000-frame workload per machine.
Lifecycle time includes machine execution plus the selected sink path; the recorder row includes finalization and publication.
The NullSink and recorder rows use identical configuration, schedule, controls, and observation request.
Process wall time is reported separately and includes process startup, preparation, and post-publication directory-size measurement.
Source checkouts recorded clean: no (exploratory; regenerate from clean pinned revisions before paper use).

| Machine | Disabled (s) | Observation + NullSink (s) | Recorder (s) | Observation delta (s, %) | Recorder delta vs NullSink (s, %) | Recorder delta vs disabled (s, %) | Evidence logical (MiB) | Recorder encoded (MiB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| chip8 | 0.073 | 6.262 | 16.804 | +6.189, +8470.6% | +10.542, +168.4% | +16.731, +22899.3% | 170.28 | 135.36 |
| pico8 | 14.372 | 16.835 | 22.175 | +2.463, +17.1% | +5.340, +31.7% | +7.804, +54.3% | 79.07 | 63.56 |
| tic80 | 4.226 | 12.847 | 20.184 | +8.621, +204.0% | +7.337, +57.1% | +15.958, +377.6% | 103.48 | 82.56 |

Process-wall medians (seconds; includes startup, preparation, and post-publication directory-size measurement):

| Machine | Disabled | Observation + NullSink | Recorder |
|---|---:|---:|---:|
| chip8 | 0.10 | 6.27 | 16.87 |
| pico8 | 14.40 | 16.86 | 22.19 |
| tic80 | 4.26 | 12.85 | 20.20 |

These are workload- and host-specific medians, not universal overhead factors. The disabled-to-NullSink contrast includes event/frame production and online normalization, while the NullSink-to-recorder contrast estimates the incremental recorder lifecycle cost. Percentages with a very small disabled baseline should be read with their absolute deltas. Recorder encoded volume is storage output, not process memory.
