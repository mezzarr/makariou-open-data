# Makariou open data

An independent, open record of who and what moves along **Archbishop Makarios III Avenue (Makariou), Nicosia**, and the streets around it, built to read the **six-month trial that lets private cars back onto Makariou north** fairly, week by week.

## Get the data, no code needed
**📊 Dashboard (phone-friendly, Greek / English): https://mezzarr.github.io/makariou-open-data/**

| I want… | Open this |
|---|---|
| **This week's numbers**, in plain words and a chart | [`reports/latest.md`](reports/latest.md) (every Monday) |
| **Every day since Aug 2023 in Excel**: one row per day, one column per measure | [`downloads/daily.csv`](downloads/daily.csv) → the **Download raw file** button (⬇) top right |
| **Every week since Aug 2023 in Excel**, with the same week a year earlier and the % change | [`downloads/weekly.csv`](downloads/weekly.csv) |
| What each column means | [`downloads/README.md`](downloads/README.md) |
| Everything, hour by hour (for analysts) | [`data/`](data/) and [`DATA_SOURCES.md`](DATA_SOURCES.md) |

Both CSV files open directly in Excel or Google Sheets and are refreshed every morning. On a phone, the GitHub page shows them as a searchable table.

> **Στα ελληνικά:** Ανοικτά δεδομένα για τη Λεωφόρο Μακαρίου, για να διαβάζουμε κάθε εβδομάδα την πιλοτική επαναλειτουργία της για ιδιωτικά οχήματα. **Πίνακας με διαγράμματα:** https://mezzarr.github.io/makariou-open-data/ . **Η εβδομαδιαία ανάγνωση:** `reports/latest.md` (κάθε Δευτέρα). **Για Excel:** `downloads/daily.csv` (μία γραμμή ανά ημέρα) και `downloads/weekly.csv` (μία γραμμή ανά εβδομάδα και δείκτη, με σύγκριση με την ίδια εβδομάδα πέρσι). Ανοίξτε το αρχείο και πατήστε «Download raw file». Όλα ενημερώνονται αυτόματα.

**Method, definitions, rules:** [`METHOD.md`](METHOD.md) · **Every source, endpoint and licence:** [`DATA_SOURCES.md`](DATA_SOURCES.md)

This project takes no position on the trial. It fixes its indicators **before** the trial starts ([`config/panel.json`](config/panel.json)), publishes the code and the data, and lets the numbers speak. It is not affiliated with the Municipality of Nicosia or any other authority.

## The trial (as reported, 16 Dec 2026)
Nicosia council voted 26–4 for a six-month pilot. Private cars will be allowed one-way **northbound** on about 700 m of Makariou north, the shared space towards Evagorou, **Monday–Friday 09:00–17:00**, with a left turn into Mnasiadou for parking. Bus lanes stay. The Traffic Body and the Ministry of Transport still have to approve it. The expected start is about 1.5–2 months after the vote. Sources: Cyprus Mail and Kiprinform, 16 Dec 2026.

Because cars are allowed only in that window, every week carries a **built-in control**: the same street at weekends, in the evenings and southbound. Comparing the window with the control, before and after, separates the trial's effect from season, weather and events (see METHOD.md).

## What is collected

| Data | Source | How often | History | Status |
|---|---|---|---|---|
| People, bikes, cars, motorcycles, buses, trucks crossing ~150 count lines on ~65 city cameras (≈40 in the corridor) | Smart Nicosia, City of Nicosia (open API) | hourly, collected daily | **since Aug 2023** (backfilled) | ✅ |
| Bus positions every 30 s → bus travel time and speed on Makariou north / south | National Access Point GTFS-RT (Public Works) | 30 s | from 17 Dec 2026 | ✅ live recorder |
| Car journey times between Bluetooth sensors (Makariou south both ways, Lykavitou ↔ Griva Digeni, Makariou/Evagorou →) | Public Works, via the National Access Point | 5 min | from 17 Dec 2026 | ✅ live recorder |
| Waze alerts (jams, closures, accidents) within 2 km | Waze, via the National Access Point | 5 min | from 17 Dec 2026 | ✅ live recorder |
| nextbike stations within 800 m (bikes available) | nextbike Cyprus | 5 min | from 17 Dec 2026 | ✅ live recorder |
| Air quality NO₂, PM₁₀, PM₂.₅ (Nicosia traffic and residential stations) | Dept. of Labour Inspection | hourly, collected daily | since Aug 2023 | ✅ |
| Weather (temperature, rain, wind) at Makariou | Open-Meteo | hourly, collected daily | since Aug 2023 | ✅ |
| Public holidays, roadworks, bus route names, hand-kept notes | computed / Public Works / GTFS | daily | — | ✅ |
| Ground-floor shops open / closed / to let along the trial stretch | volunteers, monthly walk ([template](templates/vacancy_walk.csv)) | monthly | — | 🙋 needs people |

## Gaps in the open data
- **Camera 83, "MK (From Police St.)"**: the camera at the trial's entry point. It reported nothing in Nov–Dec 2026.
- **Public Works loop detector at the Makariou junction (sites 23/24, id 1011)**: listed on the National Access Point, but it publishes no values. The recorder polls it every 5 minutes and stores any value that appears.
- **A Bluetooth sensor pair along the trial stretch itself** (7098 Lykavitou ↔ 1014 Makariou/Evagorou): sensors exist at both ends, but no pair between them is published.
- **Air quality on the avenue**: the nearest official station is ~2 km away. A low-cost sensor on a balcony on Makariou north would fill this.
- **The impact studies** the council's decision relied on.
- Waze traffic speeds (the National Access Point endpoint returned HTTP 503 on 17 Dec 2026).

## Layout
```
collect/      one script per source (+ live_poller.py for the 30 s / 5 min feeds)
analysis/     scorecard.py: the weekly report · downloads.py: the Excel-ready summaries · dashboard.py: the public page
downloads/    daily.csv and weekly.csv (Excel-ready, refreshed daily)
config/       corridor.json (Makariou centreline from OSM) · panel.json (the fixed indicators)
data/         the data, CSV (camera counts as monthly .csv.gz), one folder per source
reports/      weekly scorecards (Markdown + chart)
poller/       fallback: run the live recorder on an own machine instead of GitHub
.github/      daily collect, live recorder, weekly scorecard, manual backfill (GitHub Actions)
```

## How it runs
Everything runs on **GitHub Actions** (free for public repositories). No server, nothing to maintain.
- **Every morning (05:20 Cyprus time in winter):** re-collect the last 7 days of camera counts, air quality, weather and context, then rebuild `downloads/`.
- **Live recorder:** bus positions every 30 s and Bluetooth, Waze and nextbike every 5 min, recorded in back-to-back runs of ~5.5 h on weekdays 06:30–22:15 and weekends 08:30–17:30. These sources keep no history, so whatever is not recorded is lost. See [`.github/workflows/recorder.yml`](.github/workflows/recorder.yml).
- **Mondays, 09:00:** the weekly scorecard.
- **Every morning, after the collection:** the dashboard is rebuilt and published to GitHub Pages ([`.github/workflows/pages.yml`](.github/workflows/pages.yml)).

If GitHub ever stops the recorder, the same script runs on any always-on machine: [`poller/README.md`](poller/README.md).

Run locally:
```bash
pip install -r requirements.txt
python collect/smartnicosia.py hourly --days-back 7
python analysis/scorecard.py --week 2026-W50
```

## Credits and licences
Code: MIT. Data stay under their sources' terms, and every reuse must keep the credit lines:
"Source: Smart Nicosia, City of Nicosia" · Public Works Department / Cyprus National Access Point (CC BY 4.0) · Department of Labour Inspection (CC BY-SA 4.0) · Open-Meteo (CC BY 4.0) · © OpenStreetMap contributors (ODbL) · nextbike Cyprus (CC0 1.0). Smart Nicosia states that the data it produces are Open Data, "available to the community for reuse (research, application development, etc.)" ([smartnicosia.eu, Command and Control Room](https://smartnicosia.eu/el/command-and-control-room)); it names no specific licence, so we credit it on every chart. Its API is not listed on the national open-data portal (data.gov.cy), whose Nicosia datasets are CC BY 4.0 but contain no counts. See DATA_SOURCES.md.

Corrections and contributions are welcome via issues and pull requests.
