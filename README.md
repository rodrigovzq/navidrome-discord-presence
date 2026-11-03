# navidrome-discord-presence

Show what is playing on [Navidrome](https://www.navidrome.org/) as a Discord Rich
Presence card: album art, track, artist/album and a live progress bar.

```
Listening to Navidrome
  Time To Hide
  Paul McCartney & Wings — Wings At The Speed Of Sound
  ──────────────●──────────── 01:12 / 04:32
```

One Python file, no dependencies beyond `pypresence`.

## How it works (and why it runs where it runs)

Discord only accepts presence from a Discord client logged into **your** account on the
**same machine**, through a local socket (`$XDG_RUNTIME_DIR/discord-ipc-0`). A remote
server cannot set a human's activity, and a user token against the gateway is a
self-bot (bannable). So the script sits next to a Discord client — your desktop, or a
headless client on a server — and Navidrome is only the data source.

Navidrome's `/rest/getNowPlaying` (Subsonic API) reports whatever the *clients* report:
the web UI, Symfonium, Amperfy, play:Sub, substreamer, Feishin, Sonixd and most others.
Clients that do not send playback reports (scrobbling turned off, DLNA playback, files
played outside Navidrome) will not appear.

## Requirements

- Python 3.8+ and `pip install pypresence`
- A Discord client running and logged in on the same machine
- Navidrome reachable over HTTP(S) and a user to query the API
- An album cover source: covers are resolved through the public iTunes Search API,
  because Discord's image proxy fetches the image from **its** servers and can't reach a
  private address (LAN, Tailscale, VPN). If no match is found, the app logo is used.

## Install

### 1. Create the Discord application

1. <https://discord.com/developers/applications> → **New Application** → name it
   `Navidrome` (this text is what appears in the card: "Listening to Navidrome").
2. **General Information** → copy the **Application ID**.
3. **Rich Presence → Art Assets** → upload the logo with the key `navidrome`
   (the fallback image; the key must match `DISCORD_ASSET`).

### 2. Create a Navidrome user for the script

Do not reuse your own credentials. Create a regular (non-admin) account, e.g.
`discord-rpc`, from the Navidrome admin UI or the CLI:

```bash
docker exec -it <navidrome-container> navidrome user create -u discord-rpc --name "Discord RPC"
```

The CLI asks for the password on a TTY — use `docker exec -it` (without `-t` it fails
with `inappropriate ioctl for device`), or create the user in the web UI.

### 3. Install the script

```bash
sudo install -m 755 navidrome-discord-presence.py /usr/local/bin/
pip install pypresence
```

### 4. Configure

```bash
sudo install -m 600 .env.example /etc/navidrome-presence.env
sudo nano /etc/navidrome-presence.env
```

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `ND_URL` | yes | — | Navidrome base URL, e.g. `http://127.0.0.1:4533` |
| `ND_USER` | yes | — | API user (a dedicated account is recommended) |
| `ND_PASS` | yes | — | Password of that user |
| `ND_FILTER_USER` | no | *(any)* | Only show this Navidrome username's playback |
| `DISCORD_CLIENT_ID` | yes | — | Application ID from step 1 |
| `DISCORD_ASSET` | no | `navidrome` | Rich Presence asset key / fallback image |
| `POLL` | no | `15` | Seconds between polls |

### 5. Test before installing the service

```bash
set -a; . /etc/navidrome-presence.env; set +a
XDG_RUNTIME_DIR=/run/user/$(id -u) navidrome-discord-presence.py --once
```

`--once` prints the payload it would send (or `nothing playing`) without touching
Discord. If that works but nothing shows up, the problem is the Discord connection, not
Navidrome.

Start playback somewhere and run without `--once` — the card should appear on your
profile within one poll.

### 6. Run it as a service

```bash
sudo install -m 644 navidrome-discord-presence.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now navidrome-discord-presence
journalctl -u navidrome-discord-presence -f
```

Edit the unit first if needed: `ExecStart` path, `EnvironmentFile`, `User`, and
`XDG_RUNTIME_DIR` (must be the runtime dir of the user running Discord — `/run/user/1000`
for the first user, `/run/user/0` for root).

No desktop session on that machine? See [docs/headless-discord.md](docs/headless-discord.md)
for running the Discord client on a virtual display (~500 MB RAM).

## Troubleshooting

| Symptom | Cause |
|---|---|
| `ConnectionRefusedError` | Discord isn't running, or `XDG_RUNTIME_DIR` points to another user's runtime dir |
| `User logged out` (error 1000) | Discord lost the session — check the client's screen and log in again |
| `missing env ND_URL` | The service can't read the env file (`EnvironmentFile` path/permissions) |
| Nothing playing but the track is playing | The client isn't reporting playback (scrobbling disabled), or `ND_FILTER_USER` doesn't match the Navidrome username |
| Card without cover art | iTunes had no match for that album; the app logo is used instead |
| Card disappears while paused | Not a bug: the card stays but timestamps are dropped so the bar doesn't lie |
| Service restart-loops with `status=203/EXEC` | The script isn't executable: `chmod 755` |
| Card hidden in your profile | While Spotify is playing, Discord shows only the Spotify card |

Useful checks:

```bash
journalctl -u navidrome-discord-presence -n 20 --no-pager -o cat
ls -l /run/user/$(id -u)/discord-ipc-0     # no socket = Discord isn't up
curl "$ND_URL/rest/ping?u=$ND_USER&p=$ND_PASS&v=1.16.1&c=test&f=json"
```

## Limitations

- Progress follows what the client reports; clients that only report start/stop may make
  the bar restart when the next track starts.
- Album art comes from iTunes, so exotic/self-released albums fall back to the app logo.
  The exact files from your own library would require a publicly reachable URL for your
  Navidrome.
- No playback controls and no "Listening to Spotify"-style section: those are exclusive to
  Discord's official partner integrations.

## License

MIT
