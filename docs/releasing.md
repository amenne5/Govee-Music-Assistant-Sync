# Releasing

1. Move the `[Unreleased]` notes in `CHANGELOG.md` under a new version heading with the date.
2. Set `version` in `pyproject.toml` to match.
3. Merge to `main` once CI is green.
4. Tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`.
5. Create a GitHub release from the tag and paste in the changelog section.
