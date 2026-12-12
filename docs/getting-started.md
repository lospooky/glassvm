# Getting started

This guide runs a small CHIP-8 program, selects evidence, and optionally records
it. It needs Python 3.12 or newer and an installed CHIP-8 provider. The
`glassvm` facade discovers providers; it does not contain a machine itself.

## Install

In a new virtual environment, install the CHIP-8 selector from the companion
machine distribution:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install 'glassvm-machines[chip8]'
```

The selector installs the facade and CHIP-8 provider. To use all three providers,
install `glassvm-machines[all]`. See the [machine repository](https://github.com/lospooky/glassvm-machines)
for individual providers, artifact formats, and machine-specific options.

## Run and observe a program

From a checkout of this repository, run:

```sh
python examples/chip8_observation.py
```

The program sets and increments a CHIP-8 register in a loop; it needs no
external ROM or input. It runs for 60 frames. The request selects normalized
frame-completion events and frame fingerprints, and a Python consumer counts
the delivered emission kinds. The output reports the statuses separately;
for a successful run, execution is `completed`, evidence and Python delivery
are `complete`, and recording and publication are `not_requested`.

The example's explicit observation dictionary makes the selection visible.
For each channel, inspect `result["evidence_fulfillment"]["channels"]` to see
whether it was requested, its status, and item and byte counts. A successful
receipt accounts for the observation; it does not establish whether an
unobserved behavior happened.

## Retain a run

To keep the selected evidence, provide a destination that does not exist:

```sh
python examples/chip8_observation.py --record runs/example-001
```

On success, recorder finalization reports `finalized`, publication reports
`published`, and the example prints the published path.
Examine each status independently: a completed machine execution alone does
not imply a published recording. Use a new destination for each run. See
[Recording](recording.md) for staging, receipts, and reading records.

If discovery cannot find CHIP-8, confirm that you installed the provider in
the active environment. To inspect discovered providers:

```sh
python -c 'import glassvm; print(glassvm.Runtime.discover().bundles())'
```

Continue with [Core concepts](concepts.md), [Observations](observations.md),
and the [Python guide](python.md).
