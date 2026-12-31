"""Hourly refresh. Runs on GitHub's computers, without Claude and without your PC.
Reads public price pages and news feeds, writes data/prices.json, sources.json, headlines.json and status.json.
A page that fails, reads oddly, or moves more than 25% changes nothing: the old figure and its date stay."""
import csv, gzip, html, json, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA, HISTORY, JUMP = ROOT / "data", ROOT / "tools" / "history.csv", 0.25
NOW = datetime.now(timezone.utc)
TODAY = NOW.astimezone(ZoneInfo("America/New_York")).date()
rd = lambda n: json.loads((DATA / f"{n}.json").read_text(encoding="utf-8"))
def wr(n, o): (DATA / f"{n}.json").write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")

def raw(url, tries=2):
    for k in range(tries):
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (page reader)"}), timeout=30).read(6_000_000)
            return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b
        except Exception:
            if k == tries - 1: raise

def text(url):
    s = raw(url).decode("utf-8", "replace")
    s = re.sub(r"(?is)<(script|style|svg|noscript)\b.*?</\1>", " ", s)
    s = re.sub(r"(?i)</(p|div|li|tr|h\d|table)>|<br[^>]*>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)</t[dh]>", " | ", s)))
    return re.sub(r"\s*\n\s*", "\n", re.sub(r"[ \t\xa0]+", " ", s))

# ---- prices
TE = {"ga": "te-ga", "ge": "te-ge", "nd": "te-nd", "li": "te-li", "co": "te-co", "cu": "te-cu", "ni": "te-ni"}
UNITS = {"cny/kg": "CNY/kg", "cny/t": "CNY/t", "usd/t": "USD/t", "usd/lbs": "USD/lb"}
HEAD = re.compile(r"\w+ (?:\w+ )*?(?:to|at) ([\d,.]+) (\S+) on (\w+ \d+, \d{4})[^\n]*?Over the past month, [^.\n]*? has (?:(risen|fallen) ([\d.]+)%|remained flat)([^\n]*)")
YEAR = re.compile(r"(up|down) ([\d.]+)% compared|([\d.]+)% (higher|lower) than a year ago")
FX = re.compile(r"USD/CNY exchange rate \w+ (?:to|at|flat at) ([\d.]+) on (\w+ \d+, \d{4})")
num = lambda s: float(s.replace(",", ""))
iso = lambda s, f="%B %d, %Y": datetime.strptime(s, f).date().isoformat()

def te(t):
    """(price, unit, date, 30-day %, 1-year %) or None"""
    m = HEAD.search(t); y = m and YEAR.search(m[6])
    if not y or m[2].lower() not in UNITS: return None
    month = 0.0 if not m[4] else num(m[5]) * (1 if m[4] == "risen" else -1)
    return num(m[1]), UNITS[m[2].lower()], iso(m[3]), month + 0.0, num(y[2] or y[3]) * (1 if (y[1] or y[4]) in ("up", "higher") else -1) + 0.0
def smm_c(t):
    v = re.search(r"China Artificial Graphite \(for High-End EV Battery\)\s*([\d,.]+) USD/tonne", t)
    d = re.search(r"SMM-BM-AM-001\n(?:[^\n]*\n){1,8}?\| (\d{4}-\d\d-\d\d)", t)
    return (num(v[1]), d[1]) if v and d else None
def smi(t):
    v = re.search(r"\nGermanium \|\s*\$([\d,.]+) \|", t); d = re.search(r"Last updated (\w+ \d+ \d{4})", t)
    return (float(round(num(v[1]))), iso(d[1], "%b %d %Y")) if v and d else None
def yatech(t):
    v = re.search(r"([\d,.]+) USD/mtu, China domestic", t); d = re.search(r"Tungsten prices today: (\d+ \w+ \d{4})", t)
    return (num(v[1]), iso(d[1], "%d %B %Y")) if v and d else None
SPOTS = [("c", "main", "smm-c", smm_c), ("ge", "ex", "smi", smi), ("w", "cn", "yatech", yatech)]  # mineral, field, source, reader

def prices():
    P, S, notes = rd("prices"), rd("sources"), []
    keys = [*TE.values(), "te-fx", *(s[2] for s in SPOTS)]
    def grab(k):
        try: return k, text(S[k]["u"]), None
        except Exception as e: return k, "", f"{type(e).__name__}"
    with ThreadPoolExecutor(4) as pool: got = {k: (t, e) for k, t, e in pool.map(grab, keys)}
    ok = 0
    def put(i, field, k, v, when, unit=None):
        nonlocal ok
        old = P["items"][i][field]
        why = None
        if unit and unit != old["unit"]: why = f"unit is now {unit}"
        elif not (old["date"] <= when <= (TODAY + timedelta(days=1)).isoformat()): why = f"page date is {when}"
        elif v <= 0 or abs(v / old["v"] - 1) > JUMP: why = f"held, moved from {old['v']} to {v}"
        if why: notes.append(f"{i}: {why}"); return False
        old.update(v=v, date=min(when, TODAY.isoformat())); S[k]["d"] = max(S[k]["d"], old["date"]) ; ok += 1
        return True
    for i, k in TE.items():
        t, err = got[k]; p = te(t) if t else None
        if not p: notes.append(f"{i}: {err or 'page wording changed'}"); continue
        if put(i, "main", k, p[0], p[2], p[1]): P["items"][i].update(d30={"p": p[3], "src": k}, y1={"p": p[4], "src": k})
    for i, field, k, f in SPOTS:
        t, err = got[k]; p = f(t) if t else None
        if not p: notes.append(f"{i} {field}: {err or 'page wording changed'}"); continue
        put(i, field, k, *p)
    m = FX.search(got["te-fx"][0])
    if m and abs(num(m[1]) / P["usdcny"] - 1) < .05:
        r = round(num(m[1]), 3); P["usdcny"] = r; P["note"] = re.sub(r"at [\d.]+ per dollar", f"at {r} per dollar", P["note"])
        S["te-fx"].update(n=f"Trading Economics, USD/CNY {r}", d=min(iso(m[2]), TODAY.isoformat()))
    else: notes.append("USD/CNY: not updated")
    if ok: P["asOf"] = TODAY.isoformat()
    return P, S, ok, notes

# ---- headlines
G = lambda q: "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q + " when:3d", "hl": "en-US", "gl": "US", "ceid": "US:en"})
TOPIC = '("rare earth" OR gallium OR germanium OR tungsten OR antimony OR cobalt OR lithium OR graphite OR nickel OR copper OR "critical minerals" OR "export controls")'
FEEDS = [
    *[("major", n, G(f"site:{s} {TOPIC}")) for n, s in (("Reuters", "reuters.com"), ("Bloomberg", "bloomberg.com"), ("WSJ", "wsj.com"), ("FT", "ft.com"), ("AP", "apnews.com"), ("BBC", "bbc.com"), ("CNBC", "cnbc.com"))],
    *[("specialist", n, G(f"site:{s} {TOPIC}")) for n, s in (("Mining.com", "mining.com"), ("Benchmark", "source.benchmarkminerals.com"), ("Fastmarkets", "fastmarkets.com"), ("SMM", "news.metal.com"))],
    ("specialist", "Northern Miner", "https://www.northernminer.com/feed/"),
    ("specialist", "Mining Technology", "https://www.mining-technology.com/feed/"),
    ("independent", "The Oregon Group", "https://theoregongroup.com/feed/"),
]
TAGS = {"ga": "gallium", "ge": "germanium", "nd": r"neodymium|rare.earth", "dy": r"dysprosium|rare.earth", "tb": r"terbium|rare.earth", "li": "lithium", "co": "cobalt",
        "c": "graphite", "cu": "copper", "ni": "nickel", "sb": "antimony", "w": "tungsten"}
WIDE = re.compile(r"critical mineral|export (control|curb|ban)|chip (curb|bill|law|export)", re.I)
JUNK = re.compile(r"stock price|historical prices|financials -|quote -|profile and biography|stock movers|press release|sponsored|morning meeting|midday review|\bETF\b|\([A-Z.]{3,6}\) |Corp\.? \(|symposium|podcast|(Corp|Inc|Ltd)\.?$", re.I)

def feed(f):
    kind, name, url = f
    try: items = list(ET.fromstring(raw(url)).iter("item"))
    except Exception as e: return name, [], type(e).__name__
    rows = []
    for i in items:
        t, u, w = (i.findtext(k) or "" for k in ("title", "link", "pubDate"))
        if JUNK.search(t) or not u.startswith("https://"): continue
        t = re.sub(r"\s+", " ", re.sub(r" - [^-]{2,40}$", "", t)).strip()[:200]
        m = [k for k, r in TAGS.items() if re.search(rf"\b(?:{r})", t, re.I)]
        if not m and not WIDE.search(t): continue
        try: d = parsedate_to_datetime(w).astimezone(timezone.utc)
        except (TypeError, ValueError): continue
        if NOW - timedelta(days=4) < d <= NOW + timedelta(hours=1): rows.append({"n": name, "type": kind, "t": t, "u": u, "d": d.isoformat(timespec="minutes"), "m": m[:3]})
    return name, sorted(rows, key=lambda r: r["d"], reverse=True)[:8], None

def headlines():
    with ThreadPoolExecutor(4) as pool: got = list(pool.map(feed, FEEDS))
    seen, out = set(), []
    for r in sorted((r for _, rs, _ in got for r in rs), key=lambda r: r["d"], reverse=True):
        k = re.sub(r"\W+", "", r["t"].lower())[:60]
        if k not in seen: seen.add(k); out.append(r)
    return out[:40], [f"{n}: {e}" for n, _, e in got if e]

def check(P, S):
    for i, p in P["items"].items():
        for f in ("main", "ex", "cn", "alt", "fob"):
            if p.get(f): assert p[f]["v"] > 0 and p[f]["src"] in S and re.fullmatch(r"\d{4}-\d\d-\d\d", p[f]["date"]), f"{i}.{f}"
    assert len(P["items"]) == 12 and all(s["u"].startswith("https://") for s in S.values())

def main():
    P, S, ok, notes = prices(); check(P, S)
    H, bad = headlines()
    wr("prices", P); wr("sources", S)
    if H: wr("headlines", {"items": H})
    old = rd("status") if (DATA / "status.json").exists() else {}
    stamp = NOW.isoformat(timespec="seconds")
    wr("status", {"checked": stamp, "pricesAt": stamp if ok else old.get("pricesAt"), "headlinesAt": stamp if H else old.get("headlinesAt"), "priceCount": ok, "priceTotal": len(TE) + len(SPOTS), "notes": notes + bad})
    seen = {tuple(r[:3]) for r in csv.reader(HISTORY.open(encoding="utf-8"))}
    with HISTORY.open("a", newline="", encoding="utf-8") as h:
        w = csv.writer(h, lineterminator="\n")
        for i, p in P["items"].items():
            for k in ("main", "ex", "cn", "alt", "fob"):
                if p.get(k) and (i, k, p[k]["date"]) not in seen: w.writerow([i, k, p[k]["date"], p[k]["v"], p[k]["unit"], p[k]["src"]])
    print(f"{ok} of {len(TE) + len(SPOTS)} prices read, {len(H)} headlines")
    for n in notes + bad: print("-", n)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); main()
