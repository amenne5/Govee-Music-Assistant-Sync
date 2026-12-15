# Releasing

1. Move the `[Unreleased]` notes in `CHANGELOG.md` under a new version heading with the date.
2. Set `version` in `pyproject.toml` to match.
3. Merge to `main` once CI is green.
4. On GitHub, draft a new release with a new tag `vX.Y.Z` on `main`, paste in the changelog section, and
   publish it.
5. The Release workflow then attaches `govee_lights_sync-vX.Y.Z.zip`. Check that it is on the release.

The Home Assistant OS install script installs the newest `vX.Y.Z` tag, so publishing the release is what
ships it to those users. Keep tags in that exact form.
