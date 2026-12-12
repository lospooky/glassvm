# Releasing GlassVM packages

This guide describes the release responsibilities and checks for the two
GlassVM repositories. It does not pin a current version: package manifests and
the release tag are the source of truth for each release.

## Package ownership

- The `glassvm` repository owns five machine-neutral Rust crates and the
generic `glassvm` Python facade. Its release tag must match the versions in
those package manifests.
- The `glassvm-machines` repository owns the CHIP-8, PICO-8, and TIC-80 provider
packages and the metadata-only `glassvm-machines` selector. Its tag must match
the versions in those manifests.
- The two repositories release independently. The machine repository selects
published GlassVM dependencies; version numbers across repositories do not
need to match.

The selector's extras (`chip8`, `pico8`, `tic80`, and `all`) pin the tested
provider combinations. Update those selections with the provider release.

## Release sequence

1. Merge the intended source and documentation changes. Update package
   versions and dependency lockfiles in the repository being released. Confirm
   the machine packages depend on a published, compatible GlassVM version.
2. Run the repository's CI checks and review the release tag target. The
   workflows reject tags that do not match the package versions.
3. Create and push a `vMAJOR.MINOR.PATCH` tag for that repository.
4. Follow the tagged run of that repository's release workflow. The GlassVM
   workflow validates and tests the workspace, builds distributions, publishes
   its Rust crates in dependency order, then publishes the Python facade. The
   machine workflow validates and tests the providers, builds their
   distributions, publishes the providers, then publishes the selector.
5. Confirm the workflow completed and the expected artifacts are available on
   their package indexes. The tag identifies the source revision; the workflow
   and package indexes document publication.

A Git tag triggers these workflows; a GitHub Release page is not required by
the automation.

## Workflows

- [GlassVM release workflow](../../.github/workflows/release.yml)
- [Machine bundle release workflow](https://github.com/lospooky/glassvm-machines/blob/main/.github/workflows/release.yml)
- [GlassVM CI workflow](../../.github/workflows/ci.yml)
- [Machine bundle CI workflow](https://github.com/lospooky/glassvm-machines/blob/main/.github/workflows/ci.yml)
