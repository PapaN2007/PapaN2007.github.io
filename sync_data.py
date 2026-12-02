"""
sync_data.py - builds data/projects.json for the portfolio site.

Sources
  1. GitHub REST API: your public repos (no token needed).
  2. Your Obsidian vault: ONLY notes that opt in with the `portfolio` tag.
     From those notes, only the frontmatter summary/status/stack and the
     `## Portfolio` section are published. Everything else stays private.

Usage
  python sync_data.py

Settings
  sync_config.json        public settings (committed): username, hidden repos, overrides
  sync_config.local.json  your vault path (gitignored, never pushed)
  GITHUB_TOKEN env var    optional, only if you hit the 60 requests/hour limit
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_FILE = ROOT / "data" / "projects.json"
API = "https://api.github.com"

# Folders in the vault that are never scanned, even if a note inside is tagged.
SKIP_DIRS = {".obsidian", ".trash", ".git", "40-Archive", "90-Meta", "00-Inbox"}

STATUS_MAP = {
    "active": "In Progress",
    "paused": "In Progress",
    "done": "Completed",
    "archived": "Archived",
}
VALID_STATUSES = {"In Progress", "Completed", "Archived"}


# --------------------------------------------------------------------------- config

def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        print(f"[warn] {path.name} is not valid JSON ({e}); ignoring it")
        return default


def load_config():
    cfg = load_json(ROOT / "sync_config.json", {})
    local = load_json(ROOT / "sync_config.local.json", {})
    cfg.update(local)
    cfg.setdefault("github_username", "PapaN2007")
    cfg.setdefault("hide_repos", [])
    cfg.setdefault("skip_empty_repos", True)
    cfg.setdefault("skip_forks", False)
    cfg.setdefault("active_days", 120)
    cfg.setdefault("repo_overrides", {})
    cfg.setdefault("strip_from_titles", [])
    cfg["vault_path"] = os.environ.get("OBSIDIAN_VAULT") or cfg.get("vault_path")
    return cfg


# --------------------------------------------------------------------------- GitHub

def gh_get(url):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "portfolio-sync-script",
    })
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def pretty_name(name, strip_words=()):
    """'NdiayeTipCalculator' -> 'Tip Calculator', 'code-catcher-main' -> 'Code Catcher Main'."""
    s = name
    for w in sorted(strip_words, key=len, reverse=True):   # drop your own name from repo titles
        s = re.sub(re.escape(w), " ", s, flags=re.I)
    s = re.sub(r"[-_.]+", " ", s)
    s = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[a-z]{2})(?=\d)|(?<=\d)(?=[A-Z][a-z])", " ", s)
    words = [w[:1].upper() + w[1:] for w in s.split()]
    if strip_words and len("".join(words)) < 4:             # stripped too much: fall back
        return pretty_name(name)
    return " ".join(words)


def days_since(iso):
    if not iso:
        return 10**6
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - dt).days


def fetch_github(cfg, previous):
    """Returns (list of project dicts, ok flag). Falls back to the last good data on failure."""
    user = cfg["github_username"]
    prev_by_repo = {p["repo"]: p for p in previous if p.get("repo")}
    hidden = {h.lower() for h in cfg["hide_repos"]}

    try:
        repos = gh_get(f"{API}/users/{user}/repos?per_page=100&sort=pushed")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"[warn] GitHub unreachable ({e}). Keeping the {len(prev_by_repo)} repos from the last sync.")
        return [p for p in previous if "GitHub" in p.get("sources", [])], False

    projects = []
    limited = False
    for r in repos:
        name = r["name"]
        if name.lower() in hidden:
            continue
        if cfg["skip_empty_repos"] and r.get("size", 0) == 0:
            continue
        if cfg["skip_forks"] and r.get("fork"):
            continue

        # Languages: reuse last sync's numbers if the repo hasn't been pushed since (saves API calls).
        prev = prev_by_repo.get(name)
        if prev and prev.get("pushed_at") == r.get("pushed_at") and prev.get("languages"):
            languages = prev["languages"]
        elif limited:
            languages = {r["language"]: 1} if r.get("language") else {}
        else:
            try:
                languages = gh_get(r["languages_url"])
            except urllib.error.HTTPError as e:
                if e.code in (403, 429):
                    print("[warn] GitHub rate limit hit; using each repo's main language for the rest.")
                    limited = True
                languages = {r["language"]: 1} if r.get("language") else {}
            except (urllib.error.URLError, TimeoutError, OSError):
                languages = {r["language"]: 1} if r.get("language") else {}

        if r.get("archived"):
            status = "Archived"
        elif days_since(r.get("pushed_at")) <= cfg["active_days"]:
            status = "In Progress"
        else:
            status = "Completed"

        demo = r.get("homepage") or ""
        if not demo and r.get("has_pages"):
            demo = f"https://{user.lower()}.github.io/{name}/"

        primary = r.get("language") or (max(languages, key=languages.get) if languages else None)
        project = {
            "id": f"gh-{name.lower()}",
            "title": pretty_name(name, cfg["strip_from_titles"]),
            "repo": name,
            "summary": r.get("description") or (f"{'An' if primary[0] in 'AEFHILMNORSX' else 'A'} {primary} project." if primary else "A GitHub project."),
            "notes": "",
            "languages": languages,
            "primary_language": primary,
            "stack": [],
            "topics": r.get("topics", []),
            "status": status,
            "sources": ["GitHub"],
            "repo_url": r["html_url"],
            "demo_url": demo,
            "stars": r.get("stargazers_count", 0),
            "forks": r.get("forks_count", 0),
            "fork": bool(r.get("fork")),
            "created": r.get("created_at"),
            "updated": r.get("pushed_at") or r.get("updated_at"),
            "pushed_at": r.get("pushed_at"),
            "featured": False,
        }
        project.update(cfg["repo_overrides"].get(name, {}))
        projects.append(project)

    print(f"[ok] GitHub: {len(projects)} repos synced ({len(repos) - len(projects)} hidden or empty)")
    return projects, True


# --------------------------------------------------------------------------- Obsidian

FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def parse_value(v):
    v = v.strip()
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [parse_value(x) for x in re.findall(r'"(?:[^"\\]|\\.)*"|[^,]+', inner)]
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1].replace('\\"', '"')
    return v


def parse_frontmatter(text):
    m = FM_RE.match(text)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t", "-")):
            k, v = line.split(":", 1)
            v = v.split(" #", 1)[0] if not v.strip().startswith(("\"", "'", "[")) else v
            fm[k.strip()] = parse_value(v)
    return fm, text[m.end():]


def portfolio_section(body):
    """Return only the text under '## Portfolio', up to the next level-1/2 heading."""
    m = re.search(r"^##\s+Portfolio\s*$(.*?)(?=^#{1,2}\s|\Z)", body, re.M | re.S)
    return m.group(1) if m else ""


def clean_markdown(md):
    md = re.sub(r"%%.*?%%", "", md, flags=re.S)                   # Obsidian comments
    md = re.sub(r"!\[\[[^\]]*\]\]", "", md)                        # embeds
    md = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", md)           # [[note|label]] -> label
    md = re.sub(r"\[\[([^\]]*)\]\]", r"\1", md)                    # [[note]] -> note
    md = re.sub(r"^\s*- \[[ xX]\].*$\n?", "", md, flags=re.M)      # never publish to-dos
    md = re.sub(r"(?<!\w)#[a-z][\w/-]*", "", md)                   # inline #tags
    return md.strip()


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


OVERLAY_KEYS = ("title", "summary", "notes", "stack", "topics", "status", "demo_url", "featured")


def previous_notes(previous):
    """Rebuild the Obsidian notes from the last sync, so CI (which has no vault) keeps them."""
    notes = []
    for p in previous:
        if p.get("sources") == ["Obsidian"]:
            notes.append(dict(p, github=""))
        elif p.get("obsidian"):
            o = p["obsidian"]
            note = {k: o.get(k) for k in OVERLAY_KEYS}
            note.update({
                "id": "ob-" + re.sub(r"[^a-z0-9]+", "-", str(o.get("title", "")).lower()).strip("-"),
                "repo": None, "github": p.get("repo") or "", "languages": {}, "primary_language": None,
                "sources": ["Obsidian"], "repo_url": "", "stars": 0, "forks": 0, "fork": False,
                "created": p.get("created"), "updated": p.get("updated"),
            })
            notes.append(note)
    return notes


def fetch_obsidian(cfg, previous):
    if os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get("CI") == "true":
        kept = previous_notes(previous)
        print(f"[info] Running in CI: no vault here. Keeping {len(kept)} Obsidian note(s) from the last local sync.")
        return kept, False
    vault = cfg.get("vault_path")
    if not vault:
        kept = previous_notes(previous)
        print(f"[info] No vault_path set (sync_config.local.json or OBSIDIAN_VAULT). Keeping {len(kept)} note(s) from the last sync.")
        return kept, False
    vault = Path(vault)
    if not vault.is_dir():
        kept = previous_notes(previous)
        print(f"[warn] Vault folder not found. Keeping {len(kept)} Obsidian note(s) from the last sync.")
        return kept, False

    notes = []
    for path in vault.rglob("*.md"):
        if any(part in SKIP_DIRS for part in path.relative_to(vault).parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        fm, body = parse_frontmatter(text)
        tags = [str(t).lower().lstrip("#") for t in as_list(fm.get("tags"))]
        inline_tag = re.search(r"(?<!\w)#portfolio\b", body) is not None
        if "portfolio" not in tags and not inline_tag:
            continue   # not opted in: stays private

        raw_status = str(fm.get("portfolio_status") or fm.get("status") or "active")
        status = raw_status if raw_status in VALID_STATUSES else STATUS_MAP.get(raw_status.lower(), "In Progress")
        date = str(fm.get("date") or "")
        notes.append({
            "id": "ob-" + re.sub(r"[^a-z0-9]+", "-", path.stem.lower()).strip("-"),
            "title": fm.get("portfolio_title") or path.stem,
            "repo": None,
            "github": str(fm.get("github") or "").strip(),
            "summary": str(fm.get("summary") or ""),
            "notes": clean_markdown(portfolio_section(body)),
            "languages": {},
            "primary_language": None,
            "stack": [str(s) for s in as_list(fm.get("stack"))],
            "topics": [t for t in tags if t not in {"project", "portfolio"}],
            "status": status,
            "sources": ["Obsidian"],
            "repo_url": "",
            "demo_url": str(fm.get("demo") or ""),
            "stars": 0,
            "forks": 0,
            "fork": False,
            "created": date,
            "updated": date,
            "featured": str(fm.get("featured", "")).lower() == "true",
        })
    print(f"[ok] Obsidian: {len(notes)} opted-in project note(s) found")
    return notes, True


# --------------------------------------------------------------------------- merge

def merge(github, obsidian):
    by_repo = {p["repo"].lower(): p for p in github}
    merged = list(github)
    for note in obsidian:
        gh = (note.pop("github", None) or "").lower()
        repo = by_repo.get(gh) if gh else None
        if repo is None:
            # Obsidian-only project: guess a primary language from the stack.
            note["primary_language"] = note["stack"][0] if note["stack"] else None
            merged.append(note)
            continue
        # The note is the hand-written story; GitHub supplies the hard numbers.
        repo["title"] = note["title"]
        repo["summary"] = note["summary"] or repo["summary"]
        repo["notes"] = note["notes"]
        repo["stack"] = sorted(set(repo["stack"]) | set(note["stack"]), key=str.lower)
        repo["topics"] = sorted(set(repo["topics"]) | set(note["topics"]))
        repo["status"] = note["status"]
        repo["demo_url"] = note["demo_url"] or repo["demo_url"]
        repo["featured"] = repo["featured"] or note["featured"]
        repo["sources"] = ["GitHub", "Obsidian"]
        # Keep the note's own fields so a run without the vault (CI) can re-apply them.
        repo["obsidian"] = {k: note[k] for k in OVERLAY_KEYS}
    # Newest first, then featured and note-backed projects float to the top (sort is stable).
    merged.sort(key=lambda p: p.get("updated") or "", reverse=True)
    merged.sort(key=lambda p: (not p["featured"], "Obsidian" not in p["sources"]))
    return merged


def detect_changes(previous, projects):
    """GitHub repos that are new since the last sync, or have new pushes."""
    before = {p["repo"]: p for p in previous if p.get("repo")}
    changes = []
    for p in projects:
        if not p.get("repo"):
            continue
        old = before.get(p["repo"])
        if old is None:
            kind = "new"
        elif old.get("pushed_at") != p.get("pushed_at"):
            kind = "updated"
        else:
            continue
        changes.append({k: p.get(k) for k in ("title", "repo", "repo_url", "summary", "primary_language", "status", "updated", "stars")} | {"kind": kind})
    return changes


def write_changes(changes):
    """CI sets SYNC_CHANGES_FILE so the workflow can post Discord notifications."""
    path = os.environ.get("SYNC_CHANGES_FILE")
    if path:
        Path(path).write_text(json.dumps(changes, indent=2, ensure_ascii=False), encoding="utf-8")
    if changes:
        print(f"[info] {len(changes)} new/updated repo(s): " + ", ".join(c["repo"] for c in changes))


def main():
    cfg = load_config()
    previous = load_json(OUT_FILE, {}).get("projects", [])

    github, gh_ok = fetch_github(cfg, previous)
    obsidian, ob_ok = fetch_obsidian(cfg, previous)
    projects = merge(github, obsidian)

    if not projects and previous:
        print("[warn] Nothing synced; leaving the existing data/projects.json untouched.")
        return 1

    write_changes(detect_changes(previous, projects) if previous else [])

    if projects == previous:
        print(f"[done] No changes: data/projects.json already up to date ({len(projects)} projects).")
        return 0

    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "github_username": cfg["github_username"],
        "github_synced": gh_ok,
        "obsidian_synced": ob_ok,
        "projects": projects,
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(OUT_FILE)
    print(f"[done] Wrote {len(projects)} projects to {OUT_FILE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
