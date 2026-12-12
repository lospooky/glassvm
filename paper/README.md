# GlassVM manuscript

This directory contains the manuscript, its figures, and the materials supporting
its evaluation.

- `manuscript/`: LaTeX sources, bibliography, figures, and generated tables.
- `scripts/`: manuscript checks and figure and table generators.
- `experiments/`: the pinned runner, stage scripts, inputs, and dependencies.
- `results/0.4.0-0.3.4-final/`: compact records from the reported run.

Build the manuscript with Tectonic and the required LaTeX packages:

```sh
make -C paper draft
```

The PDF is written to `paper/build/main.pdf`. Use `make -C paper final` to
reject unresolved `TBA:` markers. To regenerate the evaluation figures from
the retained results, use a Python environment with Matplotlib and NumPy:

```sh
make -C paper section5-figures RESULTS_DIR=results/0.4.0-0.3.4-final PYTHON=/path/to/python
```

The evaluation tables and prose are maintained in LaTeX and checked against
the retained records. See [experiments/README.md](experiments/README.md) for
the full experiment runner and its dependencies.
