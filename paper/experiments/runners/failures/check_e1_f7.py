#!/usr/bin/env python3
"""Audit F7 from the allow-incomplete recordings produced by F6."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if p.name == "experiments")))
import paths as _paths

import argparse
import json
from pathlib import Path


def audit(source_dir: Path) -> dict[str, object]:
    rows = []
    for path in sorted(source_dir.glob("*-allow_incomplete-r*.json")):
        trial = json.loads(path.read_text())
        result = trial["result"]
        recorder = result["recorder_finalization"].get("result") or {}
        evidence = result["evidence_fulfillment"]
        published = result.get("published_run") or {}
        files = set(trial["file_paths_before_cleanup"])
        channel = next(
            (
                item
                for item in evidence.get("channels", [])
                if item.get("channel") == "normalized_events"
            ),
            {},
        )
        checks = {
            "machine_completed": result["machine_execution"]["status"] == "completed",
            "evidence_incomplete": evidence["status"] == "incomplete",
            "recording_complete": recorder.get("status") == "complete" and recorder.get("finalized"),
            "recorder_reports_incomplete_evidence": recorder.get("evidence_status") == "incomplete",
            "evidence_receipt_published": recorder.get("evidence_receipt_published") is True,
            "published": result["publication"]["status"] == "published" and published.get("published") is True,
            "receipt_files_present": {
                "published/evidence-receipt.json",
                "published/recorder-receipt.json",
            }.issubset(files),
            "overflow_channel_truncated_after_one_event": channel.get("status") == "truncated" and channel.get("item_count") == 1,
        }
        rows.append(
            {
                "source": path.name,
                "machine": trial["machine"],
                "repetition": trial["repetition"],
                "checks": checks,
            }
        )
        if not all(checks.values()):
            raise SystemExit(f"unexpected F7 outcome in {path}: {checks}")
    if len(rows) != 9:
        raise SystemExit(f"expected 9 allow-incomplete F6 trials, found {len(rows)}")
    return {
        "case": "F7",
        "source": "F6 allow-incomplete trials; no additional executions",
        "count": len(rows),
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(audit(args.source_dir), indent=2, sort_keys=True) + "\n")
    print("F7 passed: 9 finalized, published recordings with incomplete evidence")


if __name__ == "__main__":
    main()
