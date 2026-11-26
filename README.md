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

## Deploying with an agent

Written so an AI agent (or a person in a hurry) can deploy this without reading the rest.
It is ordered and idempotent; only the steps marked **[HUMAN]** need a browser and a login.

### Inputs — ask for all of them in one message

| Input | Where it comes from |
|---|---|
| Discord Application ID (`client_id`) | **[HUMAN]** step 1 below |
| Navidrome URL (`ND_URL`) | as reachable **from the machine that runs Discord**, e.g. `http://127.0.0.1:4533` |
| API username + password (`ND_USER`, `ND_PASS`) | **[HUMAN]** step 2 — a dedicated non-admin account |
| Navidrome username to filter (optional, `ND_FILTER_USER`) | the username of the account whose playback should show |

### Runbook

Everything runs on the machine where the Discord client is logged in — not on the Navidrome
server, unless the two are the same host.

```bash
# 0. Preflight. Both must pass before anything else.
python3 -V && (python3 -c 'import pypresence' 2>/dev/null || pip install pypresence)
ls -l "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/discord-ipc-0"
```

No socket = the Discord client isn't running or belongs to another user: stop and fix that
first (see [docs/headless-discord.md](docs/headless-discord.md) if the host has no desktop).
`XDG_RUNTIME_DIR` must be that same user's runtime dir — `/run/user/1000` for the first
user, `/run/user/0` for root.

```bash
# 1. [HUMAN] Create the Discord application `Navidrome`, copy its Application ID and
#    upload a logo with the asset key `navidrome`. Ask only for the Application ID.

# 2. [HUMAN] Create a regular (non-admin) Navidrome account for the script, e.g.
#    `discord-rpc`, in Settings -> Users, and hand over its password.
#    The CLI path needs a TTY and cannot be scripted:
#      docker exec -it <navidrome-container> navidrome user create -u discord-rpc --name "Discord RPC"

# 3. Install the script (re-running is safe; it overwrites).
sudo install -m 755 navidrome-discord-presence.py /usr/local/bin/

# 4. Write the config. Never echo the password into a shell history, a log or a chat:
#    substitute the values and keep the file 600.
sudo install -m 600 .env.example /etc/navidrome-presence.env
sudoedit /etc/navidrome-presence.env        # or a python/sed one-liner; then verify:
sudo stat -c '%a %n' /etc/navidrome-presence.env    # must print 600

# 5. Verify the data source BEFORE starting the service. Both outcomes are a pass:
#    a JSON payload means music is playing; "nothing playing" means the URL and the
#    credentials work but nothing is streaming. An auth error means user/password.
set -a; . /etc/navidrome-presence.env; set +a
XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" \
  navidrome-discord-presence.py --once

# 6. Install and start the unit, then confirm the IPC handshake.
sudo install -m 644 navidrome-discord-presence.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now navidrome-discord-presence
sleep 10; systemctl is-active navidrome-discord-presence
journalctl -u navidrome-discord-presence -n 20 --no-pager -o cat | grep -i 'connected to Discord'
```

Edit `ExecStart`, `EnvironmentFile`, `User` and `XDG_RUNTIME_DIR` in the unit if the paths
differ from the defaults. Add `Requires=discord-headless.service` when Discord itself is a
unit.

```bash
# 7. Prove it end to end: start playback in a client that reports to Navidrome, then
XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" \
  navidrome-discord-presence.py --once     # now prints the payload
```

The card is visible in the Discord profile popout within one poll. With no display on that
host there is no headless way to read it — ask the owner to open their profile; `connected
to Discord` only proves the socket, not the card.

### Agent rules

- **Never** print `ND_PASS` in output. Write it straight into the 600 file.
- Use the dedicated account, never the owner's credentials.
- The unit must run as the user that owns the IPC socket. If Discord runs as the login user,
  prefer a `--user` unit so `XDG_RUNTIME_DIR` and the socket always match.
- Check state, don't assume it: `systemctl is-active`, `stat -c %a`, `journalctl -o cat`.
- `--once` prints a payload but the card never appears → the problem is on the Discord side.
  Order: socket exists → service logs `connected to Discord` → **is Spotify playing?** (it
  hides every other card) → restart only this service so it re-handshakes.
- `nothing playing` while music *is* playing → the player isn't reporting to Navidrome
  (scrobbling off, DLNA, playback outside it) or `ND_FILTER_USER` doesn't match. Not a
  deploy failure; say so instead of reinstalling.
- Don't restart or re-login Discord to fix a card; the presence scripts reconnect by
  themselves (`Restart=always` after a crash).
- Uninstall: `systemctl disable --now navidrome-discord-presence`, then remove
  `/usr/local/bin/navidrome-discord-presence.py`, the unit and `/etc/navidrome-presence.env`.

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
