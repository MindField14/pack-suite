# cc-switch 多 agent 技能投递层

Scope: this machine's skills are centrally stored and delivered by cc-switch; Hermes is one of several delivery targets. Governance that only touches `%LOCALAPPDATA%/hermes/skills` is invisible to this layer and gets reverted.

## Estate map

- Store: `~/.cc-switch/skills/<directory>/SKILL.md` (+ `references/`, `scripts/`)
- Registry: `~/.cc-switch/cc-switch.db`, table `skills`
- Delivery targets: `~/.claude/skills/`, `~/.codex/skills/`, `%LOCALAPPDATA%/hermes/skills/`, `~/.config/opencode/skills/`
- Backups: `~/.cc-switch/skill-backups/<ts>_<name>/{meta.json, skill/SKILL.md}`; `~/.cc-switch/backups/` for db copies
- Log: `~/.cc-switch/logs/cc-switch.log`

## db columns that matter

`name`, `directory`, `description`, `content_hash`, and the per-app flags `enabled_claude` / `enabled_codex` / `enabled_gemini` / `enabled_opencode` / `enabled_hermes` / `enabled_grokbuild` / `enabled_mcode`.

An `enabled_<app>=1` row is both the delivery trigger and the removal scope for that app. **`name` in the db can lag the skill's frontmatter `name`** after a frontmatter rename (three skills renamed from a shared name stayed registered under the old one) — match db rows by `directory`, not `name`, and expect a `WHERE name IN (...)` query to silently miss rows.

## Operations

### Make a Hermes-side removal survive the next sync

Deleting or archiving a skill inside Hermes is undone when cc-switch re-copies that skill from the store. Flip the delivery bit so the store stops sending it:

```sql
UPDATE skills SET enabled_hermes=0 WHERE directory IN (...)
```

Write path: close the app, copy `cc-switch.db` (plus `-wal` and `-shm`) to a backup dir, connect with `sqlite3`, `BEGIN IMMEDIATE`, update, commit, then `PRAGMA integrity_check`. Never hand-edit `content_hash` — it is not derivable by trying digest variants; let the app recompute it.

### Find skills cc-switch would re-deliver that Hermes already dropped

```sql
SELECT name, directory FROM skills WHERE enabled_hermes=1
```

Then check each `directory` for absence under the Hermes skills root. Absent yet `enabled_hermes=1` means it returns on the next sync — this catches both curator-archived skills and manually archived duplicates. The same flip cleans them up.

### Bulk deletion in the manager destroys every target

Uninstall removes a skill from every app whose `enabled_*` was 1 at the time. Verify the scope empirically before advising: read the `apps` flags in `skill-backups/<ts>_<name>/meta.json` (state at uninstall) against whether the directory still exists in each root. Before the user wipes the store, either flip all `enabled_hermes=0` or confirm a `hermes backup` exists — the store copy is not the only copy that gets removed.

### Import from a package

The app installs from ZIP. Expected layout: one top-level directory per skill, each containing `SKILL.md` — the same shape as a GitHub repo download. To produce one from the Hermes root: for each registered `skill_name`, locate the directory holding its `SKILL.md` (top-level directory first, else the nested category dir), stage all of them flat, and zip with each skill dir as a top-level entry. Verify with `zipfile`: every top-level entry must have `<name>/SKILL.md`, then run `z.testzip()`. Test-import one skill before the full set, and only after the import verifies should the user delete anything.

After import, every skill defaults to enabled — re-apply `skills.disabled` from the governance session or injection cost jumps back to its pre-governance level.

## Which channel carries updates

Three ways in, and only one of them refreshes:

| Channel | Updates flow | Note |
|---|---|---|
| Git repo subscription (the `skill_repos` table: owner / repo / branch / subscribed) | **yes** | The manager installs from it and can re-pull. Repo layout must match what it already subscribes to — one directory per skill at repo root, each with `SKILL.md` (the `anthropics/skills` shape). |
| ZIP import | no | One-shot install; re-import to refresh. |
| Hand-copying into the store | no | Needs the app closed, and `content_hash` must be recomputed by the app. |

For a library the user edits in one agent and wants everywhere, the repo subscription is the only channel worth building: `git push` on the authoring side, install/update on the manager side, version history as a side effect. Confirm the capability before committing to the plan — read `skill_repos` for existing subscriptions and grep the log; do not assume it exists.

The subscription reads the repo **anonymously** — there is no token setting in `settings.json`, and every existing subscription is a public repo — so a private repo returns `DOWNLOAD_FAILED / 404` however the name is typed. Confirm before proposing the repo route:

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://api.github.com/repos/<owner>/<repo>    # 200 readable, 404 private-or-absent
curl -s -o /dev/null -w '%{http_code}\n' https://api.github.com/repos/anthropics/skills  # control: proves the network is not the problem
```

The repo must therefore be **public**, which collides with a library holding the user's proprietary work — see the split procedure below. The name is parsed from two fields, and a blank repo field is stored as `-` and logged as `获取仓库 owner/- 技能失败 … 404`; the fix is the field, not the repo.

### Repo archive limits decide whether anything installs at all

The subscription pulls the repo as one archive under two hard-coded budgets: **128 MB** (`ARCHIVE_TOO_LARGE / limit_mb:128`) and **60 s** (`DOWNLOAD_TIMEOUT / timeout:60`). Neither appears in `settings.json` — they are not configurable. A repo whose working tree zips above the limit installs nothing and the subscription just reports `识别到 0 个技能`, so size is the first thing to verify when a fresh subscription finds zero skills.

Measure before pushing: zip the working tree excluding `.git` with `ZIP_DEFLATED` and compare against 128 MB, leaving margin because the 60 s budget is charged the same download.

Shrink without breaking the skills:

- **Downsample oversized images in place instead of deleting directories.** Skill weight is usually reference imagery, not code — images were 76% of a 159 MB tree. Scaling to a max edge of 1200 px with ffmpeg kept every filename, extension, and path intact (so `SKILL.md` references still resolve) and cut a tree ~30%:
  ```bash
  ffmpeg -i in.png -vf "scale='if(gt(iw,ih),1200,-2)':'if(gt(ih,iw),1200,-2)'" -y out.png
  ````
  Drive it from a script that probes dimensions with `ffprobe`, skips files below a size floor, replaces only when the output is smaller, and reports bytes saved. Then verify by actually zipping — deflate on already-compressed PNGs is near 1, so estimation lies.
- **Grep `SKILL.md`/`README.md` for a directory path before deleting it to save space.** A referenced directory is a functional dependency; only unreferenced `examples/` and `previews/` trees are safe to drop.
- Apply the shrink to the repo working tree only — the agent's own skills root keeps full-resolution originals.

### After a store-side wipe, measure before declaring total loss

Uninstall walks the registry, so anything with no `skills` row survives it: `.archive/`, the agent's own bundled category container dirs, and agent-created skills the manager never knew about. Check what is actually left before treating the root as gone.

Restore by extracting a flat skills zip (one directory per skill) straight into the agent's skills root. The manager's removal also hits `.claude/skills` and `.codex/skills`, so a restore aimed only at one agent leaves the others empty. A full `hermes backup` archive carries `skill-bundles/` as well — a skills-only zip does not, and bundle definitions live outside every delivery root. `config.yaml` sits outside the skills tree and survives, so the `skills.disabled` list is still on disk and must be re-applied after any re-import, which defaults every skill to enabled.

### Splitting a library that must stay partly private

The user's own skills routinely include product internals, reverse-engineering notes, and personal application material. When the distribution repo has to be public, split rather than publish everything:

1. **Scan for markers; do not judge by skill name.** Read every text file in the repo copy and match a marker set reflecting this user's exposure surface: their name and usernames, product codenames, machine-code / activation vocabulary, named crack targets, copyright-application terms, and local project paths. A skill named `frontend-design` can carry a personal path; one named `…-crack-analysis` can be a clean methodology doc. Report hits per skill with the matched line so the classification is checkable, and clear the false positives (version numbers matching an ID-card regex, example LAN addresses in third-party docs) before acting.
2. **Move the hits out of the repo copy only.** The agent's skills root and local backups are separate trees and stay untouched — verify the local root still holds every removed name after the move.
3. **Clean what stays.** Skills that legitimately belong in the public set still leak through absolute paths written for the local machine. Replace the machine-specific prefix with the portable form (`$LOCALAPPDATA/…`): this removes the identifier *and* fixes a real portability bug, so it is worth doing even without a privacy motive.
4. **Re-scan before every push**, not once — new patches reintroduce paths and names. Zero hits on the full marker set is the gate.
5. **Record the exclusion list** beside the repo instructions so a later session does not re-add those skills.

Pushing needs auth, and the choice matters: the gh CLI's device-code flow and the REST API can be unreachable from networks where plain git transport works. Distinguish a blocked endpoint from a blocked network by re-running the same request against a known-public repo — if that fails too, the network is the variable rather than your repo, so retry later instead of switching approach. Prefer an SSH deploy key — the private key never leaves the machine and the public half is not a secret.

When SSH reports `Permission denied (publickey)`, confirm a key was **offered** before concluding GitHub lacks it: `ssh -vv -T git@<host> 2>&1 | grep -i "Offering public key"`. No offer line means the wrong identity file was selected, not that the key is unregistered. The usual cause is a `Host` block that does not match the hostname actually being connected — `Host github.com` does not apply to `ssh.github.com`, so a fallback to port 443 silently reverts to the default `id_rsa`/`id_ed25519` identities. Cover both names with their own block (the 443 one carrying `Port 443` and the same `IdentityFile`), and point the remote at `ssh://git@ssh.github.com:443/<owner>/<repo>.git` when port 22 is filtered.

## What the manager does not propagate

The manager delivers **skill directories only**. Scenario-pack definitions are agent-native and never travel with them:

| Agent | One-command-multiple-skills | Location |
|---|---|---|
| Hermes | native bundle | `<hermes-home>/skill-bundles/<slug>.yaml`, invoked as `/slug` |
| Claude Code | custom slash command | `~/.claude/commands/<name>.md` |
| Codex CLI | custom prompt | `~/.codex/prompts/<name>.md` (some builds invoke as `/prompts:<name>`) |

To give one pack to Claude Code or Codex, generate a markdown prompt file per pack whose body names the member skills plus the scenario instruction. Those files live outside every delivery root, so a skills-only backup misses them — back them up alongside the bundle definitions.

## Before reverse-engineering the app, read its log

`~/.cc-switch/logs/cc-switch.log` names supported operations and failure causes verbatim (`Skill X installed from ZIP`, `Skill X 已在卸载前备份到 …`, `Symlink 创建失败 … os error 1314`). One grep answers "can this app do X"; brute-forcing an internal format does not — the `content_hash` digest resisted fifteen hash variants while the log had already named the import mechanism. Find the official channel before imitating internals.