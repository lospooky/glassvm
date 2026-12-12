"""Run a tiny CHIP-8 program and consume selected evidence online."""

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", help="new destination directory for a published run")
    args = parser.parse_args()

    # Select frame-completion events and frame fingerprints.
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
    sink = CounterSink()
    runtime = glassvm.Runtime.discover()
    # Set V0 to 1, increment it, and loop; no input is needed.
    program = bytes.fromhex("600170011202")
    prepared = runtime.prepare(
        "chip8",
        program,
        observation=observation,
        execution_controls={"frame_limit": 60, "step_limit": None, "bundle_limits": []},
    )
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
    if result["published_run"] is not None:
        print("published run:", result["published_run"]["path"])


if __name__ == "__main__":
    main()
