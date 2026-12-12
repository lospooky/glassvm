# Changelog

All notable changes to GlassVM are recorded here. This changelog follows
[Keep a Changelog] and the project uses [Semantic Versioning]. Dates are the
creation dates of the corresponding Git tags; package versions and source
revisions are defined by those tags and their release workflows.

## [Unreleased]

### Documentation

- Added a self-contained CHIP-8 getting-started tutorial and reorganized the
  documentation around user tasks, reference material, and maintenance.
- Consolidated release instructions into one maintainer guide; removed stale
  release snapshots and overlapping contract/concepts pages.
- Clarified the reading and querying guide so it focuses on caller-supplied
  event collections.

## [v0.4.0] — 2026-11-15

### Changed

- Validate requested normalized event kinds during preparation.
- Separate recorder failures from machine-execution and evidence-delivery
  outcomes, including recorder write and finalization failures.

## [v0.3.2] — 2026-11-08

### Changed

- Report recorder finalization separately from publication.
- Keep recorder write failures out of evidence-delivery failure accounting.
- Add checks for execution, evidence, and publication failure outcomes.

## [v0.3.1] — 2026-10-26

### Added

- Add project documentation and a benchmark for Python emission consumers.

## [v0.3.0] — 2026-10-12

### Added

- Include the prepared execution identity in run provenance.

### Changed

- Make the GlassVM release workflow safe to retry when some artifacts have
  already been published.

## [v0.2.0] — 2026-10-12

### Added

- Add bounded, synchronous Python emission consumers with owned batches.
- Build facade wheels for CPython 3.12, 3.13, and 3.14 from a source
  distribution.

### Changed

- Release GlassVM packages independently from the machine-provider packages.

## [v0.1.2] — 2026-10-08

### Added

- Bound recorder accounting with fixed per-channel counters and validate
  aggregate totals in recorder receipt schema 1.1.0.
- Build PyPI-compatible facade wheels.

## [v0.1.1] — 2026-10-07

### Added

- Add release automation and package metadata for the public Rust crates and
  generic Python facade.
- Support Python 3.12 through 3.14.

### Changed

- Enforce capability-output budgets and reject legacy Python provider
  protocols.
- Remove obsolete core capability constants and finalize the generic facade's
  package identity.

The separate [`python-v0.1.1`] tag was also created on 2026-10-07 for the
facade wheel build; `v0.1.1` is the unified release tag.

## [v0.1.0] — 2026-08-30

### Added

- Establish the standalone GlassVM workspace with the machine-neutral Rust
  crates and generic Python facade.

### Changed

- Move machine implementations and provider wheels to the companion
  `glassvm-machines` repository.

[Keep a Changelog]: https://keepachangelog.com/en/1.1.0/
[Semantic Versioning]: https://semver.org/spec/v2.0.0.html
[Unreleased]: https://github.com/lospooky/glassvm/compare/v0.4.0...main
[v0.4.0]: https://github.com/lospooky/glassvm/compare/v0.3.2...v0.4.0
[v0.3.2]: https://github.com/lospooky/glassvm/compare/v0.3.1...v0.3.2
[v0.3.1]: https://github.com/lospooky/glassvm/compare/v0.3.0...v0.3.1
[v0.3.0]: https://github.com/lospooky/glassvm/compare/v0.2.0...v0.3.0
[v0.2.0]: https://github.com/lospooky/glassvm/compare/v0.1.2...v0.2.0
[v0.1.2]: https://github.com/lospooky/glassvm/compare/v0.1.1...v0.1.2
[v0.1.1]: https://github.com/lospooky/glassvm/compare/v0.1.0...v0.1.1
[v0.1.0]: https://github.com/lospooky/glassvm/tree/v0.1.0
[`python-v0.1.1`]: https://github.com/lospooky/glassvm/tree/python-v0.1.1
