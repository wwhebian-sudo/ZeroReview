# ZeroReview

A clean, **320x170** native framebuffer app for **M5Stack CardputerZero** that tracks **your** app submissions on **cardputer.cc** (`CardputerZero/packages`).

## Features

- **Queue View (`1:Queue`)** — Lists all pull requests submitted by your GitHub account (both `czdev publish` and `dev.cardputer.cc` portal submissions) with `OPEN`, `MERGED`, and `CLOSED` badges and CI indicator dots.
- **Detail View (`2:Detail`)** — Inspect individual CI checks (failed checks sorted first) and the latest reviewer/bot comment.
- **Store Sync (`3:Sync`)** — 3-stage publishing pipeline status: **PR Review -> Global Hub -> CN Mirror** (probes registries directly with zero GitHub API quota cost).
- **Config View (`4:Config`)** — Shows repository, username, token status, poll interval, sound alert setting, and API rate-limit quota.
- **In-App Username Setup** — Press `U` to enter your GitHub username directly on the 46-key keyboard (no SSH or JSON editing required).
- **Offline Cache & Chime** — Keeps your last fetched list during rate limits/outages and plays a soft two-tone chime when a PR status changes.

## Controls (CardputerZero 46-key)

| Key | Action |
|---|---|
| `1` - `4` | Switch tabs (`Queue`, `Detail`, `Sync`, `Config`) |
| `Z` / `C` or `H` / `L` or `[` / `]` | Previous / Next tab |
| `F` / `X` or `K` / `J` or `Up` / `Down` | Move selection in Queue |
| `Enter` | Open PR Detail & fetch CI/comments |
| `U` | Set / change GitHub username |
| `R` | Refresh current view (3s cooldown) |
| `S` | Probe Global & CN mirror sync |
| `P` | Cycle poll interval (`2` / `5` / `10` / `15` min) |
| `A` | Toggle sound alert |
| Hold `ESC` (1.5s) | Exit app (with progress bar) |

## Configuration (`~/.config/zeroreview/config.json`)

```json
{
  "github_user": "your-github-username",
  "github_token": "",
  "poll_interval_sec": 300,
  "sound_alert": true
}
```

Optionally add a free read-only GitHub PAT (no scopes needed) in `github_token` to raise limits from `60/hr` (Core) / `10/min` (Search) to `5000/hr` / `30/min`.

## Usage

```bash
# Run on CardputerZero (/dev/fb0 + evdev)
./run.sh

# Render 320x170 demo screenshots
python3 main.py --demo

# Fetch your live PR list to stdout
python3 main.py --preview
```

## License

MIT
