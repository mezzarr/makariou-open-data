# Downloads: the numbers, ready for Excel

Two files, rebuilt every morning from the data in [`../data`](../data). To download one, open it on GitHub and press **Download raw file** (⬇, top right). It opens in Excel, LibreOffice or Google Sheets.

| File | One row is… | Use it for |
|---|---|---|
| [`daily.csv`](daily.csv) | one day (since Aug 2023) | charts by day, checking a specific date |
| [`weekly.csv`](weekly.csv) | one week × one measure | the weekly reading: this week vs last year |

All times are Cyprus local time. **"09–17"** means 09:00–16:59, the hours private cars are allowed in the trial.

## daily.csv columns
| Column | Meaning |
|---|---|
| Date, Weekday, Day type | Day type is `weekday`, `weekend` or `holiday` (Cyprus public holidays) |
| Holiday / note | the holiday's name, or a note such as a camera outage or a council decision ([`../data/context/notes.csv`](../data/context/notes.csv)) |
| Camera data completeness 09–17 (%) | the average share of the 8 hours from 09 to 17 in which the panel's cameras reported. Below ~90%, treat that day's counts with care |
| Cars / Buses / Bicycles / Pedestrians, *place* | the count from one city camera (Smart Nicosia) for 09–17 that day. **Blank = the camera sent nothing (no data), not zero.** Which camera and which counting line each column uses: [`../config/panel.json`](../config/panel.json) |
| Bus travel time, Makariou north/south NB/SB (median s) | the median time a bus took to cross that stretch, 09–17, worked out from live bus positions. NB = northbound, SB = southbound. Starts 17 Dec 2026 |
| Car journey time, *route* (median s) | the median car journey time between two Public Works Bluetooth sensors, 09–17. Starts 17 Dec 2026 |
| Air, Nicosia traffic station, NO2 / PM10 (µg/m³) | the 09–17 average at the official station. **It is ~2 km from Makariou**, so it tracks the city, not the avenue |
| Temperature (°C), Rain (mm) | the 09–17 average temperature and the total rain at Makariou (Open-Meteo) |
| Parking occupancy, *zone* (%) | the share of time the Municipality's on-street parking spaces were occupied, 09–17, from its space sensors (Smart Nicosia). Zones: within 150 m of Makariou north (the trial stretch), 150–300 m from it, within 300 m of Makariou south. Starts Sep 2023. Method: [`../analysis/iot.py`](../analysis/iot.py) |
| Noise, Smart Nicosia AirQ#20x *place* (dB) | the 09–17 energy-average noise level at a Smart Nicosia unit (Municipal Theatre, City Hall, Kyriakou Matsi, Agios Antonios market). **Starts May 2026 only**: the sensors were replaced or recalibrated in Mar–May 2026. Their NO2/PM readings are not used (unreliable); raw values are in `../data/smartnicosia/air/` |

## weekly.csv columns
Weeks are ISO weeks (Monday to Sunday). `week_starts` is the Monday.

| Column | Meaning |
|---|---|
| `weekday_09_17_avg_per_day` | **the headline**: the average 09–17 count per weekday (Mon–Fri, public holidays excluded): the hours with cars during the trial |
| `weekend_09_17_avg_per_day` | the same hours on Saturday and Sunday: no cars, used as a **control** |
| `weekday_19_22_avg_per_day` | weekday evenings 19:00–21:59: no cars, a second **control** |
| `…_days_with_data` | how many days the average is based on (5 is a full working week) |
| `weekday_09_17_same_week_last_year` | the headline figure for the same ISO week a year earlier |
| `change_vs_last_year_pct` | the % change from that week |

### Reading it fairly
- **The trial's effect is the difference between the window and the controls.** If weekday 09–17 changes but weekends and evenings change by the same amount, the cause is the season, weather or the economy, not the trial.
- **A big year-on-year jump on one camera usually means the camera or its counting line changed**, not the street. Cross-check it with the neighbouring cameras before quoting it.
- **Watch the days with data.** A week built on 2 days is weaker than one built on 5. Known outage: 22 Oct (14:00) to 9 Nov 2026 (11:00).
- **Counts are machine counts from video.** Good for trends; less reliable for exact totals.

Source credits must stay with any reuse: Smart Nicosia, City of Nicosia (camera counts) · Public Works Department / Cyprus National Access Point (bus positions, Bluetooth; CC BY 4.0) · Department of Labour Inspection (air quality; CC BY-SA 4.0) · Open-Meteo (weather; CC BY 4.0).

---

### Στα ελληνικά, σύντομα
- **daily.csv:** μία γραμμή ανά ημέρα από τον Αύγουστο 2023. Κάθε στήλη είναι ένα μέτρο για τις ώρες 09:00–17:00: καταμετρήσεις καμερών, χρόνος διέλευσης λεωφορείων, χρόνοι διαδρομής αυτοκινήτων, πληρότητα στάθμευσης (από Σεπτ. 2023), θόρυβος (από Μάιο 2026), αέρας, καιρός. **Κενό κελί = δεν υπάρχουν δεδομένα, όχι μηδέν.**
- **weekly.csv:** μία γραμμή ανά εβδομάδα και δείκτη. Η κύρια στήλη είναι `weekday_09_17_avg_per_day`, ο μέσος όρος καθημερινής 09–17, δηλαδή οι ώρες με αυτοκίνητα. Τα Σαββατοκύριακα και τα βράδια είναι οι **ομάδες ελέγχου** χωρίς αυτοκίνητα. Η στήλη `change_vs_last_year_pct` δίνει τη μεταβολή σε σχέση με την ίδια εβδομάδα πέρσι.
- **Τίμια ανάγνωση:** η επίδραση της πιλοτικής εφαρμογής είναι η διαφορά ανάμεσα στις ώρες με αυτοκίνητα και στις ομάδες ελέγχου, όχι η απλή μεταβολή.
