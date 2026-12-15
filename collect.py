"""
Kenai Peninsula events collector: Kenai, Soldotna, Cooper Landing and Homer.

Run it with:   python3 collect.py
It downloads upcoming events from each source below, then writes index.html
(a single page you can open in any browser) and opens it.

Uses only Python's built-in libraries, so there is nothing to install.
"""

import html
import json
import os
import re
import sys
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.cookiejar import CookieJar
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
USER_AGENT = "Mozilla/5.0 (Macintosh) peninsula-events personal calendar"
AK = ZoneInfo("America/Anchorage")
DAYS_AHEAD = 60

# Towns shown as their own filter. Anything else nearby is grouped as "Nearby".
TOWNS = ["Kenai", "Soldotna", "Cooper Landing", "Homer"]
NEARBY = ["Nikiski", "Sterling", "Kasilof", "Ninilchik", "Anchor Point", "Clam Gulch", "Fritz Creek", "Seldovia"]

# ---------------------------------------------------------------------------
# Sources. Edit here to add or remove one.
#   kind:     how the calendar is read (see the fetch_* functions below)
#   town:     used when the event itself doesn't say where it is
#   category: used when no keyword rule (further down) matches the title
# ---------------------------------------------------------------------------
SOURCES = [
    # Theater
    {"name": "Triumvirate Theatre", "kind": "ticketleap", "id": "triumviratetheatre",
     "town": "Kenai", "category": "Theater", "link": "https://triumviratetheatre.org/"},
    {"name": "Pier One Theatre", "kind": "squarespace", "url": "https://pieronetheatre.org/events",
     "town": "Homer", "category": "Theater", "link": "https://pieronetheatre.org/"},
    # Fine arts and museums
    {"name": "Homer Council on the Arts", "kind": "tribe", "site": "https://homerart.org",
     "town": "Homer", "category": "Fine arts", "link": "https://homerart.org/"},
    {"name": "Bunnell Street Arts Center", "kind": "tribe", "site": "https://bunnellarts.org",
     "town": "Homer", "category": "Fine arts", "link": "https://bunnellarts.org/"},
    {"name": "Pratt Museum", "kind": "tribe", "site": "https://prattmuseum.org",
     "town": "Homer", "category": "Fine arts", "link": "https://prattmuseum.org/"},
    # Outdoors and nature learning
    {"name": "Kenai Watershed Forum", "kind": "tribe", "site": "https://kenaiwatershed.org",
     "town": "Soldotna", "category": "Outdoors", "link": "https://kenaiwatershed.org/"},
    {"name": "Cook Inletkeeper", "kind": "tribe", "site": "https://inletkeeper.org",
     "town": "Homer", "category": "Outdoors", "link": "https://inletkeeper.org/"},
    {"name": "Center for Alaskan Coastal Studies", "kind": "squarespace",
     "url": "https://akcoastalstudies.org/events", "town": "Homer", "category": "Outdoors",
     "link": "https://akcoastalstudies.org/events"},
    {"name": "Kachemak Heritage Land Trust", "kind": "squarespace",
     "url": "https://kachemaklandtrust.org/events", "town": "Homer", "category": "Outdoors",
     "link": "https://kachemaklandtrust.org/events"},
    # Breweries (only Grace Ridge publishes a readable calendar)
    {"name": "Grace Ridge Brewing", "kind": "squarespace", "url": "https://graceridgebrewing.com/calendar",
     "town": "Homer", "category": "Breweries", "link": "https://graceridgebrewing.com/calendar"},
    # Adult recreation at the Soldotna Regional Sports Complex (Finnly booking schedules)
    {"name": "Soldotna Field House", "kind": "finnly", "host": "soldotnafh", "schedule": 762,
     "town": "Soldotna", "category": "Adult rec", "venue": "Soldotna Field House",
     "link": "https://soldotnafh.finnlyconnect.com/schedule/762",
     # only the city's public "Activity:" sessions, minus kids' programs and all-day open hours
     "keep": r"^Activity:", "drop": r"youth|tots?\b|grades|kids|homeschool|open gym|walking track"},
    {"name": "Soldotna Ice Arena", "kind": "finnly", "host": "soldotnaice", "schedule": 767,
     "town": "Soldotna", "category": "Adult rec", "venue": "Soldotna Ice Arena",
     "link": "https://soldotnaice.finnlyconnect.com/schedule/767",
     "keep": r"public skate|rusty blades|adult|stick ?(&|and|n) ?puck|drop[- ]in|broomball|curling|open hockey",
     "drop": r"tots|homeschool lts|private"},
    # High school sports: home games only (ArbiterLive school calendars)
    {"name": "Soldotna High School", "kind": "arbiter", "id": 21192, "town": "Soldotna",
     "category": "Sports", "link": "https://arbiterlive.com/School/Calendar/21192"},
    {"name": "Kenai Central High School", "kind": "arbiter", "id": 11643, "town": "Kenai",
     "category": "Sports", "link": "https://arbiterlive.com/School/Calendar/11643"},
    {"name": "Homer High School", "kind": "arbiter", "id": 10383, "town": "Homer",
     "category": "Sports", "link": "https://arbiterlive.com/School/Calendar/10383"},
    {"name": "Nikiski High School", "kind": "arbiter", "id": 16009, "town": "Nikiski",
     "category": "Sports", "link": "https://arbiterlive.com/School/Calendar/16009"},
    {"name": "Ninilchik School", "kind": "arbiter", "id": 16018, "town": "Ninilchik",
     "category": "Sports", "link": "https://arbiterlive.com/School/Calendar/16018"},
]

# Places worth checking that don't publish a calendar this script can read.
CHECK_ALSO = [
    ("Breweries", "Kenai River Brewing (Soldotna)", "https://www.kenairiverbrewing.com/events"),
    ("Breweries", "St. Elias Brewing (Soldotna)", "https://www.steliasbrewingco.com/"),
    ("Breweries", "Homer Brewing Company", "https://homerbrew.com/"),
    ("Outdoors", "Kenai National Wildlife Refuge programs", "https://www.fws.gov/refuge/kenai/visit-us/activities"),
    ("Outdoors", "Alaska Islands & Ocean Visitor Center (Homer)", "https://www.fws.gov/refuge/alaska-maritime"),
    ("Community", "Cooper Landing Chamber calendar", "https://www.cooperlandingchamber.com/calendar-of-events"),
    ("Community", "Kenai Chamber & Visitor Center calendar", "https://web.kenaichamber.org/atlas/calendar"),
    ("Community", "Peninsula Clarion community calendar", "https://events.peninsulaclarion.com/cal"),
    ("Community", "Homer News community calendar", "https://events.homernews.com/cal"),
    ("Sports", "All Homer High team schedules", "https://kpbsd.org/schools/homer-high/athletics/"),
    ("Adult rec", "Soldotna Field House hours, open gym and drop-in info", "https://www.soldotna.org/departments/parks_recreation/field_house.php"),
]

# Title keywords that set the category (checked in this order). Sports games keep "Sports".
CATEGORY_RULES = [
    ("Theater", r"\b(play|theat(er|re)|shakespeare|drama|musical|improv|one[- ]act|staged reading)\b"),
    ("Music", r"\b(concert|jam|band|choir|chorus|orchestra|symphony|music|songwriter|recital|fiddle)\b"),
    ("Outdoors", r"\b(hike|hiking|ski|skiing|snowshoe|bird|birding|wildlife|trail|fish|fishing|nature|"
                 r"outdoor|beach|tide ?pool|kayak|paddle|garden|watershed|walk|stream|river|forest|"
                 r"moose|whale|stars|aurora|ecology|salmon|wetland|plant|tree)\b"),
    ("Fine arts", r"\b(art|arts|paint|painting|pottery|wheel|ceramic|clay|gallery|exhibit|exhibition|craft|"
                  r"print|printmaking|sculpt|poetry|film|dance|drawing|photograph|weaving|fiber|studio)\b"),
]
SKIP_TITLES = re.compile(r"board of directors|board meeting|no school|early release|practice\b|certif|"
                         r"in-service|inservice|parent.teacher|conference day", re.I)
SCHOOL_EVENT_KEEP = re.compile(r"\b(concert|play|musical|art show|choir|band|drama|recital|"
                               r"showcase|festival|one[- ]acts?|production)\b", re.I)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def get(url, params=None, timeout=30, opener=None, data=None):
    if params:
        url = url + "?" + urlencode(params)
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, */*"},
                  data=urlencode(data).encode() if data else None)
    with (opener.open(req, timeout=timeout) if opener else urlopen(req, timeout=timeout)) as resp:
        return resp.read().decode("utf-8", "ignore")


def clean(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def town_for(city, default):
    """Return the town filter value, or None if the event is somewhere else (e.g. Anchorage)."""
    if not city:
        return default
    for t in TOWNS + NEARBY:
        if t.lower() in city.lower():
            return t
    return None


def categorize(title, default):
    if default == "Sports":
        return "Sports"
    for cat, pattern in CATEGORY_RULES:
        if re.search(pattern, title, re.I):
            return cat
    return default


def event(src, title, start, end=None, all_day=False, town=None, venue="", url="", note=""):
    return {
        "title": title,
        "start": start.isoformat(),
        "end": end.isoformat() if end else None,
        "allDay": all_day,
        "town": town or src["town"],
        "venue": venue,
        "category": categorize(title, src["category"]),
        "source": src["name"],
        "url": url or src["link"],
        "note": note,
    }


# ---------------------------------------------------------------------------
# Readers, one per kind of calendar
# ---------------------------------------------------------------------------
def fetch_tribe(src, start, end):
    """WordPress sites using The Events Calendar plugin."""
    out, url = [], src["site"] + "/wp-json/tribe/events/v1/events"
    params = {"per_page": 50, "start_date": start.strftime("%Y-%m-%d"), "end_date": end.strftime("%Y-%m-%d")}
    for _ in range(6):  # at most 300 events per source
        d = json.loads(get(url, params))
        for e in d.get("events", []):
            venue = e.get("venue") if isinstance(e.get("venue"), dict) else {}
            town = town_for(venue.get("city"), src["town"])
            if not town:
                continue
            s = datetime.fromisoformat(e["start_date"]).replace(tzinfo=AK)
            f = datetime.fromisoformat(e["end_date"]).replace(tzinfo=AK)
            out.append(event(src, clean(e["title"]), s, f, e.get("all_day", False), town,
                             clean(venue.get("venue", "")), e.get("url", ""), clean(e.get("cost", ""))))
        if not d.get("next_rest_url"):
            break
        url, params = d["next_rest_url"], None
    return out


def fetch_squarespace(src, start, end):
    d = json.loads(get(src["url"], {"format": "json"}))
    base = src["url"].split("/", 3)[:3]
    out = []
    for e in d.get("upcoming", []):
        s = datetime.fromtimestamp(e["startDate"] / 1000, AK)
        f = datetime.fromtimestamp(e["endDate"] / 1000, AK) if e.get("endDate") else None
        loc = e.get("location") or {}
        city = loc.get("addressLine2", "")
        town = town_for(city, src["town"])
        if not town or s > end:
            continue
        out.append(event(src, clean(e["title"]), s, f, False, town, clean(loc.get("addressTitle", "")),
                         "/".join(base) + e.get("fullUrl", "")))
    return out


def fetch_ticketleap(src, start, end):
    d = json.loads(get(f"https://events.ticketleap.com/api/organization-listing/{src['id']}/upcoming"))
    out = []
    for e in d.get("listings", []):
        s = datetime.fromisoformat(e["event_start"]).replace(tzinfo=AK)
        f = datetime.fromisoformat(e["event_end"]).replace(tzinfo=AK) if e.get("event_end") else None
        note = []
        if e.get("children_count", 0) > 1:
            note.append(f"{e['children_count']} performances")
        if e.get("min_price_fmt"):
            note.append("from " + e["min_price_fmt"])
        if e.get("sold_out"):
            note.append("SOLD OUT")
        out.append(event(src, clean(e["listing_title"]), s, f, False, town_for(e.get("venue_city"), src["town"]),
                         clean(e.get("venue_name", "")),
                         "https://events.ticketleap.com/tickets/" + e["listing_slug"], " · ".join(note)))
    return out


def fetch_arbiter(src, start, end):
    """ArbiterLive school calendars. Keeps home games and arts events (concerts, plays)."""
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    get(f"https://arbiterlive.com/School/Calendar/{src['id']}", opener=opener)  # sets the school in the session
    d = json.loads(get("https://arbiterlive.com/School/GetEventsByEntity/", opener=opener, data={
        "startDate": f"{start.year}-{start.month}-{start.day}", "endDate": f"{end.year}-{end.month}-{end.day}"}))
    out = []
    school = src["name"].replace(" School", "")
    for e in json.loads(d["EventsFilteredDetailString"]):
        title, kind = clean(e["title"]), e.get("itemType")
        s = datetime.strptime(e["start"], "%m/%d/%Y %I:%M %p").replace(tzinfo=AK)
        tbd = s.hour == 0 and s.minute in (0, 1)  # 12:01 AM means "time not posted"
        url = "https://arbiterlive.com" + e["url"] if e.get("url") else src["link"]
        if kind == "Game" and not e.get("isAwayGame"):
            # "Varsity Boys Basketball vs. Seward High School" -> "Soldotna High: Varsity Boys Basketball vs. Seward"
            title = school + ": " + title.replace(" High School", "").replace(" School", "")
            out.append(event(src, title, s, None, tbd, url=url, venue=src["name"],
                             note="Time not posted yet" if tbd else ""))
        elif kind == "Event" and SCHOOL_EVENT_KEEP.search(title) and not SKIP_TITLES.search(title):
            out.append(event(src, school + ": " + title, s, None, tbd, url=url, venue=src["name"])
                       | {"category": categorize(title, "Music")})
    return out


def fetch_finnly(src, start, end):
    """Finnly Connect facility schedules (the bookings are embedded in the schedule page)."""
    page = get(f"https://{src['host']}.finnlyconnect.com/schedule/{src['schedule']}")
    first = page.find('{"EventId"')
    bookings, _ = json.JSONDecoder().raw_decode(page[page.rfind("[", 0, first):])
    keep, drop = re.compile(src["keep"], re.I), re.compile(src["drop"], re.I)
    out = []
    for b in bookings:
        kind, desc = b.get("EventTypeName") or "", clean(b.get("Description"))
        text = kind + " " + desc
        if kind == "Conflict" or not keep.search(desc if src["keep"].startswith("^") else text) or drop.search(text):
            continue
        s = datetime.fromisoformat(b["start"]).replace(tzinfo=AK)
        f = datetime.fromisoformat(b["end"]).replace(tzinfo=AK)
        if f < start or s > end:
            continue
        out.append(dict(title=finnly_title(kind, desc), s=s, f=f))
    events, seen = [], set()
    for e in out:  # one booking often covers several courts or rinks: list it once
        if (e["title"], e["s"]) not in seen:
            seen.add((e["title"], e["s"]))
            events.append(event(src, e["title"], e["s"], e["f"], False, venue=src["venue"], url=src["link"])
                          | {"category": src["category"]})
    return events


def finnly_title(kind, desc):
    """'Activity: Adult Coed Flag Football Adult Coed Flag' -> 'Adult Coed Flag Football'."""
    if kind.lower().startswith("rusty blades"):
        return kind.replace("Rusty Blades", "Rusty Blades adult hockey")
    words = re.sub(r"^Activity:\s*", "", desc).replace("Artic", "Arctic").split() or kind.split()
    for k in range(2, len(words)):  # cut where the opening words start repeating
        if words[k:k + 2] == words[:2]:
            words = words[:k]
            break
    return " ".join(words)


READERS = {"tribe": fetch_tribe, "squarespace": fetch_squarespace, "finnly": fetch_finnly,
           "ticketleap": fetch_ticketleap, "arbiter": fetch_arbiter}


def collect_source(src, start, end):
    try:
        evs = [e for e in READERS[src["kind"]](src, start, end) if not SKIP_TITLES.search(e["title"])]
        return {"name": src["name"], "link": src["link"], "ok": True, "count": len(evs)}, evs
    except Exception as exc:  # one broken source shouldn't stop the page
        print(f"  ! {src['name']}: {exc}", file=sys.stderr)
        return {"name": src["name"], "link": src["link"], "ok": False, "error": str(exc)[:200], "count": 0}, []


# ---------------------------------------------------------------------------
def main():
    now = datetime.now(AK)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=DAYS_AHEAD)
    print(f"Collecting events {start:%b %d} to {end:%b %d} from {len(SOURCES)} sources…")

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda s: collect_source(s, start, end), SOURCES))

    events, seen = [], set()
    for status, evs in results:
        print(f"  {'✓' if status['ok'] else '✗'} {status['name']}: {status['count']}")
        for e in evs:
            key = (e["title"].lower(), e["start"][:16])
            stop = datetime.fromisoformat(e["end"]) if e["end"] else datetime.fromisoformat(e["start"])
            if key in seen or stop < start or datetime.fromisoformat(e["start"]) > end:
                continue
            seen.add(key)
            events.append(e)
    events.sort(key=lambda e: e["start"])

    data = {
        "generated": now.isoformat(),
        "towns": TOWNS,
        "events": events,
        "sources": [r[0] for r in results],
        "checkAlso": [{"category": c, "name": n, "url": u} for c, n, u in CHECK_ALSO],
    }
    with open(os.path.join(HERE, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    with open(os.path.join(HERE, "template.html"), encoding="utf-8") as f:
        template = f.read()
    payload = json.dumps(data).replace("</", "<\\/")
    out_path = os.path.join(HERE, "index.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(template.replace("/*__DATA__*/null", payload))
    print(f"Wrote {len(events)} events to {out_path}")
    if "--no-open" not in sys.argv:
        webbrowser.open("file://" + out_path)


if __name__ == "__main__":
    main()
