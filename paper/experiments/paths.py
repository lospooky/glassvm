"""Paths shared by the paper experiment runners and consumers."""

from pathlib import Path

EXPERIMENTS = Path(__file__).resolve().parent
PAPER = EXPERIMENTS.parent
REPOSITORY = PAPER.parent
CONFIG = EXPERIMENTS / "config"
RUNNERS = EXPERIMENTS / "runners"
CONSUMERS = EXPERIMENTS / "consumers"
