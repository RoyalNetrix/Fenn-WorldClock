# World clocks for Fenn

Times in other cities on your Fenn notch.

## What it does

- Wide tile: the first two cities and their current time.
- Page: your local time plus every city you added, each with its offset and Today/Tomorrow/Yesterday.
- Add a city by name (`Tokyo`, `new york`) or by zone (`Asia/Dubai`). Click the x to remove one.
- Accents are optional: `Plzeň` and `plzen`, `Zürich` and `zurich`, `São Paulo` and `sao paulo` all work, and your spelling is kept on the clock.
- About 160 cities that share a time zone with a bigger city are built in (Plzeň, Brno, Munich, Kraków, Manchester, Kandy and more), so the clock shows the city you asked for.
- **Any city, town or village:** if a place isn't built in, the plugin looks it up online and shows the right time. It asks Open-Meteo's place search first (cities and towns), then OpenStreetMap (villages and hamlets). Type `Zlín`, `Springfield, Missouri` or the smallest village you know. If several places match, pick one from the list, and use **Not listed? Search OpenStreetMap** to dig deeper. A **Search online** switch turns all of this off.
- Or type your own label and the zone, like `Plzeň = Europe/Prague` or `Home = Asia/Colombo`. That works without internet.
- Defaults: London, New York, Tokyo, Sydney. Updates once a minute.
- A **24-hour** switch changes the clocks to 12-hour (`9:12 PM`).
- If the time zone data is missing, the page shows an **Install tzdata** button that fixes it in one click.

## Install

1. Copy this folder to `%APPDATA%\Fenn\plugins\worldclock\` so that `plugin.toml` and `main.py` sit directly inside it.
2. In Fenn, open **Settings** and turn on **Plugin dev mode**. The tile appears within a few seconds, with no restart. (Without dev mode, restart Fenn.)
3. New tiles are added after the built-in ones, possibly on the second page. Use the pencil in the grid to move or resize it.

Requires Fenn with plugin support.

## Requirements

Python 3.9+ (Fenn can set it up for you, or use your own). Windows has no timezone database of its own, so the clocks need the `tzdata` package. If it is missing, cities show `?` and the page offers an **Install tzdata** button. You can also run `python -m pip install tzdata` yourself, in the Python that runs the plugin.

## Network and privacy

- Normally none. Built-in cities, zone names and your own labels are all worked out on your PC.
- **Only when you add a place that isn't built in, and Search online is on:**
  - `geocoding-api.open-meteo.com` gets the name you typed and answers with matching places and their time zones.
  - `nominatim.openstreetmap.org` (OpenStreetMap's search) gets the name you typed, but only if Open-Meteo found nothing or you press **Not listed? Search OpenStreetMap**.
  - `api.open-meteo.com` gets the coordinates of the OpenStreetMap place you chose, only to find its time zone.
  - Nothing else is sent, at most one search per click. Turn Search online off and the plugin uses no network at all.
- Answers from these services are treated as untrusted: they are size-limited, only redirects to HTTPS are followed, names are cleaned before they are shown, and time zones are checked before they are saved.
- **Only if you press Install tzdata:** the plugin runs `python -m pip install tzdata` with the Python that runs it, which downloads that package from pypi.org. Nothing else ever runs pip, and the package name is fixed in the code.

## Settings and data

- Your city list, the 12/24-hour choice and the Search online switch are saved in `%APPDATA%\Fenn\plugin-data\worldclock\config.json`.

## Limitations

- A name that matches several zones uses the first match alphabetically. Type the full zone (`America/Chicago`) to be exact.
- Online search needs internet. Without it (or with Search online off), a place that isn't built in needs the `Label = Zone` form.
- OpenStreetMap's free search is meant for light use. The plugin only searches when you add a place, never in the background.
- A village that isn't in OpenStreetMap either needs the `Label = Zone` form: pick the time zone of the nearest place. Zone names are listed at [en.wikipedia.org/wiki/List_of_tz_database_time_zones](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones).
- Up to 24 clocks. You can add the same zone twice under different labels.

## Troubleshooting

- **Tile says "Stopped":** hover it to see the error and the last lines of the plugin's output.
- **Nothing happens:** Fenn can set up Python for you. If that didn't work, make sure `python --version` works in a new PowerShell window, or install Python from python.org and tick "Add python.exe to PATH".
- **Full log:** the logs of the last ten Fenn runs are in `%APPDATA%\Fenn\logs`.
- **Plugins are programs.** They run with the same rights as Fenn. Read the code (it is one short file) before installing any plugin.

## Credits and license

Place search by [Open-Meteo.com](https://open-meteo.com/) (free for non-commercial use, see their terms) and, for villages, [OpenStreetMap](https://www.openstreetmap.org/copyright) data © OpenStreetMap contributors (ODbL) through Nominatim. Not affiliated with either.

MIT. See `LICENSE`.

## Files

- `plugin.toml`: the plugin manifest.
- `main.py`: the whole plugin.
- `LICENSE`, `.gitignore`.
