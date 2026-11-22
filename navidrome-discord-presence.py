#!/usr/bin/env python3
"""Navidrome -> Discord Rich Presence over the local IPC socket.

Discord only accepts presence from a client logged into your account on the same
machine, so this runs next to a Discord desktop client (headless is fine, see
docs/headless-discord.md). Navidrome is only the data source: any Subsonic/OpenSubsonic
client that reports playback shows up here.

Usage: ./navidrome-discord-presence.py [--once]
       --once prints the payload it would send and exits (no Discord needed).
"""
import hashlib
import json
import os
import re
import secrets
import sys
import time
import urllib.parse
import urllib.request

from pypresence import ActivityType, Presence

ND = os.environ.get("ND_URL", "").rstrip("/")
ND_USER = os.environ.get("ND_USER", "")
ND_PASS = os.environ.get("ND_PASS", "")
FILTER = os.environ.get("ND_FILTER_USER", "").lower()  # empty = any user
CLIENT = os.environ.get("DISCORD_CLIENT_ID", "")
ASSET = os.environ.get("DISCORD_ASSET", "navidrome")
POLL = int(os.environ.get("POLL", "15"))
ART_CACHE = os.environ.get(
    "ART_CACHE", os.path.expanduser("~/.cache/navidrome-presence-artwork.json")
)
_art_mem = {}

for _name, _value in (("ND_URL", ND), ("ND_USER", ND_USER), ("ND_PASS", ND_PASS),
                      ("DISCORD_CLIENT_ID", CLIENT)):
    if not _value:
        sys.exit(f"missing env {_name} (see .env.example)")


def api(endpoint, **params):
    """Subsonic call with token auth (t = md5(password + salt))."""
    salt = secrets.token_hex(6)
    query = {
        "u": ND_USER,
        "t": hashlib.md5((ND_PASS + salt).encode()).hexdigest(),
        "s": salt,
        "v": "1.16.1",
        "c": "discord-rpc",
        "f": "json",
        **params,
    }
    url = f"{ND}/rest/{endpoint}?{urllib.parse.urlencode(query)}"
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.load(r)["subsonic-response"]


def now_playing():
    entries = api("getNowPlaying").get("nowPlaying", {}).get("entry", [])
    if isinstance(entries, dict):  # a single entry arrives as an object
        entries = [entries]
    mine = [e for e in entries if e.get("username", "").lower() == FILTER] if FILTER else entries
    playing = [e for e in mine if e.get("state", "playing") != "paused"]
    return (playing or mine or [None])[0]


def artwork(artist, album):
    """Public cover URL via the iTunes Search API.

    Discord's image proxy fetches the URL from its own servers, so a cover served by
    your Navidrome (LAN/Tailscale address) does not load. Falls back to the app asset.
    """
    if not artist and not album:
        return ASSET
    key = f"{artist}|{album}".lower()
    if key in _art_mem:
        return _art_mem[key] or ASSET
    try:
        with open(ART_CACHE) as f:
            cache = json.load(f)
    except Exception:
        cache = {}
    url = cache.get(key)
    if url is None:
        # "Album (Deluxe Edition)" is a worse search term than "Album"
        query = re.sub(r"\s*[\(\[].*?[\)\]]", "", f"{artist} {album}").strip()
        # ponytail: first iTunes hit from the same artist; odd local releases fall back to the logo
        try:
            uri = "https://itunes.apple.com/search?" + urllib.parse.urlencode(
                {"term": query, "entity": "album", "limit": "5"}
            )
            with urllib.request.urlopen(uri, timeout=10) as r:
                results = json.load(r).get("results", [])
            first = artist.split(",")[0].split()[0].lower()
            hit = next((x for x in results if first in x.get("artistName", "").lower()), None)
            hit = hit or (results[0] if results else None)
            url = hit["artworkUrl100"].replace("100x100bb", "600x600bb") if hit else ""
            if url:
                cache[key] = url
                os.makedirs(os.path.dirname(ART_CACHE), exist_ok=True)
                with open(ART_CACHE, "w") as f:
                    json.dump(cache, f)
        except Exception:
            url = ""
    _art_mem[key] = url
    return url or ASSET


def payload(entry):
    title = entry.get("title") or "Navidrome"
    artist = entry.get("artist") or entry.get("displayArtist") or ""
    album = entry.get("album") or ""
    state = " — ".join(x for x in (artist, album) if x) or "Navidrome"
    pos = entry.get("positionMs", 0) / 1000
    runtime = entry.get("duration") or 0

    out = {
        "details": title[:128],
        "state": state[:128],
        "large_image": artwork(artist, album),
        "large_text": (album or "Navidrome")[:128],
        "activity_type": ActivityType.LISTENING,
    }
    if entry.get("state", "playing") == "paused":
        out["state"] = (out["state"] + " (paused)")[:128]
    else:
        start = int(time.time() - pos)
        out["start"] = start
        if runtime > pos:
            out["end"] = int(start + runtime)
    return out


def main():
    once = "--once" in sys.argv
    rpc = None
    while True:
        try:
            entry = now_playing()
            pl = payload(entry) if entry else None
            if once:
                print(json.dumps(pl, ensure_ascii=False, indent=2) if pl else "nothing playing")
                return
            if rpc is None:
                rpc = Presence(CLIENT)
                rpc.connect()
                print("connected to Discord", flush=True)
            if pl:
                rpc.update(**pl)
            else:
                rpc.clear()
        except Exception as e:  # Discord closed, network down, ... just retry
            print(f"{time.strftime('%H:%M:%S')} {type(e).__name__}: {e}", flush=True)
            try:
                rpc and rpc.close()
            except Exception:
                pass
            rpc = None
            if once:
                raise
            time.sleep(5)
            continue
        time.sleep(POLL)


if __name__ == "__main__":
    main()
