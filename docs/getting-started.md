# Getting started

This tutorial runs a small CHIP-8 program, selects evidence, and optionally
records it. It needs Python 3.12 or newer and an installed CHIP-8 provider.
The generic `glassvm` facade discovers providers; it does not contain a machine
implementation.

## Install

In a new virtual environment, install the CHIP-8 provider selection:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install 'glassvm-machines[chip8]'
```

The selector installs the facade and CHIP-8 provider. To install all three
providers, use `glassvm-machines[all]`. See the
[`glassvm-machines` repository](https://github.com/lospooky/glassvm-machines)
for machine-specific artifact formats and options.

## Run and observe

Save the following complete script as `getting_started.py`:

```python
import argparse
from collections import Counter

import glassvm


class CounterSink:
    def __init__(self):
        self.kinds = Counter()

    def emit_batch(self, emissions):
        self.kinds.update(item["kind"] for item in emissions)

    def record_capability_outputs(self, outputs):
        pass

    def record_capability_receipts(self, receipts):
        pass


parser = argparse.ArgumentParser()
parser.add_argument("--record", help="new destination directory for a published run")
args = parser.parse_args()

observation = {
    "schema_version": {"major": 2, "minor": 1, "patch": 0},
    "guarantee": "summary",
    "normalized_events": {
        "events": {"kinds": ["frame_completed"]},
        "access_detail": "none",
        "state_diffs": False,
    },
    "frames": {"capture": "hashes"},
    "capabilities": [],
    "native_evidence": {"enabled": False, "all": False, "kinds": []},
    "snapshots": {"capture": "none"},
    "input_value_evidence": {"enabled": False},
    "budgets": {},
    "overflow": "fail",
}

runtime = glassvm.Runtime.discover()
# Set V0 to 1, increment it, and loop; no input or external ROM is needed.
program = bytes.fromhex("600170011202")
prepared = runtime.prepare(
    "chip8",
    program,
    observation=observation,
    execution_controls={"frame_limit": 60, "step_limit": None, "bundle_limits": []},
)
sink = CounterSink()
recorder = glassvm.FileRecorder(args.record) if args.record else None
result = prepared.execute(sinks=[sink], file_recorder=recorder)

for key in (
    "machine_execution",
    "evidence_fulfillment",
    "python_sink_delivery",
    "recorder_finalization",
    "publication",
):
    print(f"{key}: {result[key]['status']}")
print("emissions:", dict(sink.kinds))
print("evidence channels:", result["evidence_fulfillment"]["channels"])
if result["published_run"] is not None:
    print("published run:", result["published_run"]["path"])
```

Run without recording:

```sh
python getting_started.py
```

The program runs for 60 frames. Its request selects normalized frame-completion
events and frame fingerprints; the consumer counts delivered emission kinds.
The result reports machine execution, evidence fulfillment, consumer delivery,
recorder finalization, and publication separately. The evidence receipt reports
whether the requested channels were fulfilled; it does not establish whether
an unobserved behavior happened.

To retain the evidence, choose a destination that does not already exist:

```sh
python getting_started.py --record runs/example-001
```

Use a fresh destination for each run. See [Recording](recording.md) for the
publication lifecycle and how to read the resulting run.

If discovery cannot find CHIP-8, confirm that the provider is installed in the
active environment. To inspect discovered providers:

```sh
python -c 'import glassvm; print(glassvm.Runtime.discover().bundles())'
```

Continue with [Observations](observations.md) and the [Python guide](python.md).
