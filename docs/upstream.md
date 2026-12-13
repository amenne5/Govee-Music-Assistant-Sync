# Submitting to Music Assistant upstream

The plugin lives in this repository for now. To have it ship with Music Assistant, it has to become a
pull request against [music-assistant/server](https://github.com/music-assistant/server), under
`music_assistant/providers/govee_lights_sync/`. Checklist:

- [ ] Tested by at least a few people on more than one model; collect device reports first.
- [ ] Read the server's contributing and provider-development docs, and match their current provider
      structure and manifest fields (`manifest.json` here may need updating).
- [ ] Run the server's own ruff and mypy settings on the folder. The `noqa` comments here are for those.
- [ ] Settings use the server's config entry types and the strings live in `strings.json`.
- [ ] Docs page for music-assistant.io (the manifest's `documentation` link points to it).
- [ ] The tests move with the code, or are dropped if the server expects none for providers.
- [ ] No new dependencies, or each one is justified and pinned in `requirements`.
- [ ] Marked `stage: experimental` at first.
- [ ] Flashing warning kept in the docs.
- [ ] Open the pull request, and be ready to answer review comments.
