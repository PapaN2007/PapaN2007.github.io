"""
notify_discord.py - posts an embed to Discord for each new/updated GitHub repo.

Standard library only. Two modes:
  python notify_discord.py <changes.json>               new/updated GitHub repos (GitHub Actions)
  python notify_discord.py --notes <old.json> <new.json>  newly added Obsidian notes (auto_sync.ps1)
Reads DISCORD_WEBHOOK_URL from the environment; does nothing if it isn't set.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

SITE_URL = "https://papan2007.github.io"
COLORS = {"new": 0x5EE7FF, "updated": 0x9B7BFF}


def post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json",
        "User-Agent": "PortfolioSync (https://papan2007.github.io, 1.0)",
    })
    for attempt in range(3):
        try:
            urllib.request.urlopen(req, timeout=20).close()
            return True
        except urllib.error.HTTPError as e:
            if e.code == 429:                       # rate limited: wait and retry
                time.sleep(float(e.headers.get("Retry-After", "2")))
                continue
            print(f"[warn] Discord returned HTTP {e.code}")
            return False
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            print(f"[warn] Couldn't reach Discord: {e}")
            time.sleep(2)
    return False


def embed(c):
    verb = "🆕 New repo" if c["kind"] == "new" else "🔄 Repo updated"
    summary = c.get("summary") or ""
    e = {
        "title": f"{verb}: {c['title']}"[:256],
        "url": c.get("repo_url") or SITE_URL,
        "color": COLORS.get(c["kind"], 0x5EE7FF),
        "fields": [
            {"name": "Language", "value": c.get("primary_language") or "n/a", "inline": True},
            {"name": "Status", "value": c.get("status") or "n/a", "inline": True},
            {"name": "Repo", "value": f"[{c['repo']}]({c.get('repo_url')})", "inline": True},
        ],
        "footer": {"text": "Portfolio auto-sync"},
    }
    if c.get("updated"):
        e["timestamp"] = c["updated"]
    if summary and not summary.endswith(" project."):
        e["description"] = summary[:1000]
    return e


def note_key(p):
    return (p.get("obsidian") or {}).get("title") or (p["title"] if p.get("sources") == ["Obsidian"] else None)


def new_notes(old_path, new_path):
    """Projects that gained an Obsidian note between two projects.json files."""
    def load(path):
        try:
            return json.load(open(path, encoding="utf-8")).get("projects", [])
        except (OSError, json.JSONDecodeError):
            return []
    before = {note_key(p) for p in load(old_path)} - {None}
    return [p for p in load(new_path) if note_key(p) and note_key(p) not in before]


def note_embed(p):
    body = p.get("summary") or ""
    if p.get("notes"):
        body += "\n\n" + p["notes"]
    stack = sorted(set((p.get("stack") or []) + list((p.get("languages") or {}).keys())))
    e = {
        "title": f"📝 New project note: {p['title']}"[:256],
        "url": p.get("repo_url") or SITE_URL,
        "description": body[:3900],
        "color": 0x9B7BFF,
        "fields": [{"name": "Status", "value": p.get("status") or "n/a", "inline": True}],
        "footer": {"text": "Synced from Obsidian"},
    }
    if stack:
        e["fields"].insert(0, {"name": "Stack", "value": ", ".join(stack)[:1024], "inline": True})
    return e


def main():
    url = (os.environ.get("DISCORD_WEBHOOK_URL") or "").strip()
    if not url:
        print("[info] DISCORD_WEBHOOK_URL not set; skipping Discord notification.")
        return 0
    if len(sys.argv) >= 4 and sys.argv[1] == "--notes":
        notes = new_notes(sys.argv[2], sys.argv[3])
        if not notes:
            print("[info] No newly added Obsidian notes; nothing to post.")
            return 0
        ok = True
        for i in range(0, len(notes), 10):
            payload = {"username": "Portfolio Sync", "embeds": [note_embed(p) for p in notes[i:i + 10]]}
            if i == 0:
                payload["content"] = f"{len(notes)} new project note(s) on the portfolio: <{SITE_URL}>"
            ok = post(url, payload) and ok
        print(f"[ok] Posted {len(notes)} new note(s) to Discord." if ok else "[warn] Some Discord posts failed.")
        return 0
    path = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        changes = json.load(open(path, encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        print("[info] No changes file; nothing to post.")
        return 0
    if not changes:
        print("[info] No new or updated repos; nothing to post.")
        return 0
    embeds = [embed(c) for c in changes]
    ok = True
    for i in range(0, len(embeds), 10):             # max 10 embeds per webhook message
        payload = {"username": "Portfolio Sync", "embeds": embeds[i:i + 10]}
        if i == 0:
            payload["content"] = f"{len(changes)} repo change(s) synced to the portfolio: <{SITE_URL}>"
        ok = post(url, payload) and ok
    print(f"[ok] Posted {len(changes)} change(s) to Discord." if ok else "[warn] Some Discord posts failed.")
    return 0   # never fail the deploy because of Discord


if __name__ == "__main__":
    sys.exit(main())
