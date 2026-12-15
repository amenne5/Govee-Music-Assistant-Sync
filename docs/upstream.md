# Submitting to Music Assistant upstream

The plugin lives in this repository. To ship with Music Assistant it has to become a pull request against
[music-assistant/server](https://github.com/music-assistant/server) (base branch `dev`), in
`music_assistant/providers/govee_lights_sync/`. This page is the working checklist; the PR is yours to open.

## Two routes

Music Assistant has two ways in (see its CONTRIBUTING.md):

1. **The server.** Installed for every user, supported by the project, reviewed. It needs: demand
   (a linked feature request), a docs PR, the provider guide and usage policy followed, passing checks and
   its own tests, and you as listed maintainer for as long as it ships.
2. **The community catalog.** You release from this repository when you want. Users install it from the
   Marketplace after enabling the community catalog. A bot checks each release; the project does not
   review the code. Start from the community-provider-template and submit with the catalog's form.

Route 2 is lighter and keeps full control of the effects. Route 1 gets the plugin to everyone. It can be
done in that order: list in the catalog first, send the PR when more people have tested it.

## AI policy (read before route 1)

The Open Home Foundation's AI policy allows AI-assisted code, but: no autonomous agents opening PRs,
the contributor must review and understand every change, and the PR description and answers to
maintainers must be in the contributor's own words. So the pull request, the discussion and every reply
come from you, not from Claude. The drafts here are notes to rewrite.

## What is prepared

- `python tools/make_upstream.py` builds `upstream/`: the provider in `music_assistant/providers/`
  and the tests in `tests/providers/`, with imports, manifest and formatting adapted to the server
  (ruff at line length 100, the server's lint rules from `tools/mass-ruff/`, Python 3.14 syntax).
  Rerun it after any change; this repository stays the source of truth.
- `docs/upstream-submission/`: draft of the music-assistant.io page, the feature request and the PR
  description.

## Steps

- [ ] Post the feature request in music-assistant/support discussions and link it.
- [ ] More people test, ideally another model. Record results in `docs/tested-devices.md`.
- [ ] Fork music-assistant/server, copy the contents of `upstream/` into a branch from `dev`.
- [ ] Run the server's setup (`scripts/setup.sh`), then `pre-commit run --all-files` and
      `pytest tests/providers/govee_lights_sync`. These have not run against a real checkout yet, only
      ruff with the server's rules, and a loose mypy pass of the code here.
- [ ] Check on the real server what this repository could not: the **Test lights** action, advanced
      entries, `depends_on` and the settings screen, on the server's current dev build.
- [ ] Docs PR against music-assistant.io `beta` (new pages go there): the page draft, plus an icon in
      `public/assets/icons/`. The server's docs CONTRIBUTING.md has the exact steps.
- [ ] Open the PR against `dev`, fill in the template in your own words, link the discussion and docs PR.
- [ ] Answer review comments yourself.
