# Method

Fixed on 17 Dec 2026, before the trial starts. Any later change gets a dated entry in the change log at the end. Indicators live in `config/panel.json`.

## 1. Question
What changes on Makariou and around it when private cars are allowed onto Makariou north (northbound, Mon–Fri 09:00–17:00), compared with what would have happened anyway?

## 2. Design: windows and controls
| Period | Definition (local time) | Role |
|---|---|---|
| **Window** | Mon–Fri 09:00–16:59 | the hours cars are allowed (treatment) |
| **Buffer** | Mon–Fri 17:00–18:59 | cars parked before 17:00 still leave: not used as control |
| **Evening control** | Mon–Fri 19:00–21:59 | same street, no cars |
| **Weekend control** | Sat–Sun 09:00–16:59 | same hours, no cars |
| **Year-on-year** | the same ISO week one year earlier | season, holidays, heat |

Trial effect on an indicator ≈ (window during − window before) − (control during − control before), checked against the same weeks a year earlier. The "before" baseline is the 8 comparable weeks before the start date, excluding holiday weeks (Christmas–New Year, Green Monday, Easter) and outage weeks. Once the start date is set in `panel.json`, the baseline weeks are listed here **before** the first trial week's report.

Known threats, stated in advance:
- **Spill-over into the control.** Cars may enter just before 17:00 or habits may shift to evenings, so the effect can leak into the control. That is why there is a buffer, and the evening control is read separately from the weekend control.
- **Seasonality.** The trial runs roughly Feb–Aug: Green Monday, Easter, school holidays and the August exodus all fall inside it. That is why the year-on-year comparison is a gate, not an optional extra.
- **Concurrent changes**, such as roadworks, events, strikes or new shops, are logged in `data/context/`.

## 3. Rules for the city camera counts (Smart Nicosia)
- One indicator = one camera count line (or the IN + OUT lines of **one** cross-section). Lines at different places are **never added**: one person or car crosses several.
- Counts are hourly per line, collected as 24 one-hour windows a day ([h, h+1 h − 1 ms]). These sum exactly to the platform's daily totals (checked 17 Dec 2026).
- **No data is not zero.** If a camera reported nothing at all in a period, that day is "no data". Coverage (the share of window hours with any report) is printed next to every figure, and below 80 % is flagged ⚠️.
- A re-fetch that comes back below 50 % of what is already held for the same hour does not overwrite it (the platform occasionally returns partial results). Logged in `data/smartnicosia/fetch_log.csv`.
- The object classes are the vendor's video analytics: people, bike, car, motorcycle, bus, truck. Some lines give implausible splits (e.g. ~3,000 "trucks"/day on the Evagorou line). Trends within one line are more trustworthy than absolute levels or comparisons between classes.
- Known outage: from 22 Oct 2026 14:00 to 9 Nov 2026 11:00, only 12 of 65 cameras reported (all key Makariou cameras silent). Days are listed in `data/smartnicosia/coverage.csv`.

## 4. Bus travel times
- Source: national GTFS-RT vehicle positions, polled every 30 s. Only vehicles within 1.3 km of the corridor are kept.
- Each position is projected onto the Makariou centreline (OSM; north = 648 m shared space, south = 1,314 m four-lane). A **traversal** is recorded when a trip's positions bracket both ends of a segment; entry and exit times are interpolated linearly. Direction: NB = south end → north end.
- Dropped: traversals whose bracketing positions are more than 120 s apart, or longer than 1 h. Kept as-is: dwell time at stops is part of the travel time.
- Reported: count, median and 85th-percentile time, median speed, Mon–Fri 09–17.
- Privacy: the feed's `vehicle.label` looks like a registration plate and is never stored. `vehicle.id` (fleet number) is kept only to join a bus's consecutive positions.

## 5. Car journey times (Bluetooth)
Public Works publishes the current median journey time and speed per sensor pair (one snapshot every ~5 min). We store each new snapshot for pairs within ~1.5 km and report the median and 85th percentile Mon–Fri 09–17. `-1` = no value (stored as blank). No pair covers the trial stretch itself (7098 ↔ 1014); Makariou south is covered both ways (1012 ↔ 7098).

## 6. Other sources
- **Air quality**: the Nicosia Traffic station is ~2 km south-west of Makariou. It is a **city-level** reference, not a corridor measurement. The Residential station is background.
- **Weather**: Open-Meteo hourly at the corridor centre, used to explain footfall and cycling swings (rain, heat).
- **nextbike**: bikes available per station every 5 min. Activity = the sum of absolute changes between snapshots (a proxy, not trips).
- **Waze alerts**: unique alert ids by type and street within 2 km.
- **Shop vacancy walk**: monthly, same route, same template, with photos. Status: open / closed (temporarily) / vacant / to let / works.

## 7. Privacy
No video, images, plates or personal data are collected. Camera data are aggregate counts as published by the platform. Internal stream addresses that appear in the camera API are not stored. nextbike bike numbers are not stored.

## Change log
- 2026-12-17: v1 of the method and panel.
- 2026-12-17 (same day, before publication of any reading): weekday averages leave out Cyprus public holidays, in the scorecard and in `downloads/` alike. Display label of cam 83 corrected to "silent since late Oct 2026" (its weekday data end in ISO week 2026-W43). No indicator definitions changed.
- 2026-12-17: the live recorder runs on GitHub Actions inside recording windows (weekdays 06:30–22:15, weekends 08:30–17:30, Cyprus time) instead of on an own machine 24/7. All design periods fall inside the windows.
- 2026-12-17: panel additions before the trial: motorcycles and trucks at mid-stretch (cam 46, same lines as the cars) and buses at Ethnikis Frouras (cam 107). Outage dates corrected from the hourly data: 22 Oct 2026 14:00 to 9 Nov 2026 11:00 (65 → 12 cameras, abrupt).
- 2026-12-17: Sources on standby. A daily watch (`collect/context.py`, `data/context/watch.csv`) checks the Public Works detector at the Makariou junction, the Bluetooth pair 7098 ↔ 1014 and the data.gov.cy parking-availability feed; the recorder also polls the detector every 5 min and stores any value (`data/detectors/`). Camera 83 stays in the panel and fills itself if it returns; camera 121 (new on 10 Nov 2026, location undocumented) is stored but kept out of the indicators. Licence correction: nextbike's GBFS feed states CC0 1.0.
- 2026-12-17: Daily charts (journey times, Waze, nextbike, recorder hours) show the latest figures instead of a chart until at least 3 days of data exist.
- 2026-12-17: Map of every measurement point (dashboard section "Where we measure"; `collect/build_map.py`). Smart Nicosia air/noise units (6 stations, hourly since July 2025) and 149 on-street parking-space sensors within 300 m of the corridor (since at least June 2024) are now collected daily (`collect/smartnicosia_iot.py`); dashboard sections for them follow once the history is in. Camera 121 is probably on Archiepiskopou Makariou II Street, a different street ~1.6 km north-east, not on Makariou III Avenue.
- 2026-12-17: Smart Nicosia reuse basis corrected: the Municipality declares Smart Nicosia data "Open Data … available to the community for reuse (research, application development)" (https://smartnicosia.eu/el/command-and-control-room). No specific licence is named; every chart keeps the credit line.
- 2026-12-17: Parking occupancy and noise added (`analysis/iot.py`, in daily.csv / weekly.csv and on the dashboard).
  - Parking: share of time each on-street space was occupied, 09–17, by zone (within 150 m of the trial stretch: 59 sensors; 150–300 m: 68; within 300 m of Makariou south: 22), from Sep 2023. Status 1 = occupied, checked against the daily pattern (19% at 03–06 h, ~60% at midday). A last status is held for at most 6 h (sensors re-confirm about every 4 h).
  - Noise: energy average in dB, from 1 May 2026 only, because every unit shows a step in Mar–May 2026.
  - Smart Nicosia NO2/PM10 are not used: summer 2025 NO2 read 46–53 ug/m3 against 9–14 at the DLI station, Kyriakou Matsi NO2 read ~4 for Jun–Oct 2026, and PM10 steps in May 2026.
  - The camera-outage band is now drawn only on camera-based charts.
- 2026-12-17: Parking "occupancy by hour of day" on the dashboard.
  - Each hour's mean occupancy per zone, for Mon–Fri (excluding holidays), Saturday or Sunday.
  - Compares the last 8 complete weeks with the 8 weeks before and with the same 8 weeks a year earlier (52 weeks back, so the weekdays match).
  - An hour needs at least 3 days with data.
  - Rebuilt every morning after the daily collection.
- 2026-12-19: Daily job hardened after a failed run (the DLI air-quality site returned an empty page and the whole job stopped before saving).
  - Each source now runs on its own and the data are always committed.
  - The DLI fetch retries over about 5 minutes.
  - `collect/freshness.py` fails the job only when a source's newest data are older than its limit (48–96 h). Look-back windows refill a missed morning, so a single failure is no longer an alarm.
  - The dashboard is rebuilt as soon as the daily collect finishes, not only on its own schedule (GitHub often starts scheduled jobs hours late).
