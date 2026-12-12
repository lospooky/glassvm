# Slice 5: selectable-observation measurements

Each cell reports the median of independent process repetitions. Raw per-run
observations remain authoritative in `raw/`; this table does not replace them.
All recipes use identical artifact/configuration/empty-schedule material per
machine and the same frame limit. Work is reported as the machine's returned
frame/cycle coordinates and termination; cycle units are machine-specific.
Evidence budgets are deliberately unbounded (all configured maxima are null).
The Python providers configure hard recorder limits of 1 MiB per block, 256
records per segment, 2 MiB per segment, and 1 MiB live buffer per channel.
A measurement is complete only when execution returns, evidence and recorder
receipts are complete, and publication succeeds. Any other outcome is retained
as an anomaly rather than treated as an ordinary overhead observation.

## Runtime, work, outcome, and total storage

The recipe ID names the exact request in `OBSERVATION_RECIPES.toml`; its
workload-specific resolved event/capability selectors are in the raw trial.
Artifact keys are the first 12 hex digits of the fixture SHA-256; full
digests and full GlassVM/machine source revisions remain in each raw trial.
At collection, the GlassVM checkout was marked dirty for experiment/docs
work and the machine checkout was clean; the exact flags are in every trial.

| Machine | Recipe/request ID | Artifact key | Source commits GVM/machines | n | Frames / cycles / termination | Evidence / recorder / publish | Prepare s median | Execute+publish s median | Worker s median | Peak RSS bytes median | Evidence items / logical bytes | Recorder records / logical bytes / encoded bytes | Blocks / segments / files | Physical directory bytes |
| --- | --- | --- | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| chip8 | all_normalized | 010f9ab220f5 | f7aa5cad/7a6e0afa | 5 | 600 / 7200 / Timeout | complete / complete / True | 0.000493 | 1.155616 | 1.217225 | 30273536 | 18478 / 13647889 | 18478 / 14017449 / 10556621 | 73 / 73 / 76 | 10683099 |
| chip8 | disabled | 010f9ab220f5 | f7aa5cad/7a6e0afa | 5 | 600 / 7200 / Timeout | complete / complete / True | 0.000494 | 0.050406 | 0.108805 | 29995008 | 0 / 0 | 0 / 0 / 0 | 0 / 0 / 3 | 84766 |
| chip8 | frame_full | 010f9ab220f5 | f7aa5cad/7a6e0afa | 5 | 600 / 7200 / Timeout | complete / complete / True | 0.000482 | 1.257591 | 1.317155 | 30425088 | 600 / 19878399 | 600 / 19884399 / 10015498 | 29 / 10 / 13 | 10106304 |
| chip8 | frame_hashes | 010f9ab220f5 | f7aa5cad/7a6e0afa | 5 | 600 / 7200 / Timeout | complete / complete / True | 0.000485 | 0.076171 | 0.136319 | 29974528 | 600 / 280259 | 600 / 286259 / 214044 | 3 / 3 / 6 | 300691 |
| chip8 | minimal | 010f9ab220f5 | f7aa5cad/7a6e0afa | 5 | 600 / 7200 / Timeout | complete / complete / True | 0.000477 | 0.053956 | 0.113091 | 30019584 | 2 / 717 | 2 / 757 / 583 | 1 / 1 / 4 | 86163 |
| chip8 | mixed | 010f9ab220f5 | f7aa5cad/7a6e0afa | 5 | 600 / 7200 / Timeout | complete / complete / True | 0.000495 | 0.234737 | 0.295873 | 29986816 | 3170 / 1726597 | 3170 / 1784055 / 1364329 | 16 / 16 / 19 | 1459652 |
| chip8 | selected_native | 010f9ab220f5 | f7aa5cad/7a6e0afa | 5 | 600 / 7200 / Timeout | complete / complete / True | 0.000477 | 0.054070 | 0.112901 | 30076928 | 1 / 445 | 1 / 464 / 374 | 1 / 1 / 4 | 85980 |
| chip8 | selected_normalized | 010f9ab220f5 | f7aa5cad/7a6e0afa | 5 | 600 / 7200 / Timeout | complete / complete / True | 0.000499 | 0.195409 | 0.255301 | 30003200 | 2568 / 1443988 | 2568 / 1495348 / 1148388 | 11 / 11 / 14 | 1239780 |
| chip8 | visual_capability | 010f9ab220f5 | f7aa5cad/7a6e0afa | 5 | 600 / 7200 / Timeout | complete / complete / True | 0.000520 | 0.230160 | 0.291242 | 30076928 | 3169 / 1726152 | 3169 / 1783591 / 1363955 | 15 / 15 / 18 | 1458446 |
| pico8 | all_normalized | 491888897d07 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000274 | 0.786322 | 0.847552 | 30806016 | 2402 / 1186842 | 2402 / 1234882 / 967709 | 10 / 10 / 13 | 1395271 |
| pico8 | disabled | 491888897d07 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000268 | 0.327222 | 0.387730 | 30720000 | 0 / 0 | 0 / 0 / 0 | 0 / 0 / 3 | 421621 |
| pico8 | frame_full | 491888897d07 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000285 | 1.559661 | 1.622734 | 30998528 | 600 / 20179846 | 600 / 20185846 / 10010160 | 20 / 10 / 13 | 10437674 |
| pico8 | frame_hashes | 491888897d07 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000261 | 0.363460 | 0.424982 | 30720000 | 600 / 289068 | 600 / 295068 / 224184 | 3 / 3 / 6 | 647684 |
| pico8 | minimal | 491888897d07 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000278 | 0.330774 | 0.392156 | 30765056 | 2 / 672 | 2 / 712 / 545 | 1 / 1 / 4 | 422984 |
| pico8 | mixed | 491888897d07 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000290 | 0.409024 | 0.469253 | 30781440 | 1802 / 796936 | 1802 / 827023 / 640789 | 10 / 10 / 13 | 1069588 |
| pico8 | selected_native | 491888897d07 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000260 | 0.334152 | 0.395739 | 30691328 | 1 / 538 | 1 / 557 / 464 | 1 / 1 / 4 | 422927 |
| pico8 | selected_normalized | 491888897d07 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000279 | 0.369918 | 0.429654 | 30748672 | 1200 / 506424 | 1200 / 530424 / 415640 | 5 / 5 / 8 | 840528 |
| pico8 | visual_capability | 491888897d07 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000279 | 0.410919 | 0.472453 | 30724096 | 1801 / 796395 | 1801 / 826463 / 640323 | 9 / 9 / 12 | 1068292 |
| tic80 | all_normalized | f095a8ad5344 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000259 | 0.347225 | 0.407618 | 30220288 | 3002 / 1440904 | 3002 / 1500944 / 1169053 | 12 / 12 / 15 | 1440631 |
| tic80 | disabled | f095a8ad5344 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000263 | 0.163300 | 0.222690 | 29884416 | 0 / 0 | 0 / 0 / 0 | 0 / 0 / 3 | 264499 |
| tic80 | frame_full | f095a8ad5344 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000274 | 9.865735 | 9.932302 | 35540992 | 600 / 257029067 | 600 / 257035067 / 120220554 | 300 / 150 / 153 | 120569752 |
| tic80 | frame_hashes | f095a8ad5344 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000265 | 0.262118 | 0.323249 | 30199808 | 600 / 278848 | 600 / 284848 / 213385 | 3 / 3 / 6 | 479768 |
| tic80 | minimal | f095a8ad5344 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000254 | 0.167956 | 0.227799 | 30064640 | 2 / 658 | 2 / 698 / 529 | 1 / 1 / 4 | 265846 |
| tic80 | mixed | f095a8ad5344 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000277 | 0.331804 | 0.392358 | 30183424 | 2402 / 1041299 | 2402 / 1083386 / 830664 | 13 / 13 / 16 | 1104131 |
| tic80 | selected_native | f095a8ad5344 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000257 | 0.165458 | 0.227194 | 29986816 | 1 / 409 | 1 / 428 / 346 | 1 / 1 / 4 | 265695 |
| tic80 | selected_normalized | f095a8ad5344 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000273 | 0.226578 | 0.286862 | 30154752 | 1800 / 761100 | 1800 / 797100 / 616400 | 8 / 8 / 11 | 885957 |
| tic80 | visual_capability | f095a8ad5344 | f7aa5cad/7a6e0afa | 5 | 600 / 600 / frame_limit | complete / complete / True | 0.000275 | 0.328963 | 0.389203 | 30216192 | 2401 / 1040887 | 2401 / 1082955 / 830316 | 12 / 12 / 15 | 1102944 |

## Per-channel accounting

Values are `items/evidence-logical-bytes/recorder-encoded-bytes`; recorder encoded bytes are physical-channel accounting, not the evidence receipt's logical size.

| Machine | Recipe | Normalized | Native | Frames | Capabilities | Snapshots | Input values |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| chip8 | all_normalized | 18478/13647889/10556621 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| chip8 | disabled | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| chip8 | frame_full | 0/0/n/a | 0/0/n/a | 600/19878399/10015498 | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| chip8 | frame_hashes | 0/0/n/a | 0/0/n/a | 600/280259/214044 | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| chip8 | minimal | 2/717/583 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| chip8 | mixed | 2568/1443988/1148388 | 1/445/374 | 600/281801/215178 | 1/363/389 | 0/0/n/a | 0/0/n/a |
| chip8 | selected_native | 0/0/n/a | 1/445/374 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| chip8 | selected_normalized | 2568/1443988/1148388 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| chip8 | visual_capability | 2568/1443988/1148388 | 0/0/n/a | 600/281801/215178 | 1/363/389 | 0/0/n/a | 0/0/n/a |
| pico8 | all_normalized | 2402/1186842/967709 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| pico8 | disabled | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| pico8 | frame_full | 0/0/n/a | 0/0/n/a | 600/20179846/10010160 | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| pico8 | frame_hashes | 0/0/n/a | 0/0/n/a | 600/289068/224184 | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| pico8 | minimal | 2/672/545 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| pico8 | mixed | 1200/506793/415733 | 1/541/466 | 600/289409/224371 | 1/193/219 | 0/0/n/a | 0/0/n/a |
| pico8 | selected_native | 0/0/n/a | 1/538/464 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| pico8 | selected_normalized | 1200/506424/415640 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| pico8 | visual_capability | 1200/506793/415733 | 0/0/n/a | 600/289409/224371 | 1/193/219 | 0/0/n/a | 0/0/n/a |
| tic80 | all_normalized | 3002/1440904/1169053 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| tic80 | disabled | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| tic80 | frame_full | 0/0/n/a | 0/0/n/a | 600/257029067/120220554 | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| tic80 | frame_hashes | 0/0/n/a | 0/0/n/a | 600/278848/213385 | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| tic80 | minimal | 2/658/529 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| tic80 | mixed | 1800/761377/616470 | 1/412/348 | 600/279281/213595 | 1/229/251 | 0/0/n/a | 0/0/n/a |
| tic80 | selected_native | 0/0/n/a | 1/409/346 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| tic80 | selected_normalized | 1800/761100/616400 | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a | 0/0/n/a |
| tic80 | visual_capability | 1800/761377/616470 | 0/0/n/a | 600/279281/213595 | 1/229/251 | 0/0/n/a | 0/0/n/a |

## Anomalies and interpretation

- None detected by the mechanical checks.

Runtime medians are descriptive for this host and these finite workloads;
the isolated-process high-water RSS includes interpreter/provider startup,
and is not an allocation-only or bounded-memory claim. Physical directory
bytes include recorder framing and metadata; evidence logical bytes do not.
