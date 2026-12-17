# Data sources

All endpoints were tested on **17 Dec 2026**. "Script" is the collector in `collect/`.

| # | Source | Endpoint | Licence / credit | Cadence | History | Script | Status 17 Dec 2026 |
|---|---|---|---|---|---|---|---|
| 1 | **Smart Nicosia camera counts**, City of Nicosia (vendor: Nokia IOC / video analytics) | `https://nokia.smartnicosia.eu/backend/openapi/getTrafficReports?va_ids=[]&group_by=stream&start_date=<ms>&end_date=<ms>` · camera list `/analytics` · docs `/api-docs/` | No terms stated. Credit: "Source: Smart Nicosia, City of Nicosia" | hourly | from Aug 2023 | `smartnicosia.py` | ✅ (outage 22 Oct 14:00 – 9 Nov 2026 11:00; cam 83 silent since) |
| 2 | **Bus positions (GTFS-RT)**, Public Works / Cyprus National Access Point | `http://20.19.98.194:8328/Api/api/gtfs-realtime` | CC BY 4.0 | ~30 s | none: we record | `live_poller.py`, `bus_traversals.py` | ✅ 310 vehicles island-wide, ~25 near Makariou |
| 3 | **Bus timetable (GTFS, NPT Nicosia)** | `https://www.motionbuscard.org.cy/opendata/downloadfile?file=GTFS%5C9_google_transit.zip&rel=True` | CC BY 4.0 | daily | current feed | `context.py` (routes) | ✅ |
| 4 | **Bluetooth journey times**, Public Works | `https://www.traffic4cyprus.org.cy/swarco3/api/Data/PredefinedLocationDataPublication` (pair definitions: `PredefinedLocationPublication`, sites: `BTMeasurementSiteTablePublication`) | CC BY 4.0 | ~5 min snapshot | none: we record | `live_poller.py` | ✅ 330 pairs; Makariou south both ways |
| 5 | **Waze alerts**, via the NAP | `https://fixcyprus.cy/gnosis/open/api/nap/datasets/waze_alerts/` (DATEX II) | CC BY 4.0 | live | none: we record | `live_poller.py` | ✅ |
| 6 | Waze traffic (jams with speeds) | `https://fixcyprus.cy/gnosis/open/api/nap/datasets/waze_traffic/` | CC BY 4.0 | live | — | not yet | ❌ HTTP 503 |
| 7 | Public Works loop detectors | `https://www.traffic4cyprus.org.cy/swarco3/api/Data/MeasuredDataPublication` · site list `.../TrafficMeasurementSiteTablePublication` · `fixcyprus.cy/.../its_sensors/Traffic_Detector/` | CC BY 4.0 | live | — | not used | ❌ 92 sites listed, no values (Makariou = site 1011 / detector 2059) |
| 8 | **nextbike stations** | `https://api.nextbike.net/maps/nextbike-live.json?city=206` (NAP copy: `fixcyprus.cy/.../nextbikestations/`) | nextbike terms; NAP copy CC BY 4.0 | 5 min | none: we record | `live_poller.py` | ✅ 100 stations, 13 within 700 m |
| 9 | **Air quality**, Dept. of Labour Inspection | `https://www.airquality.dli.mlsi.gov.cy/all_stations_data_range_PM/{from}/{to}` | CC BY-SA 4.0 | hourly | years | `air_quality.py` | ✅ Nicosia Traffic is ~2 km from Makariou |
| 10 | Smart Nicosia air sensors AirQ#200–205 | `https://smartnicosia.eu/el/air-quality` (HTML only) | not stated | live | — | not used | ⚠️ none on Makariou |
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
