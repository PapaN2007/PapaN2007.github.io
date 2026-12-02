# CLAUDE.md: Portfolio repo rules

This repo is the live site at https://papan2007.github.io (GitHub Pages, deployed by `.github/workflows/sync-portfolio.yml`).

## "sync obsidian"

When the user says **"sync obsidian"** (or "sync my notes", "update the portfolio from Obsidian"), do this without asking first:

1. `git pull --rebase origin main`. The Action auto-commits `data/projects.json`, so always pull first to avoid conflicts.
2. `python sync_data.py`. The vault path comes from `sync_config.local.json` (gitignored).
   - It must print `[ok] Obsidian: N opted-in project note(s) found`. If it says the vault was skipped or not found, stop and tell the user. Don't push data that's missing notes.
3. If `git status --short` shows no change to `data/projects.json`, say "already up to date" and stop.
4. Otherwise show which projects were added or changed (titles), then:
   ```
   git add data/projects.json
   git commit -m "Sync Obsidian portfolio notes"
   git push origin main
   ```
5. The push triggers the workflow, which redeploys the site. Report the commit, and check the run with `gh run list --workflow sync-portfolio.yml --limit 1`.

## Rules

- **Privacy:** only vault notes tagged `portfolio` are published, and only their summary, status, stack, github, demo and `## Portfolio` section. Never change `sync_data.py` to publish more without the user asking.
- Never commit `sync_config.local.json`, vault paths, or anything from the vault besides `data/projects.json`.
- Don't hand-edit `data/projects.json`. Change `sync_config.json` (hidden repos, overrides) or the vault note, then re-sync.
- Plain HTML/CSS/JS, no build step. Keep it that way.
- Preview locally with `python -m http.server 8000`.
