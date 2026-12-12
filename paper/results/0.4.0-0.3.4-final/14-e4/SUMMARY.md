# E4 observation-dependence results

Completed trials: 81/81.

| Machine | Trials | PreparedRunIdentity values | Reported execution projections | Frame-hash projections |
|---|---:|---:|---:|---:|
| chip8 | 27 | 1 | 1 | 1 |
| pico8 | 27 | 1 | 1 | 1 |
| tic80 | 27 | 1 | 1 | 1 |

An identity count of one indicates that the same prepared execution was
used across the compared observation contracts. Execution-projection
counts above one identify observation-dependent differences in common
machine metrics or the machine-fault value. Frame-hash projection counts
compare only recipes that requested fingerprint-only frame artifacts.
These comparisons do not establish equality of complete machine state;
the current result contract exposes no observation-independent final-state digest.
