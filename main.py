"""Fenn world clocks. Stdlib only. Windows has no time zone database of its own, so the page offers an Install
button (pip install tzdata) when it is missing.
Network: only when you add a city that is not built in, and only if "Search online" is on: Open-Meteo's place
search (geocoding-api.open-meteo.com) gets the name you typed and answers with the time zone. If it finds nothing,
or you ask for more, OpenStreetMap's search (nominatim.openstreetmap.org) gets the name, and Open-Meteo's
forecast service (api.open-meteo.com) turns the chosen place's coordinates into a time zone."""
import importlib, json, os, re, subprocess, sys, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import datetime
try:
    from zoneinfo import ZoneInfo, available_timezones
except ImportError:
    ZoneInfo = available_timezones = None

DATA = os.environ.get("FENN_DATA_DIR") or os.environ.get("NOOK_DATA_DIR") or "."   # NOOK_DATA_DIR is the older name
CFG_PATH = os.path.join(DATA, "config.json")
out_lock = threading.Lock()
cfg = {"zones": ["Europe/London", "America/New_York", "Asia/Tokyo", "Australia/Sydney"], "h24": True, "online": True}
tile_w, msg_note, installing, inst_note = 104, "", False, ""
choices, choices_src, searching = [], "", False   # search results waiting for your pick (and where they came from); True while a search runs
MAX_ZONES = 24
GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"
AGENT = "fenn-worldclock-plugin (+https://github.com/RoyalNetrix/Fenn-WorldClock)"   # Nominatim asks every app to identify itself
ZONE_RE = r"[A-Za-z0-9_+\-]+(/[A-Za-z0-9_+\-]+){0,2}"
UNKNOWN = "Unknown place. Try a city, a zone (Asia/Dubai), or your own label: Plzeň = Europe/Prague"

# Cities that have no time zone of their own: they share the zone of a bigger city.
PLACES = {
    "Europe/Prague": ["Plzeň", "Pilsen", "Brno", "Ostrava", "Olomouc", "Liberec", "České Budějovice", "Hradec Králové", "Pardubice"],
    "Europe/Berlin": ["Munich", "München", "Hamburg", "Frankfurt", "Cologne", "Köln", "Stuttgart", "Düsseldorf", "Leipzig", "Dresden", "Nuremberg", "Nürnberg", "Hanover"],
    "Europe/Warsaw": ["Kraków", "Krakow", "Gdańsk", "Wrocław", "Poznań", "Łódź", "Katowice"],
    "Europe/Rome": ["Milan", "Milano", "Naples", "Napoli", "Turin", "Torino", "Florence", "Firenze", "Venice", "Venezia", "Bologna", "Genoa"],
    "Europe/Madrid": ["Barcelona", "Valencia", "Seville", "Sevilla", "Bilbao", "Málaga", "Zaragoza"],
    "Europe/Paris": ["Lyon", "Marseille", "Toulouse", "Nice", "Bordeaux", "Lille", "Strasbourg", "Nantes"],
    "Europe/London": ["Manchester", "Birmingham", "Liverpool", "Edinburgh", "Glasgow", "Leeds", "Bristol", "Cardiff", "Belfast"],
    "Europe/Vienna": ["Graz", "Salzburg", "Innsbruck", "Linz"],
    "Europe/Zurich": ["Geneva", "Genève", "Basel", "Bern", "Lausanne"],
    "Europe/Amsterdam": ["Rotterdam", "The Hague", "Utrecht", "Eindhoven"],
    "Europe/Brussels": ["Antwerp", "Antwerpen", "Ghent", "Gent", "Bruges"],
    "Europe/Budapest": ["Debrecen", "Szeged"],
    "Europe/Belgrade": ["Novi Sad", "Niš"],
    "Europe/Moscow": ["Saint Petersburg", "St Petersburg", "Kazan"],
    "America/New_York": ["Boston", "Washington", "Miami", "Philadelphia", "Atlanta", "Orlando", "Pittsburgh", "Baltimore", "Charlotte"],
    "America/Chicago": ["Dallas", "Houston", "Austin", "Minneapolis", "Kansas City", "Milwaukee", "New Orleans", "San Antonio"],
    "America/Denver": ["Salt Lake City", "Albuquerque", "Boulder"],
    "America/Los_Angeles": ["San Francisco", "Seattle", "San Diego", "Las Vegas", "Portland", "San Jose", "Sacramento"],
    "America/Toronto": ["Ottawa", "Montréal", "Montreal", "Québec"],
    "America/Mexico_City": ["Guadalajara", "Monterrey", "Puebla"],
    "America/Sao_Paulo": ["Rio de Janeiro", "Brasília", "Brasilia", "Salvador"],
    "Asia/Kolkata": ["Mumbai", "Delhi", "New Delhi", "Bangalore", "Bengaluru", "Hyderabad", "Chennai", "Pune", "Ahmedabad"],
    "Asia/Colombo": ["Kandy", "Galle", "Jaffna", "Negombo", "Matara", "Kurunegala", "Anuradhapura"],
    "Asia/Shanghai": ["Beijing", "Shenzhen", "Guangzhou", "Chengdu", "Wuhan", "Tianjin"],
    "Asia/Tokyo": ["Osaka", "Kyoto", "Nagoya", "Yokohama", "Sapporo", "Fukuoka"],
    "Asia/Seoul": ["Busan", "Incheon"],
    "Asia/Dubai": ["Abu Dhabi", "Sharjah"],
    "Australia/Sydney": ["Canberra", "Newcastle"],
    "Pacific/Auckland": ["Wellington", "Christchurch"],
}


def send(msg):
    with out_lock:
        sys.stdout.write(json.dumps(msg) + "\n")
        sys.stdout.flush()


def load_cfg():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass


def save_cfg():
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
    except OSError as e:
        print("save failed:", e, file=sys.stderr)


def txt(text, **kw):
    return {"type": "text", "text": text, **kw}


def install_package(pkg):
    """Installs one fixed package (never user input) into the Python that is running this plugin.
    Only called when you click the Install button. Returns (ok, short message)."""
    def pip(*args):
        return subprocess.run([sys.executable, "-m", "pip", *args, "--disable-pip-version-check", pkg],
                              capture_output=True, text=True, timeout=180,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        r = pip("install")
        if r.returncode != 0 and "No module named pip" in (r.stdout + r.stderr):
            subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"], capture_output=True, text=True, timeout=180,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            r = pip("install")
        if r.returncode != 0:
            r = pip("install", "--user")
        importlib.invalidate_caches()
        if r.returncode == 0:
            return True, "Installed."
        lines = (r.stderr or r.stdout).strip().splitlines()
        hint = " (this Python has no pip)" if "No module named pip" in (r.stdout + r.stderr) else ""
        return False, (lines[-1][:80] if lines else "pip failed") + hint
    except Exception as e:
        return False, str(e)[:80]


def default_label(z):
    return z.split("/")[-1].replace("_", " ")


def split_entry(e):
    z, _, label = e.partition("|")
    return z, label


def tfmt(dt):
    return dt.strftime("%H:%M") if cfg["h24"] else dt.strftime("%I:%M %p").lstrip("0")


def tshort(dt):
    """The same time, as short as it can be, for the narrow tile: 14:05, or 2:05p in 12-hour mode."""
    return dt.strftime("%H:%M") if cfg["h24"] else dt.strftime("%I:%M").lstrip("0") + ("a" if dt.hour < 12 else "p")


def rows():
    local = datetime.now().astimezone()
    res, missing = [], False
    for entry in cfg["zones"]:
        z, label = split_entry(entry)
        name = label or default_label(z)
        try:
            t = datetime.now(ZoneInfo(z))
        except Exception:
            res.append((entry, name, None, "", None))
            missing = True
            continue
        mins = int((t.utcoffset() - local.utcoffset()).total_seconds() // 60)
        h, m = divmod(abs(mins), 60)
        off = ("+" if mins >= 0 else "-") + f"{h}h" + (f" {m}m" if m else "")
        day = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}.get((t.date() - local.date()).days, "")
        sub = f"{day} · {off}" if mins else day
        res.append((entry, name, tfmt(t), sub, tshort(t)))
    return local, res, missing


render_lock = threading.RLock()


def render():
    with render_lock:
        draw()


def draw():
    local, rs, missing = rows()
    if tile_w < 70:
        tile = txt(tfmt(local), size="title", bold=True)
    else:
        lines = [f"{ts} {n}" for _, n, _, _, ts in rs[:2] if ts] or (["Zone data missing", "Open to fix"] if missing else ["Open to add cities"])
        tile = {"type": "row", "align": "center", "gap": 10, "children": [
            {"type": "icon", "icon": "globe-hemisphere-west", "size": 26, "color": "accent"},
            {"type": "column", "gap": 0, "children": [txt(s, size="small") for s in lines]}]}
    send({"type": "tile", "view": tile})

    def row(zid, name, t, sub, removable):
        kids = [{"type": "column", "gap": 0, "children": [txt(name, bold=True), txt(sub, size="small", color="dim")]},
                {"type": "spacer"}, txt(t or "?", size="title")]
        if removable:
            kids.append({"type": "button", "id": "rm:" + zid, "icon": "x", "tooltip": "Remove"})
        return {"type": "row", "align": "center", "gap": 8, "children": kids}

    note = msg_note
    fix = []
    if missing:
        fix = [txt("Installing…" if installing else "Time zone data is missing for this Python.", size="small", color="red"),
               *([] if installing else [{"type": "button", "id": "install", "label": "Install tzdata", "icon": "download-simple", "primary": True}])]
    page = {"type": "column", "gap": 8, "scroll": True, "children": [
        {"type": "row", "align": "center", "gap": 8, "children": [
            {"type": "input", "id": "add", "value": "", "hint": "Add any city (Plzeň, Tokyo, Springfield, Missouri)", "width": 230},
            {"type": "spacer"},
            {"type": "toggle", "id": "online", "value": bool(cfg["online"]), "label": "Search online"},
            {"type": "toggle", "id": "h24", "value": bool(cfg["h24"]), "label": "24-hour"}]},
        *([txt(note, size="small", color="red")] if note else []),
        *([txt("Searching…", size="small", color="dim")] if searching else []),
        *([txt("Which one?", size="small", color="dim"),
           *[{"type": "button", "id": f"pick:{k}", "label": " · ".join(x for x in (p["name"], p["admin1"], p["country"]) if x) + (f"  ({default_label(p['tz'])})" if p.get("tz") else ""), "width": 0}
             for k, p in enumerate(choices)],
           *([{"type": "button", "id": "osm", "label": "Not listed? Search OpenStreetMap", "icon": "magnifying-glass", "width": 0}] if choices_src == "om" else []),
           {"type": "button", "id": "cancel", "label": "Cancel", "icon": "x"}] if choices else []),
        *fix,
        *([txt(inst_note, size="small", color="dim")] if inst_note else []),
        row("local", "Local", tfmt(local), local.strftime("%a %d %b"), False),
        *[row(z, n, t, s, True) for z, n, t, s, _ in rs]]}
    send({"type": "page", "view": page})


EXTRA = str.maketrans({"ł": "l", "Ł": "l", "ø": "o", "Ø": "o", "đ": "d", "Đ": "d", "ß": "ss", "æ": "ae", "Æ": "ae", "œ": "oe", "ı": "i"})


def norm(s):
    """Lower case, no accents, spaces and hyphens as underscores: 'Plzeň' and 'plzen' are the same."""
    s = unicodedata.normalize("NFKD", str(s).translate(EXTRA))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[\s\-_]+", "_", s.strip().lower())


ALIASES = {}
for _zone, _cities in PLACES.items():
    for _city in _cities:
        _key = norm(_city)
        if _key not in ALIASES or ALIASES[_key][1].isascii():   # keep the accented spelling when a city is listed both ways
            ALIASES[_key] = (_zone, _city)
_zone_names = None


def zone_names():
    global _zone_names
    if _zone_names is None:
        _zone_names = sorted(available_timezones()) if available_timezones else []
    return _zone_names


def clean_label(s):
    s = " ".join(str(s).replace("|", " ").split())[:30]
    return s if s.isprintable() else ""


def lookup(text):
    """Turns what you typed into a saved entry: 'Zone' or 'Zone|Label'. Or None.
    Accepts a city ('Tokyo', 'Plzeň', 'zurich'), a zone ('Asia/Dubai') or your own label ('Plzeň = Europe/Prague')."""
    text = " ".join(str(text).split())
    own = ""
    if "=" in text:
        own, _, text = text.partition("=")
        own, text = clean_label(own), text.strip()
    n = norm(text)
    if not n or not zone_names():
        return None
    zone, label = None, own
    by_full = {norm(z): z for z in zone_names()}
    if n in by_full:                                   # a full zone name: Asia/Dubai
        zone = by_full[n]
    else:                                              # a city that has its own zone: Tokyo, Zurich
        zone = next((z for z in zone_names() if norm(z.split("/")[-1]) == n), None)
    if zone is None and n in ALIASES:                  # a city that shares a zone: Plzeň, Munich, Kandy
        zone, alias_label = ALIASES[n]
        label = label or alias_label
    if zone is None:
        return None
    if not label and not text.isascii():               # keep the spelling you typed: Zürich, São Paulo
        label = clean_label(text)
    if label and norm(label) == norm(default_label(zone)) and label.isascii():
        label = ""
    return zone + ("|" + label if label else "")


def friendly(e):
    s = str(e)
    if any(k in s for k in ("11001", "getaddrinfo", "Name or service", "unreachable", "10051", "10065")):
        return "no internet"
    if "timed out" in s:
        return "timed out"
    return s[:40]


MAX_BYTES = 1_000_000   # no answer from these services is ever this big: refuse to read more
MAX_INPUT = 100         # the most characters of what you type that are ever sent anywhere


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Follow redirects only to HTTPS, so an answer can't push a request onto plain HTTP."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise urllib.error.URLError("refused a redirect to a non-HTTPS address")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(SafeRedirect)


def safe(value, limit):
    """Text that came from the internet: one line, printable characters only, cut to `limit`."""
    s = " ".join(str(value).split())[:limit]
    return s if s.isprintable() else "".join(c for c in s if c.isprintable())


def get_json(url, params):
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": AGENT, "Accept": "application/json"})
    with OPENER.open(req, timeout=8) as r:
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("answer too large")
    return json.loads(raw)


def geo_search(text):
    """Open-Meteo place search: up to 6 distinct places, best first. Raises on network trouble."""
    def ask(name):
        d = get_json(GEOCODE, {"name": name, "count": 10, "language": "en", "format": "json"})
        return (d.get("results") or []) if isinstance(d, dict) else []
    found = ask(text)
    if not found and "," in text:      # the service wants an exact qualifier; try the bare name and match loosely
        base, _, hint = text.partition(",")
        hint = norm(hint)
        found = [x for x in ask(base.strip()) if isinstance(x, dict) and hint and any(hint in norm(x.get(k, "")) for k in ("admin1", "country", "country_code"))]
    out, seen = [], set()
    for x in found if isinstance(found, list) else []:
        if not isinstance(x, dict) or not isinstance(x.get("name"), str):
            continue
        tz, name = x.get("timezone", ""), safe(x["name"], 60)
        key = (name, str(x.get("admin1")), str(x.get("country_code")))
        if name and isinstance(tz, str) and re.fullmatch(ZONE_RE, tz) and key not in seen:
            seen.add(key)
            out.append({"name": name, "admin1": safe(x.get("admin1") or "", 40), "country": safe(x.get("country") or "", 40), "tz": tz})
    return out[:6]


def osm_search(text):
    """OpenStreetMap (Nominatim) place search, for villages and hamlets: up to 6 places, with coordinates but no zone yet."""
    base = {"q": text, "format": "jsonv2", "limit": 8, "addressdetails": 1, "accept-language": "en"}
    found = get_json(NOMINATIM, dict(base, featureType="settlement"))
    if not isinstance(found, list) or not found:
        time.sleep(1.1)   # Nominatim's rule: at most one request per second
        found = get_json(NOMINATIM, base)
        found = [x for x in found if isinstance(x, dict) and x.get("category") in ("place", "boundary")] if isinstance(found, list) else []
    out, seen = [], set()
    for x in found:
        if not isinstance(x, dict):
            continue
        try:
            lat, lon = float(x["lat"]), float(x["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        a = x.get("address") if isinstance(x.get("address"), dict) else {}
        raw = x.get("name") if isinstance(x.get("name"), str) and x.get("name").strip() else str(x.get("display_name", "")).split(",")[0]
        name = safe(raw, 60)
        admin1, country = safe(a.get("state") or a.get("region") or a.get("county") or "", 40), safe(a.get("country") or "", 40)
        key = (name, admin1, country)
        if name and key not in seen:
            seen.add(key)
            out.append({"name": name, "admin1": admin1, "country": country, "lat": lat, "lon": lon, "tz": ""})
    return out[:6]


def tz_for(lat, lon):
    """The time zone of a spot on Earth, from Open-Meteo's forecast service."""
    d = get_json(FORECAST, {"latitude": round(lat, 3), "longitude": round(lon, 3), "current": "temperature_2m",
                            "timezone": "auto", "forecast_days": 1})
    tz = d.get("timezone", "")
    if not (isinstance(tz, str) and re.fullmatch(ZONE_RE, tz)):
        raise ValueError("no time zone for that spot")
    return tz


def entry_for(place, typed):
    """Saved entry for a search result: the zone, plus a label (the spelling you typed if it is the same name)."""
    label = clean_label(place["name"])
    base = typed.partition(",")[0].strip()
    if base and not base.isascii() and norm(base) == norm(place["name"]):
        label = clean_label(base)
    if label and norm(label) == norm(default_label(place["tz"])) and label.isascii():
        label = ""
    return place["tz"] + ("|" + label if label else "")


def add_entry(entry):
    """Adds a clock and returns the note to show ('' when all is well)."""
    if entry in cfg["zones"]:
        return "That one is already in the list."
    if len(cfg["zones"]) >= MAX_ZONES:
        return f"Up to {MAX_ZONES} clocks. Remove one first."
    cfg["zones"].append(entry)
    save_cfg()
    return ""


def run_search(text, only_osm=False):
    """Open-Meteo first (cities and towns, with their zone). OpenStreetMap when that finds nothing, or when asked
    (villages and hamlets). One match is added at once; several are shown for you to pick."""
    global msg_note, choices, choices_src, searching
    searching, choices, msg_note = True, [], ""
    render()
    try:
        found, src = ([], "osm") if only_osm else (geo_search(text), "om")
        if not found:
            found, src = osm_search(text), "osm"
        if len(found) == 1 and not found[0]["tz"]:
            found[0]["tz"] = tz_for(found[0]["lat"], found[0]["lon"])
    except Exception as e:
        searching, msg_note = False, f"Couldn't search online ({friendly(e)}). Use your own label instead: Plzeň = Europe/Prague"
        render()
        return
    searching = False
    if not found:
        msg_note = f"No place found for \"{text[:30]}\" (searched Open-Meteo and OpenStreetMap). Check the spelling, add a country (Springfield, Missouri), or use Label = Zone."
    elif len(found) == 1:
        msg_note = add_entry(entry_for(found[0], text))
    else:
        choices, choices_src = [dict(p, typed=text) for p in found], src
    render()


def search_and_add(text):
    run_search(text)


def resolve_and_add(place):
    """An OpenStreetMap place has coordinates but no zone yet: ask for it, then add the clock."""
    global msg_note, choices, searching
    searching, choices = True, []
    render()
    try:
        place["tz"] = place["tz"] or tz_for(place["lat"], place["lon"])
        note = add_entry(entry_for(place, place["typed"]))
    except Exception as e:
        note = f"Couldn't get the time zone ({friendly(e)})."
    searching, msg_note = False, note
    render()


def do_install():
    global installing, inst_note
    installing, inst_note = True, ""
    render()
    ok, msg = install_package("tzdata")
    installing, inst_note = False, msg
    global _zone_names
    _zone_names = None
    try:
        ZoneInfo.clear_cache()
    except Exception:
        pass
    render()


def ticker():
    while True:
        render()
        time.sleep(60 - time.time() % 60 + 0.2)


def sanitize_cfg():
    """Settings files can be corrupted or hand-edited: keep only values of the right type and range."""
    def valid(e):
        if not isinstance(e, str) or len(e) > 120:
            return False
        z, sep, label = e.partition("|")
        return bool(re.fullmatch(r"[A-Za-z0-9_+\-]+(/[A-Za-z0-9_+\-]+){0,2}", z)) and (not sep or (0 < len(label) <= 40 and label.isprintable()))
    cfg["zones"] = list(dict.fromkeys(e for e in cfg.get("zones", []) if valid(e)))[:MAX_ZONES]
    cfg["h24"] = cfg.get("h24") is not False
    cfg["online"] = cfg.get("online") is not False


def main():
    global tile_w, msg_note, choices, searching
    try:
        sys.stdin.reconfigure(encoding="utf-8")
    except Exception:
        pass
    load_cfg()
    sanitize_cfg()
    threading.Thread(target=ticker, daemon=True).start()
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        t = msg.get("type")
        if t == "event":
            i, v = str(msg.get("id")), msg.get("value")
            if i == "add" and msg.get("kind") == "submit":
                q = " ".join(str(v or "").split())[:MAX_INPUT]
                z = lookup(q)
                choices = []
                if z:
                    msg_note = add_entry(z)
                elif len(q) > 1 and cfg["online"] and not searching:
                    msg_note, searching = "", True   # mark it busy now, so a second Enter can't start a second search
                    threading.Thread(target=search_and_add, args=(q,), daemon=True).start()
                else:
                    msg_note = UNKNOWN if q else ""
                render()
            elif i.startswith("pick:"):
                k = int(i[5:]) if i[5:].isdigit() else -1
                if 0 <= k < len(choices) and not choices[k].get("tz") and not searching:
                    searching = True
                    threading.Thread(target=resolve_and_add, args=(choices[k],), daemon=True).start()
                else:
                    if 0 <= k < len(choices):
                        msg_note = add_entry(entry_for(choices[k], choices[k]["typed"]))
                    choices = []
                render()
            elif i == "osm":
                if choices and not searching:
                    searching = True
                    threading.Thread(target=run_search, args=(choices[0]["typed"], True), daemon=True).start()
                render()
            elif i == "cancel":
                choices, msg_note = [], ""
                render()
            elif i == "online":
                cfg["online"] = bool(v)
                save_cfg()
                render()
            elif i == "h24":
                cfg["h24"] = bool(v)
                save_cfg()
                render()
            elif i == "install" and not installing:
                threading.Thread(target=do_install, daemon=True).start()
            elif i.startswith("rm:") and i[3:] in cfg["zones"]:
                cfg["zones"].remove(i[3:])
                save_cfg()
                render()
        elif t == "layout" and msg.get("target") == "tile":
            tile_w = msg.get("width", tile_w)
            render()
        elif t == "shutdown":
            save_cfg()
            return


if __name__ == "__main__":
    main()
