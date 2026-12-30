# ✈️ Mansterdam Flight Checker

**Two travellers, two starting cities, one holiday.** Pick a go date and a return date, and this browser app searches holidays all over Europe and ranks the destinations by what the trip costs **for both of you together**: the cheapest flight from city A plus the cheapest flight from city B.

> Example: a return flight to Krakow costs €200 from Amsterdam and €300 from Manchester, so the trip total for Krakow is **€500**.

Because you are travelling together, the report also shows how well your schedules line up: the **difference in arrival time at the destination**, and the **difference in when each of you needs to be at the airport and takes off** (and, for the return trip, when each flight leaves the destination).

It is a Python application: a [Streamlit](https://streamlit.io) web UI in front of [`flights`](https://pypi.org/project/flights/), a Python library that queries live Google Flights prices (its import name is `fli`). A second mode compares two starting cities for one fixed destination in detail.

---

## What it does

### 🏖️ Find a cheap holiday (default mode)

1. You choose **two starting cities** (by default Amsterdam and Manchester), a **go date** and a **return date**.
2. The app prices a curated catalogue of **European holiday destinations** — up to 112 cities and islands, from London and Paris to Krakow, Porto, Santorini and Olbia — as round trips from **both** starting cities for your exact dates.
3. Cities with several airports are searched across **all** of their airports (London covers Heathrow, Gatwick, Stansted, Luton, London City and Southend), so the price really is the cheapest way to reach that city.
4. Every destination gets a **trip total = cheapest fare from city A + cheapest fare from city B**, and the app builds a report:
   - a **verdict** with the cheapest destination, its total, how the price splits between the two cities, and how far below the median it sits;
   - **three top-deal cards** (🥇 🥈 🥉) with the total, a split bar showing each city's share, the actual outbound and return flights from both cities (including when to be at the airport), and a **Meet-up timing** block;
   - a **stacked bar chart** of the 10 cheapest destinations, where each bar is the two fares added together;
   - a **ranking table** of every destination that returned a complete price: total, fare from each city, how much more than the cheapest, the **airport gap**, **arrival gap** and **return gap**, and the airlines;
   - **“Explore a destination in detail”**: pick any destination from the ranking to see its full comparison report (cheapest flights from both cities, median, cheapest non-stop, all options, chart);
   - a **download button** that saves the whole ranking as a Markdown file.

### ⏱️ Meeting-time differences (both modes)

Travelling together means more than picking the cheapest ticket. For every destination the app compares the cheapest itinerary from each starting city and shows:

- **Be at airport** — the clock time each traveller should be at their departure airport, assuming you arrive **2 hours before take-off** (e.g. an 08:30 flight means being there at 06:30; a red-eye shows “day before”).
- **Airport gap** — the difference between those two times, i.e. how far apart you have to leave for the airport and take off, with who is earlier (e.g. `2h 30m apart · AMS earlier`).
- **Arrival gap** — the difference between the two landing times at the destination, with who lands earlier (e.g. `1h 45m apart · MAN earlier`). Next-day arrivals count: landing a day later shows as a gap of 24 hours or more.
- **Return gap** — the difference between the two return departure times from the destination, so you know how far apart your flights home leave.

In the holiday ranking these three gaps are columns of the table; the top-deal cards show the actual clock times (`AMS 06:30 · MAN 09:00`) above each gap. In the fixed-destination comparison, the verdict banner adds a **Meet-up timing** line, the city cards show the “at airport” time for every flight, and the Markdown export includes both.

### 🆚 Compare two cities (fixed destination)

The original mode is still there: choose two starting cities, **one destination** and your dates. The app searches both cities and reports which one is cheaper, by how much (money and percentage), the cheapest options from each city, and the **combined trip total if both travellers fly**. It also supports one-way trips, custom numbers of options per city and a Markdown download of the full report.

---

## Technologies used

| Technology | Role in this project |
| --- | --- |
| **Python 3.10+** | The application language. |
| **[flights](https://pypi.org/project/flights/)** (`flights==0.11.1`, imported as `fli`) | The Google Flights scraper. It talks directly to Google Flights' internal API and returns structured flights and prices. No API key is needed. |
| **[Streamlit](https://streamlit.io)** (`1.50+`, tested with `1.69`) | Turns the Python code into a web app that runs in your browser. It handles the widgets, layout, charts, tables and downloading. |
| **[pandas](https://pandas.pydata.org)** | Holds the ranking table, option tables and chart data shown in the UI. |
| **[pytest](https://pytest.org)** | Runs the automated test suite (development only). |

No JavaScript or frontend framework is written by hand — Streamlit generates the browser UI. There are no additional services, databases or API keys to set up.

> `flights` is an unofficial, community-maintained library. It is not affiliated with Google, and Google can change its API at any time.

---

## Requirements

- **Python 3.10 or newer** (the `flights` package requires it; the app was built and tested with Python 3.12).
- **Internet access** (it fetches live prices from Google Flights).
- A modern web browser (Chrome, Edge, Firefox, Safari).

Check your Python version first:

```bash
python3 --version
```

If it reports 3.9 or lower, install a newer Python first — see [Troubleshooting](#troubleshooting).

---

## Installation

### 1. Get the project onto your computer

Open a terminal in the project folder (the folder containing `app.py`).

### 2. Create a virtual environment and install the dependencies

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**Alternative: with [uv](https://docs.astral.sh/uv/) (fast, can also download Python for you)**

```bash
uv venv --python 3.12
uv pip install -r requirements.txt
```

That's everything: `requirements.txt` installs `flights`, `streamlit` and `pandas`.

### 3. Run the app

```bash
streamlit run app.py
```

(With `uv`: `uv run streamlit run app.py`.)

Streamlit starts a local web server and opens **http://localhost:8501** in your browser. If the browser does not open by itself, copy that address into your browser. To stop the app, press `Ctrl+C` in the terminal.

---

## How to use it

At the top of the page, pick a mode: **Find a cheap holiday** (selected by default) or **Compare two cities**.

### Mode 1 — Find a cheap holiday

1. **Starting city A / Starting city B** — where the two travellers fly from. Click a box and type a city name, airport name or IATA code to filter the list. The app starts with Amsterdam (`AMS`) and Manchester (`MAN`), the example from the introduction. The two cities must be different.
2. **Destinations to check** — how many European destinations to price:
   - **Quick** — 23 classic city-break and beach destinations;
   - **Standard** — 52 destinations (default);
   - **Thorough** — 112 destinations, including smaller airports and seasonal islands.
3. **Go date / Return date** — the exact travel dates. The holiday finder is always a round trip: both travellers fly out on the go date and back on the return date. Departure dates in the past are not allowed.
4. **Adults per traveller** — how many adults each flight is priced for (1–9). Leave at 1 when each traveller books one ticket.
5. Optionally change the **currency**, **cabin class** and **maximum stops**.
6. Click **“Find cheap holidays”**. A progress bar and a live line (“Priced 34 of 102 lookups · cheapest so far: Dublin €127 · Barcelona €222 · London €224”) keep you company while lookups run. A typical scan takes 10–15 seconds for Quick, 20–35 seconds for Standard and up to about a minute for Thorough, depending on your connection.
7. **Read the report:**
   - **The verdict banner** names the cheapest destination, its total price, what each traveller pays, and how far below the median of all destinations it is.
   - **The three top-deal cards** show total, split bar, the cheapest outbound and return flight for each city (with the time to be at the airport) and a **Meet-up timing** block: when each of you has to be at your airport, when each of you lands, when your return flights leave, and the gaps between those times.
   - **The chart** stacks the fare from each city for the 10 cheapest destinations.
   - **The table** ranks every destination with a complete price. *Extra vs cheapest* shows how much more a destination costs than the winner; *Airport gap*, *Arrival gap* and *Return gap* show how far apart your schedules are (with who is earlier).
   - **Destinations without a complete price** (in a collapsible section) lists any destination for which one of the two cities had no flight or a lookup failed, with the reason.
   - **“Explore a destination in detail”** — choose any destination from the ranking (the cheapest is pre-selected) to load its full comparison report: verdict, both city cards, chart, every option analysed, and a separate Markdown download.
   - **“Download the full holiday ranking as Markdown”** saves the complete ranking and the top three itineraries as a text file.
8. **Change your mind?** Edit any input and press **Find cheap holidays** again. Until you do, the old ranking stays visible with a notice that your inputs have changed. Repeating the exact same search within 15 minutes reuses the cached result.

> Your starting cities are automatically skipped as destinations: starting in Amsterdam means the app will not suggest Amsterdam as a holiday.

### Mode 2 — Compare two cities

1. Pick **Starting city A**, **Starting city B** and **Destination**. They must all be different.
2. Choose **Round trip** or **One-way**, the dates, number of adults, cabin class, maximum stops, currency and how many of the cheapest options per city to analyse (1–10, default 5).
3. Click **“Compare flights”**.
4. The report shows which city is cheaper, the percentage you save, the **combined trip total if both travellers fly**, a **meet-up timing** line (how far apart your airport times, arrivals and return departures are), a card per city with the cheapest flight (including when to be at the airport), median, cheapest non-stop and fare range, a chart comparing the cheapest options, tables with every option analysed, and a Markdown download.

### What the numbers mean

| Term | Meaning |
| --- | --- |
| **Trip total** (holiday mode) | Cheapest round-trip fare from city A **plus** the cheapest round-trip fare from city B, for the same go and return dates. Example: €200 from Amsterdam + €300 from Manchester = **€500**. |
| **Combined trip total if both fly** (compare mode) | The same sum, shown inside the comparison report for the chosen destination. |
| **Cheapest fare** | The lowest total price Google Flights returned for that round trip in one direction, for the selected number of adults, cabin class and stop filter. |
| **Median of the N destinations checked** | The middle value of all trip totals that returned a complete price. Half of the destinations are cheaper than this, half are more expensive — it puts the winner's price in perspective. |
| **Extra vs cheapest** | How much more a destination costs than the cheapest one found (e.g. `+€78`). |
| **Be at airport** | The time you should be at your departure airport for that flight: departure time minus 2 hours (`AIRPORT_BUFFER_MINUTES` in `flight_report/timing.py`). If that falls on the previous day it says “(day before)”. |
| **Airport gap** | Difference between the two travellers' “be at airport” times (identical to the difference between their departure times), with who is earlier, e.g. `2h 30m apart · AMS earlier`. `Same time` means both leave at the same time. |
| **Arrival gap** | Difference between the two arrival times at the destination, with who lands earlier, e.g. `1h 45m apart · MAN earlier`. Arrivals after midnight are taken into account. |
| **Return gap** | Difference between the two return departure times from the destination, with whose flight leaves earlier. |
| **Meet-up timing** | One-line summary of the airport gap, arrival gap and (for round trips) return gap, shown in the fixed-destination comparison. |
| **Saving (%)** (compare mode) | The difference between the two cheapest fares, expressed as a percentage of the **more expensive** fare. |
| **Cheapest non-stop** (compare mode) | Lowest fare with no stops in either direction; “None found” means every option analysed had at least one stop. |
| **Options listed** (compare mode) | How many priced options are included in the report for that city. Rows without a price (rare) are skipped and counted separately. |
| **Adults per traveller** | Each flight is priced for this many adults. With 1, every traveller books one ticket; the trip total adds the two travellers' fares. |

---

## Project structure

```
mansterdam_flight_checker/
├── app.py                      # Streamlit page: mode switch, forms, report rendering
├── flight_report/
│   ├── models.py               # Dataclasses and enums (FlightOption, ComparisonReport, HolidayDeal, HolidaySearchResult, …)
│   ├── holidays.py             # Curated European destination catalogue + Quick/Standard/Thorough scopes
│   ├── catalog.py              # Airport list/lookup built from the `flights` package data
│   ├── timing.py               # Meet-up timing: be-at-airport times, arrival and return gaps
│   ├── search.py               # Adapter around `fli`: builds filters (incl. multi-airport cities), converts results
│   ├── service.py              # compare_routes() and search_holiday_deals() orchestration
│   ├── report.py               # Stats, formatting, verdicts and both Markdown exports
│   └── cards.py                # HTML/CSS for verdict banners, city cards, holiday deal cards
├── tests/                      # Offline pytest suite (no network calls)
├── .streamlit/config.toml      # Streamlit settings (no usage stats, compact toolbar)
├── requirements.txt            # Runtime dependencies
├── requirements-dev.txt        # Runtime + pytest
└── README.md
```

### How the data flows

```
Streamlit widgets (app.py)
        │  two starting cities, dates, params, scope
        ▼
flight_report.service.search_holiday_deals()
        │  one round-trip lookup per (starting city, destination), run in parallel
        ├──► flight_report.search.GoogleFlightsSearcher.search()
        │           │  builds FlightSearchFilters (all airports of the city), calls fli.search.SearchFlights
        │           ▼
        │       Google Flights  ──►  list[FlightOption]  ──►  cheapest per city
        ▼
HolidayDeal.total_price = cheapest from A + cheapest from B
HolidayDeal.timing      = flight_report.timing.timing_for_options(cheapest A, cheapest B)
                          (be-at-airport times, arrival times, return departures and their gaps)
        ▼
HolidaySearchResult ──► report.py  (verdict, ranking table, gaps, Markdown)
                    └─► cards.py   (verdict banner, top-deal cards, meet-up timing, chart, tables)
```

A few implementation details worth knowing:

- **One lookup per city and destination:** for each destination the app asks Google Flights for the cheapest round-trip option from city A and from city B (one outbound option expanded into its return flights). A destination is ranked once both lookups succeeded.
- **Why a catalogue and not Google's “Explore”:** the `flights` package also has an Explore endpoint, but in live testing it was rate-limit flaky and returned prices for only about 20 of 76 destinations. Exact round-trip lookups are reliable and give real itineraries; a curated catalogue of 112 popular destinations keeps the search broad and complete.
- **Round-trip prices:** the `flights` library returns `(outbound, return)` pairs. The total price for a specific pairing is carried on the return row, so the app uses that and falls back to the outbound price only when the return row has no price.
- **Errors don't hide results:** every lookup is summarised independently. If one city fails for one destination, that destination is listed under “Destinations without a complete price” with the reason, and the rest of the ranking is unaffected.
- **Fresh client per lookup:** the underlying `SearchFlights` client is stateful, so a new one is created for every search. The library itself caps requests at about 10 per second, which keeps the parallel scan within Google's limits.
- **Caching:** both the detailed comparison and the holiday scan are cached for 15 minutes per unique set of inputs. Scans with failed lookups are evicted from the cache immediately so a retry really retries.

---

## Running the tests

The tests are completely offline — they use fake search results and Streamlit's `AppTest` harness, so no requests go to Google.

```bash
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest
```

You should see all tests pass (290 tests). They cover the data models, statistics, formatting, the meet-up timing calculations (airport buffer, arrival/return gaps, overnight arrivals), both Markdown exports, the destination catalogue (every airport code is validated against the `flights` package), the Google Flights adapter (including multi-airport cities), the holiday and comparison services, the HTML cards, and the full Streamlit flows including validation, caching, stale-report warnings and destination drill-down.

---

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `ERROR: No matching distribution found for flights` or `No solution found ... requires Python >=3.10` | You are using Python 3.9 or older. Install Python 3.12 (from [python.org](https://www.python.org/downloads/), with `brew install python@3.12`, or with `uv python install 3.12`), then recreate the virtual environment with that interpreter: `python3.12 -m venv .venv`. |
| `streamlit: command not found` | The virtual environment is not active. Run `source .venv/bin/activate` (Windows: `.venv\Scripts\Activate.ps1`) first, or use `python -m streamlit run app.py`. |
| Port 8501 is already in use | Run `streamlit run app.py --server.port 8502`. |
| The holiday scan takes long | Pick a smaller **Destinations to check** scope: Quick takes about 10–15 seconds, Standard 20–35 seconds, Thorough up to about a minute. Results are cached for 15 minutes, so pressing the button again with the same inputs is instant. |
| Some destinations are missing from the ranking | Open **“Destinations without a complete price”** in the report: it lists each one with the reason (no flights from one city for those dates, or a failed lookup). Failed lookups are not cached, so press **Find cheap holidays** again to retry. |
| A card says “Search failed: …” | Google Flights returned no usable answer for that lookup, or the network request failed. Wait a moment and retry; try nearby dates, another starting airport, or a different scope. |
| A destination like “Rome” is missing because you fly to Rome, or your own city is not suggested | Destinations served by either starting airport are skipped on purpose. |
| I want a city with several airports | Multi-airport cities in the catalogue are already searched across all their airports. In **Compare two cities** you pick one specific airport. |

---

## Limitations & fair use

- Fares are **live snapshots** from Google Flights. They change often and are only guaranteed once booked. The app does not include checked bags, seat selection or other extras, and does not book anything.
- **The catalogue is curated:** 112 popular European holiday destinations (cities and islands) rather than every airport in Europe. Each destination is a city, so its price is the cheapest way to reach any of its airports. Smaller regional airports and non-holiday destinations may not be included.
- **Same dates for both travellers:** both flights are priced for the same go and return dates; the app does not search flexible date ranges or different lengths of stay.
- **Timing is based on the two cheapest flights:** the gaps compare the cheapest itinerary from each city, not every possible combination. “Be at the airport” assumes a **2-hour check-in buffer** before departure (change `AIRPORT_BUFFER_MINUTES` in `flight_report/timing.py` if you prefer 1.5 or 3 hours), and all times are the local times at each airport as reported by Google Flights — time zones are already reflected in those local times.
- Prices are shown in the currency you pick; Google converts them from its local currency, so the exact amount can differ slightly from the airline's own site.
- The app is not affiliated with Google. It relies on the unofficial [`flights`](https://pypi.org/project/flights/) package, so a change on Google's side can break lookups until that package is updated (`pip install -U flights`).
- A Thorough scan makes roughly 450 requests to Google Flights. Please use it for personal trip planning and be gentle with how often you run it — cached results help.
