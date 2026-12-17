# Data sources

All endpoints were tested on **17 Dec 2026**. "Script" is the collector in `collect/`.

| # | Source | Endpoint | Licence / credit | Cadence | History | Script | Status 17 Dec 2026 |
|---|---|---|---|---|---|---|---|
| 1 | **Smart Nicosia camera counts**, City of Nicosia (vendor: Nokia IOC / video analytics) | `https://nokia.smartnicosia.eu/backend/openapi/getTrafficReports?va_ids=[]&group_by=stream&start_date=<ms>&end_date=<ms>` · camera list `/analytics` · docs `/api-docs/` | Declared Open Data by the Municipality ("available to the community for reuse": https://smartnicosia.eu/el/command-and-control-room); no specific licence named. Credit: "Source: Smart Nicosia, City of Nicosia" | hourly | from Aug 2023 | `smartnicosia.py` | ✅ (outage 22 Oct 14:00 – 9 Nov 2026 11:00; cam 83 silent since) |
| 2 | **Bus positions (GTFS-RT)**, Public Works / Cyprus National Access Point | `http://20.19.98.194:8328/Api/api/gtfs-realtime` | CC BY 4.0 | ~30 s | none: we record | `live_poller.py`, `bus_traversals.py` | ✅ 310 vehicles island-wide, ~25 near Makariou |
| 3 | **Bus timetable (GTFS, NPT Nicosia)** | `https://www.motionbuscard.org.cy/opendata/downloadfile?file=GTFS%5C9_google_transit.zip&rel=True` | CC BY 4.0 | daily | current feed | `context.py` (routes) | ✅ |
| 4 | **Bluetooth journey times**, Public Works | `https://www.traffic4cyprus.org.cy/swarco3/api/Data/PredefinedLocationDataPublication` (pair definitions: `PredefinedLocationPublication`, sites: `BTMeasurementSiteTablePublication`) | CC BY 4.0 | ~5 min snapshot | none: we record | `live_poller.py` | ✅ 330 pairs; Makariou south both ways |
| 5 | **Waze alerts**, via the NAP | `https://fixcyprus.cy/gnosis/open/api/nap/datasets/waze_alerts/` (DATEX II) | CC BY 4.0 | live | none: we record | `live_poller.py` | ✅ |
| 6 | Waze traffic (jams with speeds) | `https://fixcyprus.cy/gnosis/open/api/nap/datasets/waze_traffic/` | CC BY 4.0 | live | — | not yet | ❌ HTTP 503 |
| 7 | Public Works loop detectors | `https://www.traffic4cyprus.org.cy/swarco3/api/Data/MeasuredDataPublication` · site list `.../TrafficMeasurementSiteTablePublication` · `fixcyprus.cy/.../its_sensors/Traffic_Detector/` | CC BY 4.0 | live | — | `live_poller.py` (watch) | ⏸ 92 sites listed, no values. Makariou junction = measurement sites 23 (ACC) / 24 (TCC), id 1011. Polled every 5 min; any value is stored in `data/detectors/` |
| 8 | **nextbike stations** | `https://api.nextbike.net/maps/nextbike-live.json?city=206` (NAP copy: `fixcyprus.cy/.../nextbikestations/`) | CC0 1.0 (stated as `license_id` in nextbike's GBFS feed: `gbfs.nextbike.net/maps/gbfs/v2/nextbike_cy/el/system_information.json`); NAP copy CC BY 4.0 | 5 min | none: we record | `live_poller.py` | ✅ 100 stations, 13 within 700 m |
| 9 | **Air quality**, Dept. of Labour Inspection | `https://www.airquality.dli.mlsi.gov.cy/all_stations_data_range_PM/{from}/{to}` | CC BY-SA 4.0 | hourly | years | `air_quality.py` | ✅ Nicosia Traffic is ~2 km from Makariou |
| 10 | Smart Nicosia air/noise units AirQ#200–205 | API `getTelemetryRange` (see "Smart Nicosia devices" below) | Declared Open Data (see 1) | hourly | from Jun 2025 | `smartnicosia_iot.py` | ⚠️ noise used from May 2026 only (sensor change/recalibration Mar–May 2026); NO2/PM10 not used (disagree with the reference station; failures). Raw kept |
| 11 | Sensor.Community low-cost sensors | `https://data.sensor.community/airrohr/v1/filter/area=35.164,33.364,1.5` | ODbL | — | — | — | ❌ none within 1.5 km |
| 12 | **Weather**, Open-Meteo | `archive-api.open-meteo.com/v1/archive`, `api.open-meteo.com/v1/forecast` | CC BY 4.0 | hourly | decades | `weather.py` | ✅ |
| 13 | **Roadworks / traffic events**, Public Works | `https://www.traffic4cyprus.org.cy/swarco3/api/Data/SituationPublication` | CC BY 4.0 | live | — | `context.py` | ✅ |
| 14 | Nicosia Municipality events RSS | `https://www.nicosia.org.cy/el-GR/rss/events/` | CC BY 4.0 | — | — | dropped | ❌ redirects to HTML (site change) |
| 15 | Makariou geometry | OpenStreetMap via Overpass | ODbL, © OpenStreetMap contributors | once | — | `build_corridor.py` | ✅ |
| 16 | Smart Nicosia speed reports | `/backend/openapi/hourlyReports?week=&year=` | not stated | 15 min | — | not used | ⚠️ location of the speed camera not documented |

## Notes on specific sources
- **Smart Nicosia `getTrafficReports`**: `va_ids` must be a JSON array (`[]` = all cameras). `group_by` accepts `hour` (sums across cameras), `day` or `stream` (per camera › line › object type › direction). Times are bucketed in local Cyprus time, and the window end is inclusive.
- **GTFS-RT** is plain HTTP on a bare IP: fetch it server-side.
- **The air-quality range endpoint** accepts `YYYY-MM-DD HH:MM` bounds. We request 7 days at a time.

## On standby (checked automatically every day, `collect/context.py watch` → `data/context/watch.csv`)

The dashboard shows these under "Sources on standby" (Data quality section).

| Source | What it would give | Status on 17 Dec 2026 |
|---|---|---|
| Smart Nicosia camera 83 (trial entrance from Police St) | Cars entering the trial stretch | Silent since 22 Oct 2026. It is in the panel; the hourly collection takes all cameras, so its chart fills itself if it returns. |
| Smart Nicosia camera 121 "Archiepiskopou Makariou 2_LPR_Outbound" | Cars at an unpublished point on Makariou | Sending data since 10 Nov 2026. Stored, but not in the indicators until its location is known. |
| Public Works loop detector, Makariou junction (sites 23/24, id 1011) | Vehicles at the junction ~150 m south of the stretch | Listed, no values. |
| Bluetooth pair 7098 ↔ 1014 | Car journey time on the trial stretch itself | Not published (328 pairs listed, none on the stretch). |
| data.gov.cy "Current availability of parking spaces, Municipality of Nicosia" (CC BY 4.0, 4 municipal car parks, live XML) | Car-park occupancy | Broken: `nicosia.org.cy/el-GR/rss/parkingspaces/` redirects to the Municipality home page. |

## National open-data portal (data.gov.cy): what the Municipality of Nicosia publishes there

Checked 17 Dec 2026: 47 datasets from the Municipality, all CC BY 4.0. They are static lists (announcements and tenders by year, points of interest, municipal car parks and their capacity, cycle paths, commercial streets, squares, parks, transport modes), last modified 16 Jan 2024, plus the live parking feed above, which is broken. **None contains traffic, pedestrian or camera counts.** The Smart Nicosia camera API is a separate system (the Municipality's Smart Nicosia platform, built by Nokia, co-funded under "THALIA 2021-2027") and is not listed on the portal. Its own site declares the data Open Data for community reuse, without naming a licence.

## Smart Nicosia devices (added 17 Dec 2026)

The same open API as the camera counts also lists the Municipality's IoT devices
(`/backend/openapi/getTenantDevices?entityType=TENANT&entityName=CYTA`, 740 devices), with values through
`getLatestTelemetry` and history through `getTelemetryRange` (at most 1000 records per call without login).
No login. Declared Open Data by the Municipality (see source 1); no specific licence named. Collected by `collect/smartnicosia_iot.py`.

| Device type | Count | What it gives | History | Stored in |
|---|---|---|---|---|
| `smartsense` air/noise units "AirQ#200-205" (Δημοτικό Θέατρο, Δημαρχείο, Κυριάκου Μάτση, Αγορά Αγίου Αντωνίου, Άγιος Δομέτιος, Δημοτικές Αποθήκες) | 7 devices, 6 stations | Hourly NO2, NO, PM10, PM2.5, PM1, O3, CO, SO2, noise (dB), temperature, humidity | from July 2025 (#205 changed device Mar/Apr 2026) | `data/smartnicosia/air/` |
| `Parking` on-street space sensors | 303 (149 within 300 m of the corridor) | Status messages per space (1/0) | from at least June 2024 | `data/smartnicosia/parking_events/` |
| `ParkingLot` municipal car parks | 5 | Free/occupied spaces | none since Feb 2023 (dead) | not collected |
| `Camera` | 31 | Coordinates of the video-analytics cameras (used for the map) | – | `data/smartnicosia/devices.csv` |

The cameras' video streams are listed in the camera API as internal addresses; they are not public and are
deliberately not stored or used. Imagery would be personal data; this project uses counts only.

## Map (`collect/build_map.py` → `config/basemap.json`, `config/locations.json`)

Streets and city walls from OpenStreetMap (ODbL). Camera positions: the Municipality's coordinates from the
device list where the camera is listed (6 of the 15 panel cameras); otherwise placed from the camera's own name
(junction or shop) with OSM and drawn as approximate. Where both exist, name-based guesses were 3-74 m off,
except camera 44 (234 m). Bluetooth sensors, the loop detector, nextbike stations, air stations and parking
sensors use the providers' own coordinates.
