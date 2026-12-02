"""
setup_discord.py - sets up your Discord server to match your Second Brain & Portfolio.

What it does (safe to re-run: it reuses what already exists):
  1. Creates the categories and channels below (skips any that already exist).
  2. Posts project embeds from data/projects.json in #github-repos and #obsidian-notes
     (deletes the bot's own previous embeds there first, so you never get duplicates).
  3. Creates a "Portfolio Sync" webhook in #github-repos and saves its URL to .env
     as DISCORD_WEBHOOK_URL (never printed in full, never committed).

Needs in .env:   DISCORD_BOT_TOKEN=...
Optional:        DISCORD_GUILD_ID=...   (only if the bot is in more than one server)
Bot permissions: Manage Channels, Manage Webhooks, Send Messages, Embed Links, Read Message History

Usage:  python setup_discord.py
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path

import discord
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
DATA_FILE = ROOT / "data" / "projects.json"
SITE_URL = "https://papan2007.github.io"
WEBHOOK_NAME = "Portfolio Sync"

CYAN = 0x5EE7FF
VIOLET = 0x9B7BFF
PINK = 0xFF6EC7

LAYOUT = {
    "📢-info": {
        "welcome": "Start here: what this server is and where things live.",
        "announcements": "Big updates, launches and milestones.",
    },
    "💻-projects": {
        "github-repos": "Every public GitHub repo. New and updated repos are posted here automatically.",
        "obsidian-notes": "Project write-ups synced from the Obsidian vault.",
        "dev-logs": "Progress notes, bugs fixed, things learned.",
    },
    "🧠-second-brain": {
        "ideas-and-brainstorms": "Raw ideas. No filter.",
        "resources": "Links, docs, tutorials and references worth keeping.",
    },
}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")   # emoji-safe printing on Windows


# --------------------------------------------------------------------------- helpers

def clip(text, limit):
    text = str(text or "")
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def fmt_date(iso):
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).strftime("%b %d, %Y")
    except ValueError:
        return str(iso or "")[:10]


def save_env_value(key, value):
    """Add or replace KEY=value in .env without touching the other lines."""
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    lines = [ln for ln in lines if not ln.strip().startswith(f"{key}=")]
    lines.append(f"{key}={value}")
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_projects():
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8")).get("projects", [])
    except (OSError, json.JSONDecodeError) as e:
        print(f"[warn] Couldn't read {DATA_FILE.name} ({e}). Run python sync_data.py first.")
        return []


# --------------------------------------------------------------------------- embeds

def github_embeds(projects):
    repos = [p for p in projects if "GitHub" in p.get("sources", [])]
    langs = {}
    for p in repos:
        for lang, b in (p.get("languages") or {}).items():
            langs[lang] = langs.get(lang, 0) + b
    total = sum(langs.values()) or 1
    top = ", ".join(f"{l} {round(b / total * 100)}%" for l, b in sorted(langs.items(), key=lambda x: -x[1])[:5])
    counts = {s: sum(p["status"] == s for p in repos) for s in ("In Progress", "Completed", "Archived")}

    header = discord.Embed(
        title="🛰️ GitHub Repositories",
        url=f"{SITE_URL}/#projects",
        description=(
            f"**{len(repos)} public repos** synced to the portfolio.\n"
            f"🟢 {counts['In Progress']} in progress · ✅ {counts['Completed']} completed · 📦 {counts['Archived']} archived\n"
            f"**Top languages:** {top or 'n/a'}\n\n"
            "New and updated repos get posted here automatically."
        ),
        color=CYAN,
    )
    header.set_footer(text="Synced from github.com/PapaN2007")

    embeds = [header]
    for start in range(0, len(repos), 12):        # 12 repos per embed keeps it readable
        chunk = repos[start:start + 12]
        e = discord.Embed(color=CYAN)
        for p in chunk:
            lang = p.get("primary_language") or "n/a"
            line = f"`{lang}` · {p['status']} · updated {fmt_date(p.get('updated'))}"
            if p.get("summary") and not p["summary"].endswith(" project."):
                line = clip(p["summary"], 140) + "\n" + line
            e.add_field(name=clip(p["title"], 250), value=clip(f"{line}\n[Open repo]({p['repo_url']})", 1024), inline=False)
        embeds.append(e)
    return embeds


def obsidian_embeds(projects):
    notes = [p for p in projects if "Obsidian" in p.get("sources", [])]
    if not notes:
        return [discord.Embed(title="🧠 Obsidian notes", color=VIOLET,
                              description="No notes are tagged `portfolio` yet.")]
    embeds = [discord.Embed(
        title="🧠 Project notes from Obsidian",
        description=f"{len(notes)} project write-ups synced from the Second Brain vault.",
        url=SITE_URL, color=VIOLET)]
    for p in notes:
        body = p.get("summary", "")
        if p.get("notes"):
            body += "\n\n" + p["notes"]
        e = discord.Embed(title=clip(p["title"], 256), url=p.get("repo_url") or SITE_URL,
                          description=clip(body, 4000), color=VIOLET)
        stack = sorted(set((p.get("stack") or []) + list((p.get("languages") or {}).keys())))
        if stack:
            e.add_field(name="Stack", value=clip(", ".join(stack), 1024), inline=True)
        e.add_field(name="Status", value=p["status"], inline=True)
        if p.get("updated"):
            e.add_field(name="Updated", value=fmt_date(p["updated"]), inline=True)
        embeds.append(e)
    return embeds


# --------------------------------------------------------------------------- setup

async def ensure_layout(guild):
    channels = {}
    for cat_name, chans in LAYOUT.items():
        category = discord.utils.get(guild.categories, name=cat_name)
        if category is None:
            category = await guild.create_category(cat_name, reason="Portfolio server setup")
            print(f"[new] category {cat_name}")
        else:
            print(f"[ok]  category {cat_name} already exists")
        for name, topic in chans.items():
            ch = discord.utils.get(guild.text_channels, name=name)
            if ch is None:
                ch = await guild.create_text_channel(name, category=category, topic=topic, reason="Portfolio server setup")
                print(f"[new]   #{name}")
            else:
                if ch.category != category:
                    await ch.edit(category=category)
                print(f"[ok]    #{name} already exists")
            channels[name] = ch
    return channels


async def repost(channel, embeds, me):
    deleted = 0
    async for msg in channel.history(limit=100):
        if msg.author.id == me.id:
            await msg.delete()
            deleted += 1
    for i in range(0, len(embeds), 10):           # Discord allows 10 embeds per message
        await channel.send(embeds=embeds[i:i + 10])
    print(f"[ok]  #{channel.name}: posted {len(embeds)} embed(s){f', removed {deleted} old' if deleted else ''}")


async def ensure_webhook(channel):
    hooks = await channel.webhooks()
    hook = discord.utils.get(hooks, name=WEBHOOK_NAME)
    if hook is None:
        hook = await channel.create_webhook(name=WEBHOOK_NAME, reason="GitHub Actions repo notifications")
        print(f"[new] webhook '{WEBHOOK_NAME}' in #{channel.name}")
    else:
        print(f"[ok]  webhook '{WEBHOOK_NAME}' already exists")
    save_env_value("DISCORD_WEBHOOK_URL", hook.url)
    print(f"[ok]  saved DISCORD_WEBHOOK_URL to .env  (…{hook.url[-6:]})")


def main():
    load_dotenv(ENV_FILE)
    token = (os.getenv("DISCORD_BOT_TOKEN") or "").strip()
    if not token:
        sys.exit("DISCORD_BOT_TOKEN is missing. Put DISCORD_BOT_TOKEN=... in .env (not .env.txt).")
    guild_id = os.getenv("DISCORD_GUILD_ID")
    projects = load_projects()

    client = discord.Client(intents=discord.Intents.default())
    result = {"ok": False}

    @client.event
    async def on_ready():
        try:
            guilds = client.guilds
            if guild_id:
                guild = client.get_guild(int(guild_id))
            elif len(guilds) == 1:
                guild = guilds[0]
            else:
                names = ", ".join(f"{g.name} ({g.id})" for g in guilds) or "none"
                print(f"[error] The bot is in {len(guilds)} servers: {names}. Set DISCORD_GUILD_ID in .env.")
                return
            if guild is None:
                print("[error] Server not found. Check DISCORD_GUILD_ID and that the bot was invited.")
                return
            print(f"[ok]  connected as {client.user} to server '{guild.name}'")

            perms = guild.me.guild_permissions
            missing = [n for n in ("manage_channels", "manage_webhooks", "send_messages", "embed_links", "read_message_history")
                       if not getattr(perms, n)]
            if missing:
                print(f"[error] The bot's role is missing: {', '.join(missing)}. "
                      "Give it these in Server Settings → Roles, then re-run.")
                return

            channels = await ensure_layout(guild)
            await repost(channels["github-repos"], github_embeds(projects), client.user)
            await repost(channels["obsidian-notes"], obsidian_embeds(projects), client.user)
            await ensure_webhook(channels["github-repos"])
            result["ok"] = True
        except discord.Forbidden as e:
            print(f"[error] Discord refused an action (missing permission?): {e.text}")
        except discord.HTTPException as e:
            print(f"[error] Discord API error: {e}")
        finally:
            await client.close()

    try:
        client.run(token, log_handler=None)
    except discord.LoginFailure:
        sys.exit("[error] Discord rejected the token. Reset it in the Developer Portal and update .env.")
    print("[done] Server setup complete." if result["ok"] else "[stopped] Setup didn't finish; see the message above.")
    sys.exit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
