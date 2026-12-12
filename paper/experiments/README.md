# Paper experiments

This directory contains the final experiment runner, workload and observation
requests, stage-specific runners, and analysis scripts for the GlassVM paper.
The final pinned run records are in
[`../results/0.4.0-0.3.4-final/`](../results/0.4.0-0.3.4-final/).

## Reproduce the full run

From the GlassVM repository root, with Python 3.12 and `uv` installed, provide
the path to a `glassvm-machines` checkout and a new results directory outside
both repositories:

```sh
uv run --locked --project paper/experiments --python 3.12 \
  python paper/experiments/run_paper.py all \
  --machines-root /path/to/glassvm-machines \
  --results-root /path/to/new-results-directory
```

The runner uses the published GlassVM `0.4.0` facade and machine providers
`0.3.4`. It checks the package tags and pinned fixture digests, records a
manifest and trial data for each stage, and stops if a stage has an unexpected
outcome. It does not silently retry or replace trials.

The runner and its stage-specific scripts define the evaluated settings and
outcome handling. The checked-in final records are the values used by the
current manuscript; earlier pilots and intermediate runs are not part of this
result set.

## Layout

- `config/` contains workload, observation, and result definitions.
- `runners/` groups observation, resource, failure, comparison, and cohort stages.
- `consumers/` contains Glass Garden and Glass Relay.
- `tests/` checks the experiment harness and consumers.

Run the experiment checks in the locked Python environment:

```sh
uv run --locked --project paper/experiments python -m unittest discover \
  -s paper/experiments/tests -p 'test_*.py'
```
