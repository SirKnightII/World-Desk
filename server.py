#!/usr/bin/env python3
"""World News Hub - run: python3 server.py  then open http://localhost:8000
Collects RSS news from Europe, Asia, Americas, Africa, Middle East + global
categories, ranks by importance, tags positive/negative, and lets you
translate the page with Google Translate."""
import base64, hmac, json, os, re, time, html, threading, zlib, struct
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime, format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen, Request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlparse, parse_qs, quote

PORT = int(os.environ.get("WORLD_DESK_PORT") or os.environ.get("PORT") or 8000)
# 127.0.0.1 = only this computer can open the page. Use WORLD_DESK_HOST=0.0.0.0 to let other devices (or a web host) reach it
HOST = os.environ.get("WORLD_DESK_HOST", "127.0.0.1")
# Set WORLD_DESK_PASSWORD to ask for a password before showing anything (use it whenever others can reach the page)
PASSWORD = os.environ.get("WORLD_DESK_PASSWORD", "")
CACHE_SECONDS = 60  # refresh every minute

B = "https://feeds.bbci.co.uk/news/"
# (source, region, category, url) - add your own feeds here!
FEEDS = [
    ("BBC", "Europe", "World", B + "world/europe/rss.xml"),
    ("BBC", "Asia", "World", B + "world/asia/rss.xml"),
    ("BBC", "Americas", "World", B + "world/us_and_canada/rss.xml"),
    ("BBC", "Americas", "World", B + "world/latin_america/rss.xml"),
    ("BBC", "Africa", "World", B + "world/africa/rss.xml"),
    ("BBC", "Middle East", "World", B + "world/middle_east/rss.xml"),
    ("Guardian", "Europe", "World", "https://www.theguardian.com/world/europe-news/rss"),
    ("Guardian", "Asia", "World", "https://www.theguardian.com/world/asia-pacific/rss"),
    ("Guardian", "Americas", "World", "https://www.theguardian.com/world/americas/rss"),
    ("Al Jazeera", "Global", "World", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("Japan Times", "Asia", "World", "https://www.japantimes.co.jp/feed/"),
    ("BBC", "Global", "Economics", B + "business/rss.xml"),
    ("Guardian", "Global", "Economics", "https://www.theguardian.com/business/rss"),
    ("BBC", "Global", "Sports", "https://feeds.bbci.co.uk/sport/rss.xml"),
    ("Guardian", "Global", "Sports", "https://www.theguardian.com/sport/rss"),
    ("BBC", "Global", "Technology", B + "technology/rss.xml"),
    ("BBC", "Global", "Science", B + "science_and_environment/rss.xml"),
    ("BBC", "Global", "Health", B + "health/rss.xml"),
    ("BBC", "Global", "Culture", B + "entertainment_and_arts/rss.xml"),
    ("NPR", "Americas", "World", "https://feeds.npr.org/1004/rss.xml"),
    ("NPR", "Americas", "Economics", "https://feeds.npr.org/1006/rss.xml"),
    # German (last value = language code)
    ("Tagesschau", "Europe", "World", "https://www.tagesschau.de/index~rss2.xml", "de"),
    ("Spiegel", "Europe", "World", "https://www.spiegel.de/ausland/index.rss", "de"),
    ("Spiegel", "Global", "Economics", "https://www.spiegel.de/wirtschaft/index.rss", "de"),
    ("Spiegel", "Global", "Sports", "https://www.spiegel.de/sport/index.rss", "de"),
    # Italian
    ("ANSA", "Europe", "World", "https://www.ansa.it/sito/notizie/mondo/mondo_rss.xml", "it"),
    ("ANSA", "Global", "Economics", "https://www.ansa.it/sito/notizie/economia/economia_rss.xml", "it"),
    ("ANSA", "Global", "Sports", "https://www.ansa.it/sito/notizie/sport/sport_rss.xml", "it"),
    ("ANSA", "Global", "Technology", "https://www.ansa.it/sito/notizie/tecnologia/tecnologia_rss.xml", "it"),
]

NYT = "https://rss.nytimes.com/services/xml/rss/nyt/"
FEEDS += [
    ("DW", "Europe", "World", "https://rss.dw.com/xml/rss-en-all"),
    ("France 24", "Europe", "World", "https://www.france24.com/en/rss"),
    ("Sky News", "Europe", "World", "https://feeds.skynews.com/feeds/rss/world.xml"),
    ("Sky News", "Global", "Economics", "https://feeds.skynews.com/feeds/rss/business.xml"),
    ("Sky News", "Global", "Technology", "https://feeds.skynews.com/feeds/rss/technology.xml"),
    ("Le Monde", "Europe", "World", "https://www.lemonde.fr/en/rss/une.xml"),
    ("Zeit", "Europe", "World", "https://newsfeed.zeit.de/index", "de"),
    ("FAZ", "Europe", "World", "https://www.faz.net/rss/aktuell/", "de"),
    ("Süddeutsche", "Europe", "World", "https://rss.sueddeutsche.de/rss/Topthemen", "de"),
    ("Der Standard", "Europe", "World", "https://www.derstandard.at/rss", "de"),
    ("Kicker", "Global", "Sports", "https://newsfeed.kicker.de/news/aktuell", "de"),
    ("Corriere", "Europe", "World", "https://xml2.corriereobjects.it/rss/homepage.xml", "it"),
    ("Repubblica", "Europe", "World", "https://www.repubblica.it/rss/homepage/rss2.0.xml", "it"),
    ("Gazzetta", "Global", "Sports", "https://www.gazzetta.it/rss/home.xml", "it"),
    ("NYT", "Americas", "World", NYT + "Americas.xml"),
    ("NYT", "Global", "World", NYT + "World.xml"),
    ("NYT", "Global", "Economics", NYT + "Business.xml"),
    ("NYT", "Global", "Technology", NYT + "Technology.xml"),
    ("NYT", "Global", "Sports", NYT + "Sports.xml"),
    ("NYT", "Global", "Science", NYT + "Science.xml"),
    ("NYT", "Global", "Health", NYT + "Health.xml"),
    ("NYT", "Global", "Culture", NYT + "Arts.xml"),
    ("CBC", "Americas", "World", "https://www.cbc.ca/webfeed/rss/rss-world"),
    ("CNBC", "Global", "Economics", "https://www.cnbc.com/id/10000664/device/rss/rss.html"),
    ("The Economist", "Global", "Economics", "https://www.economist.com/finance-and-economics/rss.xml"),
    ("Nikkei Asia", "Asia", "World", "https://asia.nikkei.com/rss/feed/nar"),
    ("SCMP", "Asia", "World", "https://www.scmp.com/rss/91/feed"),
    ("CNA", "Asia", "World", "https://www.channelnewsasia.com/rssfeeds/8395986"),
    ("Straits Times", "Asia", "World", "https://www.straitstimes.com/news/asia/rss.xml"),
    ("Times of India", "Asia", "World", "https://timesofindia.indiatimes.com/rssfeeds/296589292.cms"),
    ("Times of Israel", "Middle East", "World", "https://www.timesofisrael.com/feed/"),
    ("Arab News", "Middle East", "World", "https://www.arabnews.com/rss.xml"),
    ("Africanews", "Africa", "World", "https://www.africanews.com/feed/rss"),
    ("Ars Technica", "Global", "Technology", "https://feeds.arstechnica.com/arstechnica/index"),
    ("TechCrunch", "Global", "Technology", "https://techcrunch.com/feed/"),
    ("Wired", "Global", "Technology", "https://www.wired.com/feed/rss"),
    ("NASA", "Global", "Science", "https://www.nasa.gov/feed/"),
    ("ScienceDaily", "Global", "Science", "https://www.sciencedaily.com/rss/all.xml"),
    ("WHO", "Global", "Health", "https://www.who.int/rss-feeds/news-english.xml"),
    ("Guardian", "Global", "Culture", "https://www.theguardian.com/culture/rss"),
    ("ESPN", "Global", "Sports", "https://www.espn.com/espn/rss/news"),
    ("Sky Sports", "Global", "Sports", "https://www.skysports.com/rss/12040"),
    # Arts
    ("Artnet News", "Global", "Arts", "https://news.artnet.com/feed"),
    ("Hyperallergic", "Global", "Arts", "https://hyperallergic.com/feed/"),
    ("Colossal", "Global", "Arts", "https://www.thisiscolossal.com/feed/"),
    ("Guardian", "Global", "Arts", "https://www.theguardian.com/artanddesign/rss"),
    ("Smithsonian", "Global", "Arts", "https://www.smithsonianmag.com/rss/arts-culture/"),
    # History
    ("Smithsonian", "Global", "History", "https://www.smithsonianmag.com/rss/history/"),
    ("Ancient Origins", "Global", "History", "https://www.ancient-origins.net/rss.xml"),
    ("Archaeology Magazine", "Global", "History", "https://www.archaeology.org/feed"),
    ("Live Science", "Global", "History", "https://www.livescience.com/feeds/all"),
    # More languages (use the Translate dropdown to read them)
    ("Le Monde FR", "Europe", "World", "https://www.lemonde.fr/rss/une.xml", "fr"),
    ("France 24 FR", "Europe", "World", "https://www.france24.com/fr/rss", "fr"),
    ("Le Figaro", "Europe", "World", "https://www.lefigaro.fr/rss/figaro_actualites-a-la-une.xml", "fr"),
    ("RFI", "Global", "World", "https://www.rfi.fr/fr/rss", "fr"),
    ("BBC Afrique", "Africa", "World", "https://feeds.bbci.co.uk/afrique/rss.xml", "fr"),
    ("El País", "Europe", "World", "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/portada", "es"),
    ("El Mundo", "Europe", "World", "https://e00-elmundo.uecdn.es/elmundo/rss/portada.xml", "es"),
    ("BBC Mundo", "Americas", "World", "https://feeds.bbci.co.uk/mundo/rss.xml", "es"),
    ("DW Español", "Global", "World", "https://rss.dw.com/xml/rss-sp-all", "es"),
    ("Marca", "Global", "Sports", "https://e00-marca.uecdn.es/rss/portada.xml", "es"),
    ("BBC Brasil", "Americas", "World", "https://feeds.bbci.co.uk/portuguese/rss.xml", "pt"),
    ("Folha", "Americas", "World", "https://feeds.folha.uol.com.br/emcimadahora/rss091.xml", "pt"),
    # Specialist sources
    ("ARTnews", "Global", "Arts", "https://www.artnews.com/feed/"),
    ("Dezeen", "Global", "Arts", "https://www.dezeen.com/feed/"),
    ("ArchDaily", "Global", "Arts", "https://www.archdaily.com/feed"),
    ("Federal Reserve", "Global", "Economics", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("ECB", "Europe", "Economics", "https://www.ecb.europa.eu/rss/press.xml"),
    ("Bank of England", "Europe", "Economics", "https://www.bankofengland.co.uk/rss/news"),
    ("VoxEU", "Global", "Economics", "https://cepr.org/rss/vox-content"),
    ("MarketWatch", "Global", "Economics", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("Phys.org", "Global", "Science", "https://phys.org/rss-feed/"),
    ("New Scientist", "Global", "Science", "https://www.newscientist.com/feed/home/"),
    ("Quanta", "Global", "Science", "https://api.quantamagazine.org/feed/"),
    ("Space.com", "Global", "Science", "https://www.space.com/feeds/all"),
    ("Science News", "Global", "Science", "https://www.sciencenews.org/feed"),
    ("STAT", "Global", "Health", "https://www.statnews.com/feed/"),
    ("MIT Technology Review", "Global", "Technology", "https://www.technologyreview.com/feed/"),
    ("IEEE Spectrum", "Global", "Technology", "https://spectrum.ieee.org/feeds/feed.rss"),
    ("Engadget", "Global", "Technology", "https://www.engadget.com/rss.xml"),
    ("HistoryExtra", "Global", "History", "https://www.historyextra.com/feed/"),
    ("Medievalists", "Global", "History", "https://www.medievalists.net/feed/"),
    ("JSTOR Daily", "Global", "History", "https://daily.jstor.org/feed/"),
    ("Guardian", "Global", "Sports", "https://www.theguardian.com/football/rss"),
    ("Autosport", "Global", "Sports", "https://www.autosport.com/rss/feed/all"),
    ("Motorsport.com", "Global", "Sports", "https://www.motorsport.com/rss/f1/news/"),
    ("Literary Hub", "Global", "Culture", "https://lithub.com/feed/"),
    # High-signal sources
    ("Semafor", "Global", "World", "https://www.semafor.com/rss.xml"),
    ("Politico", "Global", "World", "https://rss.politico.com/politics-news.xml"),
    ("ProPublica", "Global", "World", "https://feeds.propublica.org/propublica/main"),
    ("WSJ", "Global", "World", "https://feeds.a.dj.com/rss/RSSWorldNews.xml"),
    ("WSJ", "Global", "Economics", "https://feeds.a.dj.com/rss/RSSMarketsMain.xml"),
    ("Business Insider", "Global", "Economics", "https://feeds.businessinsider.com/custom/all"),
    ("The Verge", "Global", "Technology", "https://www.theverge.com/rss/index.xml"),
    ("Hacker News", "Global", "Technology", "https://hnrss.org/frontpage"),
]

POS = set("""win wins won victory record growth grow gains rise rises surge boost breakthrough
success cure saves rescued rescue peace deal agreement celebrate celebrates hope recovery
recover improve improves launch launches award champion champions triumph relief praised
discovery milestone rebound ceasefire freed""".split())
NEG = set("""war killed kill dead death dies attack attacks crisis crash collapse fall falls
plunge fears fear threat threatens strike strikes protest protests violence disaster
storm flood fire explosion shooting arrested cuts layoffs loss lose losses ban sanctions
recession inflation scandal fraud charged hostage bomb wounded missing victims warn
warns shortage outbreak""".split())
POS |= set("""signs extends beats thrilling delighted triumphs wins winner unveils honoured
sieg siegt gewinnt rekord erfolg wachstum einigung frieden rettung gerettet durchbruch hoffnung
erholung meister feiert vittoria vince vinto crescita accordo pace salvato salvati successo
scoperta ripresa campione festa tregua liberati""".split())
NEG |= set("""pauses halts rejects rejected defeat defeated injury injured sacked suspended concern
worry delay delayed blow slump drops denied crashes plunges killed
krieg tot tote tötet getötet angriff krise absturz unfall brand streik verletzt anschlag
geiseln vermisst gewalt katastrophe überschwemmung festgenommen entlassungen verlust warnt
insolvenz guerra morto morti uccide ucciso attacco crollo incidente esplosione incendio
sciopero ferito feriti strage ostaggi disperso violenza disastro alluvione tempesta
arrestato licenziamenti perdita allarme terremoto naufragio""".split())
STOP = set("""the and for with that this from have has are was were will after over into about
says said new more than their they what when who how out not but you your its his her
amid could would year years first""".split())

STOP |= set("""dans pour avec les des une est sont plus par sur como para pero esta este una los las del por con que dell della delle nell sono dass eine einen nicht wird auch sich sind über für
per con una gli del dei""".split())
LIVE = re.compile(r"\blive\b|live scores|as it happened|clockwatch|minute[- ]by[- ]minute|liveticker|live-ticker|diretta", re.I)

cache = {"t": 0, "data": []}
lock = threading.Lock()

ARCHIVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "archive.json")
KEEP_DAYS = 14  # how long the archive keeps old stories


def load_archive():
    try:
        with open(ARCHIVE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


archive = load_archive()


def update_archive(data):
    now = time.time()
    with lock:
        for i in data:
            if i["link"] not in archive:
                archive[i["link"]] = {**{k: v for k, v in i.items() if k != "text"}, "first_seen": now}
        for l in [l for l, v in archive.items() if v.get("first_seen", now) < now - KEEP_DAYS * 86400]:
            del archive[l]
        try:
            with open(ARCHIVE_FILE, "w", encoding="utf-8") as f:
                json.dump(archive, f)
        except Exception as e:
            print("archive save failed:", e)


def get_archive():
    with lock:
        return sorted(archive.values(), key=lambda x: -x["ts"])[:3000]


def words(text):
    return {w for w in re.findall(r"[a-zà-ÿß]{4,}", text.lower()) if w not in STOP}


def trunc(s, n=220):
    if len(s) <= n:
        return s
    return s[:n].rsplit(" ", 1)[0].rstrip(",.;:-– ") + "…"


def clean(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


MRSS = "{http://search.yahoo.com/mrss/}"


def imgs(it):
    """Pick the largest image attached to a feed item."""
    best, bw = "", -1
    for e in list(it.iter(MRSS + "content")) + list(it.iter(MRSS + "thumbnail")) + list(it.iter("enclosure")):
        u = e.get("url") or ""
        t = e.get("type") or e.get("medium") or "image"
        if not u.startswith(("http://", "https://")) or not t.startswith("image"):
            continue
        try:
            w = int(e.get("width") or 0)
        except ValueError:
            w = 0
        if w > bw:
            best, bw = u, w
    big = best.replace("/240/", "/800/") if "ichef.bbci.co.uk" in best else best
    return {"img": big, "img0": best}


def parse_xml(raw):
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        text = raw.decode("utf-8", "replace")
        text = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)([A-Za-z][A-Za-z0-9]*);",
                      lambda m: html.unescape(m.group(0)) if html.unescape(m.group(0)) != m.group(0) else "", text)
        text = re.sub(r"^<\?xml[^>]*\?>", "", text.lstrip())
        return ET.fromstring(text)


VIDEO_URL = re.compile(r"/videos?(?:/|$|\?)|[/-]video-\d|youtu\.be|youtube\.com|vimeo\.com", re.I)
VIDEO_TITLE = re.compile(r"^\s*(video|watch|vídeo|vidéo)\s*[:|–—-]", re.I)


def is_video(it, link, title):
    """A story counts as video if the feed says so, the address looks like a video page, or the title starts with 'Video:'."""
    for e in list(it.iter(MRSS + "content")) + list(it.iter("enclosure")):
        if (e.get("type") or e.get("medium") or "").lower().startswith("video"):
            return True
    return bool(VIDEO_URL.search(link) or VIDEO_TITLE.search(title))


YT = re.compile(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:[^#]*&)?v=|embed/|shorts/))([\w-]{11})")


def vids(it, link):
    """A direct video file from the feed (mp4/webm) or a YouTube id, if the story has one."""
    src = ""
    for e in list(it.iter(MRSS + "content")) + list(it.iter("enclosure")):
        u, t = e.get("url") or "", (e.get("type") or "").lower()
        if u.startswith(("http://", "https://")) and (t in ("video/mp4", "video/webm") or re.search(r"\.(mp4|webm)(\?|$)", u, re.I)):
            src = u
            break
    m = YT.search(link)
    return {"vsrc": src, "yt": m.group(1) if m else ""}


FLUFF = re.compile(r"you won'?t believe|blow your mind|what happens next|doctors hate|one weird trick|will change your life|"
                   r"you need to see|\bnumber \d+ will\b|shocking truth", re.I)
ATOM = "{http://www.w3.org/2005/Atom}"


def feed_items(root):
    """RSS items, or Atom entries converted to the same shape (The Verge and many blogs use Atom)."""
    items = list(root.iter("item"))
    if items:
        return items
    out = []
    for e in root.iter(ATOM + "entry"):
        it = ET.Element("item")
        ET.SubElement(it, "title").text = e.findtext(ATOM + "title") or ""
        href = next((l.get("href") for l in e.findall(ATOM + "link") if l.get("href") and l.get("rel", "alternate") == "alternate"), "")
        ET.SubElement(it, "link").text = href
        ET.SubElement(it, "description").text = e.findtext(ATOM + "summary") or ""
        if e.findtext(ATOM + "content"):
            ET.SubElement(it, CONTENT).text = e.findtext(ATOM + "content")
        when = e.findtext(ATOM + "published") or e.findtext(ATOM + "updated")
        try:
            ET.SubElement(it, "pubDate").text = format_datetime(datetime.fromisoformat(when.replace("Z", "+00:00")))
        except Exception:
            pass
        for child in e:
            if child.tag.startswith("{http://search.yahoo.com/mrss/}"):
                it.append(child)
        out.append(it)
    return out


errors, printed, health, filtered = {}, set(), {}, {}


CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"


def body_text(it):
    """The longest text the publisher's feed offers for this story (usually an excerpt)."""
    short = trunc(clean(it.findtext("description")))
    full = re.sub(r"\s+", " ", clean(it.findtext(CONTENT) or it.findtext("description")))
    return trunc(full, 1200) if len(full) > len(short) + 40 else ""


def fetch(feed):
    source, region, cat, url, *rest = feed
    lang = rest[0] if rest else "en"
    out = []
    try:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0 WorldNewsHub"})
        root = parse_xml(urlopen(req, timeout=10).read())
        for pos, it in enumerate(feed_items(root)):
            title = clean(it.findtext("title"))
            link = (it.findtext("link") or "").strip()
            if not title or not link.startswith(("http://", "https://")):
                continue
            if FLUFF.search(title):  # obvious clickbait: skipped, and counted on the Sources page
                filtered[url] = filtered.get(url, 0) + 1
                continue
            try:
                ts = parsedate_to_datetime(it.findtext("pubDate")).timestamp()
            except Exception:
                ts = time.time()
            out.append({
                "title": title, "link": link,
                "summary": trunc(clean(it.findtext("description"))), "text": body_text(it),
                "source": source, "region": region, "category": cat, "lang": lang,
                "ts": ts, "pos": pos, **imgs(it), "video": is_video(it, link, title), **vids(it, link),
            })
    except Exception as e:
        errors[url] = str(e)[:100]
        if url not in printed:  # print each broken feed only once
            printed.add(url)
            print("feed failed:", url, e)
    return out


def fetch_h(feed):
    url = feed[3]
    errors.pop(url, None)
    filtered.pop(url, None)
    out = fetch(feed)
    err = errors.pop(url, "")
    health[url] = {"source": feed[0], "category": feed[2], "ok": not err, "items": len(out), "err": err,
                   "filtered": filtered.pop(url, 0)}
    return out


def tokens(text):
    return set(re.findall(r"[a-zà-ÿß]+", text.lower()))


POS |= set("""reopens approved approves soars jumps rallies recovers""".split())
NEG |= set("""earthquake quake tsunami hurricane tragedy casualties dies stabbed hacked outage
bankruptcy tariffs tariff default plummets slumps shutdown evacuated""".split())
POS |= set("""victoire gagne croissance accord paix sauvé succès découverte reprise champion trêve
victoria gana récord crecimiento acuerdo paz rescatado éxito descubrimiento recuperación campeón tregua""".split())
NEG |= set("""guerre mort morts attaque crise accident incendie grève blessés otages violence catastrophe
inondation tempête arrêté licenciements séisme guerra muerto muertos ataque crisis accidente explosión
huelga heridos rehenes violencia catástrofe inundación tormenta detenido despidos terremoto""".split())
NEGATORS = {"no", "not", "never", "without", "averts", "avoids", "averted", "denies", "nicht", "kein", "senza",
            "non", "pas", "jamais", "sans", "nunca", "sin"}


def polarity(text):
    toks = re.findall(r"[a-zà-ÿß]+", text.lower())
    p = n = 0
    for i, w in enumerate(toks):
        v = 1 if w in POS else -1 if w in NEG else 0
        if v and any(t in NEGATORS for t in toks[max(0, i - 2):i]):
            v = -v  # "no injuries" is good news, "not a win" is not
        p += v > 0
        n += v < 0
    return p, n


def tone(item):
    tp, tn = polarity(item["title"])
    dp, dn = polarity(item["summary"])
    p, n = 2 * tp + dp, 2 * tn + dn  # headline words count double
    return "positive" if p > n else "negative" if n > p else "neutral"


# How much each outlet counts when many outlets report a story (default 0.8)
SRC_W = {s: 1.0 for s in ["BBC", "NYT", "Guardian", "NPR", "DW", "Al Jazeera", "The Economist", "Tagesschau", "Le Monde"]}
SRC_W.update({s: 0.6 for s in ["Ancient Origins", "Live Science", "Colossal", "Hyperallergic", "Archaeology Magazine",
                                "ScienceDaily", "Artnet News", "Africanews", "Arab News", "Times of India"]})
DEFAULT_W = 0.8


def cluster(items, ws):
    """Group items that tell the same story (same category + language, many shared headline words)."""
    n = len(items)
    parent, size = list(range(n)), [1] * n

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    idx = {}
    for k, w in enumerate(ws):
        for x in w:
            idx.setdefault(x, []).append(k)
    pairs = {}
    for lst in idx.values():
        if len(lst) > 25:
            continue
        for a in range(len(lst)):
            for b in range(a + 1, len(lst)):
                i, j = lst[a], lst[b]
                if items[i]["category"] == items[j]["category"] and items[i].get("lang") == items[j].get("lang"):
                    pairs[(i, j)] = pairs.get((i, j), 0) + 1
    for (i, j), c in sorted(pairs.items(), key=lambda kv: -kv[1]):
        if c >= 3 and c / max(1, min(len(ws[i]), len(ws[j]))) >= 0.4:
            a, b = find(i), find(j)
            if a != b and size[a] + size[b] <= 25:
                parent[b] = a
                size[a] += size[b]
    groups = {}
    for k in range(n):
        groups.setdefault(find(k), []).append(k)
    return list(groups.values())


# Specialist outlets count fully in their own field (so big outlets do not drown them out)
SPEC_CAT = {
    "Arts": ["Artnet News", "Hyperallergic", "Colossal", "Smithsonian", "ARTnews", "Dezeen", "ArchDaily"],
    "Sports": ["Kicker", "Marca", "Gazzetta", "ESPN", "Sky Sports", "Autosport", "Motorsport.com"],
    "Economics": ["CNBC", "The Economist", "Federal Reserve", "ECB", "Bank of England", "VoxEU", "MarketWatch"],
    "Science": ["NASA", "ScienceDaily", "Phys.org", "New Scientist", "Quanta", "Space.com", "Science News"],
    "Health": ["WHO", "STAT"],
    "Technology": ["Ars Technica", "Wired", "TechCrunch", "MIT Technology Review", "IEEE Spectrum", "Engadget"],
    "History": ["Smithsonian", "Archaeology Magazine", "Live Science", "Ancient Origins", "HistoryExtra", "Medievalists", "JSTOR Daily"],
    "Culture": ["Literary Hub"],
}
SPEC_REGION = {"Asia": ["Nikkei Asia", "SCMP", "CNA", "Straits Times", "Japan Times", "Times of India"],
               "Middle East": ["Times of Israel", "Arab News"], "Africa": ["Africanews", "BBC Afrique"]}
SPEC = {(src, k): 1.0 for d in (SPEC_CAT, SPEC_REGION) for k, lst in d.items() for src in lst}
HIGH_SIGNAL = [("Semafor", "World"), ("Politico", "World"), ("ProPublica", "World"), ("WSJ", "World"), ("WSJ", "Economics"),
               ("Business Insider", "Economics"), ("The Verge", "Technology"), ("Hacker News", "Technology"), ("Ars Technica", "Technology")]
for _s, _c in HIGH_SIGNAL:
    SPEC[(_s, _c)] = 1.2  # a small boost on top of the normal specialist weight
COV_MAX = 5.0  # the most points that "many outlets cover it" can ever add


def weight(item):
    for key in ((item["source"], item["category"]), (item["source"], item["region"])):
        if key in SPEC:
            return SPEC[key]
    return SRC_W.get(item["source"], DEFAULT_W)


def lead_key(x):
    """Steady order for choosing the lead of a merged story: source weight, has photo, fuller text, earliest, link."""
    return (-weight(x), not x["img"], -len(x.get("text") or x["summary"]), x["ts"], x["link"])


def build():
    with ThreadPoolExecutor(12) as ex:
        items = [i for batch in ex.map(fetch_h, FEEDS) for i in batch]
    seen, uniq = set(), []
    for i in items:
        if i["link"] not in seen:
            seen.add(i["link"])
            uniq.append(i)
    ws = [words(i["title"]) for i in uniq]
    now, out = time.time(), []
    for g in cluster(uniq, ws):
        mem = [uniq[k] for k in g]
        rep = min(mem, key=lead_key)
        best = {}
        for m in mem:
            best[m["source"]] = max(best.get(m["source"], 0), weight(m))
        cov = sum(best.values())  # weighted number of outlets
        cov_pts = COV_MAX * (1 - 0.7 ** cov)  # first outlets matter most, then it levels off
        age_h = max(0, (now - max(m["ts"] for m in mem)) / 3600)
        live = bool(LIVE.search(rep["title"]))
        score = (cov_pts + max(max(0, 1 - m["pos"] / 15) for m in mem)
                 + 3 * 0.5 ** (age_h / 8)                              # freshness: halves every 8h
                 - (4 if age_h > 36 and len(best) < 3 else 0))         # old + few outlets = off the front page
        also = sorted(({"source": m["source"], "link": m["link"], "title": m["title"]} for m in mem if m is not rep),
                      key=lambda a: (a["source"], a["link"]))[:8]
        item = dict(rep, live=live, score=round(score, 2), cover=len(best), also=also)
        item["tone"] = tone(item)
        out.append(item)
    out.sort(key=lambda x: (-x["score"], x["link"]))
    return out


# ---------- live sports scores (ESPN public scoreboard data) ----------
FB = "Football"
LEAGUES = [  # (name, ESPN path, sport) - top leagues only, in display order
    ("Premier League", "soccer/eng.1", FB), ("La Liga", "soccer/esp.1", FB), ("Serie A", "soccer/ita.1", FB),
    ("Bundesliga", "soccer/ger.1", FB), ("Ligue 1", "soccer/fra.1", FB),
    ("Champions League", "soccer/uefa.champions", FB), ("Europa League", "soccer/uefa.europa", FB),
    ("Conference League", "soccer/uefa.europa.conf", FB), ("World Cup", "soccer/fifa.world", FB),
    ("European Championship", "soccer/uefa.euro", FB), ("Nations League", "soccer/uefa.nations", FB),
    ("FA Cup", "soccer/eng.fa", FB), ("Copa del Rey", "soccer/esp.copa_del_rey", FB),
    ("Coppa Italia", "soccer/ita.coppa_italia", FB), ("DFB-Pokal", "soccer/ger.dfb_pokal", FB),
    ("Eredivisie", "soccer/ned.1", FB), ("Primeira Liga", "soccer/por.1", FB),
    ("Scottish Premiership", "soccer/sco.1", FB), ("Austrian Bundesliga", "soccer/aut.1", FB),
    ("Swiss Super League", "soccer/sui.1", FB), ("Süper Lig", "soccer/tur.1", FB),
    ("Belgian Pro League", "soccer/bel.1", FB), ("MLS", "soccer/usa.1", FB), ("Liga MX", "soccer/mex.1", FB),
    ("Brasileirão", "soccer/bra.1", FB), ("Argentine Primera", "soccer/arg.1", FB),
    ("Copa Libertadores", "soccer/conmebol.libertadores", FB),
    ("NBA", "basketball/nba", "Basketball"), ("WNBA", "basketball/wnba", "Basketball"),
    ("NFL", "football/nfl", "American football"), ("NCAA Football", "football/college-football", "American football"),
    ("NHL", "hockey/nhl", "Hockey"), ("MLB", "baseball/mlb", "Baseball"),
    ("ATP Tour", "tennis/atp", "Tennis"), ("WTA Tour", "tennis/wta", "Tennis"),
]
# shown by default; everything else can be switched on under Sports > My leagues
DEFAULT_ON = {"Premier League", "La Liga", "Serie A", "Bundesliga", "Ligue 1", "Champions League", "Europa League",
              "World Cup", "European Championship", "Nations League", "Austrian Bundesliga", "MLS",
              "NBA", "NFL", "NHL", "MLB", "ATP Tour", "WTA Tour"}
SCORES_BASE = "https://site.api.espn.com/apis/site/v2/sports/"
score_cache = {"data": []}
day_cache, bad_leagues = {}, {}


def league_day(path, off):
    day = f"{datetime.now(timezone.utc) + timedelta(days=off):%Y%m%d}"
    ttl = 30 if off == 0 else 600  # today refreshes fast, yesterday/tomorrow rarely
    c = day_cache.get((path, day))
    if c and time.time() - c[0] < ttl:
        return c[1]
    base = SCORES_BASE + path + "/scoreboard"
    err = None
    for url in [f"{base}?dates={day}&limit=100", f"{base}?dates={day}"] + ([base] if off == 0 else []):
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0 WorldNewsHub"})
            data = json.loads(urlopen(req, timeout=10).read())
            day_cache[(path, day)] = (time.time(), data)
            return data
        except Exception as e:
            err = e
    raise err


def parse_tennis(data, name, rank):
    """Tennis: tournaments contain groupings (singles/doubles) of matches between players."""
    out = []
    for ev in data.get("events", []):
        for grp in ev.get("groupings", []):
            if "singles" not in grp.get("grouping", {}).get("displayName", "").lower():
                continue
            for c in grp.get("competitions", []):
                try:
                    a, b = sorted(c["competitors"], key=lambda x: x.get("order", 0))[:2]
                    sets = list(zip([int(float(x.get("value", 0))) for x in a.get("linescores", [])],
                                    [int(float(x.get("value", 0))) for x in b.get("linescores", [])]))
                    st = c["status"]["type"]
                    done = sets[:-1] if st["state"] == "in" else sets  # the running set is not won yet
                    out.append({
                        "league": f"{name} · {ev.get('name', '')}", "lkey": name, "sport": "Tennis", "rank": rank,
                        "id": str(c.get("id", "")) + str(ev.get("id", "")), "date": c.get("date") or ev["date"],
                        "state": st["state"], "detail": " ".join(f"{x}-{y}" for x, y in sets) or st.get("shortDetail", ""),
                        "home": a["athlete"]["displayName"], "away": b["athlete"]["displayName"],
                        "h_score": str(sum(x > y for x, y in done)), "a_score": str(sum(y > x for x, y in done)),
                    })
                except Exception:
                    continue
    return out


def fetch_league(lg):
    name, path, sport = lg
    if bad_leagues.get(path, 0) > time.time():
        return []
    rank, out, seen, errs = LEAGUES.index(lg), [], set(), []
    for off in (-1, 0, 1):
        try:
            data = league_day(path, off)
        except Exception as e:
            errs.append(e)
            continue
        if sport == "Tennis":
            for g in parse_tennis(data, name, rank):
                if g["id"] not in seen:
                    seen.add(g["id"])
                    out.append(g)
            continue
        for ev in data.get("events", []):
            try:
                if ev["id"] in seen:
                    continue
                comp = ev["competitions"][0]
                st = ev["status"]["type"]
                t = {c["homeAway"]: c for c in comp["competitors"]}
                seen.add(ev["id"])
                out.append({
                    "league": name, "lkey": name, "sport": sport, "rank": rank, "id": ev["id"], "date": ev["date"], "path": path,
                    "state": st["state"], "detail": st.get("shortDetail", ""),
                    "home": t["home"]["team"].get("displayName", ""), "away": t["away"]["team"].get("displayName", ""),
                    "h_score": t["home"].get("score", ""), "a_score": t["away"].get("score", ""),
                })
            except Exception:
                continue
    if len(errs) == 3:  # league not available: stop asking for an hour
        bad_leagues[path] = time.time() + 3600
        print("scores unavailable (retry in 1h):", path, errs[0])
    return out


def score_refresher():
    while True:
        try:
            with ThreadPoolExecutor(8) as ex:
                data = [g for batch in ex.map(fetch_league, LEAGUES) for g in batch]
            for k in [k for k, v in day_cache.items() if time.time() - v[0] > 3600]:
                del day_cache[k]
            with lock:
                score_cache["data"] = data
        except Exception as e:
            print("score refresh failed:", e)
        time.sleep(30)


def get_scores():
    with lock:
        return list(score_cache["data"])


# ---------- Formula 1 standings ----------
F1_BASE = "https://api.jolpi.ca/ergast/f1/current/"
f1_cache = {"t": 0, "data": None}


def f1_get(path):
    req = Request(F1_BASE + path, headers={"User-Agent": "Mozilla/5.0 WorldNewsHub"})
    return json.loads(urlopen(req, timeout=10).read())["MRData"]


F1_KEYS = [("FirstPractice", "Practice 1"), ("SecondPractice", "Practice 2"), ("ThirdPractice", "Practice 3"),
           ("SprintShootout", "Sprint Qualifying"), ("SprintQualifying", "Sprint Qualifying"), ("Sprint", "Sprint"), ("Qualifying", "Qualifying")]
F1_MINUTES = {"Practice 1": 60, "Practice 2": 60, "Practice 3": 60, "Sprint Qualifying": 45, "Sprint": 60, "Qualifying": 60, "Race": 120}
F1_RESULTS = {"Qualifying": ("qualifying.json", "QualifyingResults"), "Sprint": ("sprint.json", "SprintResults"), "Race": ("results.json", "Results")}
f1_sched, f1_done, f1_tried = {"t": 0, "races": []}, {}, {}  # f1_done = results that are final and never fetched again


def f1_epoch(date, t):
    return datetime.strptime(date + " " + (t or "12:00:00Z").rstrip("Z")[:8], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()


def f1_weekend():
    now = time.time()
    if not f1_sched["races"] or now - f1_sched["t"] > 3600:
        req = Request("https://api.jolpi.ca/ergast/f1/current.json", headers={"User-Agent": "Mozilla/5.0 WorldNewsHub"})
        f1_sched["races"], f1_sched["t"] = json.loads(urlopen(req, timeout=10).read())["MRData"]["RaceTable"]["Races"], now
    for r in f1_sched["races"]:
        if f1_epoch(r["date"], r.get("time")) + 3 * 3600 < now:
            continue  # this race is over, look at the next one
        seen, out = set(), []
        for name, o in [(n, r[k]) for k, n in F1_KEYS if k in r] + [("Race", r)]:
            if name in seen:
                continue
            seen.add(name)
            st = f1_epoch(o["date"], o.get("time"))
            en = st + F1_MINUTES[name] * 60
            key, res = (r["season"], r["round"], name), None
            if en < now and name in F1_RESULTS:
                res = f1_done.get(key)  # locked in once fetched
                if res is None and now - f1_tried.get(key, 0) > 120:
                    f1_tried[key] = now
                    try:
                        ep, rk = F1_RESULTS[name]
                        rows = f1_get(f"{r['round']}/{ep}")["RaceTable"]["Races"][0][rk]
                        res = [{"pos": x["position"], "name": x["Driver"]["givenName"] + " " + x["Driver"]["familyName"],
                                "team": x["Constructor"]["name"],
                                "time": (x.get("Q3") or x.get("Q2") or x.get("Q1")) if name == "Qualifying" else ((x.get("Time") or {}).get("time") or x.get("status", "")),
                                "points": x.get("points", "")} for x in rows]
                        if res:
                            f1_done[key] = res
                    except Exception:
                        res = None
            out.append({"name": name, "start": int(st), "end": int(en), "results": res})
        return {"name": r["raceName"], "round": r["round"], "sessions": out}
    return None


F1_NAMES = {"fp1": "Practice 1", "fp2": "Practice 2", "fp3": "Practice 3", "qual": "Qualifying", "qualifying": "Qualifying",
            "race": "Race", "sprint": "Sprint", "sq": "Sprint Qualifying", "ss": "Sprint Qualifying"}
f1live_cache = {"t": 0, "data": None}


def get_f1_live():
    """Running order of the session that is on track right now (ESPN scoreboard: one event per weekend, one competition per session)."""
    if f1live_cache["data"] is not None and time.time() - f1live_cache["t"] < 10:
        return f1live_cache["data"]
    try:
        evs = om_get("https://site.api.espn.com/apis/site/v2/sports/racing/f1/scoreboard").get("events", [])
        live = None
        event = ""
        for ev in evs:
            for comp in ev.get("competitions", []):
                if pick(comp, "status", "type", "state") != "in":
                    continue
                ab = (pick(comp, "type", "abbreviation") or pick(comp, "type", "text") or "").lower()
                rows = []
                for i, x in enumerate(comp.get("competitors", [])):
                    try:
                        pos = int(x.get("order") or i + 1)
                    except (TypeError, ValueError):
                        pos = i + 1
                    rows.append({"pos": pos, "name": pick(x, "athlete", "displayName") or pick(x, "athlete", "fullName") or ""})
                rows.sort(key=lambda r: r["pos"])
                live = {"name": F1_NAMES.get(ab, pick(comp, "type", "text") or ab.upper()), "lap": pick(comp, "status", "period"),
                        "detail": pick(comp, "status", "type", "detail", default=""), "rows": rows}
                event = ev.get("name") or ev.get("shortName") or ""
                break
            if live:
                break
        data = {"event": event, "live": live}
    except Exception as e:
        data = {"error": str(e)[:80], "live": None}
    f1live_cache.update(t=time.time(), data=data)
    return data


def get_f1():
    with lock:
        c = dict(f1_cache)
    if c["data"] and time.time() - c["t"] < 300:
        return c["data"]
    if not c["data"] and c.get("err") and time.time() - c["err"][0] < 120:
        return {"error": c["err"][1]}
    try:
        ds = f1_get("driverStandings.json")["StandingsTable"]
        cs = f1_get("constructorStandings.json")["StandingsTable"]["StandingsLists"]
        lastr = f1_get("last/results.json")["RaceTable"]["Races"]
        nextr = f1_get("next.json")["RaceTable"]["Races"]
        dl = ds["StandingsLists"][0]
        last = next_ = None
        if lastr:
            r = lastr[0]
            last = {"name": r["raceName"], "round": r["round"], "date": r["date"], "circuit": r["Circuit"]["circuitName"],
                    "results": [{"pos": x["position"], "name": x["Driver"]["givenName"] + " " + x["Driver"]["familyName"],
                                 "team": x["Constructor"]["name"], "time": (x.get("Time") or {}).get("time") or x.get("status", ""),
                                 "points": x["points"]} for x in r["Results"]]}
        if nextr:
            r = nextr[0]
            loc = r["Circuit"].get("Location", {})
            next_ = {"name": r["raceName"], "date": r["date"] + ("T" + r["time"] if r.get("time") else ""),
                     "circuit": r["Circuit"]["circuitName"], "place": ", ".join(x for x in [loc.get("locality"), loc.get("country")] if x)}
        try:
            weekend = f1_weekend()
        except Exception:
            weekend = None
        data = {"season": ds.get("season", ""), "round": dl.get("round", ""),
                "drivers": [{"pos": x["position"], "name": x["Driver"]["givenName"] + " " + x["Driver"]["familyName"],
                             "team": (x.get("Constructors") or [{}])[-1].get("name", ""), "points": x["points"], "wins": x["wins"]}
                            for x in dl["DriverStandings"]],
                "teams": [{"pos": x["position"], "name": x["Constructor"]["name"], "points": x["points"], "wins": x["wins"]}
                          for x in (cs[0]["ConstructorStandings"] if cs else [])],
                "last": last, "next": next_, "weekend": weekend}
    except Exception as e:
        print("f1 failed:", e)
        with lock:
            f1_cache["err"] = (time.time(), str(e)[:100])
        return c["data"] or {"error": str(e)[:100]}
    with lock:
        f1_cache.update(t=time.time(), data=data)
    return data


# ---------- link preview text (the description a publisher shows when a story is shared) ----------
preview_cache = {}
preview_lock = threading.Lock()


class MetaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            a = dict(attrs)
            k, c = (a.get("property") or a.get("name") or "").lower(), a.get("content")
            if k and c and k not in self.meta:
                self.meta[k] = c


def known_links():
    with lock:
        links = {i["link"] for i in cache["data"]} | {a["link"] for i in cache["data"] for a in i.get("also", [])}
        return links | set(archive)


def get_preview(url):
    with preview_lock:
        c = preview_cache.get(url)
    if c and time.time() - c[0] < (86400 if c[1] else 3600):
        return {"text": c[1]}
    if url not in known_links():  # only links from our own story list can be fetched
        return {"text": ""}
    text = ""
    try:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh) WorldNewsHub", "Accept-Language": "en,de;q=0.8,it;q=0.7"})
        raw = urlopen(req, timeout=8).read(300000).decode("utf-8", "replace")
        p = MetaParser()
        try:
            p.feed(raw[:200000])
        except Exception:
            pass
        for k in ("og:description", "twitter:description", "description"):
            if p.meta.get(k):
                text = trunc(re.sub(r"\s+", " ", html.unescape(p.meta[k])).strip(), 600)
                break
    except Exception:
        pass  # blocked, paywalled or offline: the reader keeps the feed text
    with preview_lock:
        if len(preview_cache) > 2000:
            preview_cache.clear()
        preview_cache[url] = (time.time(), text)
    return {"text": text}


build_lock = threading.Lock()


# ---------- match details + league tables (ESPN public data) ----------
def pick(d, *ks, default=None):
    for k in ks:
        if not isinstance(d, dict):
            return default
        d = d.get(k)
        if d is None:
            return default
    return d


# Official services only. Which one carries a match depends on your country.
BROADCASTERS = {"espn": "https://www.espn.com/watch/", "sky sports": "https://www.skysports.com/watch", "dazn": "https://www.dazn.com",
                "peacock": "https://www.peacocktv.com", "nbc": "https://www.nbc.com/live", "paramount": "https://www.paramountplus.com",
                "cbs": "https://www.cbssports.com/watch/", "fox": "https://www.foxsports.com/live", "apple tv": "https://tv.apple.com",
                "prime video": "https://www.primevideo.com", "amazon": "https://www.primevideo.com", "nba": "https://www.nba.com/watch",
                "nfl": "https://www.nfl.com/plus/", "mlb": "https://www.mlb.com/tv", "nhl": "https://www.nhl.com/tv",
                "canal": "https://www.canalplus.com", "bein": "https://www.beinsports.com", "viaplay": "https://viaplay.com"}


def broadcaster_link(name):
    n = name.lower()
    return next((u for k, u in BROADCASTERS.items() if k in n), "")


def parse_match(data):
    comp = (pick(data, "header", "competitions") or [{}])[0]
    cs = {c.get("homeAway"): c for c in comp.get("competitors", [])}
    h, a = cs.get("home", {}), cs.get("away", {})
    out = {"league": pick(data, "header", "league", "name", default="") or "", "home": pick(h, "team", "displayName", default=""),
           "away": pick(a, "team", "displayName", default=""), "hs": h.get("score", ""), "as": a.get("score", ""),
           "status": pick(comp, "status", "type", "detail", default=""), "venue": pick(data, "gameInfo", "venue", "fullName", default="")}
    src = data.get("keyEvents") or data.get("scoringPlays") or [x for x in data.get("plays", []) if x.get("scoringPlay")]
    evs = []
    for e in src:
        kind = (pick(e, "type", "text", default="") or "").lower()
        per = pick(e, "period", "number")
        evs.append({"t": pick(e, "clock", "displayValue", default="") or (f"P{per}" if per else ""),
                    "i": "⚽" if "goal" in kind else "🟨" if "yellow" in kind else "🟥" if "red" in kind else "🔁" if "substitution" in kind else "•",
                    "x": e.get("text") or e.get("shortText") or pick(e, "type", "text", default="")})
    out["events"] = evs[-40:]
    com = [{"t": pick(c, "time", "displayValue", default=""), "x": c.get("text", "")} for c in data.get("commentary", []) if c.get("text")]
    if not com:
        com = [{"t": " ".join(str(x) for x in [pick(p_, "period", "number", default=""), pick(p_, "clock", "displayValue", default="")] if x),
                "x": p_.get("text", "")} for p_ in data.get("plays", []) if p_.get("text")]
    out["commentary"] = com[-30:][::-1]
    teams = pick(data, "boxscore", "teams") or []
    out["stats"] = []
    if len(teams) == 2:
        def sm(t):
            return {x.get("name"): (x.get("label") or x.get("displayName") or x.get("name"), x.get("displayValue"))
                    for x in t.get("statistics", []) if x.get("name")}
        first, second = sorted(teams, key=lambda t: pick(t, "team", "displayName") != out["home"])
        A, B = sm(first), sm(second)
        out["stats"] = [[A[k][0], A[k][1], B[k][1]] for k in A if k in B and A[k][1] not in (None, "")][:10]
    out["lineups"] = [{"team": pick(r, "team", "displayName", default=""), "formation": r.get("formation", ""),
                       "starters": [(str(p_.get("jersey", "")) + " " + pick(p_, "athlete", "displayName", default="")).strip()
                                    for p_ in r.get("roster", []) if p_.get("starter")]} for r in data.get("rosters", [])]
    out["lineups"] = [l for l in out["lineups"] if l["starters"]]
    names = []
    for b in (comp.get("broadcasts") or []) + (data.get("broadcasts") or []):
        for n in [pick(b, "media", "shortName")] + list(b.get("names", [])):
            if n and n not in names:
                names.append(n)
    out["broadcasts"] = [{"n": n, "u": broadcaster_link(n)} for n in names[:6]]
    out["highlights"] = [{"t": v.get("headline") or v.get("title") or "Highlights", "u": pick(v, "links", "web", "href", default=""),
                          "img": v.get("thumbnail", ""), "src": urlparse(pick(v, "links", "web", "href", default="")).hostname or ""}
                         for v in data.get("videos", [])[:2] if str(pick(v, "links", "web", "href", default="")).startswith("https://")]
    return out


STAND_PATHS = {l[1] for l in LEAGUES if l[2] != "Tennis"}
match_cache, stand_cache = {}, {}


def match_api(path):
    q = parse_qs(urlparse(path).query)
    p_, i = q.get("path", [""])[0], q.get("id", [""])[0]
    if p_ not in STAND_PATHS or not re.fullmatch(r"\d{1,12}", i):
        return {"error": "bad request"}
    c = match_cache.get((p_, i))
    if c and time.time() - c[0] < 15:
        return c[1]
    try:
        res = parse_match(om_get(f"https://site.api.espn.com/apis/site/v2/sports/{p_}/summary?event={i}"))
    except Exception as e:
        return {"error": str(e)[:80]}
    if len(match_cache) > 300:
        match_cache.clear()
    match_cache[(p_, i)] = (time.time(), res)
    return res


STAND_COLS = {
    "Football": [("P", ("gamesPlayed",)), ("W", ("wins",)), ("D", ("ties", "draws")), ("L", ("losses",)),
                 ("GD", ("pointDifferential", "goalDifferential")), ("Pts", ("points",))],
    "Basketball": [("W", ("wins",)), ("L", ("losses",)), ("PCT", ("winPercent",)), ("GB", ("gamesBehind",))],
    "American football": [("W", ("wins",)), ("L", ("losses",)), ("T", ("ties",)), ("PCT", ("winPercent",))],
    "Baseball": [("W", ("wins",)), ("L", ("losses",)), ("PCT", ("winPercent",)), ("GB", ("gamesBehind",))],
    "Hockey": [("GP", ("gamesPlayed",)), ("W", ("wins",)), ("L", ("losses",)), ("OTL", ("otLosses",)), ("PTS", ("points",))]}


def parse_standings(data, sport):
    cols, groups = STAND_COLS[sport], []

    def walk(node, title):
        if not isinstance(node, dict):
            return
        entries = pick(node, "standings", "entries")
        name = node.get("name") or title
        if entries:
            rows = []
            for e in entries:
                st = {x.get("name"): x for x in e.get("stats", [])}
                v = [next((st[a].get("displayValue", st[a].get("value", "")) for a in al if a in st), "–") for _, al in cols]
                rows.append({"team": pick(e, "team", "displayName", default=""), "v": v, "k": pick(st, "rank", "value", default=1e9)})
            rows.sort(key=lambda r: r["k"])  # keeps ESPN's own order when there is no rank
            groups.append({"name": name, "cols": [c for c, _ in cols], "rows": [{"team": r["team"], "v": r["v"]} for r in rows]})
        for ch in node.get("children", []):
            walk(ch, ch.get("name") or name)
    walk(data, data.get("name", ""))
    return {"groups": groups}


def standings_api(path):
    p_ = parse_qs(urlparse(path).query).get("path", [""])[0]
    if p_ not in STAND_PATHS:
        return {"error": "bad request"}
    c = stand_cache.get(p_)
    if c and time.time() - c[0] < 900:
        return c[1]
    try:
        res = parse_standings(om_get("https://site.api.espn.com/apis/v2/sports/%s/standings" % p_), next(l[2] for l in LEAGUES if l[1] == p_))
    except Exception as e:
        return {"error": str(e)[:80]}
    stand_cache[p_] = (time.time(), res)
    return res


# ---------- weather (Open-Meteo, free, no key) ----------
WX = {0: "Clear ☀️", 1: "Mostly clear 🌤️", 2: "Partly cloudy ⛅", 3: "Overcast ☁️", 45: "Fog 🌫️", 48: "Fog 🌫️",
      51: "Light drizzle 🌦️", 53: "Drizzle 🌦️", 55: "Heavy drizzle 🌧️", 56: "Freezing drizzle 🌧️", 57: "Freezing drizzle 🌧️",
      61: "Light rain 🌧️", 63: "Rain 🌧️", 65: "Heavy rain 🌧️", 66: "Freezing rain 🌧️", 67: "Freezing rain 🌧️",
      71: "Light snow 🌨️", 73: "Snow 🌨️", 75: "Heavy snow ❄️", 77: "Snow grains 🌨️", 80: "Showers 🌦️", 81: "Showers 🌦️",
      82: "Heavy showers ⛈️", 85: "Snow showers 🌨️", 86: "Snow showers 🌨️", 95: "Thunderstorm ⛈️",
      96: "Thunderstorm, hail ⛈️", 99: "Thunderstorm, hail ⛈️"}
wx_cache, wx_lock = {}, threading.Lock()


def om_get(url):
    return json.loads(urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0 WorldNewsHub"}), timeout=8).read())


def get_weather(lat, lon):
    key = (round(lat, 2), round(lon, 2))
    with wx_lock:
        c = wx_cache.get(key)
    if c and time.time() - c[0] < 600:
        return c[1]
    d = om_get("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current=temperature_2m,apparent_temperature,"
               "relative_humidity_2m,weather_code,wind_speed_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,"
               "precipitation_probability_max&timezone=auto&forecast_days=7" % key)
    cur, dl = d["current"], d["daily"]
    rain = dl.get("precipitation_probability_max") or [None] * len(dl["time"])
    data = {"now": {"temp": cur["temperature_2m"], "feels": cur.get("apparent_temperature"), "humidity": cur.get("relative_humidity_2m"),
                    "wind": cur.get("wind_speed_10m"), "text": WX.get(cur["weather_code"], "")},
            "days": [{"date": dl["time"][i], "text": WX.get(dl["weather_code"][i], ""), "max": dl["temperature_2m_max"][i],
                      "min": dl["temperature_2m_min"][i], "rain": rain[i]} for i in range(len(dl["time"]))]}
    with wx_lock:
        wx_cache[key] = (time.time(), data)
    return data


def geocode(q):
    q = q.strip()[:80]
    if len(q) < 2:
        return []
    with wx_lock:
        c = wx_cache.get(("geo", q.lower()))
    if c and time.time() - c[0] < 86400:
        return c[1]
    d = om_get("https://geocoding-api.open-meteo.com/v1/search?name=%s&count=6&language=en&format=json" % quote(q))
    res = [{"n": ", ".join(x for x in [r.get("name"), r.get("admin1"), r.get("country")] if x),
            "lat": r["latitude"], "lon": r["longitude"]} for r in d.get("results", [])]
    with wx_lock:
        wx_cache[("geo", q.lower())] = (time.time(), res)
    return res


def weather_api(path):
    q = parse_qs(urlparse(path).query)
    try:
        if path.startswith("/api/geocode"):
            return geocode(q.get("q", [""])[0])
        lat, lon = float(q["lat"][0]), float(q["lon"][0])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError
        return get_weather(lat, lon)
    except Exception:
        return [] if path.startswith("/api/geocode") else {"error": "unavailable"}


# ---------- service worker: lets the page be installed, and shows the last news when offline ----------
SW_JS = r'''const C="worlddesk-v1";
self.addEventListener("install",e=>self.skipWaiting());
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{const r=e.request,u=new URL(r.url);
 if(r.method!=="GET"||u.origin!==location.origin)return;
 const keep=r.mode==="navigate"||u.pathname==="/api/news"||u.pathname==="/api/scores";
 e.respondWith(fetch(r).then(res=>{if(res.ok&&keep){const cp=res.clone();caches.open(C).then(c=>c.put(r,cp))}return res})
  .catch(()=>caches.match(r).then(m=>m||new Response("You are offline.",{status:503}))))});
'''.encode()


def get_news():
    with lock:
        empty = not cache["data"]
    if empty:
        with build_lock:  # requests arriving together wait for one build
            with lock:
                empty = not cache["data"]
            if empty:
                _do_refresh()
    return cache["data"]


def refresh():
    with build_lock:
        _do_refresh()


def _do_refresh():
    data = build()
    with lock:
        if data:  # keep old news if every feed failed
            cache["data"], cache["t"] = data, time.time()
    if data:
        update_archive(data)


def refresher():
    while True:
        try:
            refresh()
        except Exception as e:
            print("refresh failed:", e)
        time.sleep(CACHE_SECONDS)


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>The World Desk</title>
<link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/icon-192.png"><meta name="theme-color" content="#b3121b">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="World Desk">
<style>
:root{--bg:#fbfaf7;--card:#fff;--tx:#161616;--mut:#6a6a6a;--bd:#dedbd3;--ac:#b3121b;--pos:#15803d;--neg:#b91c1c}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#121212;--card:#1c1c1c;--tx:#ececec;--mut:#9a9a9a;--bd:#333;--ac:#ff6b6b;--pos:#4ade80;--neg:#f87171}}
:root[data-theme=dark]{--bg:#121212;--card:#1c1c1c;--tx:#ececec;--mut:#9a9a9a;--bd:#333;--ac:#ff6b6b;--pos:#4ade80;--neg:#f87171}
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,sans-serif;background:var(--bg);color:var(--tx)}
a{color:inherit;text-decoration:none}a:hover{color:var(--ac)}
.mast,main{max-width:1180px;margin:0 auto;padding:14px 24px}main{padding-bottom:70px}
.mast{padding-bottom:0}.mast-top{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px}
.mast-r{display:flex;gap:12px;justify-content:flex-end;align-items:flex-start}
.logo{font:700 clamp(28px,5vw,48px)/1 Georgia,"Times New Roman",serif;color:var(--ac);text-align:center}
.logo small{display:block;font:11px system-ui;color:var(--mut);letter-spacing:.16em;text-transform:uppercase;margin-top:8px}
#nav{display:flex;flex-wrap:wrap;justify-content:center;gap:2px 10px;border-top:1px solid var(--bd);border-bottom:1px solid var(--bd);margin-top:14px;padding:2px 0}
#util{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:2px;margin-top:4px}
button.chip{border:1px solid var(--bd);background:var(--card);color:var(--tx);padding:6px 12px;border-radius:99px;cursor:pointer;font-size:14px}
button.chip.on{background:var(--ac);color:#fff;border-color:var(--ac)}
#nav button.chip,#util button.chip{border:0;border-bottom:2px solid transparent;border-radius:0;background:none;color:var(--tx);padding:9px 8px}
#util button.chip{font-size:13px;color:var(--mut);padding:4px 8px}
#nav button.chip.on,#util button.chip.on{background:none;color:var(--ac);border-bottom-color:var(--ac)}
.filters{display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin:6px 0 4px;font-size:13px;color:var(--mut)}
select,#q,.kwin{padding:6px 10px;border:1px solid var(--bd);border-radius:8px;background:var(--card);color:var(--tx);font-size:14px}
#q{display:none;min-width:240px}.kwin{font-size:15px}
.page-title{font:700 40px/1.1 Georgia,"Times New Roman",serif;margin:18px 0 22px}
.hero{display:grid;grid-template-columns:6fr 3fr 3fr;gap:28px}.hero.nocol{grid-template-columns:2fr 1fr}
.col{display:flex;flex-direction:column;gap:24px}
.lead img,.card img,.col img{width:100%;aspect-ratio:3/2;object-fit:cover;display:block;background:var(--bd)}
.vwrap{position:relative;display:block;min-height:120px;background:#222}.vwrap:hover{opacity:.92}.vph{aspect-ratio:3/2}
.play{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:52px;height:52px;border-radius:50%;background:rgba(0,0,0,.65);color:#fff;display:flex;align-items:center;justify-content:center;font-size:20px;padding-left:3px;border:2px solid #fff}
.rd video,.rd iframe{display:block;width:100%;max-height:420px;aspect-ratio:16/9;margin:10px 0;background:#000;border:0}
.kick{color:var(--ac);font:700 12px system-ui;text-transform:uppercase;letter-spacing:.06em;margin-top:10px}
.lead h2{font:700 30px/1.15 Georgia,serif;margin:6px 0}.hl{font:700 20px/1.2 Georgia,serif;margin:4px 0}.hl.sm{font-size:17px}
.lead p,.card p{color:var(--mut);font-size:15px;margin:6px 0 8px}.card p{font-size:14px}
.card,.it{border-top:1px solid var(--bd);padding-top:10px}.it{padding:12px 0}
.side h3,.lg{font:700 12px system-ui;text-transform:uppercase;letter-spacing:.09em;color:var(--mut);margin:0 0 6px}.lg{margin:18px 0 8px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:28px 24px}
.sec{font:700 24px Georgia,serif;margin:30px 0 12px;border-bottom:1px solid var(--bd);padding-bottom:6px}
.meta{font-size:12px;color:var(--mut);display:flex;gap:8px;flex-wrap:wrap}
.t-positive{color:var(--pos);font-weight:600}.t-negative{color:var(--neg);font-weight:600}
.acts{display:flex;gap:6px;margin-top:8px;flex-wrap:wrap}
button.act{border:1px solid var(--bd);background:transparent;color:var(--mut);padding:3px 10px;border-radius:8px;cursor:pointer;font-size:12px}
button.act:hover{color:var(--ac);border-color:var(--ac)}
.read a,.read p{opacity:.5}
.row{padding:10px 0;border-bottom:1px solid var(--bd)}.row a{font:600 17px Georgia,serif}
.day{font-weight:600;margin:18px 0 2px;color:var(--mut);font-size:14px}.bar{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}
.games{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}
.game{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;align-items:center;border:1px solid var(--bd);background:var(--card);padding:10px 12px;border-radius:6px}
.game .tm{font-weight:600;font-size:14px}.game .r{text-align:right}.game .sc{font:700 20px Georgia,serif}
.game .gs{grid-column:1/-1;text-align:center;font-size:12px;color:var(--mut)}.game.live{border-color:var(--ac)}
.livedot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--ac);margin-right:6px;animation:p 1.2s infinite}@keyframes p{50%{opacity:.25}}
.livebar{background:var(--ac);color:#fff;padding:8px 12px;font-size:14px;cursor:pointer;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;margin-bottom:8px}
#toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:#222;color:#fff;padding:8px 16px;border-radius:99px;font-size:14px;opacity:0;transition:opacity .2s;pointer-events:none}#toast.show{opacity:1}
.also{font-size:13px;margin:6px 0}.also summary{cursor:pointer;color:var(--ac)}.also a{display:block;margin:3px 0;color:var(--mut)}
.livecov{border:1px solid var(--ac);border-radius:6px;padding:10px 14px;margin:0 0 24px;background:var(--card)}
.livecov .lg{color:var(--ac);margin-top:0}.lvrow{padding:5px 0;border-top:1px solid var(--bd)}.lvrow:first-of-type{border-top:0}.lvrow a{font:600 17px Georgia,serif}
.tbl{width:100%;border-collapse:collapse;font-size:14px}.tbl th,.tbl td{padding:6px 8px;border-bottom:1px solid var(--bd);text-align:left}.tbl th{color:var(--mut);font-size:12px;text-transform:uppercase}
.two{display:grid;grid-template-columns:1fr 1fr;gap:28px}@media(max-width:860px){.two{grid-template-columns:1fr}}
.logo{cursor:pointer}
#reader{position:fixed;inset:0;background:rgba(0,0,0,.55);display:none;overflow:auto;z-index:50}#reader.show{display:block}
.rd{max-width:720px;margin:30px auto;background:var(--card);padding:24px 28px;border-radius:8px}.rd img{width:100%;max-height:380px;object-fit:cover;margin:10px 0}
.rdh{font:700 30px/1.15 Georgia,serif;margin:8px 0}.rdt{font:18px/1.6 Georgia,serif;margin:14px 0}.orig{color:var(--ac);font-size:14px}
.acts a.ext{border:1px solid var(--bd);color:var(--mut);padding:3px 10px;border-radius:8px;font-size:12px}.acts a.ext:hover{color:var(--ac);border-color:var(--ac)}
@media(max-width:860px){.acts button.act,.acts a.ext{padding:8px 12px;font-size:14px}}
.act-l{border:1px solid var(--bd);color:var(--mut);padding:3px 10px;border-radius:8px;font-size:12px;cursor:pointer}
.filters label{display:flex;gap:6px;align-items:center}
.goog-te-gadget{font-size:12px!important}#google_translate_element{min-height:30px}
@media(max-width:860px){.hero,.hero.nocol{grid-template-columns:1fr}.mast-top{grid-template-columns:1fr;text-align:center}.mast-r{justify-content:center}#util{justify-content:center}.page-title{font-size:30px}}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}*{-webkit-tap-highlight-color:transparent}
button:active,a.ext:active{opacity:.7}
@keyframes sheet{from{transform:translateY(36px);opacity:0}to{transform:none;opacity:1}}@keyframes fadein{from{opacity:0}to{opacity:1}}
#reader{overscroll-behavior:contain;animation:fadein .18s}.rd{animation:sheet .22s ease-out}
#navbar{max-width:1180px;margin:0 auto;padding:0 24px}.mast.mini{padding-top:0}#f-toggle{display:none}
@media(prefers-reduced-motion:reduce){*{animation:none!important;scroll-behavior:auto!important}}
@media(max-width:860px){
 .mast{padding:8px 14px 0}.mast.mini{padding:2px 14px 0}main{padding:6px 14px 60px}
 #navbar{padding:0;position:sticky;top:0;z-index:20;background:var(--bg);box-shadow:0 1px 0 var(--bd)}
 .mast-top{grid-template-columns:1fr auto;grid-template-areas:"logo tools" "meta meta";text-align:left;gap:2px 8px}
 .logo{grid-area:logo;font-size:27px;text-align:left}.logo small{display:none}
 .mast-r{grid-area:tools;gap:6px;align-items:center}.mast-top>div:first-child{grid-area:meta}#today{display:none}
 #nav{flex-wrap:nowrap;justify-content:flex-start;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;margin-top:4px;border-top:0;padding:0 14px}
 #nav::-webkit-scrollbar,#util::-webkit-scrollbar,.bar.hs::-webkit-scrollbar{display:none}
 #nav button.chip,#util button.chip{flex:0 0 auto;white-space:nowrap}
 #util{flex-wrap:nowrap;overflow-x:auto;justify-content:flex-start;scrollbar-width:none}
 #f-toggle{display:inline-flex;margin:6px 0}.filters{display:none;margin:0 0 8px}.filters.open{display:flex}
 select,#q,.kwin{font-size:16px}
 .page-title{font-size:30px;margin:10px 0 14px}.lead h2{font-size:25px}
 .lead img,.card img,.col img{aspect-ratio:16/10}
 .bar.hs{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin-right:-14px;padding-right:14px}.bar.hs .chip{flex:0 0 auto;white-space:nowrap}
 .games,.grid{grid-template-columns:1fr}.grid{gap:22px}
 .tbl{font-size:12.5px}.tbl th,.tbl td{padding:6px 4px}
 .rd{margin:0;min-height:100%;border-radius:14px 14px 0 0;padding:18px 16px 40px}.rdh{font-size:26px}.rdt{font-size:17px}
}
.wx{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr));gap:16px}.wxc{border:1px solid var(--bd);background:var(--card);border-radius:8px;padding:12px 14px}
.wxc h3{margin:0 0 4px;font:700 18px Georgia,serif;display:flex;justify-content:space-between;align-items:center}.wxn{font-size:34px;font-weight:700}
.wxd{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;text-align:center;font-size:11px;margin-top:10px;color:var(--mut)}.wxd b{display:block;font-size:18px;margin:2px 0}
.star{border:0;background:none;color:var(--mut);cursor:pointer;font-size:16px;padding:0 4px}.star.on{color:#d4a017}.game.pin{border-color:#d4a017}
.rd.nomove{animation:none}
</style></head><body>
<header class="mast">
 <div class="mast-top">
  <div><div id="today" class="meta"></div><div id="updated" class="meta"></div></div>
  <div class="logo notranslate" role="link" tabindex="0" title="Back to Latest" onclick="go('latest')" onkeydown="if(event.key==='Enter')go('latest')">THE WORLD DESK<small>News from every corner</small></div>
  <div class="mast-r"><button class="chip notranslate" id="themebtn" onclick="cycleTheme()"></button><div id="google_translate_element"></div></div>
 </div>
</header>
<div id="navbar"><nav id="nav"></nav></div>
<div class="mast mini"><div id="util"></div></div>
<main>
 <button class="chip" id="f-toggle" onclick="document.querySelector('.filters').classList.toggle('open')">Filters ▾</button>
 <div class="filters"><label>Region <select id="f-region"></select></label> <label>Tone <select id="f-tone"></select></label> <label>Language <select id="f-lang"></select></label>
 <label><input type="checkbox" id="f-neg"> Hide bad news</label> <label><input type="checkbox" id="f-pers"> Personalize</label>
 <button class="act" id="f-reset" style="display:none" onclick="resetFilters()">Reset filters</button>
 <input id="q" placeholder="Search the archive…" oninput="query=this.value.toLowerCase();render()"></div>
 <div id="livebar" class="notranslate"></div>
 <h1 id="h-top" class="page-title">Latest</h1><div id="top"></div>
 <h2 id="h-rest" class="sec"></h2><div id="rest"></div>
 <p class="meta" id="status"></p><div id="toast"></div><div id="reader"></div>
</main>
<script>
const REG=["All","Europe","Asia","Americas","Africa","Middle East","Global"];
const TONES=["All","positive","negative","neutral"];
let news=[],S={region:"All",tone:"All",lang:"All",cats:new Set()};
try{const s=JSON.parse(localStorage.getItem("wn")||"null");if(s){S.region=s.region;S.tone=s.tone;S.lang=s.lang||"All";S.cats=new Set(s.cats)}}catch(e){}
const save=()=>{try{localStorage.setItem("wn",JSON.stringify({region:S.region,tone:S.tone,lang:S.lang,cats:[...S.cats]}))}catch(e){}};
function chips(id,list,isOn,click){const el=document.getElementById(id);el.innerHTML="";
 list.forEach(v=>{const b=document.createElement("button");b.className="chip"+(isOn(v)?" on":"");b.textContent=v;
 b.onclick=()=>{click(v);save();render()};el.appendChild(b)})}
const ld=(k,d)=>{try{return JSON.parse(localStorage.getItem(k)||"null")||d}catch(e){return d}};
const sv=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}};
let saved=ld("wn_saved",{}),read=new Set(ld("wn_read",[])),hist=ld("wn_hist",[]),archive=[],query="",view="latest";
function logHist(n){hist=hist.filter(h=>h.item.link!==n.link);hist.unshift({item:n,at:Date.now()});hist=hist.slice(0,300);sv("wn_hist",hist)}
const esc=s=>String(s==null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
let theme=ld("wn_theme","auto"),alerts=ld("wn_alerts",{kw:[]}),known=new Set();
function applyTheme(){const r=document.documentElement;if(theme==="auto")r.removeAttribute("data-theme");else r.setAttribute("data-theme",theme);
 document.getElementById("themebtn").textContent=theme==="auto"?"◐ Auto":theme==="dark"?"☾ Dark":"☀ Light"}
function cycleTheme(){theme={auto:"light",light:"dark",dark:"auto"}[theme];sv("wn_theme",theme);applyTheme()}
applyTheme();
function notifyNew(fresh){
 const hits=fresh.filter(n=>{const t=(n.title+" "+n.summary).toLowerCase();return alerts.kw.some(k=>t.includes(k))});
 if(!hits.length)return;
 toast("🔔 "+hits.length+" new "+(hits.length>1?"stories match":"story matches")+" your alerts");
 if(!("Notification" in window)||Notification.permission!=="granted")return;
 hits.slice(0,3).forEach(n=>{const x=new Notification("🔔 "+n.source,{body:n.title});x.onclick=()=>{window.open(n.link,"_blank");x.close()}})}
function ago(ts){const h=(Date.now()/1000-ts)/3600;return h<1?"just now":h<24?Math.round(h)+"h ago":Math.round(h/24)+"d ago"}
function toast(t){const e=document.getElementById("toast");e.textContent=t;e.classList.add("show");setTimeout(()=>e.classList.remove("show"),1800)}
const ext=n=>`<a class="ext" href="${esc(n.link)}" target="_blank" rel="noopener" data-a="ext" data-l="${encodeURIComponent(n.link)}" title="Open the original article">↗ Original</a>`;
function acts(n){const l=encodeURIComponent(n.link);
 return `<div class="acts"><button class="act" data-a="save" data-l="${l}">${saved[n.link]?"★ Saved":"☆ Save"}</button>
 <button class="act" data-a="read" data-l="${l}">${read.has(n.link)?"✓ Read":"Mark read"}</button>
 <button class="act" data-a="share" data-l="${l}">Share</button>${ext(n)}</div>`}
function meta(n){return `<div class="meta"><span>${n.source}</span><span>${n.region}</span><span>${n.category}</span><span class="t-${n.tone}">${n.tone}</span>${n.live?"<span>● live</span>":""}${(n.cover||1)>1?`<span>▲ ${n.cover} outlets</span>`:""}<span>${ago(n.ts)}</span></div>`}
function link(n){return `<a href="${esc(n.link)}" target="_blank" rel="noopener" data-a="open" data-l="${encodeURIComponent(n.link)}">${esc(n.title)}</a>`}
function imgTag(n){return n.img?`<img loading="lazy" decoding="async" referrerpolicy="no-referrer" src="${esc(n.img)}" data-fb="${esc(n.img0||"")}" onerror="if(this.dataset.fb&&this.src!==this.dataset.fb){this.src=this.dataset.fb}else{this.remove()}" alt="">`:""}
// the reader shows a real player when the feed gives a video file or a YouTube link, else a play button that opens the publisher
function readerMedia(n){
 if(n.vsrc&&/^https?:/.test(n.vsrc))return `<video controls preload="none" playsinline referrerpolicy="no-referrer" ${n.img?`poster="${esc(n.img)}"`:""} src="${esc(n.vsrc)}"></video>`;
 if(n.yt&&/^[\w-]{11}$/.test(n.yt))return `<iframe src="https://www.youtube-nocookie.com/embed/${n.yt}" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen loading="lazy"></iframe>`;
 if(!n.video)return imgTag(n);
 return `<a class="vwrap" href="${esc(n.link)}" target="_blank" rel="noopener" data-a="ext" data-l="${encodeURIComponent(n.link)}" title="Watch the video at ${esc(n.source)}">${imgTag(n)||'<div class="vph"></div>'}<span class="play">▶</span></a>`}
function kick(n){return `<div class="kick">${esc(n.category)} · ${esc(n.region)}</div>`}
const rd=n=>read.has(n.link)?"read":"";
function card(n){return `<article lang="${n.lang||"en"}" class="card ${rd(n)}">${imgTag(n)}${kick(n)}<div class="hl">${link(n)}</div><p>${esc(n.summary)}</p>${meta(n)}${also(n)}${acts(n)}</article>`}
function lead(n){return `<article lang="${n.lang||"en"}" class="lead ${rd(n)}">${imgTag(n)}${kick(n)}<h2>${link(n)}</h2><p>${esc(n.summary)}</p>${meta(n)}${also(n)}${acts(n)}</article>`}
function side(n){const d=new Date(n.ts*1000);return `<div lang="${n.lang||"en"}" class="it ${rd(n)}"><div class="meta">${d.toLocaleDateString([],{day:"numeric",month:"short"})} · ${d.toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})}</div><div class="hl sm">${link(n)}</div>${meta(n)}<div class="acts">${ext(n)}</div></div>`}
function row(n){return `<div lang="${n.lang||"en"}" class="row ${rd(n)}">${link(n)}${meta(n)}${acts(n)}</div>`}
async function share(n){const d={title:n.title,text:n.title+" ("+n.source+")",url:n.link};
 if(navigator.share){try{await navigator.share(d);return}catch(e){if(e.name==="AbortError")return}}
 try{await navigator.clipboard.writeText(n.title+"\n"+n.link);toast("Link copied")}catch(e){prompt("Copy this link:",n.link)}}
async function shareSaved(){const t=Object.values(saved).sort((a,b)=>b.savedAt-a.savedAt).map(n=>"• "+n.title+"\n  "+n.link).join("\n");
 if(!t)return toast("Nothing saved yet");
 if(navigator.share){try{await navigator.share({title:"My saved news",text:t});return}catch(e){if(e.name==="AbortError")return}}
 try{await navigator.clipboard.writeText(t);toast("Saved list copied")}catch(e){prompt("Copy:",t)}}
document.addEventListener("click",e=>{if(e.target.id==="reader"){closeReader();return}const b=e.target.closest("[data-a]");if(!b)return;
 if(b.dataset.a==="closereader"){closeReader();return}
 if(b.dataset.a==="gosports"){go("sports",null,"scores");return}
 if(b.dataset.a==="wsearch"){const q=(document.getElementById("wq").value||"").trim();
  if(q.length>1)fetch("/api/geocode?q="+encodeURIComponent(q)).then(r=>r.json()).then(d=>{wres=d;if(!d.length)toast("No place found");render()});return}
 if(b.dataset.a==="wadd"){const r=wres[+b.dataset.l];if(r&&!places.some(p=>pk(p)===r.lat.toFixed(2)+","+r.lon.toFixed(2))){places.unshift([r.n,r.lat,r.lon]);sv("wn_places",places)}wres=[];loadWx();render();return}
 if(b.dataset.a==="wrm"){const k=decodeURIComponent(b.dataset.l);places=places.filter(p=>pk(p)!==k);sv("wn_places",places);render();return}
 if(b.dataset.a==="fav"){const t=decodeURIComponent(b.dataset.l).toLowerCase(),f=opts.favs||[];opts.favs=f.includes(t)?f.filter(x=>x!==t):[...f,t];sv("wn_opts",opts);render();return}
 if(b.dataset.a==="match"){openMatch(decodeURIComponent(b.dataset.l));return}
 if(b.dataset.a==="stsport"){stSport=decodeURIComponent(b.dataset.l);stPath="";render();return}
 if(b.dataset.a==="f1more"){f1ten=!f1ten;render();return}
 if(b.dataset.a==="export"){exportBackup();return}
 if(b.dataset.a==="lg"){const n=decodeURIComponent(b.dataset.l),on=leagues.filter(l=>leagueOn(l.name)).map(l=>l.name);
  opts.my=on.includes(n)?on.filter(x=>x!==n):[...on,n];sv("wn_opts",opts);render();return}
 if(b.dataset.a==="lgreset"){opts.my=null;sv("wn_opts",opts);render();return}
 if(b.dataset.a==="lgnone"){opts.my=[];sv("wn_opts",opts);render();return}
 if(b.dataset.a==="sub"){go("sports",null,b.dataset.l);return}
 if(b.dataset.a==="sport"){opts.sport=decodeURIComponent(b.dataset.l);sv("wn_opts",opts);render();return}
 if(b.dataset.a==="addloc"){const i=document.getElementById("loc"),v=(i.value||"").trim().toLowerCase();if(v&&!local.kw.includes(v)){local.kw.push(v);sv("wn_local",local)}render();return}
 if(b.dataset.a==="rmloc"){const k=decodeURIComponent(b.dataset.l);local.kw=local.kw.filter(x=>x!==k);sv("wn_local",local);render();return}
 if(b.dataset.a==="clearhist"){hist=[];sv("wn_hist",hist);render();return}
 if(b.dataset.a==="addkw"){const i=document.getElementById("kw"),v=(i.value||"").trim().toLowerCase();if(v&&!alerts.kw.includes(v)){alerts.kw.push(v);sv("wn_alerts",alerts)}render();return}
 if(b.dataset.a==="rmkw"){const k=decodeURIComponent(b.dataset.l);alerts.kw=alerts.kw.filter(x=>x!==k);sv("wn_alerts",alerts);render();return}
 if(b.dataset.a==="perm"){try{Notification.requestPermission().then(()=>render())}catch(e){toast("Not supported here")}return}
 const l=decodeURIComponent(b.dataset.l),a=b.dataset.a,n=news.find(x=>x.link===l)||saved[l];if(!n)return;
 if(a==="save"){if(saved[l])delete saved[l];else saved[l]={...n,savedAt:Date.now()};sv("wn_saved",saved)}
 else if(a==="read"){if(read.has(l))read.delete(l);else{read.add(l);logHist(n)}sv("wn_read",[...read])}
 else if(a==="tts"){toggleSpeak(n);return}
 else if(a==="ext"){read.add(l);sv("wn_read",[...read]);logHist(n);render();return}
 else if(a==="open"){if(e.metaKey||e.ctrlKey||e.shiftKey)return;e.preventDefault();read.add(l);sv("wn_read",[...read]);logHist(n);render();openReader(n);return}
 else if(a==="share"){share(n);return}
 render()});
function loadArchive(){fetch("/api/archive").then(r=>r.json()).then(d=>{archive=d;render()}).catch(()=>toast("Archive unavailable"))}
function dayLabel(ts){const d=new Date(ts*1000),t=new Date(),y=new Date(Date.now()-864e5),k=x=>x.toDateString();
 return k(d)===k(t)?"Today":k(d)===k(y)?"Yesterday":d.toLocaleDateString(undefined,{weekday:"long",day:"numeric",month:"long"})}
const LN={en:"English",de:"Deutsch",it:"Italiano",fr:"Français",es:"Español",pt:"Português"};
const NAV=["Latest","World","Economics","Sports","Technology","Science","Health","Culture","Arts","History","Local","Weather"];
const SP=["All","Football","Basketball","American football","Baseball","Hockey","Tennis"];
let scores=[],leagues=[],prevSc={},sub="news",health=[],opts={hideNeg:false,pers:true,sport:"All",my:null,...ld("wn_opts",{})},local=ld("wn_local",{kw:[]});
const SW=new Set("the and for with that this from have has are was were will after over into about says said more than their they what when who how out not but you your its his her new could would year years first amid".split(" "));
const leagueOn=n=>opts.my?opts.my.includes(n):(leagues.find(l=>l.name===n)||{on:true}).on;
function exportBackup(){const data={v:1,saved,read:[...read],hist,alerts,local,opts,S:{region:S.region,tone:S.tone,lang:S.lang,cats:[...S.cats]}};
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:"application/json"}));a.download="world-desk-backup.json";a.click();toast("Backup downloaded")}
function importBackup(inp){const f=inp.files[0];if(!f)return;const r=new FileReader();
 r.onload=()=>{try{const d=JSON.parse(r.result);
  if(d.saved&&typeof d.saved==="object"){saved=d.saved;sv("wn_saved",saved)}
  if(Array.isArray(d.read)){read=new Set(d.read);sv("wn_read",d.read)}
  if(Array.isArray(d.hist)){hist=d.hist;sv("wn_hist",hist)}
  if(d.alerts&&Array.isArray(d.alerts.kw)){alerts=d.alerts;sv("wn_alerts",alerts)}
  if(d.local&&Array.isArray(d.local.kw)){local=d.local;sv("wn_local",local)}
  if(d.opts&&typeof d.opts==="object"){opts={...opts,...d.opts};sv("wn_opts",opts)}
  toast("Backup restored");render()}catch(e){toast("That file is not a valid backup")}};r.readAsText(f)}
const wd=t=>(String(t).toLowerCase().match(/[a-zà-ÿß]{4,}/g)||[]).filter(w=>!SW.has(w));
function interest(){const m={},c={};
 Object.values(saved).forEach(n=>{wd(n.title).forEach(w=>m[w]=(m[w]||0)+2);c[n.category]=(c[n.category]||0)+2});
 hist.slice(0,100).forEach(h=>{wd(h.item.title).forEach(w=>m[w]=(m[w]||0)+1);c[h.item.category]=(c[h.item.category]||0)+1});
 return {m,c}}
function localHit(n){return local.kw.length>0&&local.kw.some(k=>(n.title+" "+n.summary+" "+n.source).toLowerCase().includes(k))}
function adj(n,I){let b=0;
 if(opts.pers){const tot=Object.values(I.c).reduce((a,x)=>a+x,0);
  b+=Math.min(2.5,0.5*wd(n.title).reduce((a,w)=>a+(I.m[w]||0),0));if(tot)b+=1.5*(I.c[n.category]||0)/tot}
 if(localHit(n))b+=2;return (n.score||0)+b}
function ranked(list){const I=interest();return list.map(n=>[n,adj(n,I)]).sort((a,b)=>b[1]-a[1]).map(x=>x[0])}
function also(n){return n.also&&n.also.length?`<details class="also"><summary>Also reported by ${n.also.length} more</summary>${n.also.map(a=>`<a href="${esc(a.link)}" target="_blank" rel="noopener">${esc(a.source)} — ${esc(a.title)}</a>`).join("")}</details>`:""}
// ---- navigation with browser Back/Forward support
function route(){return view==="latest"?(S.cats.size===1?"#cat/"+encodeURIComponent([...S.cats][0]):"#latest"):view==="sports"?"#sports/"+sub:"#"+view}
function go(v,c,sb){view=v;if(v==="latest")S.cats=c?new Set([c]):new Set();if(sb)sub=sb;
 if(v==="archive")loadArchive();if(v==="health")loadHealth();if(v==="weather")loadWx();if(v==="sports"&&sub==="f1"){loadF1();loadF1Live()}
 try{history.pushState(null,"",route())}catch(e){}try{window.scrollTo(0,0)}catch(e){}render()}
function fromHash(){const h=location.hash.slice(1).split("/"),a=h[0]||"latest";
 if(a==="cat"){view="latest";S.cats=new Set([decodeURIComponent(h[1]||"")])}
 else if(a==="sports"){view="sports";sub=["scores","leagues","f1","standings"].includes(h[1])?h[1]:"news";if(sub==="f1"){loadF1();loadF1Live()}}
 else if(["saved","history","archive","alerts","local","health","weather"].includes(a)){view=a;if(a==="archive")loadArchive();if(a==="health")loadHealth();if(a==="weather")loadWx()}
 else{view="latest";S.cats=new Set()}}
window.addEventListener("popstate",()=>{fromHash();render()});
function sel(id,list,get,set){const e=document.getElementById(id);e.innerHTML=list.map(v=>`<option value="${v}" ${get()===v?"selected":""}>${v}</option>`).join("");e.onchange=()=>{set(e.value);save();render()}}
const isFav=t=>(opts.favs||[]).includes(String(t).toLowerCase());
const star=t=>`<button class="star ${isFav(t)?"on":""}" data-a="fav" data-l="${encodeURIComponent(t)}" title="Favorite team">${isFav(t)?"★":"☆"}</button>`;
function game(g){const live=g.state==="in",done=g.state==="post",d=new Date(g.date);
 const t=d.toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"}),day=d.toLocaleDateString([],{weekday:"short",day:"numeric",month:"short"});
 const mid=g.state==="pre"?t:g.h_score+" – "+g.a_score;
 const gs=live?`<span class="livedot"></span>${esc(g.detail)}`:done?esc(g.detail||"FT")+" · "+day:day;
 return `<div class="game notranslate ${live?"live":""} ${(isFav(g.home)||isFav(g.away))?"pin":""}" ${g.path?`data-a="match" data-l="${encodeURIComponent(g.path+"|"+g.id)}" style="cursor:pointer" title="Tap for match details"`:""}><div class="tm">${star(g.home)}${esc(g.home)}</div><div class="sc">${esc(mid)}</div><div class="tm r">${esc(g.away)}${star(g.away)}</div><div class="gs">${gs}</div></div>`}
function leagueBlocks(list){const by={};list.forEach(g=>(by[g.league]=by[g.league]||[]).push(g));
 return Object.keys(by).sort((a,b)=>(by[a][0].rank||0)-(by[b][0].rank||0)).map(l=>`<h3 class="lg">${esc(l)}</h3><div class="games">${by[l].map(game).join("")}</div>`).join("")}
function updateLive(){const live=scores.filter(g=>g.state==="in"&&leagueOn(g.lkey||g.league));
 document.getElementById("livebar").innerHTML=((view==="latest"&&S.cats.size===0)||(view==="sports"&&sub==="news"))&&live.length?`<div class="livebar" data-a="gosports"><b>● LIVE</b> &nbsp;${live.slice(0,8).map(g=>esc(g.home)+" "+esc(g.h_score)+"–"+esc(g.a_score)+" "+esc(g.away)).join("  ·  ")}</div>`:""}
// front page: lead + columns + side list (newest first). Old stories only make the top block if many outlets cover them.
function front(f,cap,showLive){
 const topL=[],restL=[],cnt={},now=Date.now()/1000,cut=now-172800;
 const lv=showLive?f.filter(n=>n.live&&n.ts>now-43200).sort((a,b)=>b.ts-a.ts).slice(0,5):[];
 const lvHtml=lv.length?`<div class="livecov"><h3 class="lg"><span class="livedot"></span>Live blogs</h3><div class="meta" style="margin-bottom:6px">Minute-by-minute updates from newsrooms</div>${lv.map(n=>`<div class="lvrow" lang="${n.lang||"en"}">${link(n)} <span class="meta">${esc(n.source)} · ${ago(n.ts)}</span></div>`).join("")}</div>`:"";
 const bySrc={};
 f.filter(n=>!n.live).forEach(n=>{const c=n.category;cnt[c]=cnt[c]||0;bySrc[n.source]=bySrc[n.source]||0;const ok=n.ts>cut||(n.cover||1)>=3;
  if(topL.length<9&&ok&&bySrc[n.source]<2&&(!cap||cnt[c]<3)){topL.push(n);cnt[c]++;bySrc[n.source]++}else restL.push(n)});
 const L=topL.find(n=>n.img)||topL[0];let h="<p class='meta'>No stories match. <button class='act' onclick='resetFilters()'>Reset filters</button></p>";
 if(L){const o=topL.filter(n=>n!==L),cols=o.filter(n=>n.img).slice(0,2),sd=o.filter(n=>!cols.includes(n)).sort((a,b)=>b.ts-a.ts);
  h=`<div class="hero ${cols.length?"":"nocol"}">${lead(L)}${cols.length?`<div class="col">${cols.map(card).join("")}</div>`:""}<aside class="side"><h3 class="lg">Latest</h3>${sd.map(side).join("")}</aside></div>`}
 f.filter(n=>n.live&&!lv.includes(n)).forEach(n=>restL.push(n));
 return [lvHtml+h,restL]}
function resetFilters(){S.region=S.tone=S.lang="All";opts.hideNeg=false;query="";const q=document.getElementById("q");if(q)q.value="";save();sv("wn_opts",opts);render()}
function render(){
 const act=view==="sports"?"Sports":view==="local"?"Local":view==="weather"?"Weather":view==="latest"?(S.cats.size===0?"Latest":S.cats.size===1?[...S.cats][0]:""):"";
 chips("nav",NAV,v=>v===act,v=>{if(v==="Sports")go("sports",null,"news");else if(v==="Local")go("local");else if(v==="Weather")go("weather");else go("latest",v==="Latest"?null:v)});
 const u={saved:"Saved ("+Object.keys(saved).length+")",history:"Reading history ("+hist.length+")",archive:"Archive",alerts:"🔔 Alerts ("+alerts.kw.length+")",health:"Sources"};
 chips("util",[...Object.values(u),"Share saved list"],v=>v===u[view],v=>{const k=Object.keys(u).find(x=>u[x]===v);if(k)go(k);else shareSaved()});
 sel("f-region",REG,()=>S.region,v=>S.region=v);sel("f-tone",TONES,()=>S.tone,v=>S.tone=v);sel("f-lang",["All","English","Deutsch","Italiano","Français","Español","Português"],()=>S.lang,v=>S.lang=v);
 const nAct=(S.region!=="All")+(S.tone!=="All")+(S.lang!=="All")+(opts.hideNeg?1:0);
 document.getElementById("f-toggle").textContent="Filters"+(nAct?" ("+nAct+")":"")+" ▾";
 const onChip=document.querySelector("#nav .chip.on");if(onChip&&onChip.scrollIntoView)onChip.scrollIntoView({inline:"center",block:"nearest"});
 const nb=document.getElementById("f-neg"),pb=document.getElementById("f-pers");nb.checked=opts.hideNeg;pb.checked=opts.pers;
 nb.onchange=()=>{opts.hideNeg=nb.checked;sv("wn_opts",opts);render()};pb.onchange=()=>{opts.pers=pb.checked;sv("wn_opts",opts);render()};
 document.getElementById("q").style.display=view==="archive"?"block":"none";
 document.getElementById("f-reset").style.display=(S.region!=="All"||S.tone!=="All"||S.lang!=="All"||opts.hideNeg||(view==="archive"&&query))?"":"none";
 const top=document.getElementById("top"),rest=document.getElementById("rest"),ht=document.getElementById("h-top"),hr=document.getElementById("h-rest"),st=document.getElementById("status");
 const filt=n=>(S.region==="All"||n.region===S.region)&&(S.tone==="All"||n.tone===S.tone)&&(!opts.hideNeg||n.tone!=="negative")&&(S.lang==="All"||LN[n.lang||"en"]===S.lang)&&(!query||n.title.toLowerCase().includes(query));
 const grid=l=>`<div class="grid">${l.map(card).join("")}</div>`;
 hr.style.display="none";rest.innerHTML="";top.className="";updateLive();
 if(view==="weather"){
  ht.textContent="Weather";
  top.innerHTML=`<div class="bar"><input id="wq" class="kwin" placeholder="Search any city, village or country…" onkeydown="if(event.key==='Enter')document.querySelector('[data-a=wsearch]').click()"><button class="chip" data-a="wsearch">Search</button></div>`+
   (wres.length?`<div class="bar">${wres.map((r,i)=>`<button class="chip" data-a="wadd" data-l="${i}">+ ${esc(r.n)}</button>`).join("")}</div>`:"")+
   `<div class="wx">${places.map(wxCard).join("")}</div><p class="meta">Forecasts from Open-Meteo.</p>`;
  st.textContent="";return}
 if(view==="health"){
  ht.textContent="Sources";const ok=health.filter(h=>h.ok).length;
  top.innerHTML=`<p class="meta">${ok} of ${health.length} sources are working. A source that fails is tried again every minute.</p>`+
   health.map(h=>`<div class="row"><b>${esc(h.source)}</b> <span class="meta">${esc(h.category)} · ${h.ok?"✓ "+h.items+" stories":"✗ "+esc(h.err)}${h.filtered?" · "+h.filtered+" clickbait skipped":""}</span></div>`).join("");
  st.textContent="";return}
 if(view==="local"){
  ht.textContent="Local";
  top.innerHTML=`<p class="meta">Add places, regions or outlets you care about (a town, a country, or an outlet name like "ANSA"). Matching stories show up here and rank higher everywhere.</p>
  <div class="bar"><input id="loc" class="kwin" placeholder="Add a place or outlet…" onkeydown="if(event.key==='Enter')document.querySelector('[data-a=addloc]').click()"><button class="chip" data-a="addloc">Add</button></div>
  <div class="bar">${local.kw.map(k=>`<button class="chip on" data-a="rmloc" data-l="${encodeURIComponent(k)}">${esc(k)} ✕</button>`).join("")||"<span class='meta'>Nothing added yet.</span>"}</div>`;
  const l=news.filter(n=>localHit(n)&&filt(n)).sort((a,b)=>b.ts-a.ts);
  if(local.kw.length){hr.style.display="";hr.textContent="Local stories";rest.innerHTML=l.length?grid(l.slice(0,60)):"<p class='meta'>No matching stories right now.</p>"}
  st.textContent=l.length+" stories";return}
 if(view==="alerts"){
  ht.textContent="Alerts";
  const perm="Notification" in window?Notification.permission:"unsupported";
  const pm=perm==="granted"?"Desktop notifications are on.":perm==="denied"?"Notifications are blocked for this page in your browser settings.":perm==="unsupported"?"This browser does not support notifications, but you will still see a message on the page.":"Desktop notifications are not enabled yet.";
  top.innerHTML=`<p class="meta">Add words you care about (a topic, a company, a team name). You get an alert when a new story contains one, and when a live match with that team changes score. Keep this page open in a tab.</p>
  <div class="bar"><input id="kw" class="kwin" placeholder="Add a keyword…" onkeydown="if(event.key==='Enter')document.querySelector('[data-a=addkw]').click()"><button class="chip" data-a="addkw">Add</button></div>
  <div class="bar">${alerts.kw.map(k=>`<button class="chip on" data-a="rmkw" data-l="${encodeURIComponent(k)}">${esc(k)} ✕</button>`).join("")||"<span class='meta'>No keywords yet.</span>"}</div>
  <p class="meta">${pm}</p>${perm==="default"?`<button class="act" data-a="perm">Enable desktop notifications</button>`:""}`;
  st.textContent="";return}
 if(view==="saved"){
  const l=Object.values(saved).sort((a,b)=>b.savedAt-a.savedAt);
  ht.textContent="Saved stories";
  top.innerHTML=`<div class="bar"><button class="act" data-a="export">Export backup</button><label class="act-l">Import backup<input type="file" accept=".json" style="display:none" onchange="importBackup(this)"></label></div>`+grid(l)+(l.length?"":"<p class='meta'>Nothing saved yet. Tap ☆ Save on any story.</p>");
  st.textContent=l.length+" saved";return}
 if(view==="history"){
  ht.textContent="Reading history";
  top.innerHTML=(hist.length?`<button class="act" data-a="clearhist">Clear history</button>`:"<p class='meta'>Stories you open or mark as read will show up here.</p>")+
   hist.map(h=>`<div class="row ${rd(h.item)}">${link(h.item)}${meta(h.item)}<div class="meta">Opened ${ago(h.at/1000)}</div>${acts(h.item)}</div>`).join("");
  st.textContent=hist.length+" in history";return}
 if(view==="archive"){
  const l=archive.filter(filt).slice(0,400);let last="",out="";
  l.forEach(n=>{const d=dayLabel(n.ts);if(d!==last){out+=`<div class="day">${d}</div>`;last=d}out+=row(n)});
  ht.textContent="Archive (last 14 days)";top.innerHTML=out||"<p class='meta'>No archived stories match yet.</p>";
  st.textContent=l.length+" stories";return}
 if(view==="sports"){
  ht.textContent="Sports";
  const T=[["news","Sports news"],["scores","Live &amp; results"],["standings","Standings"],["f1","Formula 1"],["leagues","My leagues"]];
  const tabs=`<div class="bar hs">${T.map(t=>`<button class="chip ${sub===t[0]?"on":""}" data-a="sub" data-l="${t[0]}">${t[1]}</button>`).join("")}</div>`;
  if(sub==="standings"){
   const sps=SP.filter(x=>x!=="All"&&x!=="Tennis"),lgs=leagues.filter(l=>l.sport===stSport&&leagueOn(l.name));
   if(!lgs.find(l=>l.path===stPath))stPath=lgs.length?lgs[0].path:"";
   const c=stCache[stPath];if(stPath&&(!c||Date.now()-c.t>900000))loadStanding(stPath);
   top.innerHTML=tabs+`<div class="bar hs">${sps.map(x=>`<button class="chip ${stSport===x?"on":""}" data-a="stsport" data-l="${encodeURIComponent(x)}">${x}</button>`).join("")}</div>`+
    (lgs.length?`<select id="st-lg" onchange="pickStanding(this.value)">${lgs.map(l=>`<option value="${l.path}" ${l.path===stPath?"selected":""}>${esc(l.name)}</option>`).join("")}</select>`:"<p class='meta'>Turn on a league under My leagues first.</p>")+standingHtml(stPath);
   st.textContent="";return}
  if(sub==="f1"){
   top.innerHTML=tabs+f1LiveHtml()+(!f1?"<p class='meta'>Loading Formula 1 data…</p>":f1.error?`<p class="meta">Could not load Formula 1 data (${esc(f1.error)}). It comes from a free public F1 data service that is sometimes unavailable.</p>`:f1Html());
   st.textContent="";return}
  if(sub==="news"){
   const a=ranked(news.filter(n=>n.category==="Sports"&&filt(n))),[h,rl]=front(a,false,true);
   top.innerHTML=tabs+h;hr.style.display=rl.length?"":"none";hr.textContent="More sports news";rest.innerHTML=grid(rl.slice(0,60));
   st.textContent=a.length+" articles";return}
  if(sub==="leagues"){
   const by={};leagues.forEach(l=>(by[l.sport]=by[l.sport]||[]).push(l));
   top.innerHTML=tabs+`<p class="meta">Choose which leagues show in Live &amp; results and in the red live bar.</p><div class="bar"><button class="act" data-a="lgreset">Reset to default</button><button class="act" data-a="lgnone">Clear all</button></div>`+
    Object.keys(by).map(sp=>`<h3 class="lg">${esc(sp)}</h3><div class="bar">${by[sp].map(l=>`<button class="chip ${leagueOn(l.name)?"on":""}" data-a="lg" data-l="${encodeURIComponent(l.name)}">${esc(l.name)}</button>`).join("")}</div>`).join("");
   st.textContent="";return}
  const sc=scores.filter(g=>(opts.sport==="All"||g.sport===opts.sport)&&leagueOn(g.lkey||g.league)),
   live=sc.filter(g=>g.state==="in"),done=sc.filter(g=>g.state==="post").sort((a,b)=>b.date.localeCompare(a.date)),next=sc.filter(g=>g.state==="pre").sort((a,b)=>a.date.localeCompare(b.date));
  top.innerHTML=tabs+`<div class="bar hs">${SP.map(x=>`<button class="chip ${opts.sport===x?"on":""}" data-a="sport" data-l="${encodeURIComponent(x)}">${x}</button>`).join("")}</div>`+
   (()=>{const m=scores.filter(g=>leagueOn(g.lkey||g.league)&&(isFav(g.home)||isFav(g.away)));return m.length?`<h2 class="sec">⭐ Your teams</h2>`+leagueBlocks(m):""})()+`<h2 class="sec"><span class="livedot"></span>Live now</h2>`+(live.length?leagueBlocks(live):"<p class='meta'>No matches live right now. Scores refresh every 30 seconds.</p>")+
   `<h2 class="sec">Results</h2>`+(done.length?leagueBlocks(done.slice(0,120)):"<p class='meta'>No recent results yet.</p>")+
   `<h2 class="sec">Coming up</h2>`+(next.length?leagueBlocks(next.slice(0,80)):"<p class='meta'>Nothing scheduled in the next day.</p>");
  st.textContent=live.length+" live";return}
 const f=ranked(news.filter(n=>filt(n)&&(!S.cats.size||S.cats.has(n.category)))),[h,restL]=front(f,S.cats.size!==1,S.cats.size===0||S.cats.has("World"));
 ht.textContent=act||"Latest";top.innerHTML=h;
 hr.style.display=restL.length?"":"none";hr.textContent="More news";rest.innerHTML=grid(restL.slice(0,60));
 st.textContent=f.length+" stories";
}
let feedSig="",lastR=0;
function ingest(d,first){
 if(known.size===0)first=true;
 const fresh=first?[]:d.filter(n=>!known.has(n.link));
 d.forEach(n=>known.add(n.link));news=d;
 document.getElementById("updated").textContent="Updated "+new Date().toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"});
 if(fresh.length)notifyNew(fresh);
 const sg=d.slice(0,90).map(n=>n.link+"|"+n.score+"|"+n.cover).join(",");
 const changed=sg!==feedSig||Date.now()-lastR>300000;feedSig=sg; // only redraw when something changed (or every 5 min to refresh "5m ago")
 if(changed&&view!=="alerts"&&view!=="local"){lastR=Date.now();render()}
}
function load(first){fetch("/api/news").then(r=>r.json()).then(d=>ingest(d,first)).catch(()=>{if(first)document.getElementById("status").textContent="Could not load news."})}
function checkGoals(d){const cur={};
 d.filter(g=>g.state==="in").forEach(g=>{const k=g.league+g.id,v=g.h_score+"-"+g.a_score;cur[k]=v;
  if(prevSc[k]!==undefined&&prevSc[k]!==v&&alerts.kw.concat(opts.favs||[]).some(w=>(g.home+" "+g.away).toLowerCase().includes(w))){
   const t=g.home+" "+g.h_score+"–"+g.a_score+" "+g.away;toast("⚽ "+t);
   if("Notification" in window&&Notification.permission==="granted")new Notification("Score update · "+g.league,{body:t})}});
 prevSc=cur}
function loadScores(){fetch("/api/scores").then(r=>r.json()).then(d=>{checkGoals(d);scores=d;if(view==="sports")render();else updateLive()}).catch(()=>{})}
let readerLink="",prevCache={},matchTimer=null,mkey="";
function toggleSpeak(n){if(!window.speechSynthesis)return toast("This browser can't read aloud");const s=speechSynthesis;if(s.speaking){s.cancel();return}
 const t=document.getElementById("rdt"),u=new SpeechSynthesisUtterance(n.title+". "+((t&&t.textContent)||n.summary||""));
 u.lang={en:"en-GB",de:"de-DE",it:"it-IT",fr:"fr-FR",es:"es-ES",pt:"pt-PT"}[n.lang||"en"];s.speak(u)}
function closeReader(){document.getElementById("reader").classList.remove("show");if(document.body)document.body.style.overflow="";if(window.speechSynthesis)speechSynthesis.cancel();clearInterval(matchTimer);matchTimer=null;mkey=""}
function openReader(n){clearInterval(matchTimer);matchTimer=null;mkey="";const d=new Date(n.ts*1000),body=n.text||n.summary||"";
 document.getElementById("reader").innerHTML=`<div class="rd" lang="${n.lang||"en"}"><button class="act" data-a="closereader" style="float:right">✕ Close</button>${kick(n)}<h2 class="rdh">${esc(n.title)}</h2>${readerMedia(n)}
 <div class="meta">${esc(n.source)} · ${d.toLocaleString([],{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"})} · <span class="t-${n.tone}">${n.tone}</span></div>
 <p class="rdt" id="rdt">${esc(body)||"The publisher did not include any text for this story."}</p>
 <p class="meta" id="rdc">Text from ${esc(n.source)}'s news feed. Publishers only share an excerpt, so this is not the full article.</p>${also(n)}${acts(n)}<div class="acts"><button class="act" data-a="tts" data-l="${encodeURIComponent(n.link)}">🔊 Listen</button></div>
 <p><a class="orig" href="${esc(n.link)}" target="_blank" rel="noopener">${n.video?"Watch the video at ":"Read the full article at "}${esc(n.source)} ↗</a></p></div>`;
 document.getElementById("reader").classList.add("show");if(document.body)document.body.style.overflow="hidden";
 const cur=(n.text||n.summary||"").length,cut=!n.text&&(n.summary||"").endsWith("…");readerLink=n.link;
 const apply=t=>{if(readerLink!==n.link||!t||(!cut&&t.length<=cur+20)||t.length<60)return;const a=document.getElementById("rdt"),c=document.getElementById("rdc");
  if(a)a.textContent=t;if(c)c.textContent="Preview text from "+n.source+"'s page (the description the publisher shows when a story is shared). This is not the full article."};
 if(prevCache[n.link]!==undefined)apply(prevCache[n.link]);
 else if(cur<580)fetch("/api/preview?url="+encodeURIComponent(n.link)).then(r=>r.json()).then(d=>{prevCache[n.link]=d.text||"";apply(prevCache[n.link])}).catch(()=>{})}
document.addEventListener("keydown",e=>{if(e.key==="Escape")closeReader()});
// ---- match details: loaded when you tap a game; a live game refreshes every 20s and the timer stops when the popup closes
function openMatch(key){
 const [path,id]=key.split("|"),R=document.getElementById("reader");clearInterval(matchTimer);matchTimer=null;mkey=key;
 R.innerHTML=`<div class="rd nomove"><button class="act" data-a="closereader" style="float:right">✕ Close</button><p class="meta">Loading match…</p></div>`;
 R.classList.add("show");if(document.body)document.body.style.overflow="hidden";
 const g=scores.find(x=>x.path===path&&x.id===id);
 const load=()=>fetch("/api/match?path="+encodeURIComponent(path)+"&id="+encodeURIComponent(id)).then(r=>r.json()).then(d=>{if(mkey===key)R.innerHTML=matchHtml(d,g)}).catch(()=>{});
 load();if(g&&g.state==="in")matchTimer=setInterval(()=>{if(mkey===key)load();else{clearInterval(matchTimer);matchTimer=null}},20000)}
function matchHtml(d,g){const close=`<button class="act" data-a="closereader" style="float:right">✕ Close</button>`;
 if(!d||d.error)return `<div class="rd nomove">${close}<p class="meta">Details for this match are not available right now.</p></div>`;
 const ev=(d.events||[]).map(e=>`<div class="row notranslate"><span class="meta">${esc(e.t)}</span> ${e.i} ${esc(e.x)}</div>`).join("")||"<p class='meta'>No key events yet.</p>";
 const sts=d.stats&&d.stats.length?`<h3 class="lg">Stats</h3><table class="tbl notranslate"><tr><th>${esc(d.home)}</th><th></th><th>${esc(d.away)}</th></tr>${d.stats.map(r=>`<tr><td>${esc(r[1])}</td><td class="meta">${esc(r[0])}</td><td>${esc(r[2])}</td></tr>`).join("")}</table>`:"";
 const com=(d.commentary||[]).length?`<details class="also"><summary>Commentary (${d.commentary.length})</summary>${d.commentary.map(c=>`<div class="row"><span class="meta">${esc(c.t)}</span> ${esc(c.x)}</div>`).join("")}</details>`:"";
 const lu=(d.lineups||[]).length?`<details class="also"><summary>Line-ups</summary>${d.lineups.map(l=>`<h3 class="lg">${esc(l.team)}${l.formation?" · "+esc(l.formation):""}</h3><p class="meta notranslate">${l.starters.map(esc).join(" · ")}</p>`).join("")}</details>`:"";
 const bc=(d.broadcasts||[]).length?`<p class="meta">Watch on (depends on your country): ${d.broadcasts.map(b=>b.u?`<a class="orig" href="${esc(b.u)}" target="_blank" rel="noopener">${esc(b.n)} ↗</a>`:esc(b.n)).join(" · ")}</p>`:"";
 const hl=(d.highlights||[]).map(h=>`<a class="vwrap" href="${esc(h.u)}" target="_blank" rel="noopener">${h.img?`<img loading="lazy" referrerpolicy="no-referrer" src="${esc(h.img)}" alt="">`:`<div class="vph"></div>`}<span class="play">▶</span></a><p class="meta">${esc(h.t)} (opens at ${esc(h.src||"the publisher")})</p>`).join("");
 return `<div class="rd nomove">${close}<div class="kick">${esc(d.league)}</div><h2 class="rdh notranslate">${esc(d.home)} ${esc(d.hs)} – ${esc(d.as)} ${esc(d.away)}</h2><p class="meta">${esc(d.status)}${d.venue?" · "+esc(d.venue):""}${g&&g.state==="in"?" · updates every 20 seconds":""}</p>${bc}${hl}<h3 class="lg">Key events</h3>${ev}${sts}${com}${lu}</div>`}
// ---- league tables
let stSport="Football",stPath="",stCache={},f1ten=false;
function loadStanding(path){fetch("/api/standings?path="+encodeURIComponent(path)).then(r=>r.json()).then(d=>{stCache[path]={...d,t:Date.now()};if(view==="sports"&&sub==="standings")render()}).catch(()=>{stCache[path]={error:1,t:Date.now()};if(view==="sports"&&sub==="standings")render()})}
function pickStanding(path){stPath=path;render()}
function standingHtml(path){const d=stCache[path];if(!path)return "";if(!d)return "<p class='meta'>Loading table…</p>";
 if(d.error||!d.groups||!d.groups.length)return "<p class='meta'>No table is available for this competition right now.</p>";
 return d.groups.map(g=>`<h3 class="lg">${esc(g.name)}</h3><table class="tbl notranslate"><tr><th>#</th><th>Team</th>${g.cols.map(c=>`<th>${c}</th>`).join("")}</tr>${g.rows.map((r,i)=>`<tr><td>${i+1}</td><td>${esc(r.team)}</td>${r.v.map(x=>`<td>${esc(x)}</td>`).join("")}</tr>`).join("")}</table>`).join("")}
function wkHtml(w,tb){if(!w)return "";const now=Date.now()/1000,nx=w.sessions.find(s=>now<s.start);
 return `<h3 class="lg">${esc(w.name)} weekend (your local time)</h3>`+w.sessions.map(s=>{const live=now>=s.start&&now<s.end,done=now>=s.end,q=s.name.includes("Qualifying");
  const tag=live?"<b class='t-negative'>● LIVE</b>":done?"Done":s===nx?"<b>Next</b>":"Upcoming",when=new Date(s.start*1000).toLocaleString([],{weekday:"short",hour:"2-digit",minute:"2-digit"});
  const res=done&&s.results&&s.results.length?`<details class="also"><summary>Final results (top 10)</summary>${tb(q?["#","Driver","Team","Best"]:["#","Driver","Team","Time","Pts"],s.results.slice(0,10).map(r=>q?[r.pos,r.name,r.team,r.time]:[r.pos,r.name,r.team,r.time,r.points]))}</details>`:"";
  return `<div class="row"><b>${esc(s.name)}</b> <span class="meta">${when} · ${tag}</span>${res}</div>`}).join("")}
let f1live=null,f1sig="";
function f1LiveHtml(){const l=f1live&&f1live.live;if(!l)return "";
 return `<div class="livecov"><h3 class="lg"><span class="livedot"></span>Live now · ${esc(l.name)}${l.lap?" · Lap "+esc(l.lap):""}</h3>
 <table class="tbl notranslate"><tr><th>#</th><th>Driver</th></tr>${l.rows.map(r=>`<tr><td>${r.pos}</td><td>${esc(r.name)}</td></tr>`).join("")}</table>
 <p class="meta">Running order from ESPN, refreshed every 10 seconds. Gaps and tyres are not available from free sources.</p></div>`}
function loadF1Live(){fetch("/api/f1live").then(r=>r.json()).then(d=>{const sg=JSON.stringify(d.live||null);f1live=d;
 if(sg!==f1sig){f1sig=sg;if(view==="sports"&&sub==="f1")render()}}).catch(()=>{})}
let f1=null,f1t=0;
function f1Html(){const d=f1,tb=(h,rows)=>`<table class="tbl notranslate"><tr>${h.map(x=>`<th>${x}</th>`).join("")}</tr>${rows.map(r=>`<tr>${r.map(c=>`<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</table>`;
 const dt=x=>{const t=new Date(x);return isNaN(t)?x:t.toLocaleDateString([],{weekday:"short",day:"numeric",month:"short"})};
 const nx=d.next?`<p class="meta">Next race: <b>${esc(d.next.name)}</b> · ${esc(dt(d.next.date))} · ${esc(d.next.circuit)}${d.next.place?", "+esc(d.next.place):""}</p>`:`<p class="meta">No upcoming race listed.</p>`;
 const lr=d.last?`<h3 class="lg">Last race: ${esc(d.last.name)} (${esc(dt(d.last.date))})</h3>`+tb(["#","Driver","Team","Time","Pts"],d.last.results.slice(0,f1ten?10:5).map(r=>[r.pos,r.name,r.team,r.time,r.points]))+`<button class="act" data-a="f1more">${f1ten?"Show top 5":"Show top 10"}</button>`:"";
 return nx+wkHtml(d.weekend,tb)+`<div class="two"><div><h3 class="lg">Drivers' championship ${esc(d.season)} · after round ${esc(d.round)}</h3>${tb(["#","Driver","Team","Pts","Wins"],d.drivers.map(r=>[r.pos,r.name,r.team,r.points,r.wins]))}</div><div>${lr}<h3 class="lg">Constructors' championship</h3>${tb(["#","Team","Pts","Wins"],d.teams.map(r=>[r.pos,r.name,r.points,r.wins]))}</div></div><p class="meta">Standings update after each race weekend. Live timing during a race is not available from the free data source.</p>`}
function loadF1(){if(f1&&!f1.error&&Date.now()-f1t<300000)return;
 fetch("/api/f1").then(r=>r.json()).then(d=>{f1=d;f1t=Date.now();if(view==="sports"&&sub==="f1")render()}).catch(()=>{f1={error:"server not reachable"};if(view==="sports"&&sub==="f1")render()})}
let places=ld("wn_places",null)||[["London, UK",51.5072,-0.1276],["Paris, France",48.8566,2.3522],["Berlin, Germany",52.52,13.405],["Rome, Italy",41.9028,12.4964],["Madrid, Spain",40.4168,-3.7038],["Vienna, Austria",48.2082,16.3738],["Zurich, Switzerland",47.3769,8.5417]],wx={},wres=[];
const pk=p=>p[1].toFixed(2)+","+p[2].toFixed(2);
function loadWx(){places.forEach(p=>{const c=wx[pk(p)];if(c&&Date.now()-c.t<600000)return;
 fetch("/api/weather?lat="+p[1]+"&lon="+p[2]).then(r=>r.json()).then(d=>{wx[pk(p)]={...d,t:Date.now()};if(view==="weather")render()}).catch(()=>{})})}
function wxCard(p){const d=wx[pk(p)],ico=t=>(t||"").split(" ").pop(),rm=`<button class="act" data-a="wrm" data-l="${encodeURIComponent(pk(p))}">✕</button>`;
 if(!d)return `<div class="wxc"><h3>${esc(p[0])}${rm}</h3><p class="meta">Loading…</p></div>`;
 if(d.error)return `<div class="wxc"><h3>${esc(p[0])}${rm}</h3><p class="meta">Weather is unavailable right now.</p></div>`;
 return `<div class="wxc notranslate"><h3>${esc(p[0])}${rm}</h3><div><span class="wxn">${Math.round(d.now.temp)}°</span> ${esc(d.now.text)}</div>
 <div class="meta">Feels ${Math.round(d.now.feels)}° · wind ${Math.round(d.now.wind)} km/h · humidity ${d.now.humidity}%</div>
 <div class="wxd">${d.days.map(x=>`<div>${new Date(x.date+"T12:00").toLocaleDateString([],{weekday:"short"})}<b>${ico(x.text)}</b>${Math.round(x.max)}°/${Math.round(x.min)}°${x.rain!=null?`<br>${x.rain}%`:""}</div>`).join("")}</div></div>`}
function loadLeagues(){fetch("/api/leagues").then(r=>r.json()).then(d=>{leagues=d;if(view==="sports")render();else updateLive()}).catch(()=>{})}
function loadHealth(){fetch("/api/health").then(r=>r.json()).then(d=>{health=d;if(view==="health")render()}).catch(()=>{})}
document.getElementById("today").textContent=new Date().toLocaleDateString([],{weekday:"long",day:"numeric",month:"long",year:"numeric"});
fromHash();render();load(true);loadScores();loadLeagues();if("serviceWorker" in navigator)navigator.serviceWorker.register("/sw.js").catch(()=>{});setInterval(()=>load(false),60000);setInterval(loadScores,30000);setInterval(()=>{if(view==="sports"&&sub==="f1")loadF1Live()},10000);
function gt(){new google.translate.TranslateElement({pageLanguage:"en",autoDisplay:false},"google_translate_element")}
</script>
<script src="https://translate.google.com/translate_a/element.js?cb=gt"></script>
</body></html>"""


icon_cache = {}


def make_icon(size):
    """A plain red square with a white globe outline, drawn without any extra library."""
    if size in icon_cache:
        return icon_cache[size]
    c, ring, t = size / 2, size * 0.30, max(2.0, size * 0.03)
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            d = ((x - c) ** 2 + (y - c) ** 2) ** 0.5
            white = abs(d - ring) < t or (d < ring and (abs(x - c) < t / 2 or abs(y - c) < t / 2))
            row += bytes((255, 255, 255) if white else (179, 18, 27))
        rows.append(bytes(row))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))
    icon_cache[size] = png
    return png


MANIFEST = json.dumps({"name": "The World Desk", "short_name": "World Desk", "start_url": "/", "display": "standalone",
                       "background_color": "#fbfaf7", "theme_color": "#b3121b",
                       "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                                 {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"}]}).encode()


class H(BaseHTTPRequestHandler):
    def authorized(self):
        if not PASSWORD:
            return True
        try:
            given = base64.b64decode((self.headers.get("Authorization") or "").split(" ", 1)[1]).decode().split(":", 1)[1]
        except Exception:
            return False
        return hmac.compare_digest(given.encode(), PASSWORD.encode())

    def do_GET(self):
        public = self.path.startswith(("/manifest.webmanifest", "/icon-", "/sw.js"))  # needed before anyone signs in
        if not public and not self.authorized():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="The World Desk"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.startswith("/manifest.webmanifest"):
            body, ctype = MANIFEST, "application/manifest+json"
        elif self.path.startswith("/icon-"):
            body, ctype = make_icon(512 if "512" in self.path else 192), "image/png"
        elif self.path.startswith("/api/news"):
            body, ctype = json.dumps(get_news()).encode(), "application/json"
        elif self.path.startswith("/api/f1live"):
            body, ctype = json.dumps(get_f1_live()).encode(), "application/json"
        elif self.path.startswith("/api/match"):
            body, ctype = json.dumps(match_api(self.path)).encode(), "application/json"
        elif self.path.startswith("/api/standings"):
            body, ctype = json.dumps(standings_api(self.path)).encode(), "application/json"
        elif self.path.startswith("/sw.js"):
            body, ctype = SW_JS, "application/javascript"
        elif self.path.startswith(("/api/weather", "/api/geocode")):
            body, ctype = json.dumps(weather_api(self.path)).encode(), "application/json"
        elif self.path.startswith("/api/preview"):
            url = parse_qs(urlparse(self.path).query).get("url", [""])[0]
            body, ctype = json.dumps(get_preview(url)).encode(), "application/json"
        elif self.path.startswith("/api/f1"):
            body, ctype = json.dumps(get_f1()).encode(), "application/json"
        elif self.path.startswith("/api/leagues"):
            body = json.dumps([{"name": l[0], "sport": l[2], "on": l[0] in DEFAULT_ON, "path": l[1]} for l in LEAGUES]).encode()
            ctype = "application/json"
        elif self.path.startswith("/api/health"):
            hl = sorted(health.values(), key=lambda h: (h["ok"], h["source"]))
            body, ctype = json.dumps(hl).encode(), "application/json"
        elif self.path.startswith("/api/scores"):
            body, ctype = json.dumps(get_scores()).encode(), "application/json"
        elif self.path.startswith("/api/archive"):
            body, ctype = json.dumps(get_archive()).encode(), "application/json"
        else:
            body, ctype = PAGE.encode(), "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"Fetching news... then open http://localhost:{PORT}" + ("  (password protected)" if PASSWORD else ""))
    threading.Thread(target=refresher, daemon=True).start()
    threading.Thread(target=score_refresher, daemon=True).start()
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
