# Kenai Peninsula events

One page listing upcoming events in **Kenai, Soldotna, Cooper Landing and Homer** (plus nearby
Nikiski and Ninilchik), with a focus on outdoors and fine arts. Filter by date, town and category,
or search. Your filter choices are remembered.

## How to use it

The live page rebuilds itself every 6 hours on GitHub Pages (see `.github/workflows/update.yml`).
You can also build it on your own computer:

1. Open the Terminal app and go to this folder:
   ```bash
   cd "/Users/davidabel/Documents/claude code/peninsula-events"
   ```
2. Collect fresh events and open the page:
   ```bash
   python3 collect.py
   ```
   Run it again whenever you want new events. It looks 60 days ahead.

## Where the events come from

| Category | Sources |
|---|---|
| Theater | Triumvirate Theatre (TicketLeap), Pier One Theatre |
| Fine arts, music | Homer Council on the Arts, Bunnell Street Arts Center, Pratt Museum |
| Outdoors | Kenai Watershed Forum, Cook Inletkeeper, Center for Alaskan Coastal Studies, Kachemak Heritage Land Trust |
| Breweries | Grace Ridge Brewing |
| Adult rec | Soldotna Field House and Ice Arena public sessions (drop-in soccer and futsal, adult flag football, ping pong, disc golf, public skate, Rusty Blades adult hockey, adult sync skating) |
| High school sports | ArbiterLive schedules for Soldotna, Kenai Central, Homer, Nikiski and Ninilchik (home games only), plus school concerts and plays |

Some places (Kenai River Brewing, St. Elias, Homer Brewing, the Cooper Landing chamber, the
wildlife refuge) don't publish a calendar the script can read. They're listed at the bottom of the
page under "Also worth checking."

## Files

- `collect.py`: downloads the events. Add or remove sources in the `SOURCES` list near the top;
  keyword rules for categories are in `CATEGORY_RULES`.
- `template.html`: the page design.
- `index.html`: the finished page (rebuilt every time you run `collect.py`).
- `data.json`: the raw collected events, useful for checking problems.

If a source is down, the page still builds and the Sources list shows "couldn't load" for it.
