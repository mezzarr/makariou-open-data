# Live poller: FALLBACK ONLY

**Normally nothing here is needed.** The live recorder runs on GitHub Actions
([`.github/workflows/recorder.yml`](../.github/workflows/recorder.yml)). Use this page only if GitHub
stops that workflow, or if you want 24/7 recording instead of the recording windows.

Four sources keep no history, so they must be recorded as they happen: bus positions (every 30 s),
Bluetooth journey times, Waze alerts and nextbike stations (every 5 min). On your own machine the
recorder runs around the clock.

## Options
| Machine | Cost | Notes |
|---|---|---|
| Raspberry Pi 4/5 (or any old laptop) at home or in the office | ~€0–80 once | most robust and cheapest over 6+ months |
| Small Linux VPS (e.g. the smallest Hetzner / OVH plan) | ~€4–5 / month | no hardware; easiest to share between maintainers |
| A Windows PC that stays on | €0 | fine if it really stays on; Windows updates will cause gaps |

Load is tiny: about 3 HTTP requests a minute and ~4 MB of raw bus positions a day (kept locally, not committed).

## Set-up (Linux / Raspberry Pi)
```bash
git clone https://github.com/<owner>/makariou-open-data.git && cd makariou-open-data
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python collect/live_poller.py --minutes 5      # test: files appear in raw/bus and data/
sudo cp poller/makariou-poller.service /etc/systemd/system/   # edit User / paths first
sudo systemctl enable --now makariou-poller
```
Nightly commit: give the machine push access (a **fine-grained personal access token** limited to this one repository with "Contents: read and write", or a deploy key). Then schedule `poller/nightly.sh` at 02:30 (systemd timer `poller/makariou-nightly.timer` + a one-shot service, or `crontab -e`: `30 2 * * * /home/pi/makariou-open-data/poller/nightly.sh`).

## Set-up (Windows PC)
1. `pip install -r requirements.txt`
2. Task Scheduler → task "Makariou poller": trigger *At startup*, action `python collect\live_poller.py`, start in the repo folder, "restart every 1 minute if the task fails".
3. Task Scheduler → task "Makariou nightly": daily 02:30, `powershell -File poller\nightly.ps1`.

## Checking it works
`data/poller/heartbeat_YYYY-MM.csv` logs every poll (source, ok, rows). The weekly scorecard prints the share of successful polls per source, so gaps are visible to everyone.
