"""
notify_discord.py - posts an embed to Discord for each new/updated GitHub repo.

Used by the GitHub Actions workflow after sync_data.py. Standard library only.
  python notify_discord.py <changes.json>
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


def main():
    url = (os.environ.get("DISCORD_WEBHOOK_URL") or "").strip()
    if not url:
        print("[info] DISCORD_WEBHOOK_URL not set; skipping Discord notification.")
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
