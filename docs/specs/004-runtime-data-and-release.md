# SPEC-004: `runtime_data` and the v0.1.0 release

- **Status:** Complete (2026-12-17; measurement 7 = merge of `feature/release-as`; hacs/default#16649 waits for HACS review)
- **Date Created:** 2026-12-16
- **Area:** Integration code, Tooling, Docs
- **Related:** `PLAN.md` stage 4, `docs/STATUS.md`, PR #1 (`feature/rebrand-to-ktx` → `main`)

---

## 1. Summary & Motivation

SPEC-001 and SPEC-002 are closed and CI is green. Before the first release, one HA
modernization is left: the coordinator still lives in `hass.data[DOMAIN][entry_id]`, while
current HA stores per-entry objects in `entry.runtime_data` (typed, cleaned up by HA on unload).
Then the fork gets its first release, `v0.1.0`, so it can be installed through HACS instead of
`just deploy`.

PLAN stage 4 items and where they stand:

| Item | State |
| :--- | :--- |
| `ConfigFlowResult` instead of `FlowResult` | done (already in `config_flow.py`) |
| `entry.runtime_data` instead of `hass.data` | **this spec** |
| `client.pair()` handling after SPEC-002 | decided: keep `pair()` before every operation (LESSONS 2026-12-15); nothing to do |
| Config flow / coordinator tests | config flow tests exist (`tests/test_config_flow.py`); coordinator paths covered by `test_controls.py` / `test_writes.py`; nothing new here |
| Poll interval, notify instead of polling | **out of scope**: needs hardware research (does the KTX 4 send notifications?), own spec later |
| Release `v0.1.0` | **this spec** |

## 2. Non-Negotiables Checklist

- [x] No decoding changes.
- [x] No new BLE writes.
- [x] Owner measurement steps written out (section 5).
- [x] Python passes `ruff` + `ty` (`just py-check`).

## 3. Affected Files

- `custom_components/terma_blue/coordinator.py`: `type TermaBlueConfigEntry = ConfigEntry[TermaBlueCoordinator]`
- `custom_components/terma_blue/__init__.py`: `entry.runtime_data = coordinator`; unload without `hass.data`
- `button.py`, `climate.py`, `number.py`, `select.py`, `sensor.py`, `text.py`:
  `coordinator = entry.runtime_data`, entry typed as `TermaBlueConfigEntry`
- `tests/`: adjust if a test reads `hass.data`
- `pyproject.toml`: `name = "terma-blue"`, `version = "0.1.0"` (today `terma-ktx4-blue` / `1.1.0`,
  out of sync with `manifest.json` `0.1.0`)
- `CHANGELOG.md`: `## [0.1.0] - <release date>`
- `pyproject.toml`: `[tool.commitizen]`; `commitizen` in the `release` dependency group (`uv`)
- `justfile`: recipe `cz` (`just cz check` = check the commits of the current branch)
- `.github/workflows/release.yml` (new): bump + tag + GitHub release on push to `main`
- `.github/workflows/commits.yml` (new): `cz check` on pull requests
- `README.md`: short "Releases" note (Conventional Commits, merge to `main` = release)
- `docs/STATUS.md`, `docs/LESSONS.md`, `PLAN.md`

## 4. Technical Design

### Code
- `coordinator.py`: `type TermaBlueConfigEntry = ConfigEntry[TermaBlueCoordinator]` (PEP 695,
  Python 3.14).
- `async_setup_entry(hass, entry: TermaBlueConfigEntry)`: `entry.runtime_data = coordinator`
  instead of `hass.data.setdefault(...)`.
- `async_unload_entry`: on success `await entry.runtime_data.async_shutdown()`; no `pop`.
- Platforms: `coordinator = entry.runtime_data`.
- `DOMAIN` stays for identifiers, services and storage keys.
- Behaviour unchanged; existing tests must pass unchanged except where they touch `hass.data`.

### Versioning
- New domain and repo, so `0.1.0` does not clash with the upstream `1.0.x` releases
  (SPEC-001 decision). `manifest.json` already says `0.1.0`; `pyproject.toml` follows.
- Tag `v0.1.0` on `main` after PR #1 is merged. HACS shows releases, so the GitHub release
  is what users install.

### Release
- Release notes = the `0.1.0` section of `CHANGELOG.md` (I prepare the text; the owner creates the
  tag and release on GitHub: Releases → Draft a new release → tag `v0.1.0` on `main`).
- No zip: HACS downloads the tagged source.
- `v0.1.0` is made by hand (the notes already exist); commitizen takes over from the next merge,
  starting at the tag `v0.1.0`.

### Automated releases (commitizen, owner decision 2026-12-17)
Owner workflow: `feature/…` branch → PR → merge to `main` → a release comes out by itself.
- `[tool.commitizen]` in `pyproject.toml`: `name = "cz_conventional_commits"`,
  `version_provider = "uv"` (reads / writes `project.version` and the project entry in `uv.lock`), `tag_format = "v$version"`,
  `version_files = ["custom_components/terma_blue/manifest.json:\"version\""]` (line regex, works
  for JSON), `update_changelog_on_bump = true`, incremental changelog (the hand-written 0.1.0
  section and the upstream history stay below). `major_version_zero` dropped 2026-12-17 (owner
  plans 1.0): a breaking change bumps the major version.
- Bumps: `fix:` / `perf:` → patch, `feat:` → minor; `docs:`, `chore:`, `refactor:`, `test:`,
  `ci:` alone → no release.
- `Release-As: X.Y.Z` footer (owner decision 2026-12-17, for 1.0.0): the workflow reads it from the
  commits since the last tag and passes it to `cz bump X.Y.Z`; the CHANGELOG section still lists
  the commits of the PR. A manual `workflow_dispatch` was rejected: after the bot's bump commit
  there is nothing since the tag and `cz bump 1.0.0` fails with "No commits found" (exit 3).
- `.github/workflows/release.yml` on push to `main`: `astral-sh/setup-uv`, then
  `uv run --only-group release cz bump` (bump, CHANGELOG, commit `bump: version X → Y`, tag), push
  with `permissions: contents: write` (no `commitizen-action`: it installs with pip; owner: uv only);
  then `gh release create vY --notes <the new CHANGELOG section>` (full release for HACS). No
  bump (nothing releasable) → no release. The bump commit is skipped by the workflow (no loop).
- Commit messages are checked twice: `just cz check` locally (commits of the branch since
  `origin/main`) and `.github/workflows/commits.yml` on every PR (`cz check --rev-range
  base..head`).
- Merge style: merge commit or rebase keeps every commit; with squash only the PR title counts
  and must be a Conventional Commit (README note).
- Not covered: branch protection on `main` (the bot pushes the bump commit; allow it if
  protection is turned on later).

### HACS default / Marketplace (owner question 2026-12-17)
HA 2026.11+ has HACS built in as the Marketplace; its catalog is `hacs/default`
(`homeassistant/components/marketplace/const.py`: `CATALOG_REPOSITORY`). Requirements
(hacs.xyz/docs/publish/include, read 2026-12-17) and our state: public repo with description,
issues, topics ✅; OSI license ✅ MIT; HACS action + hassfest without errors or ignores ✅ (must
also pass on `main`); full GitHub release ⏳ `v0.1.0`; manifest fields, domain not used by core ✅;
`brand/icon.png` ✅; PR by the repo owner from a personal account ✅.
- I prepare the line for the `integration` file (alphabetical) and the PR text (what differs
  from `johnfromul/terma_moa_blue`, which is already listed: own domain, KTX 4 support, writes,
  schedule, translations). The owner forks `hacs/default`, branches from `master`, opens the PR.
- Review takes months; the result is noted in STATUS when it comes.

## 5. Owner Measurements Needed

| # | Do | Record |
| :--- | :--- | :--- |
| 1 | After step 1: `just deploy`, then on the integration page **Reload** the heater entry once | Entities come back, no error in the log (paste any `terma_blue` error) |
| 2 | Merge PR #1 into `main` | — |
| 3 | Create the release `v0.1.0` (notes from step 3) | Link to the release |
| 4 | HACS → Terma Blue (custom repository already added, or add it) → Download `v0.1.0` → restart HA | Integration page shows version 0.1.0; heater still works; the existing entry and entities are kept |
| 5 | After step 3b: merge a branch with a `fix:` commit into `main` | The release workflow run (link), the new tag / release, `manifest.json` version in the bump commit |
| 6 | After step 3c: fork `hacs/default`, add the line, open the PR | Link to the PR |
| 7 | After step 3b+: merge it | Release run green, no release; 1.0.0 comes later with a PR that has the footer |

## 6. Verification Plan

- [x] `just py-check` (2026-12-17, clean)
- [x] `just test` (2026-12-17, 336 passed)
- [x] hassfest + HACS (CI): green on `main` before `v0.1.0` and `v0.1.1`
- [x] Owner: reload works after `runtime_data` (measurement 1, 2026-12-17)
- [x] Owner: HACS install of `v0.1.0` works (measurement 4, 2026-12-17, through the Marketplace)
- [x] (2026-12-17; bad message exits 14) `just cz check` passes on a branch with Conventional Commits and fails on a bad message
- [x] CI: the commit check runs on a PR (passed on the `feature/release-automation` PR, 2026-12-17); after the next merge with `fix:` / `feat:` the release
      workflow bumps `pyproject.toml` + `manifest.json`, adds the CHANGELOG section, tags and
      creates the GitHub release (measurement 5, 2026-12-17: v0.1.1)
- [x] Owner: the `hacs/default` PR is open (measurement 6, 2026-12-17: hacs/default#16649)

## 7. Step-by-Step Checklist

- [x] **Step 1:** (2026-12-17, 336 tests unchanged; `TermaBlueConfigEntry` in `coordinator.py`, no `hass.data` left; owner: reload works, entities come back) `runtime_data` migration (code + tests); stop for measurement 1.
- [x] **Step 2:** (2026-12-17; `terma-blue` 0.1.0, description no longer KTX-4-only, `uv.lock` updated offline) `pyproject.toml` name / version; CHANGELOG date placeholder stays until the
      release.
- [x] **Step 3:** (2026-12-17: CHANGELOG 0.1.0 completed with SPEC-002 / SPEC-009 / runtime_data and dated; PR #1 merged; release https://github.com/kudlatyamroth/ha_terma_blue/releases/tag/v0.1.0 (tag `v0.1.0` = `d336333`, full release, not pre-release); owner installed it through the Marketplace (HA UI: "Niestandardowe repozytoria" = custom repositories) without problems) Release notes text + owner instructions (measurements 2–4); set the CHANGELOG
      date when the owner creates the release.
- [x] **Step 3b:** (2026-12-17: `commitizen` 4.20 in its own `release` dependency group (default group, CI installs only it), `[tool.commitizen]` with the `uv` version provider, `just cz`, `release.yml` and `commits.yml` on `setup-uv` + `uv run --locked --only-group release` (no pip / pipx, owner 2026-12-17), README "Releases"; CHANGELOG heading `## v0.1.0 (2026-12-17)` because incremental mode does not parse `## [0.1.0] - …`; local bump in a scratch clone: 0.1.0 → 0.1.1 in pyproject + manifest + uv.lock, `docs:` only = exit 0 without bump, section above 0.1.0, notes file = new section only; owner: "Commit messages" check passed on the PR; merged; Release run green without a bump, commit or release (no feat / fix / perf); measurement 5: `fix:` merge → bot commit `bump: version 0.1.0 → 0.1.1` (15c2503) with CHANGELOG, manifest, pyproject, uv.lock; tag `v0.1.1` on it; full release https://github.com/kudlatyamroth/ha_terma_blue/releases/tag/v0.1.1 with the new section as notes) commitizen: config, dev dependency, `just cz`, `release.yml`, `commits.yml`,
      README note; stop for measurement 5 (next merge).
- [ ] **Step 3b+:** (2026-12-17, scratch clone: tag `v0.1.2`, `feat:` with `Release-As: 1.0.0` → `v1.0.0`, section lists the PR commits) `Release-As` footer in `release.yml`, `major_version_zero` dropped, README note; stop for measurement 7 (merge, no release: only `ci:` / `docs:`).
- [x] **Step 3c:** (2026-12-17: rules re-read on hacs.xyz and in `hacs/default` `checks.yml`; repo meets them (description, issues, topics, MIT, not archived, release `v0.1.1` after green HACS + hassfest on `main`; being a GitHub fork is not a rule); line and PR text in section 9; owner opened https://github.com/hacs/default/pull/16649 "Adds new integration [kudlatyamroth/ha_terma_blue]" (one line, editable, label `New default repository`; JSON / JQ / Sorted green, first run of the other checks cancelled when the label was added, second run started); review takes months) `hacs/default` line + PR text; stop for measurement 6.
- [x] **Step 4:** (2026-12-17) Full verification, LESSONS + STATUS + PLAN update.

## 8. Retro

- **Obstacles:** commitizen's incremental changelog did not see the hand-written `## [0.1.0]`
  heading; `commitizen-action` installs with pip (owner: uv only); a manual `workflow_dispatch`
  release cannot work because `main` always ends on a tagged bump commit.
- **Root cause & solution:** heading renamed to `## v0.1.0 (2026-12-17)`; workflows run `cz`
  through `setup-uv` + `uv run --only-group release` with the `uv` version provider (bumps
  `uv.lock` too); the version is chosen with a `Release-As: X.Y.Z` commit footer instead.
  Every workflow change was tried first in a scratch clone with a real `cz bump`.
- **Entries added to `docs/LESSONS.md`:** commitizen incremental headings; no pip in CI
  (commitizen-action); bot pushes start no workflow; manual bump needs commits since the tag.

## 9. `hacs/default` PR (step 3c)

Fork `hacs/default` from a personal account (the PR must be editable: keep "Allow edits by
maintainers" ticked), new branch from `master`, e.g. `add-terma-blue`. In the file `integration`
(JSON list, sorted case-insensitively) add one line between these two:

```
  "kuchel77/diskspace",
  "kudlatyamroth/ha_terma_blue",
  "kugaevsky/glowrium-ha",
```

PR title: `Add kudlatyamroth/ha_terma_blue`. Do not request reviews. Body (the repo template, filled):

```markdown
## Checklist

- [x] I've read the [publishing documentation](https://hacs.xyz/docs/publish/start).
- [x] I've added the [HACS action](https://hacs.xyz/docs/publish/action) to my repository.
- [x] (For integrations only) I've added the [hassfest action](https://developers.home-assistant.io/blog/2020/04/16/hassfest/) to my repository.
- [x] The actions are passing without any disabled checks in my repository.
- [x] I've added a link to the action run on my repository below in the links section.
- [x] I've created a new release of the repository after the validation actions were run successfully.

## Links

Link to current release: <https://github.com/kudlatyamroth/ha_terma_blue/releases/tag/v0.1.1>
Link to successful HACS action (without the `ignore` key): <https://github.com/kudlatyamroth/ha_terma_blue/actions/runs/50146826813>
Link to successful hassfest action (if integration): <https://github.com/kudlatyamroth/ha_terma_blue/actions/runs/50146826622>

## Notes

Terma Blue (`terma_blue`) controls Terma Blue electric heating elements over Bluetooth LE.
It started as a fork of `johnfromul/terma_moa_blue` (already in the default list) and is now
maintained separately: its own domain, so both can be installed side by side; decoding fixed
for the Terma KTX 4 Blue from captures; writes with read-back (modes, setpoints, timer), the
weekly schedule, heating time / energy, diagnostics, and English + Polish translations.
```

If a newer release exists when the PR is opened, use its link and the HACS / hassfest runs of the
commit before it (Actions → workflow → branch `main`).
