# CE1 P3/P4 54-trial matrix

The six-trial pilot is excluded. This matrix contains three fresh-process repetitions per policy for each of the three frozen workloads on each machine.

| Machine | Workload | Policy | n | Events received (median) | Selected (median) | Filtered (median) | Event evidence bytes (median) | Frame bytes (median) | Bridge bytes (median) | Callback s (median) | Lifecycle s (median) | RSS MiB (median) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| chip8 | all workloads | P3 | 9 | 18478 | 882 | 17251 | 10901424 | 282211 | 11798124 | 0.005516 | 0.451 | 29.69 |
| chip8 | all workloads | P4 | 9 | 882 | 882 | 0 | 381115 | 281331 | 728188 | 0.000612 | 0.066 | 29.51 |
| chip8 | chip8_00072a250d2f | P3 | 3 | 22189 | 607 | 21582 | 10901424 | 280301 | 11798124 | 0.005748 | 0.451 | 29.69 |
| chip8 | chip8_00072a250d2f | P4 | 3 | 607 | 607 | 0 | 209035 | 279305 | 543656 | 0.000493 | 0.060 | 29.51 |
| chip8 | chip8_010f9ab220f5 | P3 | 3 | 18478 | 2568 | 15910 | 13647889 | 282300 | 14456093 | 0.005516 | 0.583 | 29.92 |
| chip8 | chip8_010f9ab220f5 | P4 | 3 | 2568 | 2568 | 0 | 1443988 | 281801 | 1838085 | 0.001127 | 0.117 | 29.68 |
| chip8 | chip8_dede54142a61 | P3 | 3 | 18133 | 882 | 17251 | 9140189 | 282211 | 9936617 | 0.005039 | 0.409 | 29.66 |
| chip8 | chip8_dede54142a61 | P4 | 3 | 882 | 882 | 0 | 381115 | 281331 | 728188 | 0.000612 | 0.066 | 29.51 |
| pico8 | all workloads | P3 | 9 | 1813 | 1200 | 613 | 886979 | 289530 | 1258556 | 0.001205 | 0.097 | 29.45 |
| pico8 | all workloads | P4 | 9 | 1200 | 1200 | 0 | 505985 | 289413 | 866437 | 0.000900 | 0.077 | 29.34 |
| pico8 | flame | P3 | 3 | 2402 | 1200 | 1202 | 1192451 | 289563 | 1583860 | 0.001696 | 2.887 | 29.64 |
| pico8 | flame | P4 | 3 | 1200 | 1200 | 0 | 506791 | 289413 | 866878 | 0.000987 | 1.032 | 29.50 |
| pico8 | hilbert-space-filling-curve | P3 | 3 | 1802 | 1200 | 602 | 882439 | 289530 | 1258556 | 0.001198 | 0.097 | 29.45 |
| pico8 | hilbert-space-filling-curve | P4 | 3 | 1200 | 1200 | 0 | 505985 | 289436 | 866437 | 0.000900 | 0.077 | 29.34 |
| pico8 | pico-8-screensaver | P3 | 3 | 1813 | 1200 | 613 | 886979 | 289367 | 1255541 | 0.001200 | 0.073 | 29.34 |
| pico8 | pico-8-screensaver | P4 | 3 | 1200 | 1200 | 0 | 504999 | 289272 | 857609 | 0.000871 | 0.064 | 29.20 |
| tic80 | all workloads | P3 | 9 | 2414 | 1800 | 614 | 1140793 | 279255 | 1679837 | 0.001592 | 0.179 | 29.86 |
| tic80 | all workloads | P4 | 9 | 1800 | 1800 | 0 | 761377 | 279197 | 1261362 | 0.001232 | 0.154 | 29.75 |
| tic80 | boing-ball-demo | P3 | 3 | 2402 | 1800 | 602 | 1133053 | 279255 | 1649221 | 0.001550 | 0.169 | 29.86 |
| tic80 | boing-ball-demo | P4 | 3 | 1800 | 1800 | 0 | 760777 | 279197 | 1261362 | 0.001199 | 0.153 | 29.75 |
| tic80 | guckidemo | P3 | 3 | 2414 | 1800 | 614 | 1140793 | 279245 | 1679837 | 0.001592 | 0.179 | 30.49 |
| tic80 | guckidemo | P4 | 3 | 1800 | 1800 | 0 | 761377 | 279186 | 1284525 | 0.001232 | 0.152 | 30.49 |
| tic80 | milky-way-in-tic-80 | P3 | 3 | 3002 | 1800 | 1202 | 1433887 | 279369 | 1891725 | 0.002007 | 2.677 | 29.56 |
| tic80 | milky-way-in-tic-80 | P4 | 3 | 1800 | 1800 | 0 | 761977 | 279275 | 1188596 | 0.001243 | 1.003 | 29.52 |

All 27 workload/repetition pairs passed the prepared-run identity, observation identity, selected-summary, and machine-result checks.

This is the approved CE1 P3/P4 paired comparison. It compares source selection with downstream online filtering on the three frozen workloads per machine; it does not measure multi-run campaign scaling.
