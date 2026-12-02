#!/usr/bin/env python3
"""World News Hub - run: python3 server.py  then open http://localhost:8000
Collects RSS news from Europe, Asia, Americas, Africa, Middle East + global
categories, ranks by importance, tags positive/negative, and lets you
translate the page with Google Translate."""
import base64, hmac, json, os, re, time, html, threading, zlib, struct, unicodedata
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
    # Stock market news
    ("Bloomberg", "Global", "Economics", "https://feeds.bloomberg.com/markets/news.rss"),
    ("Financial Times", "Global", "Economics", "https://www.ft.com/markets?format=rss"),
    # Crypto news (shown only under Economics > Crypto)
    ("CoinDesk", "Global", "Crypto", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("Cointelegraph", "Global", "Crypto", "https://cointelegraph.com/rss"),
    ("Decrypt", "Global", "Crypto", "https://decrypt.co/feed"),
    ("The Block", "Global", "Crypto", "https://www.theblock.co/rss.xml"),
    ("CNBC", "Global", "Economics", "https://www.cnbc.com/id/15839069/device/rss/rss.html"),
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
# a real live blog: starts with "Live:"/"LIVE!", ends with "- live", says "live blog/updates/coverage", "as it happened", "diretta"...
# (a TV guide "jetzt live im TV" or "Curated Live by our experts" is NOT one)
LIVE = re.compile(r"^\W*live\b\s*[:!|\u2013\u2014-]|[\u2013\u2014:|-]\s*live\W*$|\(live\)|\blive (?:blog|updates?|coverage|reaction|text|ticker|report)\b|"
                  r"as it happened|clockwatch|minute[- ]by[- ]minute|liveticker|live-ticker|\bdiretta\b", re.I)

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
    "Crypto": ["CoinDesk", "Decrypt", "The Block"],
}
SPEC_REGION = {"Asia": ["Nikkei Asia", "SCMP", "CNA", "Straits Times", "Japan Times", "Times of India"],
               "Middle East": ["Times of Israel", "Arab News"], "Africa": ["Africanews", "BBC Afrique"]}
SPEC = {(src, k): 1.0 for d in (SPEC_CAT, SPEC_REGION) for k, lst in d.items() for src in lst}
HIGH_SIGNAL = [("Semafor", "World"), ("Politico", "World"), ("ProPublica", "World"), ("WSJ", "World"), ("WSJ", "Economics"),
               ("Business Insider", "Economics"), ("Bloomberg", "Economics"), ("Financial Times", "Economics"), ("The Verge", "Technology"), ("Hacker News", "Technology"), ("Ars Technica", "Technology")]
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
                    "h_logo": t["home"]["team"].get("logo", ""), "a_logo": t["away"]["team"].get("logo", ""),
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
F1_GRACE = {"Practice 1": 300, "Practice 2": 300, "Practice 3": 300, "Sprint Qualifying": 900, "Sprint": 900, "Qualifying": 900, "Race": 3600}  # race: 2 h scheduled + 1 h, so a red-flag stop does not hide a race that is still running


def f1_session_on():
    """True if the official schedule says a session is on (or has just ended). ESPN can keep a finished session marked live."""
    try:
        w = f1_weekend()
    except Exception:
        return True  # schedule unavailable: trust ESPN
    if not w:
        return not f1_sched["races"]  # no race left in the schedule means nothing is on (an empty schedule means we simply do not know)
    now = time.time()
    return any(s["start"] - 900 <= now <= s["end"] + F1_GRACE.get(s["name"], 600) for s in w["sessions"])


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
        if live and not f1_session_on():
            live = None  # the session is already over, so do not show it as live
        if live and live["name"] in ("Race", "Sprint"):
            live["total"] = f1_total_laps(live["name"])  # lets the page show "Lap 14 of 57"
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


def team_logo(c):
    t = (c or {}).get("team") or {}
    u = t.get("logo") or next((x.get("href") for x in (t.get("logos") or []) if isinstance(x, dict) and x.get("href")), "")
    return u if str(u).startswith("https://") else ""


def clean_short(e):
    s = (e.get("shortText") or "").strip()
    return re.sub(r"\s*(Goal|Yellow Card|Red Card|Substitution|Penalty).*$", "", s, flags=re.I).strip()


def parse_event(e, soccer, aid, away_name):
    """One key event as a short row: minute, icon, side (h/a), who, a small second line (assist or 'for X'), and the full text for tapping."""
    t = (pick(e, "type", "text", default="") or "").lower()
    text = (e.get("text") or "").strip()
    per = pick(e, "period", "number")
    clock = pick(e, "clock", "displayValue", default="") or (f"P{per}" if per else "")
    tid = str(pick(e, "team", "id", default=""))
    side = "a" if (tid and tid == aid) or (not tid and pick(e, "team", "displayName") == away_name) else "h"
    parts = [n for n in (pick(p, "athlete", "displayName") or pick(p, "athlete", "shortName") for p in (e.get("participants") or []) if isinstance(p, dict)) if n]
    base = {"t": clock, "s": side, "tx": text[:500]}
    if not soccer:  # basketball, american football...: scoring plays, short text only
        return {**base, "k": "other", "i": "•", "w": (e.get("shortText") or text)[:90], "x": ""}
    if "goal" in t or ("penalty" in t and "scored" in t):
        tag = " (og)" if "own" in t else " (pen)" if "penalty" in t else ""
        m = re.search(r"\d\.\s+([^().]+?)\s*\(", text)
        who = parts[0] if parts else (m.group(1).strip() if m else clean_short(e) or "Goal")
        am = re.search(r"Assisted by ([^.]+?)(?: with | following | after |\.|$)", text)
        assist = parts[1] if len(parts) > 1 and not tag else (am.group(1).strip() if am else "")
        return {**base, "k": "goal", "i": "⚽", "w": who + tag, "x": ("Assist: " + assist) if assist else ""}
    if "yellow" in t or re.search(r"\bred\b", t):
        m = re.match(r"\s*([^()]+?)\s*\(", text)
        who = parts[0] if parts else (m.group(1).strip() if m else clean_short(e) or "Card")
        return {**base, "k": "card", "i": "🟨" if "yellow" in t else "🟥", "w": who, "x": ""}
    if "substitution" in t:
        m = re.search(r"([^.]+?) replaces ([^.]+)", text)
        if m:
            return {**base, "k": "sub", "i": "🔁", "w": m.group(1).strip(), "x": "for " + m.group(2).strip()}
        return {**base, "k": "sub", "i": "🔁", "w": parts[0] if parts else (clean_short(e) or "Substitution"), "x": ("for " + parts[1]) if len(parts) > 1 else ""}
    if "penalty" in t:  # missed or saved
        return {**base, "k": "other", "i": "✖", "w": parts[0] if parts else (clean_short(e) or "Penalty"), "x": "penalty missed"}
    return None  # kick-off, half-time, etc. are not key events


def minute_key(ev):
    m = re.match(r"\s*(\d+)'?\s*(?:\+\s*(\d+))?", ev.get("t") or "")
    return (int(m.group(1)), int(m.group(2) or 0)) if m else (999, 0)


def parse_match(data):
    comp = (pick(data, "header", "competitions") or [{}])[0]
    cs = {c.get("homeAway"): c for c in comp.get("competitors", [])}
    h, a = cs.get("home", {}), cs.get("away", {})
    out = {"league": pick(data, "header", "league", "name", default="") or "", "home": pick(h, "team", "displayName", default=""),
           "away": pick(a, "team", "displayName", default=""), "hs": h.get("score", ""), "as": a.get("score", ""),
           "status": pick(comp, "status", "type", "detail", default=""), "venue": pick(data, "gameInfo", "venue", "fullName", default="")}
    out["hl"], out["al"] = team_logo(h), team_logo(a)
    keyev = data.get("keyEvents")
    src = keyev or data.get("scoringPlays") or [x for x in data.get("plays", []) if x.get("scoringPlay")]
    aid = str(pick(a, "team", "id", default=""))
    evs = [ev for ev in (parse_event(e, bool(keyev), aid, out["away"]) for e in src) if ev]
    out["soccer"] = bool(keyev)
    if keyev:
        evs.sort(key=minute_key)  # stable, so same-minute events keep ESPN's order
    out["events"] = evs[-60:] if keyev else evs[-40:]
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


# How each sport ranks its teams (best first). ESPN does not always send a rank, so we sort by the numbers ourselves.
SORT_BY = {"Football": [("points",), ("pointDifferential", "goalDifferential")],
           "Basketball": [("winPercent",), ("wins",)],
           "American football": [("winPercent",), ("wins",), ("pointDifferential",)],
           "Baseball": [("winPercent",), ("wins",)],
           "Hockey": [("points",), ("wins",)]}


def stat_num(st, names):
    for a in names:
        x = st.get(a)
        if x is not None:
            v = x.get("value")
            if isinstance(v, (int, float)):
                return float(v)
            try:
                return float(str(x.get("displayValue", "")).replace("+", "").replace(",", ""))
            except ValueError:
                pass
    return 0.0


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
                rows.append({"team": pick(e, "team", "displayName", default=""), "v": v, "k": pick(st, "rank", "value", default=1e9),
                             "s": tuple(-stat_num(st, n) for n in SORT_BY[sport])})
            rows.sort(key=lambda r: r["s"] + (r["k"],))  # best first; ESPN's rank only breaks ties, ESPN's own order is the last resort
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
wx_sem = threading.Semaphore(2)  # at most 2 forecast requests at the same time (the free service rejects bursts)


def om_get(url, timeout=8):
    return json.loads(urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0 WorldNewsHub"}), timeout=timeout).read())


def get_weather(lat, lon):
    key = (round(lat, 2), round(lon, 2))
    with wx_lock:
        c = wx_cache.get(key)
    if c and time.time() - c[0] < 1200:
        return c[1]
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current=temperature_2m,apparent_temperature,"
           "relative_humidity_2m,weather_code,wind_speed_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,"
           "precipitation_probability_max&timezone=auto&forecast_days=7" % key)
    d, err = None, None
    with wx_sem:
        for attempt in range(3):  # try up to 3 times before giving up
            try:
                d = om_get(url)
                break
            except Exception as e:
                err = e
                if "429" in str(e):
                    break  # too many requests: retrying right away only makes it worse
                time.sleep(1 + attempt)
    if d is None:
        if c and time.time() - c[0] < 6 * 3600:  # show the last good forecast instead of an error
            return c[1]
        raise err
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
    except Exception as e:
        print("weather failed:", e)
        return [] if path.startswith("/api/geocode") else {"error": str(e)[:60] or "unavailable"}


# ---------- stocks (Yahoo Finance public data) + news only about big companies ----------
BIG = {  # ticker: names that must appear in the headline
    "AAPL": ["Apple"], "MSFT": ["Microsoft"], "NVDA": ["Nvidia"], "GOOGL": ["Alphabet", "Google"], "AMZN": ["Amazon"],
    "META": ["Meta", "Facebook"], "TSLA": ["Tesla"], "BRK-B": ["Berkshire Hathaway"], "JPM": ["JPMorgan"],
    "MA": ["Mastercard"], "WMT": ["Walmart"], "XOM": ["Exxon"], "LLY": ["Eli Lilly"], "AVGO": ["Broadcom"],
    "NFLX": ["Netflix"], "AMD": ["AMD"], "INTC": ["Intel"], "ORCL": ["Oracle"], "DIS": ["Disney"],
    "KO": ["Coca-Cola"], "PEP": ["PepsiCo"], "BAC": ["Bank of America"], "GS": ["Goldman Sachs"],
    "MS": ["Morgan Stanley"], "BA": ["Boeing"], "PFE": ["Pfizer"], "NVO": ["Novo Nordisk"], "ASML": ["ASML"],
    "SAP": ["SAP"], "SIE.DE": ["Siemens"], "VOW3.DE": ["Volkswagen"], "MBG.DE": ["Mercedes-Benz"], "BMW.DE": ["BMW"],
    "ALV.DE": ["Allianz"], "ENEL.MI": ["Enel"], "ENI.MI": ["Eni"], "ISP.MI": ["Intesa Sanpaolo"],
    "UCG.MI": ["UniCredit"], "RACE.MI": ["Ferrari"], "STLAM.MI": ["Stellantis"], "TTE.PA": ["TotalEnergies"],
    "MC.PA": ["LVMH"], "NESN.SW": ["Nestlé", "Nestle"], "NOVN.SW": ["Novartis"], "ROG.SW": ["Roche"],
    "UBSG.SW": ["UBS"], "SHEL.L": ["Shell"], "HSBA.L": ["HSBC"], "AZN.L": ["AstraZeneca"], "TM": ["Toyota"],
    "TSM": ["TSMC"], "BABA": ["Alibaba"], "RBI.VI": ["Raiffeisen Bank International"], "EBS.VI": ["Erste Group"],
}
BIG_RX = {t: re.compile(r"(?<![A-Za-z])(?:%s)(?![A-Za-z])" % "|".join(map(re.escape, n))) for t, n in BIG.items()}  # case-sensitive on purpose
MARKET_RX = re.compile(r"Wall Street|S&P 500|Nasdaq|Dow Jones|\bDAX\b|FTSE|Stoxx|Nikkei|Piazza Affari|Borsa", re.I)
STOCK_CTX = re.compile(r"shares?|stocks?|earnings|profit|revenue|results|quarter|investors?|market value|market cap|valuation|dividend|buyback|"
                       r"rally|slump|surge|plunge|tumble|soar|jumps?|sinks?|downgrade|upgrade|price target|\bIPO\b|trading|"
                       r"aktie|gewinn|umsatz|kurs|dividende|quartal|azioni|titolo|utile|borsa", re.I)
# only outlets with real newsrooms count as stock news (no aggregators, no SEO sites)
QUALITY = {"WSJ", "Bloomberg", "Financial Times", "CNBC", "MarketWatch", "The Economist", "NYT", "BBC", "Guardian", "Sky News",
           "DW", "NPR", "Spiegel", "ANSA", "Le Monde", "Corriere", "Repubblica", "Der Standard", "Zeit", "FAZ", "Süddeutsche", "Tagesschau"}
GENERIC_FIRST = {"united", "general", "first", "national", "american", "china", "royal", "banco", "banca", "international", "global", "western", "southern", "northern"}
LEGAL = re.compile(r"(?:[,\s]+(?:Inc\.?|Incorporated|Corporation|Corp\.?|Co\.?|Company|Ltd\.?|Limited|PLC|plc|AG|SE|S\.p\.A\.?|S\.A\.?|SpA|N\.V\.?|NV|Holdings?|Group|Class [A-C]|Common Stock|ADR|ADS))+$|\s*\(.*\)$")
PENNY = re.compile(r"penny stock|micro-?cap|meme stock|\bOTC\b|pump and dump|pump-and-dump", re.I)
RANGES = {"1d": "5m", "5d": "15m", "1mo": "1d", "6mo": "1d", "1y": "1d", "5y": "1wk", "max": "1mo", "ytd": "1d"}
SYM_OK = re.compile(r"[A-Z0-9.^=\-]{1,12}")
stk_cache = {}


def yh_get(path):
    err = None
    for host in ("https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com"):
        try:
            return om_get(host + path)
        except Exception as e:
            err = e
    raise err


def stock_pool():
    """Stories from quality outlets only, without penny-stock talk."""
    with lock:
        data = list(cache["data"])
    return [n for n in data if n["source"] in QUALITY and n["category"] in ("Economics", "World", "Technology")
            and not PENNY.search(n["title"])]


def stock_news():
    """Stock-market stories: a big company with a stock angle (shares, earnings...) or a major index."""
    out = []
    for n in stock_pool():
        t = n["title"]
        hits = [tk for tk, rx in BIG_RX.items() if rx.search(t)][:3]
        market = bool(MARKET_RX.search(t))
        ctx = bool(STOCK_CTX.search(t))
        if (hits and ctx) or (market and (ctx or n["category"] == "Economics")):
            out.append({**n, "tickers": hits + (["Market"] if market else []),
                        "names": [BIG[tk][0] for tk in hits] + (["Market"] if market else [])})
    out.sort(key=lambda x: (-x["score"], x["link"]))
    return out[:60]


def stock_api(path):
    q = parse_qs(urlparse(path).query)
    sym, rng = q.get("symbol", [""])[0].upper(), q.get("range", ["1mo"])[0]
    if not SYM_OK.fullmatch(sym) or rng not in RANGES:
        return {"error": "bad request"}
    c = stk_cache.get((sym, rng))
    if c and time.time() - c[0] < 60:
        return c[1]
    try:
        d = yh_get("/v8/finance/chart/%s?range=%s&interval=%s" % (quote(sym), rng, RANGES[rng]))["chart"]["result"][0]
        m = d["meta"]
        raw = [(t, v) for t, v in zip(d.get("timestamp") or [], d["indicators"]["quote"][0]["close"]) if v is not None]
        if len(raw) < 2:
            return {"error": "no data"}
        price0 = m.get("regularMarketPrice") or raw[-1][1]
        dec = 2 if price0 >= 1 else 4 if price0 >= 0.01 else 6  # tiny prices (some coins) need more decimals
        pts = [[t, round(v, dec)] for t, v in raw]
        price = round(price0, dec)
        base = m.get("chartPreviousClose") if rng == "1d" and m.get("chartPreviousClose") else pts[0][1]
        name = m.get("longName") or m.get("shortName") or sym
        if sym.endswith("-USD") and name.endswith(" USD"):
            name = name[:-4]  # "Bitcoin USD" -> "Bitcoin"
        res = {"symbol": sym, "name": name, "currency": m.get("currency", ""),
               "exchange": m.get("fullExchangeName") or m.get("exchangeName", ""), "price": price,
               "change": round(price - base, dec), "pct": round((price - base) / base * 100, 2) if base else 0,
               "hi": max(p[1] for p in pts), "lo": min(p[1] for p in pts), "pts": pts}
    except Exception as e:
        return {"error": str(e)[:80]}
    if len(stk_cache) > 1500:
        stk_cache.clear()
    stk_cache[(sym, rng)] = (time.time(), res)
    return res


def stocksearch_api(path):
    q = parse_qs(urlparse(path).query)
    text, kind = q.get("q", [""])[0].strip()[:40], q.get("type", ["stocks"])[0]
    out = {"theme": None, "items": [], "quotes": []}
    if not text:
        return out
    if kind != "crypto":  # a topic like "car" or "gold" gives a ready list of big companies
        hits = theme_match(text)
        if hits:
            out["theme"] = " · ".join(t["name"] for t in hits[:3])
            seen = set()
            for t in hits:
                for s_, n_ in t["items"]:
                    if s_ not in seen:
                        seen.add(s_)
                        out["items"].append({"s": s_, "n": n_})
            out["items"] = out["items"][:24]
    try:
        d = yh_get("/v1/finance/search?q=%s&quotesCount=10&newsCount=0" % quote(text))
        allowed = ("CRYPTOCURRENCY",) if kind == "crypto" else ("EQUITY", "ETF", "INDEX")
        have = {i["s"] for i in out["items"]}
        for x in d.get("quotes", []):
            ex = (x.get("exchDisp") or "").upper()
            sym = x.get("symbol") or ""
            if x.get("quoteType") not in allowed or not sym or sym in have or "OTC" in ex or "PINK" in ex:
                continue
            if kind == "crypto" and not sym.endswith("-USD"):
                continue
            out["quotes"].append({"s": sym, "n": x.get("shortname") or x.get("longname") or sym, "e": x.get("exchDisp", "")})
        out["quotes"] = out["quotes"][:8]
    except Exception:
        pass
    return out


def stocknews_api(path):
    q = parse_qs(urlparse(path).query)
    sym, name = q.get("symbol", [""])[0].upper(), q.get("name", [""])[0][:60]
    if not sym:
        return stock_news()
    if not SYM_OK.fullmatch(sym):
        return []
    names = BIG.get(sym)
    if not names:
        full = LEGAL.sub("", name.strip()).strip(" ,.")
        words_ = full.split()
        names = [full] if full else []
        if len(words_) > 1 and len(words_[0]) >= 5 and words_[0].lower() not in GENERIC_FIRST:
            names.append(words_[0])  # "Spotify Technology" is usually just called "Spotify"
    names = [x for x in names if len(x) >= 3]
    if not names:
        return []
    rx = re.compile(r"(?<![A-Za-z])(?:%s)(?![A-Za-z])" % "|".join(map(re.escape, names)), 0 if sym in BIG else re.I)
    out = [n for n in stock_pool() if rx.search(n["title"]) and STOCK_CTX.search(n["title"])]  # needs a stock angle, so product news is skipped
    out.sort(key=lambda x: (-x["score"], x["link"]))
    return [{**n, "tickers": [sym], "names": names[:1]} for n in out[:12]]


# ---------- topic search: "car", "gold", "banks" ... -> a curated list of big companies ----------
THEMES_RAW = [
    ("Cars & auto", "car,cars,auto,autos,automotive,automobile,vehicle,vehicles,carmaker,carmakers,ev,electric vehicles,autohersteller,automobili",
     "TSLA:Tesla,TM:Toyota,F:Ford,GM:General Motors,STLAM.MI:Stellantis,RACE.MI:Ferrari,VOW3.DE:Volkswagen,MBG.DE:Mercedes-Benz,BMW.DE:BMW,P911.DE:Porsche AG,RNO.PA:Renault,HMC:Honda,1211.HK:BYD"),
    ("Gold & silver", "gold,silver,precious metals,gold mining,gold miners,oro,argento,silber,edelmetalle,metalli preziosi",
     "NEM:Newmont,AEM:Agnico Eagle,FNV:Franco-Nevada,WPM:Wheaton Precious Metals,KGC:Kinross Gold,PAAS:Pan American Silver,GDX:Gold Miners ETF,GLD:SPDR Gold Shares (ETF),SLV:iShares Silver Trust (ETF)"),
    ("Oil & gas", "oil,gas,oil and gas,petrol,petroleum,fossil,energy,öl,erdöl,erdgas,petrolio,benzina,energia",
     "XOM:Exxon Mobil,CVX:Chevron,COP:ConocoPhillips,OXY:Occidental,SLB:Schlumberger,EQNR:Equinor,SHEL.L:Shell,BP.L:BP,TTE.PA:TotalEnergies,ENI.MI:Eni,OMV.VI:OMV"),
    ("Banks", "bank,banks,banking,banken,banca,banche,finance,financials",
     "JPM:JPMorgan,BAC:Bank of America,C:Citigroup,WFC:Wells Fargo,GS:Goldman Sachs,MS:Morgan Stanley,HSBA.L:HSBC,UCG.MI:UniCredit,ISP.MI:Intesa Sanpaolo,BNP.PA:BNP Paribas,DBK.DE:Deutsche Bank,UBSG.SW:UBS,RBI.VI:Raiffeisen Bank International,EBS.VI:Erste Group"),
    ("Chips & semiconductors", "chip,chips,semiconductor,semiconductors,halbleiter,semiconduttori,microchips",
     "NVDA:Nvidia,AMD:AMD,INTC:Intel,TSM:TSMC,ASML:ASML,AVGO:Broadcom,QCOM:Qualcomm,TXN:Texas Instruments,MU:Micron,IFX.DE:Infineon,ARM:Arm Holdings"),
    ("AI & software", "ai,artificial intelligence,ki,intelligenza artificiale,software,cloud,saas",
     "MSFT:Microsoft,GOOGL:Alphabet,META:Meta,AMZN:Amazon,NVDA:Nvidia,PLTR:Palantir,ORCL:Oracle,CRM:Salesforce,ADBE:Adobe,SAP:SAP,IBM:IBM"),
    ("Pharma & health", "pharma,pharmaceutical,pharmaceuticals,health,healthcare,medicine,biotech,drug,drugs,gesundheit,medikamente,salute,farmaceutica,farmaci",
     "LLY:Eli Lilly,NVO:Novo Nordisk,PFE:Pfizer,JNJ:Johnson & Johnson,MRK:Merck & Co,ABBV:AbbVie,AMGN:Amgen,NOVN.SW:Novartis,ROG.SW:Roche,AZN.L:AstraZeneca,SAN.PA:Sanofi,BAYN.DE:Bayer"),
    ("Luxury & fashion", "luxury,fashion,clothing,luxus,mode,lusso,moda",
     "MC.PA:LVMH,RMS.PA:Hermès,KER.PA:Kering,CFR.SW:Richemont,MONC.MI:Moncler,RACE.MI:Ferrari,ADS.DE:Adidas,NKE:Nike"),
    ("Defense & aerospace", "defense,defence,weapons,military,aerospace,aviation,rüstung,verteidigung,difesa,armi",
     "LMT:Lockheed Martin,RTX:RTX,NOC:Northrop Grumman,GD:General Dynamics,BA:Boeing,RHM.DE:Rheinmetall,LDO.MI:Leonardo,HO.PA:Thales,AIR.PA:Airbus,BA.L:BAE Systems"),
    ("Airlines & travel", "airline,airlines,flights,travel,tourism,fluggesellschaft,reisen,compagnie aeree,viaggi",
     "DAL:Delta Air Lines,UAL:United Airlines,AAL:American Airlines,LHA.DE:Lufthansa,AF.PA:Air France-KLM,RYAAY:Ryanair,BKNG:Booking Holdings,ABNB:Airbnb,MAR:Marriott"),
    ("Food & drinks", "food,drink,drinks,beverage,beverages,coffee,restaurant,restaurants,essen,getränke,cibo,bevande",
     "KO:Coca-Cola,PEP:PepsiCo,NESN.SW:Nestlé,MDLZ:Mondelez,MCD:McDonald's,SBUX:Starbucks,BN.PA:Danone,ULVR.L:Unilever"),
    ("Retail & e-commerce", "retail,shopping,shop,ecommerce,e-commerce,online shopping,einzelhandel,commercio",
     "AMZN:Amazon,WMT:Walmart,COST:Costco,HD:Home Depot,LOW:Lowe's,BABA:Alibaba,ZAL.DE:Zalando,SHOP:Shopify"),
    ("Big tech", "tech,technology,big tech,faang,magnificent seven,technologie,tecnologia",
     "AAPL:Apple,MSFT:Microsoft,GOOGL:Alphabet,AMZN:Amazon,META:Meta,NVDA:Nvidia,TSLA:Tesla,NFLX:Netflix"),
    ("Payments & fintech", "payments,payment,fintech,credit card,zahlungen,pagamenti",
     "V:Visa,MA:Mastercard,PYPL:PayPal,ADYEN.AS:Adyen,COIN:Coinbase,HOOD:Robinhood"),
    ("Telecom", "telecom,telecommunications,mobile,5g,telekommunikation,telecomunicazioni",
     "DTE.DE:Deutsche Telekom,VZ:Verizon,T:AT&T,TMUS:T-Mobile US,VOD.L:Vodafone,ORA.PA:Orange,TEF.MC:Telefónica"),
    ("Renewables & utilities", "renewable,renewables,solar,wind,green energy,clean energy,energy,utilities,utility,electricity,power,strom,erneuerbare,rinnovabili,elettricità",
     "NEE:NextEra Energy,ENPH:Enphase,FSLR:First Solar,ENEL.MI:Enel,IBE.MC:Iberdrola,RWE.DE:RWE,EOAN.DE:E.ON,VWS.CO:Vestas,ORSTED.CO:Ørsted"),
    ("Mining & metals", "mining,copper,metals,steel,lithium,uranium,minerals,bergbau,rohstoffe,metalli",
     "FCX:Freeport-McMoRan,RIO:Rio Tinto,BHP:BHP,GLEN.L:Glencore,VALE:Vale,ALB:Albemarle,CCJ:Cameco,VOE.VI:voestalpine"),
    ("Crypto-related stocks", "bitcoin,crypto,cryptocurrency,blockchain,kryptowährung",
     "COIN:Coinbase,MSTR:Strategy,MARA:Marathon Digital,RIOT:Riot Platforms,HOOD:Robinhood"),
    ("Gaming & entertainment", "gaming,games,video games,entertainment,streaming,spiele,videogiochi",
     "EA:Electronic Arts,TTWO:Take-Two,NFLX:Netflix,DIS:Disney,SPOT:Spotify,7974.T:Nintendo,SONY:Sony"),
    ("Insurance", "insurance,insurer,insurers,versicherung,versicherungen,assicurazioni,assicurazione",
     "ALV.DE:Allianz,MUV2.DE:Munich Re,G.MI:Generali,ZURN.SW:Zurich Insurance,AXA.PA:AXA,CB:Chubb"),
    ("Chemicals", "chemicals,chemical,chemistry,chemie,chimica",
     "BAS.DE:BASF,LIN:Linde,DOW:Dow,AI.PA:Air Liquide"),
    ("Industrials", "industrial,industrials,machinery,industry,industrie,industriali,engineering",
     "SIE.DE:Siemens,CAT:Caterpillar,HON:Honeywell,GE:GE Aerospace,ABBN.SW:ABB,SU.PA:Schneider Electric"),
]
THEMES = [{"name": n, "aliases": [a.strip() for a in al.split(",")], "items": [tuple(x.split(":", 1)) for x in it.split(",")]}
          for n, al, it in THEMES_RAW]


def theme_match(text):
    """Which topic lists fit the search words? (exact word, a word inside the search, or the start of a longer word)"""
    q1 = re.sub(r"[^\w&\- ]+", " ", text.lower()).strip()
    q = " " + q1 + " "
    return [t for t in THEMES if any(q1 == a or (" " + a + " ") in q or (len(q1) >= 3 and a.startswith(q1)) for a in t["aliases"])]


# ---------- biggest winners and losers (big companies and the biggest coins only) ----------
MOVER_EXTRA = ["V", "HD", "PG", "JNJ", "UNH", "CVX", "ABBV", "MRK", "COST", "CRM", "ADBE", "CSCO", "ACN", "MCD", "TMO", "ABT",
               "NKE", "QCOM", "TXN", "IBM", "GE", "CAT", "HON", "UPS", "LOW", "AMGN", "BKNG", "UBER", "PYPL", "SBUX", "PLTR",
               "ADS.DE", "DTE.DE", "BAS.DE", "DBK.DE", "IFX.DE", "AIR.PA", "OR.PA", "SAN.PA", "BNP.PA", "RMS.PA",
               "G.MI", "LDO.MI", "PRY.MI", "MONC.MI", "OMV.VI", "VOE.VI", "ABBN.SW", "ZURN.SW"]
MOVERS = list(dict.fromkeys(list(BIG) + MOVER_EXTRA))  # about 100 large companies
CRYPTO_MOVERS = ["BTC-USD", "ETH-USD", "BNB-USD", "SOL-USD", "XRP-USD", "ADA-USD", "DOGE-USD", "TRX-USD", "AVAX-USD", "LINK-USD",
                 "DOT-USD", "LTC-USD", "BCH-USD", "XLM-USD", "ATOM-USD", "NEAR-USD", "ETC-USD", "XMR-USD", "HBAR-USD", "SHIB-USD"]
UNIVERSE = {"stocks": MOVERS, "crypto": CRYPTO_MOVERS}
MOVER_RANGES = {"1d", "5d", "1mo", "6mo", "ytd", "1y"}
movers_cache, movers_busy, movers_lock = {}, set(), threading.Lock()


def build_movers(market, rng):
    """Runs in the background: looks up every company or coin for this period and keeps the best and the worst."""
    try:
        def one(sym):
            r = stock_api("/api/stock?symbol=%s&range=%s" % (quote(sym), rng))
            return None if r.get("error") else r
        with ThreadPoolExecutor(8) as ex:
            rows = [r for r in ex.map(one, UNIVERSE[market]) if r]
        if len(rows) >= 8:
            rows.sort(key=lambda r: r["pct"])
            k = min(10, len(rows) // 2)
            slim = lambda r: {x: r[x] for x in ("symbol", "name", "price", "currency", "pct", "change")}
            data = {"range": rng, "market": market, "n": len(rows), "winners": [slim(r) for r in rows[::-1][:k]], "losers": [slim(r) for r in rows[:k]]}
            with movers_lock:
                movers_cache[(market, rng)] = (time.time(), data)
        else:
            print("movers: too few results (%d) for %s %s" % (len(rows), market, rng))
    except Exception as e:
        print("movers failed:", e)
    finally:
        with movers_lock:
            movers_busy.discard((market, rng))


def movers_api(path):
    q = parse_qs(urlparse(path).query)
    rng, market = q.get("range", ["1d"])[0], q.get("market", ["stocks"])[0]
    if rng not in MOVER_RANGES or market not in UNIVERSE:
        return {"error": "bad request"}
    key = (market, rng)
    with movers_lock:
        c = movers_cache.get(key)
        start = (not c or time.time() - c[0] > (300 if rng == "1d" else 900)) and key not in movers_busy
        if start:
            movers_busy.add(key)
    if start:
        threading.Thread(target=build_movers, args=(market, rng), daemon=True).start()
    return c[1] if c else {"loading": True}  # old numbers are shown while fresh ones load


# ---------- crypto news (crypto outlets + big newsrooms, no hype) ----------
CRYPTO_SOURCES = {"CoinDesk", "Cointelegraph", "Decrypt", "The Block"}
CRYPTO_RX = re.compile(r"bitcoin|\bBTC\b|ethereum|\bETH\b|\bether\b|crypto|blockchain|stablecoin|solana|\bXRP\b|ripple|dogecoin|"
                       r"binance|coinbase|tether|\bdefi\b|digital assets?|altcoin|krypto|criptovalut", re.I)
CRYPTO_JUNK = re.compile(r"memecoin|meme coin|presale|airdrop|\b\d+x\b|shitcoin|price prediction|to the moon|giveaway|casino|gambling|"
                         r"could reach \$|will explode|next big", re.I)
COIN_RX = [(n, re.compile(p, re.I)) for n, p in [
    ("Bitcoin", r"bitcoin|\bBTC\b"), ("Ethereum", r"ethereum|\bETH\b|\bether\b"), ("Solana", r"solana"), ("XRP", r"\bXRP\b|ripple"),
    ("Dogecoin", r"dogecoin"), ("Binance", r"binance"), ("Coinbase", r"coinbase"), ("Stablecoins", r"stablecoin|tether")]]


def crypto_news():
    with lock:
        data = list(cache["data"])
    out = []
    for n in data:
        ok = (n["category"] == "Crypto" and n["source"] in CRYPTO_SOURCES) or (n["source"] in QUALITY and n["category"] in ("Economics", "World", "Technology"))
        t = n["title"]
        if not ok or not CRYPTO_RX.search(t) or CRYPTO_JUNK.search(t):
            continue
        names = [nm for nm, rx in COIN_RX if rx.search(t)][:3]
        out.append({**n, "names": names or ["Crypto"], "tickers": names})
    out.sort(key=lambda x: (-x["score"], x["link"]))
    return out[:60]


# ---------- Globe tab: countries (REST Countries, with a built-in backup list) and places (OpenStreetMap Nominatim) ----------
countries_cache, countries_lock = {"t": 0, "data": [], "live": False}, threading.Lock()
nom_cache, nom_lock, nom_last = {}, threading.Lock(), [0.0]

# name|ISO2|ISO3|capital|continent|lat|lng|area in thousand km2   (backup used when the live country service is down)
STATIC_COUNTRIES = """Afghanistan|AF|AFG|Kabul|AS|33|65|652
Albania|AL|ALB|Tirana|EU|41|20|29
Algeria|DZ|DZA|Algiers|AF|28|3|2382
Andorra|AD|AND|Andorra la Vella|EU|42.5|1.5|0.5
Angola|AO|AGO|Luanda|AF|-12.5|18.5|1247
Antigua and Barbuda|AG|ATG|Saint John's|NA|17.05|-61.8|0.4
Argentina|AR|ARG|Buenos Aires|SA|-34|-64|2780
Armenia|AM|ARM|Yerevan|AS|40|45|30
Australia|AU|AUS|Canberra|OC|-27|133|7692
Austria|AT|AUT|Vienna|EU|47.3|13.3|84
Azerbaijan|AZ|AZE|Baku|AS|40.5|47.5|87
Bahamas|BS|BHS|Nassau|NA|24.25|-76|14
Bahrain|BH|BHR|Manama|AS|26|50.5|0.8
Bangladesh|BD|BGD|Dhaka|AS|24|90|148
Barbados|BB|BRB|Bridgetown|NA|13.2|-59.5|0.4
Belarus|BY|BLR|Minsk|EU|53|28|208
Belgium|BE|BEL|Brussels|EU|50.8|4|31
Belize|BZ|BLZ|Belmopan|NA|17.25|-88.75|23
Benin|BJ|BEN|Porto-Novo|AF|9.5|2.25|115
Bhutan|BT|BTN|Thimphu|AS|27.5|90.5|38
Bolivia|BO|BOL|Sucre|SA|-17|-65|1099
Bosnia and Herzegovina|BA|BIH|Sarajevo|EU|44|18|51
Botswana|BW|BWA|Gaborone|AF|-22|24|582
Brazil|BR|BRA|Brasília|SA|-10|-55|8516
Brunei|BN|BRN|Bandar Seri Begawan|AS|4.5|114.7|6
Bulgaria|BG|BGR|Sofia|EU|43|25|111
Burkina Faso|BF|BFA|Ouagadougou|AF|13|-2|272
Burundi|BI|BDI|Gitega|AF|-3.5|30|28
Cambodia|KH|KHM|Phnom Penh|AS|13|105|181
Cameroon|CM|CMR|Yaoundé|AF|6|12|476
Canada|CA|CAN|Ottawa|NA|60|-95|9985
Cape Verde|CV|CPV|Praia|AF|16|-24|4
Central African Republic|CF|CAF|Bangui|AF|7|21|623
Chad|TD|TCD|N'Djamena|AF|15|19|1284
Chile|CL|CHL|Santiago|SA|-30|-71|756
China|CN|CHN|Beijing|AS|35|105|9707
Colombia|CO|COL|Bogotá|SA|4|-72|1142
Comoros|KM|COM|Moroni|AF|-12.2|44.25|2
Costa Rica|CR|CRI|San José|NA|10|-84|51
Croatia|HR|HRV|Zagreb|EU|45.2|15.5|57
Cuba|CU|CUB|Havana|NA|21.5|-80|110
Cyprus|CY|CYP|Nicosia|EU|35|33|9
Czechia|CZ|CZE|Prague|EU|49.75|15.5|79
DR Congo|CD|COD|Kinshasa|AF|0|25|2345
Denmark|DK|DNK|Copenhagen|EU|56|10|43
Djibouti|DJ|DJI|Djibouti|AF|11.5|43|23
Dominica|DM|DMA|Roseau|NA|15.4|-61.3|0.8
Dominican Republic|DO|DOM|Santo Domingo|NA|19|-70.7|49
Ecuador|EC|ECU|Quito|SA|-2|-77.5|284
Egypt|EG|EGY|Cairo|AF|27|30|1002
El Salvador|SV|SLV|San Salvador|NA|13.8|-88.9|21
Equatorial Guinea|GQ|GNQ|Malabo|AF|2|10|28
Eritrea|ER|ERI|Asmara|AF|15|39|118
Estonia|EE|EST|Tallinn|EU|59|26|45
Eswatini|SZ|SWZ|Mbabane|AF|-26.5|31.5|17
Ethiopia|ET|ETH|Addis Ababa|AF|8|38|1104
Fiji|FJ|FJI|Suva|OC|-18|175|18
Finland|FI|FIN|Helsinki|EU|64|26|338
France|FR|FRA|Paris|EU|46|2|551
Gabon|GA|GAB|Libreville|AF|-1|11.75|268
Gambia|GM|GMB|Banjul|AF|13.5|-15.5|11
Georgia|GE|GEO|Tbilisi|AS|42|43.5|70
Germany|DE|DEU|Berlin|EU|51|9|358
Ghana|GH|GHA|Accra|AF|8|-2|239
Greece|GR|GRC|Athens|EU|39|22|132
Grenada|GD|GRD|St. George's|NA|12.1|-61.7|0.3
Guatemala|GT|GTM|Guatemala City|NA|15.5|-90.25|109
Guinea|GN|GIN|Conakry|AF|11|-10|246
Guinea-Bissau|GW|GNB|Bissau|AF|12|-15|36
Guyana|GY|GUY|Georgetown|SA|5|-59|215
Haiti|HT|HTI|Port-au-Prince|NA|19|-72.4|28
Honduras|HN|HND|Tegucigalpa|NA|15|-86.5|112
Hungary|HU|HUN|Budapest|EU|47|20|93
Iceland|IS|ISL|Reykjavik|EU|65|-18|103
India|IN|IND|New Delhi|AS|20|77|3287
Indonesia|ID|IDN|Jakarta|AS|-5|120|1905
Iran|IR|IRN|Tehran|AS|32|53|1648
Iraq|IQ|IRQ|Baghdad|AS|33|44|438
Ireland|IE|IRL|Dublin|EU|53|-8|70
Israel|IL|ISR|Jerusalem|AS|31.5|34.75|22
Italy|IT|ITA|Rome|EU|42.8|12.8|301
Ivory Coast|CI|CIV|Yamoussoukro|AF|8|-5|322
Jamaica|JM|JAM|Kingston|NA|18.25|-77.5|11
Japan|JP|JPN|Tokyo|AS|36|138|378
Jordan|JO|JOR|Amman|AS|31|36|89
Kazakhstan|KZ|KAZ|Astana|AS|48|68|2725
Kenya|KE|KEN|Nairobi|AF|1|38|580
Kiribati|KI|KIR|South Tarawa|OC|1.4|173|0.8
Kosovo|XK|XKX|Pristina|EU|42.6|20.9|11
Kuwait|KW|KWT|Kuwait City|AS|29.5|45.75|18
Kyrgyzstan|KG|KGZ|Bishkek|AS|41|75|200
Laos|LA|LAO|Vientiane|AS|18|105|237
Latvia|LV|LVA|Riga|EU|57|25|65
Lebanon|LB|LBN|Beirut|AS|33.8|35.8|10
Lesotho|LS|LSO|Maseru|AF|-29.5|28.5|30
Liberia|LR|LBR|Monrovia|AF|6.5|-9.5|111
Libya|LY|LBY|Tripoli|AF|25|17|1760
Liechtenstein|LI|LIE|Vaduz|EU|47.2|9.5|0.2
Lithuania|LT|LTU|Vilnius|EU|56|24|65
Luxembourg|LU|LUX|Luxembourg|EU|49.75|6.2|2.6
Madagascar|MG|MDG|Antananarivo|AF|-20|47|587
Malawi|MW|MWI|Lilongwe|AF|-13.5|34|118
Malaysia|MY|MYS|Kuala Lumpur|AS|2.5|112.5|331
Maldives|MV|MDV|Malé|AS|3.25|73|0.3
Mali|ML|MLI|Bamako|AF|17|-4|1240
Malta|MT|MLT|Valletta|EU|35.9|14.4|0.3
Marshall Islands|MH|MHL|Majuro|OC|9|168|0.2
Mauritania|MR|MRT|Nouakchott|AF|20|-12|1031
Mauritius|MU|MUS|Port Louis|AF|-20.3|57.6|2
Mexico|MX|MEX|Mexico City|NA|23|-102|1964
Micronesia|FM|FSM|Palikir|OC|6.9|158.2|0.7
Moldova|MD|MDA|Chișinău|EU|47|29|34
Monaco|MC|MCO|Monaco|EU|43.7|7.4|0.002
Mongolia|MN|MNG|Ulaanbaatar|AS|46|105|1564
Montenegro|ME|MNE|Podgorica|EU|42.5|19.3|14
Morocco|MA|MAR|Rabat|AF|32|-5|447
Mozambique|MZ|MOZ|Maputo|AF|-18.25|35|801
Myanmar|MM|MMR|Naypyidaw|AS|22|98|677
Namibia|NA|NAM|Windhoek|AF|-22|17|825
Nauru|NR|NRU|Yaren|OC|-0.5|166.9|0.02
Nepal|NP|NPL|Kathmandu|AS|28|84|148
Netherlands|NL|NLD|Amsterdam|EU|52.5|5.75|42
New Zealand|NZ|NZL|Wellington|OC|-41|174|268
Nicaragua|NI|NIC|Managua|NA|13|-85|130
Niger|NE|NER|Niamey|AF|16|8|1267
Nigeria|NG|NGA|Abuja|AF|10|8|924
North Korea|KP|PRK|Pyongyang|AS|40|127|121
North Macedonia|MK|MKD|Skopje|EU|41.8|22|26
Norway|NO|NOR|Oslo|EU|62|10|386
Oman|OM|OMN|Muscat|AS|21|57|310
Pakistan|PK|PAK|Islamabad|AS|30|70|882
Palau|PW|PLW|Ngerulmud|OC|7.5|134.5|0.5
Palestine|PS|PSE|Ramallah|AS|31.9|35.2|6
Panama|PA|PAN|Panama City|NA|9|-80|76
Papua New Guinea|PG|PNG|Port Moresby|OC|-6|147|463
Paraguay|PY|PRY|Asunción|SA|-23|-58|407
Peru|PE|PER|Lima|SA|-10|-76|1285
Philippines|PH|PHL|Manila|AS|13|122|300
Poland|PL|POL|Warsaw|EU|52|20|313
Portugal|PT|PRT|Lisbon|EU|39.5|-8|92
Qatar|QA|QAT|Doha|AS|25.5|51.25|12
Republic of the Congo|CG|COG|Brazzaville|AF|-1|15|342
Romania|RO|ROU|Bucharest|EU|46|25|238
Russia|RU|RUS|Moscow|EU|60|100|17098
Rwanda|RW|RWA|Kigali|AF|-2|30|26
Saint Kitts and Nevis|KN|KNA|Basseterre|NA|17.3|-62.75|0.3
Saint Lucia|LC|LCA|Castries|NA|13.9|-61|0.6
Saint Vincent and the Grenadines|VC|VCT|Kingstown|NA|13.25|-61.2|0.4
Samoa|WS|WSM|Apia|OC|-13.6|-172.3|3
San Marino|SM|SMR|San Marino|EU|43.8|12.4|0.06
São Tomé and Príncipe|ST|STP|São Tomé|AF|1|7|1
Saudi Arabia|SA|SAU|Riyadh|AS|25|45|2150
Senegal|SN|SEN|Dakar|AF|14|-14|197
Serbia|RS|SRB|Belgrade|EU|44|21|88
Seychelles|SC|SYC|Victoria|AF|-4.6|55.7|0.5
Sierra Leone|SL|SLE|Freetown|AF|8.5|-11.5|72
Singapore|SG|SGP|Singapore|AS|1.4|103.8|0.7
Slovakia|SK|SVK|Bratislava|EU|48.7|19.5|49
Slovenia|SI|SVN|Ljubljana|EU|46.1|14.8|20
Solomon Islands|SB|SLB|Honiara|OC|-8|159|29
Somalia|SO|SOM|Mogadishu|AF|10|49|638
South Africa|ZA|ZAF|Pretoria|AF|-29|24|1221
South Korea|KR|KOR|Seoul|AS|37|127.5|100
South Sudan|SS|SSD|Juba|AF|7|30|620
Spain|ES|ESP|Madrid|EU|40|-4|506
Sri Lanka|LK|LKA|Colombo|AS|7|81|66
Sudan|SD|SDN|Khartoum|AF|15|30|1862
Suriname|SR|SUR|Paramaribo|SA|4|-56|164
Sweden|SE|SWE|Stockholm|EU|62|15|450
Switzerland|CH|CHE|Bern|EU|47|8|41
Syria|SY|SYR|Damascus|AS|35|38|185
Taiwan|TW|TWN|Taipei|AS|23.5|121|36
Tajikistan|TJ|TJK|Dushanbe|AS|39|71|143
Tanzania|TZ|TZA|Dodoma|AF|-6|35|945
Thailand|TH|THA|Bangkok|AS|15|100|513
Timor-Leste|TL|TLS|Dili|AS|-8.8|125.9|15
Togo|TG|TGO|Lomé|AF|8|1.2|57
Tonga|TO|TON|Nuku'alofa|OC|-20|-175|0.7
Trinidad and Tobago|TT|TTO|Port of Spain|NA|11|-61|5
Tunisia|TN|TUN|Tunis|AF|34|9|164
Turkey|TR|TUR|Ankara|AS|39|35|784
Turkmenistan|TM|TKM|Ashgabat|AS|40|60|488
Tuvalu|TV|TUV|Funafuti|OC|-8|178|0.03
Uganda|UG|UGA|Kampala|AF|1|32|242
Ukraine|UA|UKR|Kyiv|EU|49|32|604
United Arab Emirates|AE|ARE|Abu Dhabi|AS|24|54|84
United Kingdom|GB|GBR|London|EU|54|-2|243
United States|US|USA|Washington, D.C.|NA|38|-97|9372
Uruguay|UY|URY|Montevideo|SA|-33|-56|176
Uzbekistan|UZ|UZB|Tashkent|AS|41|64|447
Vanuatu|VU|VUT|Port Vila|OC|-16|167|12
Vatican City|VA|VAT|Vatican City|EU|41.9|12.45|0.0004
Venezuela|VE|VEN|Caracas|SA|8|-66|916
Vietnam|VN|VNM|Hanoi|AS|16|106|331
Yemen|YE|YEM|Sana'a|AS|15|48|528
Zambia|ZM|ZMB|Lusaka|AF|-15|30|753
Zimbabwe|ZW|ZWE|Harare|AF|-20|30|391"""
CONT = {"AF": "Africa", "AS": "Asia", "EU": "Europe", "NA": "North America", "SA": "South America", "OC": "Oceania"}
# other common names (English, German, Italian) so the backup list finds countries the way people type them
STATIC_ALIASES = {"US": "usa,america,united states of america,vereinigte staaten,stati uniti,amerika", "GB": "uk,britain,great britain,england,grossbritannien,vereinigtes konigreich,regno unito,gran bretagna",
                  "CZ": "czech republic,tschechien,cechia,repubblica ceca", "TR": "turkiye,turkei,turchia", "MM": "burma,birma", "CI": "cote divoire,elfenbeinkuste,costa davorio",
                  "CD": "democratic republic of the congo,congo kinshasa,demokratische republik kongo", "CG": "congo brazzaville,kongo", "KR": "korea,sudkorea,corea del sud",
                  "KP": "nordkorea,corea del nord", "SZ": "swaziland", "MK": "macedonia,nordmazedonien,macedonia del nord", "NL": "holland,niederlande,paesi bassi",
                  "DE": "deutschland,germania", "AT": "osterreich", "CH": "schweiz,svizzera,suisse", "FR": "frankreich,francia", "ES": "spanien,spagna", "IT": "italien,italia",
                  "GR": "griechenland,grecia", "EG": "agypten,egitto", "RU": "russland", "PL": "polen,polonia", "HU": "ungarn,ungheria", "SE": "schweden,svezia",
                  "NO": "norwegen,norvegia", "DK": "danemark,danimarca", "FI": "finnland,finlandia", "BE": "belgien,belgio", "PT": "portugal,portogallo", "IE": "irland,irlanda",
                  "JP": "giappone", "IN": "indien", "YE": "jemen", "SY": "syrien,siria", "IQ": "irak", "LB": "libanon,libano", "JO": "jordanien,giordania",
                  "SA": "saudi arabien,arabia saudita", "AE": "uae,vae,emirati arabi uniti,vereinigte arabische emirate", "UA": "ukraine,ucraina", "CN": "volksrepublik china,cina",
                  "IL": "israele", "IR": "persien", "TW": "formosa", "VA": "vatikan,vaticano", "BA": "bosnien,bosnia", "HR": "kroatien,croazia", "RS": "serbien", "SI": "slowenien,slovenia",
                  "SK": "slowakei,slovacchia", "RO": "rumanien,romania", "BG": "bulgarien,bulgaria", "LT": "litauen,lituania", "LV": "lettland,lettonia", "EE": "estland,estonia"}


# built-in populations in millions (about 2024): used whenever the live service has no number, so the Globe card always shows one
POP_FALLBACK = {k: int(float(v) * 1e6) for k, v in (x.split(":") for x in "AFG:42.2,ALB:2.8,DZA:46.2,AND:0.08,AGO:36.7,ATG:0.1,ARG:46.0,ARM:3.0,AUS:26.6,AUT:9.1,AZE:10.3,BHS:0.4,BHR:1.5,BGD:173,BRB:0.28,BLR:9.1,BEL:11.8,BLZ:0.41,BEN:14.1,BTN:0.78,BOL:12.4,BIH:3.2,BWA:2.4,BRA:212,BRN:0.45,BGR:6.4,BFA:23.0,BDI:13.2,KHM:17.0,CMR:28.6,CAN:40.1,CPV:0.52,CAF:5.7,TCD:18.3,CHL:19.7,CHN:1411,COL:52.9,COM:0.85,CRI:5.2,HRV:3.9,CUB:11.1,CYP:1.3,CZE:10.9,COD:105,DNK:5.9,DJI:1.1,DMA:0.07,DOM:11.3,ECU:18.1,EGY:114,SLV:6.3,GNQ:1.7,ERI:3.6,EST:1.4,SWZ:1.2,ETH:128,FJI:0.93,FIN:5.6,FRA:68.4,GAB:2.4,GMB:2.7,GEO:3.7,DEU:84.5,GHA:34.1,GRC:10.4,GRD:0.12,GTM:18.1,GIN:14.2,GNB:2.2,GUY:0.83,HTI:11.7,HND:10.6,HUN:9.6,ISL:0.39,IND:1450,IDN:281,IRN:89.2,IRQ:46.0,IRL:5.3,ISR:9.8,ITA:58.9,CIV:29.4,JAM:2.8,JPN:123.8,JOR:11.3,KAZ:20.0,KEN:55.1,KIR:0.13,XKX:1.8,KWT:4.3,KGZ:7.2,LAO:7.6,LVA:1.9,LBN:5.4,LSO:2.3,LBR:5.4,LBY:7.4,LIE:0.04,LTU:2.9,LUX:0.66,MDG:31.2,MWI:21.1,MYS:34.3,MDV:0.52,MLI:23.3,MLT:0.54,MHL:0.04,MRT:4.9,MUS:1.26,MEX:130.9,FSM:0.11,MDA:2.4,MCO:0.04,MNG:3.5,MNE:0.62,MAR:37.8,MOZ:33.9,MMR:54.5,NAM:3.0,NRU:0.012,NPL:30.9,NLD:17.9,NZL:5.3,NIC:7.0,NER:27.2,NGA:223.8,PRK:26.2,MKD:1.8,NOR:5.5,OMN:4.6,PAK:245,PLW:0.018,PSE:5.5,PAN:4.5,PNG:10.3,PRY:6.9,PER:34.4,PHL:117.3,POL:36.6,PRT:10.4,QAT:2.7,COG:6.1,ROU:19.1,RUS:144.2,RWA:14.3,KNA:0.05,LCA:0.18,VCT:0.1,WSM:0.22,SMR:0.034,STP:0.23,SAU:36.9,SEN:17.8,SRB:6.6,SYC:0.12,SLE:8.6,SGP:6.0,SVK:5.4,SVN:2.1,SLB:0.74,SOM:18.1,ZAF:60.4,KOR:51.7,SSD:11.1,ESP:48.4,LKA:22.0,SDN:48.1,SUR:0.62,SWE:10.5,CHE:8.9,SYR:23.2,TWN:23.4,TJK:10.1,TZA:67.4,THA:71.8,TLS:1.4,TGO:9.0,TON:0.1,TTO:1.5,TUN:12.2,TUR:85.8,TKM:6.5,TUV:0.011,UGA:48.6,UKR:37.0,ARE:10.1,GBR:68.3,USA:340.1,URY:3.4,UZB:36.0,VUT:0.33,VAT:0.0008,VEN:28.8,VNM:100.3,YEM:34.4,ZMB:20.6,ZWE:16.3".split(","))}


def _country(name, a2, a3, cap, cont, lat, lng, area, names, cap_ll=None, pop=0):
    n = {norm_name(x) for x in names if x} | {a2.lower(), a3.lower()}
    return {"name": name, "cca2": a2, "cca3": a3, "capital": cap, "continent": cont, "lat": lat, "lng": lng, "area": area, "cap_ll": cap_ll, "pop": pop or POP_FALLBACK.get(a3, 0), "_n": n - {""}}


def static_countries():
    out = []
    for row in STATIC_COUNTRIES.split("\n"):
        nm, a2, a3, cap, ct, la, lo, ar = row.split("|")
        out.append(_country(nm, a2, a3, cap, CONT[ct], float(la), float(lo), float(ar) * 1000, [nm] + STATIC_ALIASES.get(a2, "").split(",")))
    return out


def norm_name(s):
    s = unicodedata.normalize("NFKD", s or "")
    return re.sub(r"[^a-z0-9 ]+", "", "".join(ch for ch in s if not unicodedata.combining(ch)).lower()).strip()


def slim_country(c):
    return {k: c[k] for k in ("name", "cca2", "cca3", "capital", "continent", "lat", "lng", "area", "pop")}


def get_countries():
    """Countries with capital, continent and position. Live data (many language names) when the service answers, otherwise the built-in list."""
    with countries_lock:
        c = countries_cache
        if c["data"] and (c["live"] and time.time() - c["t"] < 7 * 86400 or not c["live"] and time.time() - c["t"] < 600):
            return c["data"]
        try:
            d = om_get("https://restcountries.com/v3.1/all?fields=name,cca2,cca3,capital,capitalInfo,continents,latlng,area,translations,altSpellings", 20)
            out = []
            for x in d:
                ll = x.get("latlng") or [0, 0]
                names = {x["name"].get("common", ""), x["name"].get("official", "")}
                names |= {t.get("common", "") for t in (x.get("translations") or {}).values()}
                names |= set(x.get("altSpellings") or [])
                capll = (x.get("capitalInfo") or {}).get("latlng")
                out.append(_country(x["name"].get("common", ""), x.get("cca2", ""), x.get("cca3", ""), (x.get("capital") or [""])[0],
                                    (x.get("continents") or [""])[0], ll[0], ll[1], x.get("area") or 0, names, capll))
            if len(out) > 150:
                try:  # population comes from a second, tiny request (the first one is already at the service's 10-field limit)
                    pops = {x.get("cca3"): x.get("population") or 0 for x in om_get("https://restcountries.com/v3.1/all?fields=cca3,population", 20)}
                    for x in out:
                        x["pop"] = pops.get(x["cca3"]) or x["pop"]
                except Exception as e:
                    print("populations failed:", e)
                c["data"], c["t"], c["live"] = out, time.time(), True
                return out
        except Exception as e:
            print("countries failed (using the built-in list):", e)
        if not c["data"] or c["live"]:
            c["data"], c["live"] = static_countries(), False
        c["t"] = time.time()
        return c["data"]


def nominatim(q):
    """One place lookup. OpenStreetMap asks for at most 1 request per second, a real User-Agent, and caching."""
    k = q.lower()
    c = nom_cache.get(k)
    if c and time.time() - c[0] < 30 * 86400:
        return c[1]
    with nom_lock:
        wait = 1.1 - (time.time() - nom_last[0])
        if wait > 0:
            time.sleep(wait)
        nom_last[0] = time.time()
        req = Request("https://nominatim.openstreetmap.org/search?format=jsonv2&addressdetails=1&limit=1&accept-language=en&q=" + quote(q),
                      headers={"User-Agent": "WorldDesk/1.0 (personal news reader)"})
        d = json.loads(urlopen(req, timeout=8).read())
    res = d[0] if d else None
    if len(nom_cache) > 2000:
        nom_cache.clear()
    nom_cache[k] = (time.time(), res)
    return res


def countries_api():
    return [slim_country(c) for c in get_countries()]


def capital_point(c):
    """The capital with its position, so the globe can always show it. Uses the live data, otherwise looks the city up once."""
    name = (c or {}).get("capital") or ""
    if not name:
        return None
    ll = c.get("cap_ll")
    if not ll:
        try:
            hit = nominatim("%s, %s" % (name, c.get("name", "")))
            if hit:
                ll = [float(hit["lat"]), float(hit["lon"])]
                c["cap_ll"] = ll
        except Exception as e:
            print("capital lookup failed:", e)
    return {"name": name, "lat": ll[0] if ll else None, "lng": ll[1] if ll else None}


def place_api(path):
    q = parse_qs(urlparse(path).query).get("q", [""])[0].strip()[:80]
    q = " ".join(dict.fromkeys(q.split()))  # "yemen yemen" -> "yemen"
    if len(q) < 2:
        return {"error": "Type a country or a city"}
    cs = get_countries()
    key = norm_name(q)
    if key:
        for c in cs:
            if key in c["_n"]:
                return {"kind": "country", "country": slim_country(c), "cap": capital_point(c)}  # instant: no outside lookup needed
    try:
        hit = nominatim(q)
    except Exception as e:
        print("place lookup failed:", e)
        return {"error": "Place search is unavailable right now"}
    if not hit:
        return {"error": "Nothing found for \u201c%s\u201d" % q}
    addr = hit.get("address") or {}
    cc = (addr.get("country_code") or "").upper()
    host = next((c for c in cs if c["cca2"] == cc), None)
    atype = hit.get("addresstype") or hit.get("type") or ""
    name = hit.get("name") or (hit.get("display_name") or q).split(",")[0]
    town = atype in ("city", "town", "village", "suburb", "hamlet", "municipality", "borough", "neighbourhood", "quarter", "city_district")
    if host and (atype == "country" or (not town and norm_name(name) in host["_n"])):
        return {"kind": "country", "country": slim_country(host), "cap": capital_point(host)}  # a country is never shown as a city
    lat, lng = float(hit["lat"]), float(hit["lon"])
    country = slim_country(host) if host else {"name": addr.get("country", ""), "cca2": cc, "cca3": "", "capital": "", "continent": "", "lat": lat, "lng": lng, "area": 0}
    return {"kind": "city", "city": {"name": name, "lat": lat, "lng": lng, "type": atype}, "country": country, "cap": capital_point(host) if host else None}


# ---------- Globe tab: Route Explorer (no live prices, no scraping: a built-in table of big airports plus simple travel-time maths) ----------
# code|city|country|cca2|lat|lng|tier (1 = intercontinental gateway, 2 = regional, 3 = small)|hub (1 = good place to change planes)
AIRPORTS_RAW = """FCO|Rome|Italy|IT|41.80|12.25|1|1
MXP|Milan|Italy|IT|45.63|8.72|1|0
VCE|Venice|Italy|IT|45.51|12.35|2|0
BLQ|Bologna|Italy|IT|44.53|11.29|2|0
VRN|Verona|Italy|IT|45.40|10.89|3|0
TRN|Turin|Italy|IT|45.20|7.65|3|0
NAP|Naples|Italy|IT|40.88|14.29|2|0
FLR|Florence|Italy|IT|43.81|11.20|3|0
TRS|Trieste|Italy|IT|45.83|13.47|3|0
MUC|Munich|Germany|DE|48.35|11.79|1|1
FRA|Frankfurt|Germany|DE|50.04|8.56|1|1
BER|Berlin|Germany|DE|52.37|13.50|1|0
STR|Stuttgart|Germany|DE|48.69|9.22|2|0
NUE|Nuremberg|Germany|DE|49.50|11.07|3|0
HAM|Hamburg|Germany|DE|53.63|9.99|2|0
DUS|Dusseldorf|Germany|DE|51.29|6.77|2|0
VIE|Vienna|Austria|AT|48.11|16.57|1|1
INN|Innsbruck|Austria|AT|47.26|11.34|3|0
SZG|Salzburg|Austria|AT|47.79|13.00|3|0
GRZ|Graz|Austria|AT|46.99|15.44|3|0
ZRH|Zurich|Switzerland|CH|47.46|8.55|1|1
GVA|Geneva|Switzerland|CH|46.24|6.11|2|0
CDG|Paris|France|FR|49.01|2.55|1|1
NCE|Nice|France|FR|43.66|7.21|2|0
LYS|Lyon|France|FR|45.73|5.08|2|0
AMS|Amsterdam|Netherlands|NL|52.31|4.76|1|1
BRU|Brussels|Belgium|BE|50.90|4.48|1|0
LHR|London|United Kingdom|GB|51.47|-0.45|1|1
MAN|Manchester|United Kingdom|GB|53.35|-2.27|2|0
DUB|Dublin|Ireland|IE|53.42|-6.27|1|0
MAD|Madrid|Spain|ES|40.47|-3.57|1|1
BCN|Barcelona|Spain|ES|41.30|2.08|1|0
LIS|Lisbon|Portugal|PT|38.77|-9.13|1|0
ATH|Athens|Greece|GR|37.94|23.94|1|0
IST|Istanbul|Turkey|TR|41.26|28.74|1|1
CPH|Copenhagen|Denmark|DK|55.62|12.65|1|0
ARN|Stockholm|Sweden|SE|59.65|17.92|1|0
OSL|Oslo|Norway|NO|60.19|11.10|1|0
HEL|Helsinki|Finland|FI|60.32|24.96|1|0
PRG|Prague|Czechia|CZ|50.10|14.26|1|0
WAW|Warsaw|Poland|PL|52.17|20.97|1|0
BUD|Budapest|Hungary|HU|47.44|19.26|1|0
ZAG|Zagreb|Croatia|HR|45.74|16.07|2|0
LJU|Ljubljana|Slovenia|SI|46.22|14.46|3|0
BEG|Belgrade|Serbia|RS|44.82|20.31|2|0
OTP|Bucharest|Romania|RO|44.57|26.08|2|0
SOF|Sofia|Bulgaria|BG|42.70|23.41|2|0
DXB|Dubai|United Arab Emirates|AE|25.25|55.36|1|1
AUH|Abu Dhabi|United Arab Emirates|AE|24.43|54.65|1|1
DOH|Doha|Qatar|QA|25.27|51.61|1|1
RUH|Riyadh|Saudi Arabia|SA|24.96|46.70|1|0
JED|Jeddah|Saudi Arabia|SA|21.68|39.16|1|0
CAI|Cairo|Egypt|EG|30.12|31.41|1|0
CMN|Casablanca|Morocco|MA|33.37|-7.59|1|0
ADD|Addis Ababa|Ethiopia|ET|8.98|38.80|1|1
NBO|Nairobi|Kenya|KE|-1.32|36.93|1|0
LOS|Lagos|Nigeria|NG|6.58|3.32|1|0
JNB|Johannesburg|South Africa|ZA|-26.14|28.25|1|0
CPT|Cape Town|South Africa|ZA|-33.97|18.60|1|0
DEL|Delhi|India|IN|28.56|77.10|1|0
BOM|Mumbai|India|IN|19.09|72.87|1|0
BLR|Bengaluru|India|IN|13.20|77.71|1|0
MAA|Chennai|India|IN|12.99|80.17|1|0
CCU|Kolkata|India|IN|22.65|88.45|2|0
BKK|Bangkok|Thailand|TH|13.69|100.75|1|0
SIN|Singapore|Singapore|SG|1.36|103.99|1|1
KUL|Kuala Lumpur|Malaysia|MY|2.75|101.71|1|0
CGK|Jakarta|Indonesia|ID|-6.13|106.66|1|0
MNL|Manila|Philippines|PH|14.51|121.02|1|0
SGN|Ho Chi Minh City|Vietnam|VN|10.82|106.65|1|0
HKG|Hong Kong|Hong Kong|HK|22.31|113.91|1|1
PEK|Beijing|China|CN|40.08|116.58|1|0
PVG|Shanghai|China|CN|31.14|121.81|1|0
CAN|Guangzhou|China|CN|23.39|113.30|1|0
TPE|Taipei|Taiwan|TW|25.08|121.23|1|0
ICN|Seoul|South Korea|KR|37.46|126.44|1|1
NRT|Tokyo|Japan|JP|35.77|140.39|1|0
HND|Tokyo|Japan|JP|35.55|139.78|1|0
KIX|Osaka|Japan|JP|34.43|135.24|1|0
SYD|Sydney|Australia|AU|-33.94|151.18|1|0
MEL|Melbourne|Australia|AU|-37.67|144.84|1|0
AKL|Auckland|New Zealand|NZ|-37.01|174.79|1|0
JFK|New York|United States|US|40.64|-73.78|1|0
BOS|Boston|United States|US|42.36|-71.01|1|0
IAD|Washington|United States|US|38.95|-77.46|1|0
ATL|Atlanta|United States|US|33.64|-84.43|1|0
MIA|Miami|United States|US|25.79|-80.29|1|0
ORD|Chicago|United States|US|41.98|-87.90|1|0
DFW|Dallas|United States|US|32.90|-97.04|1|0
LAX|Los Angeles|United States|US|33.94|-118.41|1|0
SFO|San Francisco|United States|US|37.62|-122.38|1|0
SEA|Seattle|United States|US|47.45|-122.31|1|0
YYZ|Toronto|Canada|CA|43.68|-79.63|1|0
YVR|Vancouver|Canada|CA|49.19|-123.18|1|0
MEX|Mexico City|Mexico|MX|19.44|-99.07|1|0
BOG|Bogota|Colombia|CO|4.70|-74.14|1|0
LIM|Lima|Peru|PE|-12.02|-77.11|1|0
GRU|Sao Paulo|Brazil|BR|-23.43|-46.47|1|0
EZE|Buenos Aires|Argentina|AR|-34.82|-58.54|1|0
SCL|Santiago|Chile|CL|-33.39|-70.79|1|0"""
AIRPORTS = []
for _row in AIRPORTS_RAW.split("\n"):
    _c, _city, _co, _a2, _la, _lo, _t, _h = _row.split("|")
    AIRPORTS.append({"code": _c, "city": _city, "country": _co, "cca2": _a2, "lat": float(_la), "lng": float(_lo), "tier": int(_t), "hub": _h == "1"})
AIRPORT_BY = {a["code"]: a for a in AIRPORTS}

# airline / rail / bus sites per hub or country (home pages only: no deep links that could break)
AIRLINE_SITE = {"MUC": ("Lufthansa", "https://www.lufthansa.com"), "FRA": ("Lufthansa", "https://www.lufthansa.com"), "VIE": ("Austrian", "https://www.austrian.com"),
                "FCO": ("ITA Airways", "https://www.ita-airways.com"), "MXP": ("ITA Airways", "https://www.ita-airways.com"), "IST": ("Turkish Airlines", "https://www.turkishairlines.com"),
                "DXB": ("Emirates", "https://www.emirates.com"), "DOH": ("Qatar Airways", "https://www.qatarairways.com"), "AUH": ("Etihad", "https://www.etihad.com"),
                "AMS": ("KLM", "https://www.klm.com"), "CDG": ("Air France", "https://www.airfrance.com"), "LHR": ("British Airways", "https://www.britishairways.com"),
                "ZRH": ("SWISS", "https://www.swiss.com"), "MAD": ("Iberia", "https://www.iberia.com"), "SIN": ("Singapore Airlines", "https://www.singaporeair.com"),
                "HKG": ("Cathay Pacific", "https://www.cathaypacific.com"), "ICN": ("Korean Air", "https://www.koreanair.com"), "ADD": ("Ethiopian", "https://www.ethiopianairlines.com")}
RAIL_SITE = {"AT": ("OBB", "https://www.oebb.at"), "DE": ("Deutsche Bahn", "https://www.bahn.com"), "IT": ("Trenitalia", "https://www.trenitalia.com"), "CH": ("SBB", "https://www.sbb.ch"),
             "FR": ("SNCF Connect", "https://www.sncf-connect.com"), "ES": ("Renfe", "https://www.renfe.com"), "CZ": ("Ceske drahy", "https://www.cd.cz"), "NL": ("NS", "https://www.ns.nl"),
             "BE": ("SNCB", "https://www.belgiantrain.be"), "GB": ("National Rail", "https://www.nationalrail.co.uk"), "PL": ("PKP Intercity", "https://www.intercity.pl"),
             "HU": ("MAV", "https://www.mavcsoport.hu"), "SI": ("Slovenske zeleznice", "https://potniski.sz.si"), "HR": ("HZPP", "https://www.hzpp.hr")}
RAIL_WORLD = {"JP", "CN", "KR", "TW"}  # countries where fast trains are the normal way to cover long distances
EUROPE_RAIL_ZONE = {"Europe"}

# zones many airlines avoid right now: (name, lat min, lat max, lng min, lng max). Edit this list when the world changes.
CONFLICT_ZONES = [("Ukraine / Russia airspace", 44.0, 62.0, 22.0, 60.0), ("Iran / Iraq / Syria airspace", 24.0, 38.0, 35.0, 63.5)]
# corridors around them: (label, lat, lng, country, cca2). Indicative only: airlines pick their own exact paths.
SOUTH_SILK = [("Tbilisi corridor", 41.7, 44.8, "Georgia", "GE"), ("Baku corridor", 40.4, 49.9, "Azerbaijan", "AZ"), ("Tashkent corridor", 41.3, 69.3, "Uzbekistan", "UZ"),
              ("Almaty corridor", 43.3, 76.9, "Kazakhstan", "KZ")]
GULF_SOUTH = [("Cairo corridor", 30.0, 31.0, "Egypt", "EG"), ("Red Sea corridor", 26.0, 37.0, "Saudi Arabia", "SA")]


def hav(a, b, c, d):
    """Great-circle distance in km between (lat a, lng b) and (lat c, lng d)."""
    from math import radians, sin, cos, asin, sqrt
    p1, p2 = radians(a), radians(c)
    h = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(d - b) / 2) ** 2
    return 12742 * asin(min(1.0, sqrt(h)))


def gc_points(a, b, n):
    """n+1 points along the great circle between two {lat,lng} points."""
    from math import radians, degrees, sin, cos, atan2, sqrt, asin
    la1, lo1, la2, lo2 = radians(a["lat"]), radians(a["lng"]), radians(b["lat"]), radians(b["lng"])
    d = 2 * asin(min(1.0, sqrt(sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2)))
    out = []
    for i in range(n + 1):
        if d == 0:
            out.append((a["lat"], a["lng"]))
            continue
        f = i / n
        A, B = sin((1 - f) * d) / sin(d), sin(f * d) / sin(d)
        x = A * cos(la1) * cos(lo1) + B * cos(la2) * cos(lo2)
        y = A * cos(la1) * sin(lo1) + B * cos(la2) * sin(lo2)
        z = A * sin(la1) + B * sin(la2)
        out.append((degrees(atan2(z, sqrt(x * x + y * y))), degrees(atan2(y, x))))
    return out


def crossed_zone(a, b):
    """Name of the first conflict zone the straight flight path crosses, or None."""
    for la, lo in gc_points(a, b, 40):
        for z in CONFLICT_ZONES:
            if z[1] <= la <= z[2] and z[3] <= lo <= z[4]:
                return z[0]
    return None


def ground_kind(a, b, km, solo):
    """How you would cover this distance on the ground: ('rail'|'bus'|'car', minutes), or None when it is not a sensible overland trip."""
    if a.get("continent") != b.get("continent") or km > 2600 or not a.get("continent"):
        return None
    road = km * 1.3
    rail_ok = a.get("continent") == "Europe" or (a.get("cca2") in RAIL_WORLD and b.get("cca2") in RAIL_WORLD)
    if rail_ok:
        return ("rail", int(road / 100 * 60 + 25))
    if not solo and km <= 900:
        return ("car", int(road / 85 * 60))
    return ("bus", int(road / 65 * 60 + 25))


def ground_alt(a, b, km, solo):
    """Rail first, otherwise bus (in Europe the express bus is always a real option)."""
    if a.get("continent") != b.get("continent") or km > 2600 or not a.get("continent"):
        return None
    k = ground_kind(a, b, km, solo)
    if k and k[0] == "rail":
        return k
    road = km * 1.3
    return ("bus", int(road / 65 * 60 + 25))


def near_airports(p, maxkm=450, limit=5):
    """Airports around a point, best first: bigger airports win over a slightly closer small one."""
    c = [(hav(p["lat"], p["lng"], a["lat"], a["lng"]), a) for a in AIRPORTS]
    c = [(d, a) for d, a in c if d <= maxkm and a["tier"] <= 2]  # tiny airports (tier 3) have no useful long-distance flights: reach the big one by train or bus instead
    c.sort(key=lambda x: x[0] + (x[1]["tier"] - 1) * 120)
    return c[:limit]


def mk_stop(p):
    return {"name": p["name"], "lat": p["lat"], "lng": p["lng"], "country": p.get("country", ""), "cca2": p.get("cca2", "")}


def ap_stop(a):
    return {"name": "%s Airport (%s)" % (a["city"], a["code"]), "code": a["code"], "lat": a["lat"], "lng": a["lng"], "country": a["country"], "cca2": a["cca2"]}


def ground_leg(a, b, mode, mins, km):
    return {"mode": mode, "from": a, "to": b, "km": int(km * 1.3), "mins": mins}


def flight_mins(km):
    return int(km / 830 * 60 + 30)


def air_leg(a, b, avoid):
    """One flight; with avoid=True a leg that crosses a conflict zone is bent through a corridor around it."""
    leg = {"mode": "air", "from": a, "to": b}
    pts = [a, b]
    zone = crossed_zone(a, b)
    if zone:
        leg["zone"] = zone
    if zone and avoid:
        chain = SOUTH_SILK if max(a["lng"], b["lng"]) >= 62 else GULF_SOUTH
        lo, hi = sorted((a["lng"], b["lng"]))
        wps = [w for w in chain if lo < w[2] < hi]
        if a["lng"] > b["lng"]:
            wps.reverse()
        if wps:
            via = [{"name": w[0], "lat": w[1], "lng": w[2], "country": w[3], "cca2": w[4]} for w in wps]
            pts = [a] + via + [b]
            leg["via"] = via
            leg["detour"] = True
    km = sum(hav(pts[i]["lat"], pts[i]["lng"], pts[i + 1]["lat"], pts[i + 1]["lng"]) for i in range(len(pts) - 1))
    leg["km"] = int(km)
    leg["mins"] = flight_mins(km)
    leg["path"] = [[p["lat"], p["lng"]] for p in pts]
    return leg


def air_plan(o, d, avoid, via=None):
    """Legs between two airports: direct between two big gateways, otherwise through a connecting hub. Returns (legs, minutes) or None."""
    A, B = ap_stop(o), ap_stop(d)
    if via is None and o["tier"] == 1 and d["tier"] == 1:
        l = air_leg(A, B, avoid)
        return [l], l["mins"], False
    if via is None:  # small airport: best hub in between
        best = None
        for h in AIRPORTS:
            if not h["hub"] or h["code"] in (o["code"], d["code"]):
                continue
            r = air_plan(o, d, avoid, via=h)
            if r and (not best or r[1] < best[1]):
                best = r
        return best
    H = ap_stop(via)
    direct = hav(o["lat"], o["lng"], d["lat"], d["lng"])
    around = hav(o["lat"], o["lng"], via["lat"], via["lng"]) + hav(via["lat"], via["lng"], d["lat"], d["lng"])
    if hav(o["lat"], o["lng"], via["lat"], via["lng"]) < 500 or hav(via["lat"], via["lng"], d["lat"], d["lng"]) < 500:
        return None  # changing planes 300 km from where you started is no real connection
    if around > max(direct * 1.7, direct + 900):  # a hub far off the way is no real option
        return None
    l1, l2 = air_leg(A, H, avoid), air_leg(H, B, avoid)
    return [l1, l2], l1["mins"] + l2["mins"] + 120, True


def best_air(a, b, avoid, force_hub=False, skip_hubs=()):
    """The quickest door-to-door air plan between two places: feeder to an airport, flights, feeder from an airport."""
    best = None
    for do, ao in near_airports(a):
        for dd, ad in near_airports(b):
            if ao["code"] == ad["code"]:
                continue
            if force_hub:
                plan = None
                for h in AIRPORTS:
                    if not h["hub"] or h["code"] in (ao["code"], ad["code"]) or h["code"] in skip_hubs:
                        continue
                    r = air_plan(ao, ad, avoid, via=h)
                    if r and (not plan or r[1] < plan[1]):
                        plan = r
            else:
                plan = air_plan(ao, ad, avoid)
            if not plan:
                continue
            legs, mins, hubbed = plan
            pre, post = [], []
            total = mins + 120 + 45  # check-in and security before, baggage and exit after
            if do > 25:
                gk = ground_alt(a, dict(ap_stop(ao), continent=a.get("continent")), do, False) or ("bus", int(do * 1.3 / 65 * 60 + 25))
                pre = [ground_leg(a, ap_stop(ao), gk[0], gk[1], do)]
                total += gk[1]
            if dd > 25:
                gk = ground_alt(dict(ap_stop(ad), continent=b.get("continent")), b, dd, False) or ("bus", int(dd * 1.3 / 65 * 60 + 25))
                post = [ground_leg(ap_stop(ad), b, gk[0], gk[1], dd)]
                total += gk[1]
            if best is None or total < best[0]:
                best = (total, pre + legs + post, hubbed and legs[0]["to"].get("code"))
    return best


def plan_segment(a, b, solo, avoid):
    """All sensible ways to get from stop a to stop b: {'fast':..., 'hub':..., 'ground':...}, each a (minutes, legs) pair."""
    km = hav(a["lat"], a["lng"], b["lat"], b["lng"])
    out = {}
    g = ground_alt(a, b, km, solo)
    gk = ground_kind(a, b, km, solo)
    if gk:
        out["fast_ground"] = (gk[1], [ground_leg(mk_stop(a), mk_stop(b), gk[0], gk[1], km)])
    if g:
        out["ground"] = (g[1], [ground_leg(mk_stop(a), mk_stop(b), g[0], g[1], km)])
    if km >= 700:  # shorter trips are not worth a flight
        fast = best_air(a, b, avoid)
        if fast:
            out["fast_air"] = (fast[0], fast[1])
            hub = best_air(a, b, avoid, force_hub=True, skip_hubs=(fast[2],) if fast[2] else ()) if km >= 1500 else None
            if hub:
                out["hub"] = (hub[0], hub[1])
    return out


def describe(legs):
    """Plain-English steps: 'Start from Innsbruck, take a bus to Munich Airport (MUC), then fly to Delhi (DEL).'"""
    words = {"rail": "take a train", "bus": "take a bus", "car": "drive", "air": "fly"}
    steps = []
    for i, l in enumerate(legs):
        dest = l["to"]["name"]
        if l["mode"] == "air":
            via = l.get("via")
            extra = (" (flying around the conflict zone via the %s)" % " and ".join(v["name"] for v in via)) if via else ""
            steps.append(("fly to %s%s" % (dest, extra)))
        else:
            steps.append("%s to %s" % (words[l["mode"]], dest))
    s = "Start from %s, " % legs[0]["from"]["name"]
    s += steps[0]
    for st in steps[1:]:
        s += ", then " + st
    return s + "."


def add_links(leg, solo):
    """Direct links to the official or well-known booking sites for this leg (no prices, no scraping)."""
    a, b, m = leg["from"], leg["to"], leg["mode"]
    links = []
    if m == "air":
        o, d = a.get("code"), b.get("code")
        links.append({"label": "Google Flights", "url": "https://www.google.com/travel/flights?q=" + quote("Flights from %s to %s" % (o or a["name"], d or b["name"]))})
        if o and d:
            links.append({"label": "Skyscanner", "url": "https://www.skyscanner.net/transport/flights/%s/%s/" % (o.lower(), d.lower())})
            links.append({"label": "Kayak", "url": "https://www.kayak.com/flights/%s-%s" % (o, d)})
            links.append({"label": "Momondo", "url": "https://www.momondo.com/flight-search/%s-%s" % (o, d)})
        for code in (o, d):
            if code in AIRLINE_SITE and AIRLINE_SITE[code][0] not in [x["label"] for x in links]:
                links.append({"label": AIRLINE_SITE[code][0], "url": AIRLINE_SITE[code][1]})
    elif m == "rail":
        for cc in (a.get("cca2"), b.get("cca2")):
            if cc in RAIL_SITE and RAIL_SITE[cc][0] not in [x["label"] for x in links]:
                links.append({"label": RAIL_SITE[cc][0], "url": RAIL_SITE[cc][1]})
        links.append({"label": "Trainline", "url": "https://www.thetrainline.com"})
        links.append({"label": "Omio", "url": "https://www.omio.com"})
    elif m == "bus":
        links.append({"label": "FlixBus", "url": "https://global.flixbus.com"})
        links.append({"label": "RegioJet", "url": "https://www.regiojet.com"})
        links.append({"label": "Omio", "url": "https://www.omio.com"})
    elif m == "car":
        links.append({"label": "Google Maps", "url": "https://www.google.com/maps/dir/?api=1&travelmode=driving&origin=%s&destination=%s" % (quote(a["name"]), quote(b["name"]))})
    if m in ("rail", "bus"):
        links.append({"label": "Rome2rio", "url": "https://www.rome2rio.com/map/%s/%s" % (quote(a["name"].split(" Airport")[0]), quote(b["name"].split(" Airport")[0]))})
    leg["links"] = links


def finish_option(oid, title, tag, legs, solo):
    for l in legs:
        add_links(l, solo)
    mins = sum(l["mins"] for l in legs)
    for i, l in enumerate(legs):  # airport time: check-in and security before a flight, baggage after, and a 2 hour change between two flights
        if l["mode"] == "air":
            if i > 0 and legs[i - 1]["mode"] == "air":
                mins += 120
            else:
                mins += 120
            if i == len(legs) - 1 or legs[i + 1]["mode"] != "air":
                mins += 45
    transfers = max(0, len(legs) - 1)
    countries, seen = [], set()

    def add(name, cc, role):
        if name and name not in seen:
            seen.add(name)
            countries.append({"name": name, "cca2": cc, "role": role})
    for i, l in enumerate(legs):
        add(l["from"].get("country"), l["from"].get("cca2"), "origin" if i == 0 else "transit")
        for v in l.get("via") or []:
            add(v["country"], v["cca2"], "airspace")
        add(l["to"].get("country"), l["to"].get("cca2"), "destination" if i == len(legs) - 1 else "transit")
    last = legs[-1]["to"]
    for c in countries:  # the very last country is the destination even when an earlier leg passed through it
        c["role"] = "destination" if c["name"] == last.get("country") else c["role"]
    zone = next((l["zone"] for l in legs if l.get("zone") and not l.get("detour")), None)
    return {"id": oid, "title": title, "tag": tag, "summary": describe(legs), "legs": legs, "mins": mins, "km": sum(l["km"] for l in legs),
            "transfers": transfers, "countries": countries, "warning": ("Crosses " + zone) if zone else "",
            "detour": any(l.get("detour") for l in legs)}


def route_options(stops, solo, avoid):
    """Build the option cards for a trip of one or more segments."""
    segs = [plan_segment(stops[i], stops[i + 1], solo, avoid) for i in range(len(stops) - 1)]
    if any(not s for s in segs):
        return []

    def pick(order):
        legs, mins = [], 0
        for s in segs:
            k = next((x for x in order if x in s), None)
            if not k:
                return None
            legs += s[k][1]
            mins += s[k][0]
        return mins, legs
    opts = []
    f = [pick(("fast_ground", "fast_air", "ground"))]
    air_fast = pick(("fast_air", "fast_ground", "ground"))
    cands = [x for x in (f[0], air_fast) if x]
    fastest = min(cands, key=lambda x: x[0]) if cands else None
    seen_keys = set()

    def sig(legs):
        return "|".join("%s:%s>%s" % (l["mode"], l["from"].get("code") or l["from"]["name"], l["to"].get("code") or l["to"]["name"]) for l in legs)
    if fastest:
        seen_keys.add(sig(fastest[1]))
        opts.append(finish_option("fast", "Fastest", "Quickest overall", fastest[1], solo))
    hub = pick(("hub", "fast_ground", "fast_air", "ground"))
    if hub and sig(hub[1]) not in seen_keys:
        seen_keys.add(sig(hub[1]))
        opts.append(finish_option("hub", "Connecting / Budget hub", "Via a big hub, usually the cheaper kind of ticket", hub[1], solo))
    gr = pick(("ground",))
    if gr and sig(gr[1]) not in seen_keys:
        seen_keys.add(sig(gr[1]))
        opts.append(finish_option("ground", "Rail / Bus alternative", "No flights", gr[1], solo))
    if not avoid:  # the way around a conflict zone, shown as its own card
        bent = [plan_segment(stops[i], stops[i + 1], solo, True) for i in range(len(stops) - 1)]
        dt = None
        legs, mins, ok = [], 0, True
        for s in bent:
            k = next((x for x in ("fast_air", "hub") if x in s), None)
            if not k:
                ok = False
                break
            legs += s[k][1]
            mins += s[k][0]
        if ok and any(l.get("detour") for l in legs) and sig(legs) + "d" not in seen_keys:
            opts.append(finish_option("detour", "Airspace detour", "Flies around the conflict zone", legs, solo))
    return opts


def split_route(q):
    parts = re.split(r"\s*(?:->|\u2192|\u2794|=>|>|\u2013|\u2014)\s*|\s+to\s+|\s+nach\s+|\s+a\s+(?=[A-Z])", q.strip())
    return [p.strip(" ,") for p in parts if p.strip(" ,")][:6]


COORD_RX = re.compile(r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*[,;/ ]\s*(-?\d{1,3}(?:\.\d+)?)\s*$")


def nominatim_reverse(lat, lng):
    """What is at these coordinates? Same 1 request per second rule and cache as the place search."""
    k = "rev:%.2f,%.2f" % (lat, lng)
    c = nom_cache.get(k)
    if c and time.time() - c[0] < 30 * 86400:
        return c[1]
    with nom_lock:
        wait = 1.1 - (time.time() - nom_last[0])
        if wait > 0:
            time.sleep(wait)
        nom_last[0] = time.time()
        req = Request("https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=10&accept-language=en&lat=%s&lon=%s" % (lat, lng),
                      headers={"User-Agent": "WorldDesk/1.0 (personal news reader)"})
        d = json.loads(urlopen(req, timeout=8).read())
    if len(nom_cache) > 2000:
        nom_cache.clear()
    nom_cache[k] = (time.time(), d)
    return d


def stop_from_coords(lat, lng):
    """A start or destination given as coordinates: find the nearest place name and which country it is in."""
    cs = get_countries()
    name, host = "%.3f, %.3f" % (lat, lng), None
    try:
        d = nominatim_reverse(lat, lng) or {}
        addr = d.get("address") or {}
        host = next((c for c in cs if c["cca2"] == (addr.get("country_code") or "").upper()), None)
        nm = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("municipality") or addr.get("county") or d.get("name")
        if nm:
            name = nm
    except Exception as e:
        print("reverse lookup failed:", e)
    if not host:  # no answer: take the country whose middle is nearest
        host = min(cs, key=lambda c: hav(lat, lng, c["lat"], c["lng"]))
    return {"name": name, "lat": lat, "lng": lng, "country": host["name"], "cca2": host["cca2"], "cca3": host["cca3"], "continent": host["continent"]}


def route_api(path):
    qs = parse_qs(urlparse(path).query)
    q = qs.get("q", [""])[0].strip()[:200]
    solo = qs.get("solo", ["0"])[0] == "1"
    avoid = qs.get("avoid", ["0"])[0] == "1"
    raw = qs.get("stops", [""])[0]
    names = [n.strip()[:80] for n in raw.split("|") if n.strip()][:6] if raw else split_route(q)
    if len(names) < 2:
        return {"error": "Fill in a start and a destination"}
    stops = []
    for n in names:
        cm = COORD_RX.match(n)
        if cm:
            la, lo = float(cm.group(1)), float(cm.group(2))
            if abs(la) > 90 or abs(lo) > 180:
                return {"error": "\u201c%s\u201d are not valid coordinates (latitude first, then longitude)" % n}
            stops.append(stop_from_coords(la, lo))
            continue
        r = place_api("/x?q=" + quote(n))
        if not r or r.get("error"):
            return {"error": "Could not find \u201c%s\u201d" % n}
        c = r.get("country") or {}
        if r["kind"] == "city":
            c0 = r["city"]
            stops.append({"name": c0["name"], "lat": c0["lat"], "lng": c0["lng"], "country": c.get("name", ""), "cca2": c.get("cca2", ""), "cca3": c.get("cca3", ""), "continent": c.get("continent", "")})
        else:
            cap = r.get("cap") or {}
            has = cap.get("lat") is not None
            stops.append({"name": cap["name"] if has else c["name"], "lat": cap["lat"] if has else c["lat"], "lng": cap["lng"] if has else c["lng"],
                          "country": c["name"], "cca2": c.get("cca2", ""), "cca3": c.get("cca3", ""), "continent": c.get("continent", "")})
    for i in range(len(stops) - 1):
        if hav(stops[i]["lat"], stops[i]["lng"], stops[i + 1]["lat"], stops[i + 1]["lng"]) < 15:
            return {"error": "%s and %s are the same place" % (stops[i]["name"], stops[i + 1]["name"])}
    opts = route_options(stops, solo, avoid)
    if not opts:
        return {"error": "No sensible route found between those places"}
    return {"stops": stops, "options": opts, "solo": solo, "avoid": avoid}


# ---------- how many laps does this race have? (same circuit in the last two seasons) ----------
f1_laps_cache = {}


def f1_total_laps(kind):
    """Scheduled laps of this weekend's race or sprint, taken from the winner's lap count at the same circuit in the last two seasons
    (the larger number counts, in case a race was cut short). None for a new circuit."""
    try:
        now = time.time()
        r = next((r for r in f1_sched["races"] if f1_epoch(r["date"], r.get("time")) + 3 * 3600 >= now), None)
        if not r:
            return None
        cid, season = r["Circuit"]["circuitId"], int(r["season"])
        c = f1_laps_cache.get((cid, kind))
        if c and now - c[0] < (7 * 86400 if c[1] else 600):
            return c[1]
        best = 0
        for y in (season - 1, season - 2):
            try:
                if kind == "Race":
                    rows = om_get("https://api.jolpi.ca/ergast/f1/%d/circuits/%s/results/1.json" % (y, cid))["MRData"]["RaceTable"]["Races"]
                    best = max([best] + [int(x["Results"][0]["laps"]) for x in rows])
                else:
                    rows = om_get("https://api.jolpi.ca/ergast/f1/%d/circuits/%s/sprint/1.json" % (y, cid))["MRData"]["RaceTable"]["Races"]
                    best = max([best] + [int(x["SprintResults"][0]["laps"]) for x in rows])
            except Exception:
                continue
        f1_laps_cache[(cid, kind)] = (now, best or None)
        return best or None
    except Exception:
        return None


# ---------- translating articles (titles, summaries, popup text) into the chosen language ----------
TR_LANGS = {"en", "de", "it", "fr", "es", "pt", "nl", "pl", "tr", "ru", "uk", "ar", "zh-CN", "ja", "ko", "hi"}
tr_cache, tr_sem = {}, threading.Semaphore(2)


def gtx(text, to):
    """One call to Google's free translate endpoint (no key). The source language is detected automatically."""
    d = om_get("https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=%s&dt=t&q=%s" % (to, quote(text)), 10)
    return "".join(seg[0] for seg in d[0] if seg and seg[0])


def translate_batch(texts, to):
    """Translate a list of short texts. Several are sent in one request (one per line) to save calls; results are remembered.
    A text that could not be translated comes back as None, so the page simply keeps the original."""
    out = [None] * len(texts)
    if to not in TR_LANGS:
        return out
    todo = []
    for i, t in enumerate(texts):
        t = re.sub(r"\s+", " ", (t or "")).strip()
        if not t:
            out[i] = ""
            continue
        c = tr_cache.get((to, t))
        if c is not None:
            out[i] = c
        else:
            todo.append((i, t[:600]))
    groups, cur, size = [], [], 0
    for i, t in todo:
        if cur and (size + len(t) > 1400 or len(cur) >= 20):
            groups.append(cur)
            cur, size = [], 0
        cur.append((i, t))
        size += len(t) + 1
    if cur:
        groups.append(cur)
    with tr_sem:
        for g in groups:
            parts = [t for _, t in g]
            try:
                res = gtx("\n".join(parts), to).split("\n")
                if len(res) != len(parts):
                    raise ValueError("lines got merged")
            except Exception:
                res = []
                for p in parts:  # fall back to one request per text
                    try:
                        res.append(gtx(p, to))
                    except Exception:
                        res.append(None)
            for (i, t), r in zip(g, res):
                if r and r.strip():
                    out[i] = r.strip()
                    if len(tr_cache) > 20000:
                        tr_cache.clear()
                    tr_cache[(to, t)] = out[i]
            time.sleep(0.15)
    return out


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
<link rel="manifest" href="/manifest.webmanifest"><link rel="icon" type="image/png" href="/icon-192.png"><link rel="apple-touch-icon" href="/icon-180.png"><meta name="theme-color" content="#b3121b">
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
#reader{overscroll-behavior:contain;touch-action:pan-y pinch-zoom;animation:fadein .18s}.rd{animation:sheet .22s ease-out}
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
#google_translate_element{position:absolute;left:-9999px;top:0;width:1px;height:1px;overflow:hidden}
.goog-te-banner-frame,.goog-te-banner-frame.skiptranslate,body>.skiptranslate,#goog-gt-tt,.goog-tooltip{display:none!important}
body{top:0!important;position:static!important}.goog-text-highlight{background:none!important;box-shadow:none!important}
#langbtn.on{background:var(--ac);color:#fff;border-color:var(--ac)}
#lang{display:none;position:fixed;inset:0;z-index:45}#lang.show{display:block}.lang-bg{position:absolute;inset:0;background:rgba(0,0,0,.45)}
.lang-box{position:absolute;left:50%;bottom:0;transform:translateX(-50%);width:min(520px,100%);max-height:78vh;max-height:78dvh;overflow-y:auto;overscroll-behavior:contain;background:var(--card);color:var(--tx);border-radius:18px 18px 0 0;padding:10px 16px 34px;animation:langsheet .22s ease-out}
@keyframes langsheet{from{transform:translate(-50%,36px);opacity:0}to{transform:translate(-50%,0);opacity:1}}
.lang-top{touch-action:none;padding-bottom:4px}
.flagrow{display:flex;align-items:center;gap:12px;margin:0 0 10px;font:700 20px Georgia,serif}.flag{width:64px;height:auto;border:1px solid var(--bd);border-radius:4px}
.lrow{display:flex;justify-content:space-between;align-items:center;width:100%;text-align:left;border:0;border-top:1px solid var(--bd);background:none;color:var(--tx);padding:14px 4px;font:17px system-ui;cursor:pointer}.lrow.on{color:var(--ac);font-weight:700}
#globebox{display:none;margin:4px 0 22px}#globe{width:100%;height:min(60vh,520px);background:radial-gradient(circle at 50% 40%,#16233b,#070b14);border-radius:12px;overflow:hidden;touch-action:none}
#gcard{margin-top:12px}#gcard .tbl th{width:34%}
.rin{flex:1;min-width:0}.rtleg b{cursor:pointer}.rtopt{border:1px solid var(--bd);background:var(--card);border-radius:12px;padding:8px 12px;margin:6px 0;cursor:pointer}.rtopt.on{border-color:var(--ac);box-shadow:0 0 0 1px var(--ac)}
.rtopt h3{margin:0 0 2px;font:700 16px Georgia,serif;display:flex;justify-content:space-between;gap:8px}.rtstat{font-size:13px;color:var(--mut)}.rtwarn{color:var(--neg);font-size:13px;margin-top:4px}
.rtsum{background:var(--card);border-left:4px solid var(--ac);padding:10px 12px;margin:12px 0;font-size:15px;border-radius:0 8px 8px 0}.rtleg{border-top:1px solid var(--bd);padding:8px 0;font-size:14px}.rtleg a{margin-right:12px;display:inline-block;padding:3px 0}
#globebox.rt #globe{height:min(40vh,340px)}#globebox.rt~#h-top{display:none}
.tl{width:20px;height:20px;object-fit:contain;vertical-align:middle;margin:0 6px}.tlb,.rd img.tlb{width:64px;height:64px;max-height:none;object-fit:contain;margin:0 0 2px;display:block}
.mh{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;align-items:center;text-align:center;margin:10px 0 6px}.mt{display:flex;flex-direction:column;align-items:center;gap:4px}
.mn{font-weight:700;font-size:15px;line-height:1.2}.msc{font:700 36px/1.1 Georgia,serif}.ms{font-size:13px;color:var(--mut)}
.sc2{display:grid;grid-template-columns:1fr auto 1fr;gap:6px 12px;font-size:14px;margin:10px 0 4px}.sc2 .r{text-align:right}
.mm{color:var(--mut);font-size:12px}.kwrap{border-bottom:1px solid var(--bd)}
.kev{display:flex;align-items:center;gap:10px;padding:9px 2px;cursor:pointer}.kev .mm{min-width:46px}.kev .kn{flex:1;font-size:15px}.kev .ki{font-size:18px}
.kev.away{flex-direction:row-reverse;text-align:right}.ktx{font-size:14px;color:var(--mut);line-height:1.5;padding:2px 8px 12px}
#bnav,#sheet{display:none}
@media(max-width:860px){
 #navbar,.mast.mini{display:none}
 .bar.hs{flex-wrap:wrap;overflow-x:visible;margin-right:0;padding-right:0}
 main{padding-bottom:96px}#toast{bottom:84px}
 #bnav{display:flex;position:fixed;left:0;right:0;bottom:0;z-index:30;background:var(--card);border-top:1px solid var(--bd);padding:4px 2px 6px}
 #bnav button{flex:1;min-width:0;border:0;background:none;color:var(--mut);font:600 11px system-ui;display:flex;flex-direction:column;align-items:center;gap:1px;padding:5px 0;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 #bnav .ic{font-size:21px;line-height:1.1}#bnav button.on{color:var(--ac)}
 #sheet.show{display:block;position:fixed;inset:0;z-index:40}
 .sheet-bg{position:absolute;inset:0;background:rgba(0,0,0,.45)}
 .sheet-box{position:absolute;left:0;right:0;bottom:0;display:flex;flex-direction:column;max-height:80vh;max-height:80dvh;overflow:hidden;background:var(--card);border-radius:18px 18px 0 0;padding:10px 16px 0;animation:sheet .22s ease-out}
 #sheet-scroll{flex:1 1 auto;min-height:0;overflow-y:auto;-webkit-overflow-scrolling:touch;overscroll-behavior:contain;touch-action:pan-y;padding-bottom:calc(40px + env(safe-area-inset-bottom))}
 .sheet-grab{width:40px;height:4px;border-radius:2px;background:var(--bd);margin:0 auto 10px}
 .sheet-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}
 #sheet-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
 .tile{position:relative;border:1px solid var(--bd);background:var(--bg);color:var(--tx);border-radius:12px;padding:12px 4px;display:flex;flex-direction:column;align-items:center;gap:4px;font:600 13px system-ui;cursor:pointer}
 .tile .ic{font-size:26px}.tile.on{border-color:var(--ac);color:var(--ac)}.tile .pn{position:absolute;top:4px;right:8px;font-style:normal;color:#d4a017;font-size:15px}
 .sheet-sub{font:700 12px system-ui;text-transform:uppercase;letter-spacing:.09em;color:var(--mut);margin:18px 0 6px}
 #sheet-util{display:flex;flex-direction:column}
 #sheet-util button{text-align:left;border:0;border-top:1px solid var(--bd);background:none;color:var(--tx);padding:13px 4px;font:16px system-ui;cursor:pointer}
 .sheet-grabzone{padding:4px 0 12px;touch-action:none}.sheet-grabzone .sheet-grab{margin:0 auto}.sheet-head{touch-action:none}
 #sheet-slots{touch-action:none}.slots{display:flex;gap:8px;margin:0 0 12px}
 .slot{flex:1;min-height:66px;border:2px dashed var(--bd);border-radius:12px;display:flex;align-items:center;justify-content:center;position:relative;font:600 12px system-ui;color:var(--mut);text-align:center}
 .slot.lock{border-style:solid}.slot.more{border-style:solid;opacity:.5;flex-direction:column;gap:2px}.slot.over{border-color:var(--ac);background:rgba(179,18,27,.14)}
 .slot .slot-in{display:flex;flex-direction:column;align-items:center;gap:2px;color:var(--tx);width:100%;padding:6px 0}.slot .ic{font-size:22px}
 .slot .pn{position:absolute;top:2px;right:4px;font-style:normal;font-size:11px}
 .tile,.slot-in{-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}.lift{opacity:.3}
 .ghost{position:fixed;z-index:60;pointer-events:none;transform:translate(-50%,-70%);background:var(--card);color:var(--tx);border:2px solid var(--ac);border-radius:12px;padding:10px 16px;display:flex;flex-direction:column;align-items:center;gap:2px;font:600 13px system-ui;box-shadow:0 10px 26px rgba(0,0,0,.45)}.ghost .ic{font-size:26px}
 .mast{padding-top:6px}.logo{font-size:clamp(17px,5.4vw,24px);white-space:nowrap}
 .mast-r .chip{padding:5px 10px;font-size:13px}#updated{font-size:11px}
 #f-toggle{padding:4px 11px;font-size:13px;margin:2px 0 4px}.page-title{margin:6px 0 10px}
}
.sb{margin:9px 0}.sbt{display:flex;justify-content:space-between;font-size:14px;font-weight:600}.sbb{height:6px;border-radius:3px;background:var(--ac);overflow:hidden;margin-top:4px}.sbb i{display:block;height:100%;background:var(--mut)}
</style></head><body>
<header class="mast">
 <div class="mast-top">
  <div><div id="today" class="meta"></div><div id="updated" class="meta"></div></div>
  <div class="logo notranslate" role="link" tabindex="0" title="Back to Latest" onclick="go('latest')" onkeydown="if(event.key==='Enter')go('latest')">THE WORLD DESK<small>News from every corner</small></div>
  <div class="mast-r"><button class="chip notranslate" id="themebtn" onclick="cycleTheme()"></button><button class="chip notranslate" id="langbtn" onclick="openLang()">🌐 EN</button></div>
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
 <div id="globebox"><div class="bar"><button class="chip on" data-gm="search" onclick="gMode('search')">🔎 Search</button><button class="chip" data-gm="route" onclick="gMode('route')">🧭 Route Explorer</button></div>
 <div id="gsearch"><div class="bar"><input id="gq" class="kwin" placeholder="Search a country or city…" onkeydown="if(event.key==='Enter')worldSearch()"><button class="chip" onclick="worldSearch()">Search</button></div></div>
 <div id="rtbar" style="display:none"><div id="rtin"></div><div class="bar hs" id="rtctl"></div></div>
 <p class="meta" id="gmsg"></p><div id="globe"></div><div id="gcard"></div><div id="rtpanel" class="notranslate" style="display:none"></div></div>
 <h1 id="h-top" class="page-title">Latest</h1><div id="top"></div>
 <h2 id="h-rest" class="sec"></h2><div id="rest"></div>
 <p class="meta" id="status"></p><div id="toast"></div><div id="reader"></div>
</main>
<div id="google_translate_element"></div>
<div id="lang" class="notranslate" translate="no"><div class="lang-bg" onclick="closeLang()"></div><div class="lang-box"><div class="lang-top"><div class="sheet-grab" style="margin:0 auto 10px"></div>
 <b>Language</b><p class="meta" style="margin:4px 0 8px">Original keeps everything as published. A language translates the page and the foreign articles (titles, summaries, popup text) with Google Translate, so their text is sent to Google.</p></div><div id="lang-list"></div></div></div>
<nav id="bnav" aria-label="Sections"></nav>
<div id="sheet"><div class="sheet-bg" onclick="closeSheet()"></div><div class="sheet-box"><div class="sheet-grabzone"><div class="sheet-grab"></div></div>
 <div class="sheet-head"><b>All sections</b><button class="act" id="sheet-edit" onclick="toggleEdit()">Edit bottom bar</button></div>
 <p class="meta" id="sheet-hint" style="display:none;margin:0 0 8px">Hold a section, then drag it into the bar. Latest stays first. Drag a slot back down to remove it.</p>
 <div id="sheet-slots"></div>
 <div id="sheet-scroll"><div id="sheet-grid"></div><div class="sheet-sub">More</div><div id="sheet-util"></div></div></div></div>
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
  if(q.length>1)geoSearch(q);return}
 if(b.dataset.a==="wadd"){const r=wres[+b.dataset.l];if(r&&!places.some(p=>pk(p)===r.lat.toFixed(2)+","+r.lon.toFixed(2))){places.unshift([r.n,r.lat,r.lon]);sv("wn_places",places)}wres=[];{const q=document.getElementById("wq");if(q)q.value=""}loadWx();render();return}
 if(b.dataset.a==="wrm"){const k=decodeURIComponent(b.dataset.l);places=places.filter(p=>pk(p)!==k);sv("wn_places",places);render();return}
 if(b.dataset.a==="fav"){const t=decodeURIComponent(b.dataset.l).toLowerCase(),f=opts.favs||[];opts.favs=f.includes(t)?f.filter(x=>x!==t):[...f,t];sv("wn_opts",opts);render();return}
 if(b.dataset.a==="kev"){const id=b.dataset.l,t=b.parentElement.querySelector('.ktx[data-id="'+id+'"]');if(t){const on=t.style.display==="none";t.style.display=on?"block":"none";on?mOpen.add(id):mOpen.delete(id)}return}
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
 if(b.dataset.a==="addloc"){const i=document.getElementById("loc"),v=(i.value||"").trim().toLowerCase();if(v&&!local.kw.includes(v)){local.kw.push(v);sv("wn_local",local)}i.value="";render();return}
 if(b.dataset.a==="rmloc"){const k=decodeURIComponent(b.dataset.l);local.kw=local.kw.filter(x=>x!==k);sv("wn_local",local);render();return}
 if(b.dataset.a==="clearhist"){hist=[];sv("wn_hist",hist);render();return}
 if(b.dataset.a==="addkw"){const i=document.getElementById("kw"),v=(i.value||"").trim().toLowerCase();if(v&&!alerts.kw.includes(v)){alerts.kw.push(v);sv("wn_alerts",alerts)}i.value="";render();return}
 if(b.dataset.a==="rmkw"){const k=decodeURIComponent(b.dataset.l);alerts.kw=alerts.kw.filter(x=>x!==k);sv("wn_alerts",alerts);render();return}
 if(b.dataset.a==="perm"){try{Notification.requestPermission().then(()=>render())}catch(e){toast("Not supported here")}return}
 if(b.dataset.a==="lang"){applyLang(b.dataset.l);return}
 if(b.dataset.a==="slang"){closeSheet();openLang();return}
 if(b.dataset.a==="bnav"){navTo(b.dataset.l);return}
 if(b.dataset.a==="more"){openSheet();return}
 if(b.dataset.a==="tile"){closeSheet();navTo(b.dataset.l);return}
 if(b.dataset.a==="pin"){pinToggle(b.dataset.l);return}
 if(b.dataset.a==="sutil"){closeSheet();go(b.dataset.l);return}
 if(b.dataset.a==="sshare"){closeSheet();shareSaved();return}
 if(b.dataset.a==="econ"){const t=b.dataset.l;if(t==="stocks"||t==="crypto")go(t);else go("latest","Economics");return}
 if(b.dataset.a==="sksearch"){const M=sk,q=(document.getElementById("skq").value||"").trim();if(q)fetch(M.api.search+(M.api.search.includes("?")?"&":"?")+"q="+encodeURIComponent(q)).then(r=>r.json()).then(d=>{M.res=d.quotes||[];M.theme=d.theme?{name:d.theme,items:d.items}:null;if(M.theme)M.theme.items.forEach(it=>skFetch(it.s,"1d"));if(!M.res.length&&!M.theme)toast("Nothing found");if(inSk())render()});return}
 if(b.dataset.a==="skpick"){sk.sym=decodeURIComponent(b.dataset.l);sk.res=[];sk.theme=null;sk.tab="overview";{const q=document.getElementById("skq");if(q)q.value=""}sv(sk.ks,sk.sym);skFetch(sk.sym,sk.range);render();window.scrollTo(0,0);return}
 if(b.dataset.a==="sktab"){sk.tab=b.dataset.l;if(sk.tab==="movers")loadMovers();render();return}
 if(b.dataset.a==="skmrange"){sk.mrange=b.dataset.l;loadMovers();render();return}
 if(b.dataset.a==="skrange"){sk.range=b.dataset.l;skFetch(sk.sym,sk.range);render();return}
 if(b.dataset.a==="skwatch"){const s=decodeURIComponent(b.dataset.l);sk.list=sk.list.includes(s)?sk.list.filter(x=>x!==s):[...sk.list,s];sv(sk.kl,sk.list);skFetch(s,"1d");render();return}
 const l=decodeURIComponent(b.dataset.l),a=b.dataset.a,n=news.find(x=>x.link===l)||saved[l]||sk.top.find(x=>x.link===l);if(!n)return;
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
const NAV=["Latest","Globe","Economics","Sports","Technology","Science","Health","Culture","Arts","History","Local","Weather"];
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
 if(v==="archive")loadArchive();if(v==="health")loadHealth();if(v==="weather")loadWx();if(v==="stocks"||v==="crypto"){sk=SK[v];loadStocks()}if(v==="sports"&&sub==="f1"){loadF1();loadF1Live()}
 try{history.pushState(null,"",route())}catch(e){}try{window.scrollTo(0,0)}catch(e){}render()}
function fromHash(){const h=location.hash.slice(1).split("/"),a=h[0]||"latest";
 if(a==="cat"){view="latest";S.cats=new Set([decodeURIComponent(h[1]||"")])}
 else if(a==="sports"){view="sports";sub=["scores","leagues","f1","standings"].includes(h[1])?h[1]:"news";if(sub==="f1"){loadF1();loadF1Live()}}
 else if(["saved","history","archive","alerts","local","health","weather","stocks","crypto","globe"].includes(a)){view=a;if(a==="archive")loadArchive();if(a==="health")loadHealth();if(a==="weather")loadWx();if(a==="stocks"||a==="crypto"){sk=SK[a];loadStocks()}}
 else{view="latest";S.cats=new Set()}}
window.addEventListener("popstate",()=>{if(skipPop){skipPop=false;return}if(popOpen){closeReader(true);return}fromHash();render()});
function sel(id,list,get,set){const e=document.getElementById(id);e.innerHTML=list.map(v=>`<option value="${v}" ${get()===v?"selected":""}>${v}</option>`).join("");e.onchange=()=>{set(e.value);save();render()}}
const isFav=t=>(opts.favs||[]).includes(String(t).toLowerCase());
const star=t=>`<button class="star ${isFav(t)?"on":""}" data-a="fav" data-l="${encodeURIComponent(t)}" title="Favorite team">${isFav(t)?"★":"☆"}</button>`;
function game(g){const live=g.state==="in",done=g.state==="post",d=new Date(g.date);
 const t=d.toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"}),day=d.toLocaleDateString([],{weekday:"short",day:"numeric",month:"short"});
 const mid=g.state==="pre"?t:g.h_score+" – "+g.a_score;
 const gs=live?`<span class="livedot"></span>${esc(g.detail)}`:done?esc(g.detail||"FT")+" · "+day:day;
 return `<div class="game notranslate ${live?"live":""} ${(isFav(g.home)||isFav(g.away))?"pin":""}" ${g.path?`data-a="match" data-l="${encodeURIComponent(g.path+"|"+g.id)}" style="cursor:pointer" title="Tap for match details"`:""}><div class="tm">${star(g.home)}${tlogo(g.h_logo)}${esc(g.home)}</div><div class="sc">${esc(mid)}</div><div class="tm r">${esc(g.away)}${tlogo(g.a_logo)}${star(g.away)}</div><div class="gs">${gs}</div></div>`}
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
const KEEP_IDS=["skq","wq","kw","loc"];
let drawnView="";
function keepInputs(){const o={view:drawnView};KEEP_IDS.forEach(id=>{const e=document.getElementById(id);if(e&&typeof e.value==="string")o[id]={v:e.value,f:document.activeElement===e,s:e.selectionStart}});return o}
function restoreInputs(o){if(o.view!==view)return;KEEP_IDS.forEach(id=>{const e=document.getElementById(id),k=o[id];if(e&&k&&k.v){e.value=k.v;if(k.f){e.focus();try{e.setSelectionRange(k.s,k.s)}catch(x){}}}})}
function render(){const k=keepInputs();renderCore();restoreInputs(k);drawnView=view}
function renderCore(){
 const act=view==="globe"?"Globe":inSk()?"Economics":view==="sports"?"Sports":view==="local"?"Local":view==="weather"?"Weather":view==="latest"?(S.cats.size===0?"Latest":S.cats.size===1?[...S.cats][0]:""):"";
 chips("nav",NAV,v=>v===act,navTo);drawBar(act);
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
 const onWorld=view==="globe",gb=document.getElementById("globebox");
 gb.style.display=onWorld?"block":"none";if(onWorld)worldOpen();else worldPause();
 if(inSk()){
  ht.textContent="Economics";
  top.innerHTML=econTabs(view)+skTabs()+(sk.tab==="movers"?skMovers():skOver());
  st.textContent="";return}
 if(view==="globe"&&rt.mode==="route"){ht.textContent="Globe";top.innerHTML=rtNews();st.textContent="";return}
 if(view==="globe"){ht.textContent="Globe";const wl=world.sel?worldNewsList():[];
  top.innerHTML=world.sel?`<h2 class="sec">News about ${esc(world.sel.name)}</h2>`+(wl.length?grid(wl.slice(0,18)):"<p class='meta'>No headlines mention it right now.</p>"):"<p class='meta'>Search a country or a city, or tap a country on the globe, to see news about it.</p>";
  st.textContent="";return}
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
 const f=ranked(news.filter(n=>filt(n)&&(S.cats.size?S.cats.has(n.category):n.category!=="Crypto"))),[h,restL]=front(f,S.cats.size!==1,S.cats.size===0||S.cats.has("World"));
 ht.textContent=act||"Latest";top.innerHTML=(S.cats.size===1&&S.cats.has("Economics")?econTabs("news"):"")+h;
 hr.style.display=restL.length?"":"none";hr.textContent="More news";rest.innerHTML=grid(restL.slice(0,60));
 st.textContent=f.length+" stories";
}
// ---- stocks & crypto (Economics > Stocks / Crypto): both tabs share the same code, each keeps its own state
const inSk=()=>view==="stocks"||view==="crypto";
const skData={},skNames={};
const mkSk=o=>({tab:"overview",mrange:"1d",mov:{},range:"1mo",data:skData,names:skNames,res:[],theme:null,top:[],...o});
const SK={
 stocks:mkSk({sym:ld("wn_stsym","AAPL"),ks:"wn_stsym",kl:"wn_stlist",list:ld("wn_stlist",["AAPL","MSFT","NVDA","GOOGL","AMZN","TSLA","^GSPC","^GDAXI"]),
  api:{news:"/api/stocknews",movers:"/api/movers?market=stocks",search:"/api/stocksearch"},
  ph:"Search a company, ticker or topic (car, gold, banks…)",newsTitle:"Stock market news",
  newsDesc:"Headlines about big companies and major indices from outlets such as WSJ, Bloomberg, CNBC, MarketWatch and the Financial Times. No penny stocks.",
  uni:"large companies from the US, Germany, Italy, France, Switzerland, Austria and more"}),
 crypto:mkSk({sym:ld("wn_cksym","BTC-USD"),ks:"wn_cksym",kl:"wn_cklist",list:ld("wn_cklist",["BTC-USD","ETH-USD","BNB-USD","SOL-USD","XRP-USD","ADA-USD","DOGE-USD"]),
  api:{news:"/api/cryptonews",movers:"/api/movers?market=crypto",search:"/api/stocksearch?type=crypto"},
  ph:"Search a coin (bitcoin, solana…)",newsTitle:"Crypto news",
  newsDesc:"Headlines about Bitcoin, Ethereum and the crypto market from CoinDesk, Decrypt, The Block and major newsrooms. No memecoin hype.",
  uni:"the 20 biggest coins"})};
let sk=SK.stocks,stPts=[];
const SKR=[["1d","1D"],["5d","5D"],["1mo","1M"],["6mo","6M"],["1y","1Y"],["5y","5Y"],["max","All time"]];
const econTabs=on=>`<div class="bar hs">${[["news","Economy news"],["stocks","Stocks"],["crypto","Crypto"]].map(t=>`<button class="chip ${on===t[0]?"on":""}" data-a="econ" data-l="${t[0]}">${t[1]}</button>`).join("")}</div>`;
function skFetch(sym,rng){const D=sk.data,k=sym+"|"+rng,c=D[k];if(c&&!c.error&&Date.now()-c.t<60000)return;
 fetch("/api/stock?symbol="+encodeURIComponent(sym)+"&range="+rng).then(r=>r.json()).then(d=>{D[k]={...d,t:Date.now()};if(d.name)sk.names[sym]=d.name;if(inSk())render()}).catch(()=>{D[k]={error:"server not reachable",t:Date.now()};if(inSk())render()})}
function loadStocks(){const M=sk;if(M.tab==="movers")loadMovers();skFetch(M.sym,M.range);M.list.forEach(s=>skFetch(s,"1d"));
 fetch(M.api.news).then(r=>r.json()).then(d=>{M.top=Array.isArray(d)?d:[];if(inSk())render()}).catch(()=>{})}
function chartSvg(p){if(!p||p.length<2)return "<p class='meta'>No chart data.</p>";
 const W=700,H=260,pad=6,ys=p.map(a=>a[1]),lo=Math.min(...ys),hi=Math.max(...ys),sp=(hi-lo)||1,n=p.length-1;
 const X=i=>pad+i/n*(W-2*pad),Y=v=>pad+(1-(v-lo)/sp)*(H-2*pad);
 const d=p.map((a,i)=>(i?"L":"M")+X(i).toFixed(1)+","+Y(a[1]).toFixed(1)).join(""),col=ys[n]>=ys[0]?"var(--pos)":"var(--neg)";
 return `<svg id="stsvg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;touch-action:pan-y;margin-top:8px"><path d="${d}L${X(n)},${H}L${X(0)},${H}Z" fill="${col}" opacity=".12"/><path d="${d}" fill="none" stroke="${col}" stroke-width="2"/></svg>`}
document.addEventListener("pointermove",e=>{const s=e.target.closest&&e.target.closest("#stsvg");if(!s||!stPts.length)return;
 const r=s.getBoundingClientRect(),i=Math.max(0,Math.min(stPts.length-1,Math.round((e.clientX-r.left)/r.width*(stPts.length-1)))),p=stPts[i],el=document.getElementById("stread");
 const f=sk.range==="max"?{month:"short",year:"numeric"}:(sk.range==="1d"||sk.range==="5d")?{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"}:{day:"numeric",month:"short",year:"numeric"};
 if(el)el.textContent=new Date(p[0]*1000).toLocaleString([],f)+" · "+p[1]});
function skDetail(){const c=sk.data[sk.sym+"|"+sk.range];
 const rb=`<div class="bar hs">${SKR.map(r=>`<button class="chip ${sk.range===r[0]?"on":""}" data-a="skrange" data-l="${r[0]}">${r[1]}</button>`).join("")}</div>`;
 if(!c)return `<h3 class="lg">${esc(sk.sym)}</h3><p class="meta">Loading…</p>`;
 if(c.error)return `<h3 class="lg">${esc(sk.sym)}</h3>${rb}<p class="meta">Could not load this one (${esc(c.error)}). The free data source is sometimes unavailable.</p>`;
 stPts=c.pts;const up=c.change>=0,cls=up?"t-positive":"t-negative",sg=up?"+":"";
 return `<div class="notranslate"><h3 class="lg">${esc(c.name)} · ${esc(c.symbol)}</h3><div><span class="wxn">${c.price} ${esc(c.currency)}</span> <span class="${cls}">${sg}${c.change} (${sg}${c.pct}%)</span></div>${rb}${chartSvg(c.pts)}
 <p class="meta" id="stread">Move over the chart to see prices · High ${c.hi} · Low ${c.lo} · ${esc(c.exchange)} · change over the selected period</p>
 <button class="act" data-a="skwatch" data-l="${encodeURIComponent(c.symbol)}">${sk.list.includes(c.symbol)?"★ In watchlist":"☆ Add to watchlist"}</button></div>`}
// one small card (name, price, change today); used for the watchlist and for topic results
const skCard=(s,n)=>{const c=sk.data[s+"|1d"],ok=c&&!c.error,up=ok&&c.change>=0;
 return `<div class="game notranslate" data-a="skpick" data-l="${encodeURIComponent(s)}" style="cursor:pointer"><div class="tm">${esc(n||(ok?c.name:s))}</div><div class="sc">${ok?c.price:"…"}</div><div class="tm r ${ok?(up?"t-positive":"t-negative"):""}">${ok?(up?"+":"")+c.pct+"%":""}</div><div class="gs">${esc(s)}</div></div>`};
const skWatch=()=>`<h2 class="sec">Watchlist</h2><div class="games">${sk.list.map(s=>skCard(s)).join("")}</div>`;
const SKM=[["1d","Today"],["5d","Week"],["1mo","Month"],["6mo","6 months"],["ytd","This year"],["1y","Year"]];
const skTabs=()=>`<div class="bar hs"><button class="chip ${sk.tab==="overview"?"on":""}" data-a="sktab" data-l="overview">Chart &amp; news</button><button class="chip ${sk.tab==="movers"?"on":""}" data-a="sktab" data-l="movers">Winners &amp; losers</button></div>`;
function loadMovers(){const M=sk,r=M.mrange,c=M.mov[r];if(c&&c.winners&&Date.now()-c.t<120000)return;
 fetch(M.api.movers+"&range="+r).then(x=>x.json()).then(d=>{
  if(d.loading){M.mov[r]=c&&c.winners?c:{loading:true,t:0};if(inSk()&&sk===M&&M.tab==="movers"&&M.mrange===r)setTimeout(loadMovers,3000)}
  else M.mov[r]=d.error?{error:d.error,t:Date.now()}:{...d,t:Date.now()};
  if(inSk())render()}).catch(()=>{M.mov[r]={error:"server not reachable",t:Date.now()};if(inSk())render()})}
function skMovers(){const rb=`<div class="bar hs">${SKM.map(r=>`<button class="chip ${sk.mrange===r[0]?"on":""}" data-a="skmrange" data-l="${r[0]}">${r[1]}</button>`).join("")}</div>`,c=sk.mov[sk.mrange];
 if(!c||c.loading)return rb+"<p class='meta'>Loading… the first load can take up to 30 seconds.</p>";
 if(c.error)return rb+`<p class="meta">Could not load (${esc(c.error)}). The free data source is sometimes unavailable.</p>`;
 const tb=(title,l)=>`<h2 class="sec">${title}</h2><table class="tbl notranslate"><tr><th>#</th><th>Name</th><th>Price</th><th>Change</th></tr>${l.map((r,i)=>`<tr data-a="skpick" data-l="${encodeURIComponent(r.symbol)}" style="cursor:pointer"><td>${i+1}</td><td>${esc(r.name)}<div class="meta">${esc(r.symbol)}</div></td><td>${esc(r.price)} ${esc(r.currency)}</td><td class="${r.pct>=0?"t-positive":"t-negative"}">${r.pct>=0?"+":""}${esc(r.pct)}%</td></tr>`).join("")}</table>`;
 return rb+tb("Biggest winners",c.winners)+tb("Biggest losers",c.losers)+`<p class="meta">Ranked among ${esc(c.n)} of ${esc(sk.uni)}. Tap a row to see its chart. Prices can be delayed.</p>`}
const skOver=()=>`<div class="bar"><input id="skq" class="kwin" placeholder="${esc(sk.ph)}" onkeydown="if(event.key==='Enter')document.querySelector('[data-a=sksearch]').click()"><button class="chip" data-a="sksearch">Search</button></div>`+
 (sk.theme?`<h2 class="sec">${esc(sk.theme.name)}</h2><p class="meta">Big companies in this area. Tap one for its chart.</p><div class="games">${sk.theme.items.map(it=>skCard(it.s,it.n)).join("")}</div>`:"")+
 (sk.res.length?`<p class="meta">${sk.theme?"More matches":"Matches"}</p><div class="bar hs">${sk.res.map(r=>`<button class="chip" data-a="skpick" data-l="${encodeURIComponent(r.s)}">${esc(r.s)} · ${esc(r.n)}${r.e?" · "+esc(r.e):""}</button>`).join("")}</div>`:"")+
 skDetail()+skWatch()+skNewsHtml();
// stock and crypto stories use the same cards as every other page (reader popup, ↗ Original, save, share)
function scard(n){return card(n).replace(/<div class="kick">[^<]*<\/div>/,`<div class="kick">${esc((n.names||[]).join(" · ")||n.category)}</div>`)}
const sgrid=l=>`<div class="grid">${l.map(scard).join("")}</div>`;
function skNewsHtml(){
 return `<h2 class="sec">${esc(sk.newsTitle)}</h2><p class="meta">${esc(sk.newsDesc)}</p>`+
  (sk.top.length?sgrid(sk.top.slice(0,24)):"<p class='meta'>No matching stories right now.</p>")}
// ---- World tab: interactive 3D globe (Globe.gl, loaded only when you open the World tab) with country / city search
const world={g:null,loading:false,countries:[],byA3:{},sel:null,place:null};
const GEO_URLS=["https://cdn.jsdelivr.net/gh/vasturiano/globe.gl@master/example/datasets/ne_110m_admin_0_countries.geojson","https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_0_countries.geojson"];
const ALIAS={"United States":["US","U.S.","America"],"United Kingdom":["UK","U.K.","Britain"],"United Arab Emirates":["UAE"],"DR Congo":["Congo"],"Czechia":["Czech"],"Myanmar":["Burma"],"Turkey":["Türkiye"]};
const fold=t=>String(t||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").replace(/[^\x20-\x7e]/g,"").trim();
const worldMsg=t=>{const e=document.getElementById("gmsg");if(e)e.textContent=t||""};
const loadScript=src=>new Promise((ok,no)=>{const s=document.createElement("script");s.src=src;s.onload=ok;s.onerror=()=>no(new Error("could not load the globe library"));document.head.appendChild(s)});
const a3Of=f=>{const p=(f&&f.properties)||{};return [p.ISO_A3_EH,p.ADM0_A3,p.ISO_A3,p.GU_A3,p.SU_A3].find(x=>x&&x!=="-99"&&world.byA3[x])};
const isSel=f=>!!world.sel&&a3Of(f)===world.sel.cca3;
function polyStyle(){const g=world.g;if(!g)return;const R=rtA3(),inR=f=>R.size>0&&R.has(a3Of(f));
 g.polygonCapColor(f=>isSel(f)?"rgba(214,40,57,0.8)":inR(f)?"rgba(94,200,255,0.35)":"rgba(255,255,255,0.04)").polygonAltitude(f=>isSel(f)?0.035:inR(f)?0.015:0.006).polygonStrokeColor(f=>isSel(f)?"#ffffff":inR(f)?"#9fe0ff":"rgba(255,255,255,0.35)")}
function sizeGlobe(){const el=document.getElementById("globe");if(world.g&&el&&el.clientWidth)world.g.width(el.clientWidth).height(el.clientHeight)}
async function worldOpen(){
 if(world.g){world.g.resumeAnimation();sizeGlobe();return}
 if(world.loading)return;world.loading=true;worldMsg("Loading the globe…");
 try{
  const cs=await fetch("/api/countries").then(r=>r.json());world.countries=Array.isArray(cs)?cs:[];world.countries.forEach(c=>world.byA3[c.cca3]=c);
  if(!window.Globe)await loadScript("https://cdn.jsdelivr.net/npm/globe.gl");
  let geo=null;for(const u of GEO_URLS){try{geo=await fetch(u).then(r=>{if(!r.ok)throw 0;return r.json()});break}catch(e){}}
  const el=document.getElementById("globe");
  const g=Globe()(el).globeImageUrl("https://unpkg.com/three-globe/example/img/earth-blue-marble.jpg").bumpImageUrl("https://unpkg.com/three-globe/example/img/earth-topology.png")
   .backgroundColor("rgba(0,0,0,0)").showAtmosphere(true)
   .polygonsData(geo?geo.features:[]).polygonSideColor(()=>"rgba(0,0,0,0)").polygonsTransitionDuration(300)
   .onPolygonClick(f=>{const c=world.byA3[a3Of(f)];if(c){document.getElementById("gq").value=c.name;worldSearch()}})
   .pointsData([]).pointColor(d=>d.color||"#ffd000").pointAltitude(0.15).pointRadius(0.4)
   .labelsData([]).labelText(d=>d.name).labelSize(1.3).labelDotRadius(0.45).labelColor(d=>d.color||"#ffffff").labelAltitude(0.16)
   .pointOfView({lat:25,lng:10,altitude:2.3});
  world.g=g;polyStyle();sizeGlobe();
  worldMsg(geo?"":"Country borders could not load, but search and the info card still work.");
 }catch(e){worldMsg("The 3D globe could not load here ("+e.message+"). Search still works.")}
 world.loading=false}
const worldPause=()=>{if(world.g)world.g.pauseAnimation()};
window.addEventListener("resize",()=>{if(world.g)sizeGlobe()});
const altFor=a=>a>5e6?2.3:a>1e6?1.8:a>1e5?1.3:0.9;
const fmtPop=n=>n>=1e9?(n/1e9).toFixed(2)+" billion":n>=1e6?(n/1e6).toFixed(1)+" million":n>=1e3?Math.round(n/1e3)+" thousand":String(n);
const flagHtml=c=>c&&c.cca2?`<div class="flagrow notranslate"><img class="flag" src="https://flagcdn.com/w160/${esc(String(c.cca2).toLowerCase())}.png" alt="" onerror="this.remove()"><span>${esc(c.name)}</span></div>`:"";
function showPlace(r){const box=document.getElementById("gcard");
 if(!r||r.error){box.innerHTML=`<p class="meta">${esc(r&&r.error||"Nothing found")}</p>`;return}
 const c=r.country||{},ll=(a,b)=>Number(a).toFixed(4)+", "+Number(b).toFixed(4),city=r.kind==="city"?r.city:null;
 world.sel=c.cca3?c:null;world.place=city;
 const rows=city?[["City",city.name],["Country",c.name],["Continent",c.continent],["Capital",c.capital],["Country population",c.pop?fmtPop(c.pop):""],["Lat / Lng",ll(city.lat,city.lng)]]:[["Country",c.name],["Continent",c.continent],["Capital",c.capital],["Population",c.pop?fmtPop(c.pop):""],["Lat / Lng",ll(c.lat,c.lng)]];
 box.innerHTML=`${flagHtml(c)}<table class="tbl notranslate">${rows.filter(x=>x[1]||x[0]==="Capital").map(x=>`<tr><th>${x[0]}</th><td>${esc(x[1]||"—")}</td></tr>`).join("")}</table><p class="meta">Places: © OpenStreetMap contributors (Nominatim) · Countries: REST Countries</p>`;
 if(world.g){polyStyle();const m=[];if(r.cap&&r.cap.lat!=null)m.push({lat:r.cap.lat,lng:r.cap.lng,name:fold(r.cap.name),color:"#7fd4ff"});if(city)m.push({lat:city.lat,lng:city.lng,name:fold(city.name),color:"#ffd000"});{const mm=m.concat(rtPts());world.g.pointsData(mm).labelsData(mm.filter(p=>!p.nolabel))}
  if(city)world.g.pointOfView({lat:city.lat,lng:city.lng,altitude:0.5},1600);else world.g.pointOfView({lat:c.lat,lng:c.lng,altitude:altFor(c.area)},1600)}
 if(rt.mode==="route"&&c.name){rt.tab=c.name;rt.focusC=c}
 render()}
function worldSearch(){const q=(document.getElementById("gq").value||"").trim();if(q.length<2)return;
 fetch("/api/place?q="+encodeURIComponent(q)).then(r=>r.json()).then(showPlace).catch(()=>showPlace({error:"Search is unavailable right now"}))}
// stories whose headline names the selected country (case-sensitive, whole words)
function worldNewsList(){const c=world.sel;if(!c)return [];
 const names=[c.name,...(ALIAS[c.name]||[])].map(n=>n.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"));
 const rx=new RegExp("(^|[^A-Za-z])(?:"+names.join("|")+")($|[^A-Za-z])");
 return news.filter(n=>rx.test(n.title)).sort((a,b)=>b.score-a.score)}
// ---- Globe tab: Route Explorer (plan a trip, see it on the globe, read only the travel-operational news for the countries on the way)
const rt={mode:"search",cur:null,sel:0,solo:!!ld("wn_rsolo",false),avoid:!!ld("wn_ravoid",false),busy:false,tab:"all",focusC:null,q:"",fields:["",""],inited:false,tick:0};
const MODE_E={air:"✈️",rail:"🚆",bus:"🚌",car:"🚗"},MODE_C={air:"#ffd000",rail:"#5ec8ff",bus:"#7dff9a",car:"#ff9f5a"};
const flagE=cc=>cc&&cc.length===2?String.fromCodePoint(...[...cc.toUpperCase()].map(c=>127397+c.charCodeAt(0))):"";
const fmtDur=m=>Math.floor(m/60)+"h "+String(m%60).padStart(2,"0")+"m";
const rxEsc=s=>s.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
const OPS_RX=/strike|walkout|industrial action|stoppage|sciopero|scioperi|streik|ausstand|gr[eè]ve|huelga|greve|airspace|no-fly|notam|flights? (?:cancel|suspend|ban|halt|disrupt|delay)|cancel+ed flights|airport|airline|air traffic|\brail(?:way|ways)?\b|\btrains? (?:cancel|suspend|disrupt|delay|halt)|ferrovi|\bbahn\b|\btreni\b|\bvisa\b|entry (?:ban|rule|requirement|restriction)|border (?:clos|control|crossing|check)|schengen|etias|passport control|ground stop|runway|hurricane|typhoon|cyclone|blizzard|flood|volcano|ash cloud|bus drivers?|\bferr(?:y|ies)\b|port clos|brenner|autobahn|motorway clos/i;
const OPS_NO=/top \d+|best (?:hotels?|places|beaches|restaurants|cities)|things to do|travel guide|bucket list|where to stay|honeymoon|hotel review|instagram|influencer|celebrity/i;
const rtMsg=t=>worldMsg(t);
const rtA3=()=>{const s=new Set();if(rt.mode==="route"&&rt.cur){const o=rt.cur.options[rt.sel];if(o)o.countries.forEach(c=>{const x=world.countries.find(k=>k.cca2===c.cca2);if(x)s.add(x.cca3)})}return s};
function rtList(){const o=rt.cur&&rt.cur.options[rt.sel];return o?o.countries:[]}
function rtPts(){if(rt.mode!=="route"||!rt.cur)return [];const o=rt.cur.options[rt.sel];if(!o)return [];const m=[],seen=new Set(),add=(p,name,color,x)=>{const k=p.lat+","+p.lng;if(seen.has(k))return;seen.add(k);m.push(Object.assign({lat:p.lat,lng:p.lng,name:fold(name),color},x))};
 const st=rt.cur.stops;st.forEach((s,i)=>add(s,s.name,i===0?"#7dff9a":i===st.length-1?"#ff6b6b":"#ffd000",{alt:0.02,r:0.3,sz:0.95,dot:0.3}));
 o.legs.forEach(l=>{[l.from,l.to].forEach(p=>{if(p.code)add(p,p.code,"#d0d0d0",{alt:0.012,r:0.2,nolabel:true})});(l.via||[]).forEach(v=>add(v,v.name,"#ff9f5a",{alt:0.01,r:0.2,nolabel:true}))});return m}
function gMode(m){rt.mode=m;const d=(id,on)=>{const e=document.getElementById(id);if(e)e.style.display=on?"":"none"};
 d("gsearch",m==="search");d("gcard",m==="search");d("rtbar",m==="route");d("rtpanel",m==="route");
 document.querySelectorAll("[data-gm]").forEach(b=>b.classList.toggle("on",b.dataset.gm===m));
 rtMsg("");rtForm();const gb=document.getElementById("globebox");if(gb)gb.classList.toggle("rt",m==="route");
 if(m==="route"){world.sel=null;world.place=null;document.getElementById("gcard").innerHTML="";rtPanel();if(world.g){polyStyle();sizeGlobe();if(rt.cur)rtDraw(false);else world.g.pointsData([]).labelsData([])}}
 else{rtClear();if(world.g){polyStyle();sizeGlobe()}}
 render()}
function rtClear(){const g=world.g;if(!g||!rt.inited)return;g.arcsData([]).pathsData([]).htmlElementsData([]);if(world.sel||world.place)return;g.pointsData([]).labelsData([])}
function rtInit(g){if(rt.inited)return;rt.inited=true;
 g.arcStartLat("sLat").arcStartLng("sLng").arcEndLat("eLat").arcEndLng("eLng").arcColor(d=>d.color).arcStroke(0.4).arcDashLength(0.1).arcDashGap(0.05).arcDashAnimateTime(0)
  .arcAltitude(d=>d.air?null:0.012).arcAltitudeAutoScale(0.32)
  .pathPoints("pts").pathPointLat(p=>p[0]).pathPointLng(p=>p[1]).pathPointAlt(0.006).pathColor(d=>d.color).pathStroke(1.1).pathDashLength(0.03).pathDashGap(0.012).pathDashAnimateTime(0)
  .htmlLat("lat").htmlLng("lng").htmlElement(d=>{const el=document.createElement("div");el.style.cssText="font-size:24px;line-height:1;pointer-events:none;transform:translate(-50%,-50%);filter:drop-shadow(0 0 4px #000)";el.textContent=d.e;d.el=el;return el});
 g.pointAltitude(d=>d.alt==null?0.15:d.alt).pointRadius(d=>d.r||0.4).labelSize(d=>d.sz||1.3).labelDotRadius(d=>d.dot||0.45)}
const waitGlobe=async()=>{for(let i=0;i<60&&!world.g;i++){if(!world.loading)worldOpen();await new Promise(r=>setTimeout(r,250))}return world.g};
const toXYZ=(la,lo)=>{const a=la*Math.PI/180,b=lo*Math.PI/180;return [Math.cos(a)*Math.cos(b),Math.cos(a)*Math.sin(b),Math.sin(a)]};
function slerp(a,b,n){const A=toXYZ(a[0],a[1]),B=toXYZ(b[0],b[1]);const dot=Math.max(-1,Math.min(1,A[0]*B[0]+A[1]*B[1]+A[2]*B[2])),w=Math.acos(dot),out=[];
 for(let i=0;i<=n;i++){const f=i/n;let p;if(w<1e-6)p=A;else{const s=Math.sin(w),k1=Math.sin((1-f)*w)/s,k2=Math.sin(f*w)/s;p=[k1*A[0]+k2*B[0],k1*A[1]+k2*B[1],k1*A[2]+k2*B[2]]}
  out.push([Math.atan2(p[2],Math.hypot(p[0],p[1]))*180/Math.PI,Math.atan2(p[1],p[0])*180/Math.PI])}return out}
function rtFly(o){const st=o.legs.map(l=>l.from).concat([o.legs[o.legs.length-1].to]);let v=[0,0,0],far=0;st.forEach(p=>{const x=toXYZ(p.lat,p.lng);v=v.map((t,i)=>t+x[i])});
 const la=Math.atan2(v[2],Math.hypot(v[0],v[1]))*180/Math.PI,lo=Math.atan2(v[1],v[0])*180/Math.PI;
 st.forEach(p=>{const a=toXYZ(la,lo),b=toXYZ(p.lat,p.lng);far=Math.max(far,Math.acos(Math.max(-1,Math.min(1,a[0]*b[0]+a[1]*b[1]+a[2]*b[2])))*6371)});
 world.g.pointOfView({lat:la,lng:lo,altitude:Math.min(2.8,Math.max(0.8,far/5500*2.2))},1400)}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const legMid=l=>{const a=toXYZ(l.from.lat,l.from.lng),b=toXYZ(l.to.lat,l.to.lng),v=[a[0]+b[0],a[1]+b[1],a[2]+b[2]];return [Math.atan2(v[2],Math.hypot(v[0],v[1]))*180/Math.PI,Math.atan2(v[1],v[0])*180/Math.PI]};
const legAlt=l=>Math.min(2.8,Math.max(l.mode==="air"?0.9:0.16,l.km/3500*1.6+0.12));
const legShapes=l=>{const arcs=[],paths=[];if(l.mode==="air"){const p=l.path;for(let i=0;i<p.length-1;i++)arcs.push({sLat:p[i][0],sLng:p[i][1],eLat:p[i+1][0],eLng:p[i+1][1],color:MODE_C.air,air:true})}
 else if(l.pts)paths.push({pts:l.pts,color:MODE_C[l.mode]});else arcs.push({sLat:l.from.lat,sLng:l.from.lng,eLat:l.to.lat,eLng:l.to.lng,color:MODE_C[l.mode],air:false});return {arcs,paths}};
const allShapes=o=>{const A=[],P=[];o.legs.forEach(l=>{const s=legShapes(l);A.push(...s.arcs);P.push(...s.paths)});return {arcs:A,paths:P}};
function rtZoomLeg(i){const o=rt.cur&&rt.cur.options[rt.sel];if(!o||!world.g)return;const l=o.legs[i],m=legMid(l);const e=document.getElementById("globe");if(e)e.scrollIntoView({behavior:"smooth",block:"center"});world.g.pointOfView({lat:m[0],lng:m[1],altitude:legAlt(l)},1000)}
function rtWhole(){const o=rt.cur&&rt.cur.options[rt.sel];if(o&&world.g){const e=document.getElementById("globe");if(e)e.scrollIntoView({behavior:"smooth",block:"center"});rtFly(o)}}
// a short camera tour: zoom in on each leg (close for trains and buses, wide for flights), draw it, then show the whole trip
async function rtDraw(animate){const g=world.g,o=rt.cur&&rt.cur.options[rt.sel];if(!g||!o)return;rtInit(g);const my=++rt.tick;
 const pts=rtPts();g.pointsData(pts).labelsData(pts.filter(p=>!p.nolabel));polyStyle();
 if(!animate){const s=allShapes(o);g.arcsTransitionDuration(0).arcsData(s.arcs).pathsData(s.paths);rtFly(o);rtSnap(o,my);return}
 g.arcsData([]).pathsData([]);const A=[],P=[];
 for(const l of o.legs){if(my!==rt.tick)return;const m=legMid(l);g.pointOfView({lat:m[0],lng:m[1],altitude:legAlt(l)},900);await sleep(950);if(my!==rt.tick)return;
  const s=legShapes(l);A.push(...s.arcs);P.push(...s.paths);g.arcsTransitionDuration(500).arcsData(A.slice()).pathsData(P.slice());await sleep(650)}
 if(my!==rt.tick)return;rtFly(o);rtSnap(o,my)}
// bus and car legs follow real roads (OSRM, asked from this device). Rail and flights stay as lines.
async function rtSnap(o,my){let changed=false;
 for(const l of o.legs){if(!(l.mode==="bus"||l.mode==="car")||l.pts||l.km>1200||l.snapTried)continue;l.snapTried=true;
  try{const ac=new AbortController(),to=setTimeout(()=>ac.abort(),6000);
   const j=await fetch("https://router.project-osrm.org/route/v1/driving/"+l.from.lng+","+l.from.lat+";"+l.to.lng+","+l.to.lat+"?overview=simplified&geometries=geojson",{signal:ac.signal}).then(r=>r.json());clearTimeout(to);
   const c=j&&j.routes&&j.routes[0]&&j.routes[0].geometry&&j.routes[0].geometry.coordinates;if(c&&c.length>1){l.pts=c.map(x=>[x[1],x[0]]);changed=true}}catch(e){}}
 if(changed&&my===rt.tick){const s=allShapes(o);world.g.arcsTransitionDuration(0).arcsData(s.arcs).pathsData(s.paths)}}
// the form: a start, a destination and optional stops in between (city, country or coordinates)
function rtForm(){const box=document.getElementById("rtin");if(!box)return;const f=rt.fields,n=f.length;
 const ph=i=>i===0?"From: city, country or coordinates":i===n-1?"To: city, country or coordinates":"Stop: city, country or coordinates";
 const side=i=>i===0?'<button class="chip" title="Use my location" onclick="rtLocate()">📍</button>':(i<n-1?'<button class="chip" onclick="rtDrop('+i+')">✕</button>':"");
 box.innerHTML=f.map((v,i)=>`<div class="bar"><input class="kwin rin" data-i="${i}" value="${esc(v)}" placeholder="${ph(i)}" autocomplete="off" autocapitalize="words" oninput="rt.fields[+this.dataset.i]=this.value" onkeydown="if(event.key==='Enter')rtPlan(true)">${side(i)}</div>`).join("")+
  `<div class="bar"><button class="chip on" onclick="rtPlan(true)">Plan route</button><button class="chip" onclick="rtSwap()">⇄ Swap</button>${n<5?'<button class="chip" onclick="rtAddStop()">＋ Stop</button>':""}${rt.cur?'<button class="chip" onclick="rtReset()">✕ Clear</button>':""}</div>`}
function rtAddStop(){rt.fields.splice(rt.fields.length-1,0,"");rtForm()}
function rtDrop(i){rt.fields.splice(i,1);rtForm()}
function rtSwap(){rt.fields.reverse();rtForm()}
function rtReset(){rt.tick++;rt.cur=null;rt.tab="all";rt.focusC=null;rt.fields=["",""];rtClear();if(world.g)polyStyle();rtMsg("");rtForm();rtPanel();render()}
function rtLocate(){if(!navigator.geolocation){rtMsg("This device does not share its location here");return}rtMsg("Finding you…");
 navigator.geolocation.getCurrentPosition(p=>{rt.fields[0]=p.coords.latitude.toFixed(4)+", "+p.coords.longitude.toFixed(4);rtMsg("");rtForm()},()=>rtMsg("Location was not shared"),{timeout:8000})}
async function rtPlan(animate,keep){const st=keep?(rt.q||"").split("|").filter(Boolean):rt.fields.map(x=>(x||"").trim()).filter(Boolean);
 if(st.length<2){rtMsg("Fill in a start and a destination");return}if(rt.busy)return;rt.busy=true;
 if(!keep){rt.tick++;rt.cur=null;rt.tab="all";rt.focusC=null;rtClear();if(world.g)polyStyle();rtPanel();render()}  // the old route goes away as soon as you plan a new one
 rtForm();rtMsg("Planning the route…");
 try{const r=await fetch("/api/route?stops="+encodeURIComponent(st.join("|"))+"&solo="+(rt.solo?1:0)+"&avoid="+(rt.avoid?1:0)).then(r=>r.json());
  if(!r||r.error){rtMsg(r&&r.error||"Route planning is unavailable right now");rt.busy=false;return}
  rt.cur=r;rt.sel=0;rt.tab="all";rt.focusC=null;rt.q=st.join("|");rtMsg("");rtForm();rtPanel();render();await waitGlobe();if(world.g)rtDraw(animate!==false)}
 catch(e){rtMsg("Route planning is unavailable right now")}
 rt.busy=false}
function rtToggle(k){rt[k]=!rt[k];sv(k==="solo"?"wn_rsolo":"wn_ravoid",rt[k]);rtPanel();if(rt.cur)rtPlan(false,true)}
function rtPick(i){rt.sel=i;rt.tab="all";rt.focusC=null;rtPanel();render();rtDraw(false)}
function rtTab(t){rt.tab=t;render()}
function rtPanel(){const box=document.getElementById("rtpanel"),bar=document.getElementById("rtctl");if(!box)return;
 if(bar)bar.innerHTML=`<button class="chip${rt.solo?" on":""}" onclick="rtToggle('solo')">🚗 Solo (no cars)</button><button class="chip${rt.avoid?" on":""}" onclick="rtToggle('avoid')">⚠️ Airspace Detours</button>`;
 const r=rt.cur;if(!r){box.innerHTML="<p class='meta'>Fill in a start and a destination above, then tap Plan route. You can also add stops in between, or type coordinates like 47.26, 11.39.</p>";return}
 const cards=r.options.map((o,i)=>`<div class="rtopt${i===rt.sel?" on":""}" onclick="rtPick(${i})"><h3><span>${esc(o.title)}</span><span>${fmtDur(o.mins)}</span></h3><div class="rtstat">${i===rt.sel?esc(o.tag)+" · ":""}${o.legs.map(l=>MODE_E[l.mode]).join(" ")} · ${o.km.toLocaleString()} km · ${o.transfers} change${o.transfers===1?"":"s"}</div>${o.warning?`<div class="rtwarn">⚠️ ${esc(o.warning)}</div>`:""}</div>`).join("");
 const o=r.options[rt.sel],legs=o.legs.map((l,i)=>`<div class="rtleg"><b onclick="rtZoomLeg(${i})">${MODE_E[l.mode]} ${esc(l.from.name)} → ${esc(l.to.name)} 🔍</b><div class="rtstat">${fmtDur(l.mins)} · ${l.km.toLocaleString()} km${l.detour?" · bent around the conflict zone":""}</div><div>${(l.links||[]).map(k=>`<a href="${esc(k.url)}" target="_blank" rel="noopener noreferrer">${esc(k.label)} ↗</a>`).join("")}</div></div>`).join("");
 box.innerHTML=`${cards}<div class="rtsum notranslate"><b>In plain English</b><br>${esc(o.summary)}<br><button class="chip" style="margin-top:8px" onclick="rtWhole()">🌍 Whole route</button></div>${legs}<p class="meta">Travel times are estimates (travel to the airport, 2 h before a flight, 2 h to change planes). No live prices and no live schedules: always check the official site. Flight corridors around conflict zones are indicative.</p>`}
function rtNews(){const o=rt.cur&&rt.cur.options[rt.sel];
 if(!o)return "<p class='meta'>Plan a route to see the travel news (strikes, airspace closures, entry rules, severe weather) for the countries on the way.</p>";
 const cities={};o.legs.forEach(l=>{[l.from,l.to].forEach(p=>{if(p.country){const c=(p.name||"").replace(/ Airport \(.*\)$/,"");if(c&&!/corridor$/.test(c))(cities[p.country]=cities[p.country]||new Set()).add(c)}})});
 const role={origin:"",transit:" (Transit hub)",airspace:" (Airspace)",destination:""};
 const tabs=o.countries.map(c=>({id:c.name,label:flagE(c.cca2)+" "+c.name+(role[c.role]||""),names:[c.name,...(ALIAS[c.name]||[]),...(cities[c.name]||[])]}));
 if(rt.focusC&&!tabs.some(t=>t.id===rt.focusC.name))tabs.push({id:rt.focusC.name,label:"📍 "+rt.focusC.name,names:[rt.focusC.name,...(ALIAS[rt.focusC.name]||[])]});
 const ops=names=>{const rx=new RegExp("(^|[^A-Za-z])(?:"+names.map(rxEsc).join("|")+")($|[^A-Za-z])");return news.filter(n=>rx.test(n.title)&&OPS_RX.test(n.title+" "+(n.summary||""))&&!OPS_NO.test(n.title)).sort((a,b)=>b.score-a.score)};
 const per={};tabs.forEach(t=>per[t.id]=ops(t.names));
 const all=[],seen=new Set();tabs.forEach(t=>per[t.id].forEach(n=>{if(!seen.has(n.link)){seen.add(n.link);all.push(n)}}));all.sort((a,b)=>b.score-a.score);
 if(rt.tab!=="all"&&!per[rt.tab])rt.tab="all";
 const list=rt.tab==="all"?all:per[rt.tab];
 const chips=`<div class="bar hs"><button class="chip${rt.tab==="all"?" on":""}" onclick="rtTab('all')">All stream (${all.length})</button>${tabs.map(t=>`<button class="chip${rt.tab===t.id?" on":""}" data-t="${esc(t.id)}" onclick="rtTab(this.dataset.t)">${esc(t.label)} (${per[t.id].length})</button>`).join("")}</div>`;
 return `<h2 class="sec">Route news</h2><p class="meta">Only travel-operational headlines (strikes, airspace, entry rules, severe weather) for the countries on this route.</p>${chips}`+
  (list.length?`<div class="grid">${list.slice(0,18).map(card).join("")}</div>`:"<p class='meta'>No travel disruption headlines for this right now. That is good news, or none of your feeds covers it.</p>")}
// ---- phone navigation: a bottom bar with 4 pinned sections plus a "More" sheet with everything else
const TI={Latest:"📰",Globe:"🌍",Economics:"📈",Sports:"⚽",Technology:"💻",Science:"🔬",Health:"❤️",Culture:"🎭",Arts:"🎨",History:"🏛️",Local:"📍",Weather:"⛅"};
let pins=[...new Set((ld("wn_pins",null)||[]).filter(v=>NAV.includes(v)&&v!=="Latest"))];pins=["Latest",...pins].slice(0,4);if(pins.length<2)pins=["Latest","Sports","Economics","Globe"];
let curAct="Latest",sheetEdit=false;
function navTo(v){if(v==="Sports")go("sports",null,"news");else if(v==="Local")go("local");else if(v==="Weather")go("weather");else if(v==="Globe")go("globe");else go("latest",v==="Latest"?null:v)}
function drawBar(act){curAct=act;const b=document.getElementById("bnav"),more=!pins.includes(act)&&!!act;
 b.innerHTML=pins.map(v=>`<button class="${v===act?"on":""}" data-a="bnav" data-l="${v}"><span class="ic">${TI[v]}</span>${v}</button>`).join("")+
  `<button class="${more?"on":""}" data-a="more"><span class="ic">${more?TI[act]:"☰"}</span>${more?esc(act):"More"}</button>`}
function drawSheet(){document.getElementById("sheet-edit").textContent=sheetEdit?"Done":"Edit bottom bar";
 document.getElementById("sheet-hint").style.display=sheetEdit?"flex":"none";
 document.getElementById("sheet-slots").innerHTML=sheetEdit?`<div class="slots">${[0,1,2,3].map(i=>{const v=pins[i];return `<div class="slot ${i===0?"lock":""}" data-slot="${i}">${v?`<div class="slot-in" data-v="${v}"><span class="ic">${TI[v]}</span><span>${v}</span></div>`:`<span>drop here</span>`}${i===0?`<i class="pn">🔒</i>`:""}</div>`}).join("")}<div class="slot more"><span class="ic">☰</span><span>More</span></div></div>`:"";
 document.getElementById("sheet-grid").innerHTML=NAV.map(v=>`<button class="tile ${v===curAct?"on":""}" data-a="${sheetEdit?"pin":"tile"}" data-l="${v}"><span class="ic">${TI[v]}</span><span>${v}</span>${sheetEdit?`<i class="pn">${pins.includes(v)?"★":"☆"}</i>`:""}</button>`).join("");
 const U=[["saved","★ Saved ("+Object.keys(saved).length+")"],["history","🕘 Reading history ("+hist.length+")"],["archive","🗂️ Archive"],["alerts","🔔 Alerts ("+alerts.kw.length+")"],["health","🩺 Sources"]];
 document.getElementById("sheet-util").innerHTML=U.map(u=>`<button data-a="sutil" data-l="${u[0]}">${u[1]}</button>`).join("")+`<button data-a="slang">🌐 Language (${langShort(curLang)})</button><button data-a="sshare">↗ Share saved list</button>`}
function openSheet(){sheetEdit=false;drawSheet();document.getElementById("sheet").classList.add("show");document.getElementById("sheet-scroll").scrollTop=0}
function closeSheet(){document.getElementById("sheet").classList.remove("show")}
function toggleEdit(){sheetEdit=!sheetEdit;drawSheet()}
// ---- "Edit bottom bar": hold a section for a moment, then drag it into a slot. Latest is always first.
function pinToggle(v){if(v==="Latest")return toast("Latest always stays first");const i=pins.indexOf(v);
 if(i>=0){if(pins.length<=2)return toast("Keep at least one besides Latest");pins.splice(i,1)}
 else{if(pins.length>=4)return toast("The bar is full - hold a section and drag it onto a slot");pins.push(v)}
 sv("wn_pins",pins);drawSheet();drawBar(curAct)}
let dnd=null,swp=null;
const slotAt=(x,y)=>{const e=document.elementFromPoint(x,y);return e&&e.closest?e.closest("[data-slot]"):null};
const clearOver=()=>document.querySelectorAll(".slot.over").forEach(s=>s.classList.remove("over"));
function moveGhost(x,y){if(dnd&&dnd.ghost){dnd.ghost.style.left=x+"px";dnd.ghost.style.top=y+"px"}}
function dndStart(e){if(!sheetEdit)return;const t=e.target.closest&&e.target.closest(".tile,.slot-in");if(!t)return;
 const p=e.touches[0],v=t.dataset.l||t.dataset.v;dnd={v,from:t.classList.contains("slot-in")?"slot":"grid",x0:p.clientX,y0:p.clientY,active:false,ghost:null,src:t};
 dnd.timer=setTimeout(()=>{if(!dnd)return;dnd.active=true;try{navigator.vibrate&&navigator.vibrate(15)}catch(x){}
  const g=document.createElement("div");g.className="ghost";g.innerHTML=`<span class="ic">${TI[v]}</span><span>${v}</span>`;document.body.appendChild(g);dnd.ghost=g;moveGhost(dnd.x0,dnd.y0);dnd.src.classList.add("lift")},350)}
function dndMove(e,p){if(!dnd)return false;
 if(!dnd.active){if(Math.abs(p.clientX-dnd.x0)>8||Math.abs(p.clientY-dnd.y0)>8){clearTimeout(dnd.timer);dnd=null}return false}
 e.preventDefault();moveGhost(p.clientX,p.clientY);clearOver();const s=slotAt(p.clientX,p.clientY);if(s&&s.dataset.slot!=="0")s.classList.add("over");return true}
function dndEnd(e,p){if(!dnd)return false;clearTimeout(dnd.timer);const d=dnd;dnd=null;if(!d.active)return false;
 e.preventDefault();if(d.ghost)d.ghost.remove();d.src.classList.remove("lift");clearOver();
 const s=slotAt(p.clientX,p.clientY),over=document.elementFromPoint(p.clientX,p.clientY);let changed=false;
 if(s){const k=+s.dataset.slot;
  if(d.v==="Latest"||k===0)toast("Latest always stays first");
  else{const i=pins.indexOf(d.v);if(i>=0)pins.splice(i,1);pins.splice(Math.min(k,pins.length),0,d.v);if(pins.length>4)pins.pop();changed=true}}
 else if(d.from==="slot"&&d.v!=="Latest"&&over&&over.closest&&over.closest("#sheet-scroll")){ // dropped back onto the sections: take it off the bar
  if(pins.length>2){pins.splice(pins.indexOf(d.v),1);changed=true}else toast("Keep at least one besides Latest")}
 if(changed){sv("wn_pins",pins);drawSheet();drawBar(curAct)}return true}
// pull the sheet down (by the little handle, the title row, or the list when it is at the top) to close it
function swpStart(e){swp=null;if(e.touches.length!==1||!e.target.closest||!e.target.closest(".sheet-box"))return;
 const p=e.touches[0],sc=document.getElementById("sheet-scroll");
 swp={x0:p.clientX,y0:p.clientY,t0:Date.now(),mode:0,top:!!e.target.closest(".sheet-grabzone,.sheet-head,#sheet-slots"),atTop:sc.scrollTop<=0,box:document.querySelector(".sheet-box")}}
function swpMove(e,p){if(!swp)return;const dx=p.clientX-swp.x0,dy=p.clientY-swp.y0;
 if(swp.mode===0){if(dy>10&&dy>Math.abs(dx)*1.2&&(swp.top||swp.atTop))swp.mode=1;else if(Math.abs(dx)>10||dy<-10)swp.mode=2}
 if(swp.mode===1){e.preventDefault();swp.box.style.transition="none";swp.box.style.transform="translateY("+Math.max(0,dy)+"px)"}}
function swpEnd(p){if(!swp)return;const s=swp;swp=null;if(s.mode!==1)return;const dy=p.clientY-s.y0,fast=Date.now()-s.t0<300&&dy>40;
 s.box.style.transition="transform .2s ease-out";
 if(dy>90||fast){s.box.style.transform="translateY(100%)";setTimeout(()=>{closeSheet();s.box.style.transition=s.box.style.transform=""},200)}else s.box.style.transform=""}
(function(){const S=document.getElementById("sheet");
 S.addEventListener("touchstart",e=>{dndStart(e);swpStart(e)},{passive:true});
 S.addEventListener("touchmove",e=>{const p=e.touches[0];if(!p)return;if(dndMove(e,p))return;swpMove(e,p)},{passive:false});
 S.addEventListener("touchend",e=>{const p=e.changedTouches[0];if(!p)return;if(dndEnd(e,p)){swp=null;return}swpEnd(p)},{passive:false});
 S.addEventListener("touchcancel",()=>{if(dnd){clearTimeout(dnd.timer);if(dnd.ghost)dnd.ghost.remove();dnd.src.classList.remove("lift");dnd=null;clearOver()}if(swp&&swp.mode===1)swp.box.style.transform="";swp=null},{passive:true});
})();
// ---- language & translation. "Original" leaves every article as published. Choosing a language translates the page (Google Translate,
//      hidden behind our own button) AND the foreign-language articles themselves (titles, summaries, popup text) through our server.
const LANGS=[["orig","Original (no translation)"],["en","English"],["de","Deutsch"],["it","Italiano"],["fr","Français"],["es","Español"],["pt","Português"],["nl","Nederlands"],["pl","Polski"],["tr","Türkçe"],["ru","Русский"],["uk","Українська"],["ar","العربية"],["zh-CN","中文"],["ja","日本語"],["ko","한국어"],["hi","हिन्दी"]];
let trLang=ld("wn_tr","");if(trLang&&!LANGS.some(l=>l[0]===trLang))trLang="";
let curLang=trLang||"orig";
const trCache={};let trBusy=false,trWarned=false;
const langShort=c=>c==="orig"?"Original":c==="en"?"EN":c.split("-")[0].toUpperCase();
const clearGoogleCookie=()=>{const gone="=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/";document.cookie="googtrans"+gone;try{document.cookie="googtrans"+gone+";domain="+location.hostname}catch(e){}};
// Google's page translator is only switched on for languages other than English / original (English needs no page translation)
if(trLang&&trLang!=="en")document.cookie="googtrans=/en/"+trLang+";path=/";else clearGoogleCookie();
function updateLangBtn(){const b=document.getElementById("langbtn");if(b){b.textContent=curLang==="orig"?"🌐":"🌐 "+langShort(curLang);b.classList.toggle("on",curLang!=="orig")}}
function openLang(){document.getElementById("lang-list").innerHTML=LANGS.map(l=>`<button class="lrow ${l[0]===curLang?"on":""}" data-a="lang" data-l="${l[0]}"><span>${l[1]}</span><span>${l[0]===curLang?"✓":""}</span></button>`).join("");document.getElementById("lang").classList.add("show")}
function closeLang(){document.getElementById("lang").classList.remove("show")}
// ask the server to translate a list of texts; results are remembered here (trCache) and on the server
async function trFetch(texts,to){const need=[...new Set(texts.map(t=>(t||"").trim()).filter(t=>t&&trCache[to+"|"+t]===undefined))];
 for(let i=0;i<need.length;i+=40){const part=need.slice(i,i+40);
  try{const r=await fetch("/api/translate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({to,texts:part})});const d=await r.json();
   (d.out||[]).forEach((o,k)=>{if(o)trCache[to+"|"+part[k]]=o})}
  catch(e){if(!trWarned){trWarned=true;toast("Translation is unavailable right now")}break}}}
// show translated titles/summaries on the stories that are not already in the chosen language (and undo it when "Original" is chosen)
function applyTr(list){list.forEach(n=>{
 if(n.t0!==undefined){n.title=n.t0;n.summary=n.s0;delete n.t0;delete n.s0}
 if(!trLang||(n.lang||"en")===trLang)return;
 const t=trCache[trLang+"|"+(n.title||"").trim()],s=trCache[trLang+"|"+(n.summary||"").trim()];
 if(t||s){n.t0=n.title;n.s0=n.summary;if(t)n.title=t;if(s)n.summary=s}})}
async function translateNews(){if(!trLang||trBusy)return;trBusy=true;const lang=trLang;
 try{const items=news.filter(n=>(n.lang||"en")!==lang).sort((a,b)=>b.score-a.score).slice(0,160),texts=[];
  items.forEach(n=>{texts.push(n.title);if(n.summary)texts.push(n.summary)});
  for(let i=0;i<texts.length;i+=40){if(trLang!==lang)break;await trFetch(texts.slice(i,i+40),lang);applyTr(news);render()}
  applyTr(news)}
 finally{trBusy=false}}
// the popup text of one story
async function trBody(link,text){const lang=trLang;if(!lang||!text)return;await trFetch([text],lang);const t=trCache[lang+"|"+text.trim()];
 if(t&&readerLink===link&&trLang===lang){const a=document.getElementById("rdt"),c=document.getElementById("rdc");if(a)a.textContent=t;if(c)c.textContent="Machine translation ("+langShort(lang)+") of the excerpt the publisher shares. The original is on the publisher's page."}}
function applyLang(code){closeLang();
 const translated=/translated-(ltr|rtl)/.test(document.documentElement.className),target=code==="orig"?"":code;
 trLang=target;curLang=code;sv("wn_tr",target);updateLangBtn();
 const after=()=>{applyTr(news);if(trLang)translateNews();render()};
 if(!target||target==="en"){clearGoogleCookie();if(translated){location.reload();return}after();return}
 const sel=document.querySelector("select.goog-te-combo");
 if(sel){sel.value=target;sel.dispatchEvent(new Event("change"));after();return}
 if(!(window.google&&window.google.translate)){toast("Page translation is not available right now");after();return}
 document.cookie="googtrans=/en/"+target+";path=/";location.reload()}
updateLangBtn();
// pull a sheet down to close it (by the handle, the title, or the list when it is at the top)
function pullToClose(root,boxSel,topSel,close){let st=null;
 root.addEventListener("touchstart",e=>{st=null;if(e.touches.length!==1||!e.target.closest||!e.target.closest(boxSel))return;const p=e.touches[0],box=root.querySelector(boxSel);
  st={x0:p.clientX,y0:p.clientY,t0:Date.now(),mode:0,top:!!e.target.closest(topSel),atTop:box.scrollTop<=0,box}},{passive:true});
 root.addEventListener("touchmove",e=>{if(!st)return;const p=e.touches[0];if(!p)return;const dx=p.clientX-st.x0,dy=p.clientY-st.y0;
  if(st.mode===0){if(dy>10&&dy>Math.abs(dx)*1.2&&(st.top||st.atTop))st.mode=1;else if(Math.abs(dx)>10||dy<-10)st.mode=2}
  if(st.mode===1){e.preventDefault();st.box.style.transition="none";st.box.style.transform="translate(-50%,"+Math.max(0,dy)+"px)"}},{passive:false});
 root.addEventListener("touchend",e=>{if(!st)return;const s=st;st=null;if(s.mode!==1)return;const p=e.changedTouches[0],dy=p.clientY-s.y0,fast=Date.now()-s.t0<300&&dy>40;
  s.box.style.transition="transform .2s ease-out";
  if(dy>90||fast){s.box.style.transform="translate(-50%,100%)";setTimeout(()=>{close();s.box.style.transition=s.box.style.transform=""},200)}else s.box.style.transform=""},{passive:false});
 root.addEventListener("touchcancel",()=>{if(st&&st.mode===1)st.box.style.transform="";st=null},{passive:true})}
pullToClose(document.getElementById("lang"),".lang-box",".lang-top",closeLang);
let feedSig="",lastR=0;
function ingest(d,first){
 if(known.size===0)first=true;
 const fresh=first?[]:d.filter(n=>!known.has(n.link));
 d.forEach(n=>known.add(n.link));news=d;if(trLang){applyTr(news);translateNews()}
 document.getElementById("updated").textContent="Updated "+new Date().toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"});
 if(fresh.length)notifyNew(fresh);
 const sg=d.slice(0,90).map(n=>n.link+"|"+n.score+"|"+n.cover).join(",");
 const changed=sg!==feedSig||Date.now()-lastR>300000;feedSig=sg; // only redraw when something changed (or every 5 min to refresh "5m ago")
 if(changed&&view!=="alerts"&&view!=="local"&&!inSk()){lastR=Date.now();render()}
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
let popOpen=false,skipPop=false;
function popPush(){if(!popOpen){popOpen=true;try{history.pushState({pop:1},"",location.href)}catch(e){}}}
function closeReader(fromPop){document.getElementById("reader").classList.remove("show");
 if(popOpen){popOpen=false;if(!fromPop){try{if(history.state&&history.state.pop){skipPop=true;history.back()}}catch(e){}}}if(document.body)document.body.style.overflow="";if(window.speechSynthesis)speechSynthesis.cancel();clearInterval(matchTimer);matchTimer=null;mkey=""}
function openReader(n){clearInterval(matchTimer);matchTimer=null;mkey="";const d=new Date(n.ts*1000),body=n.text||n.summary||"",wantTr=!!trLang&&(n.lang||"en")!==trLang;
 document.getElementById("reader").innerHTML=`<div class="rd" lang="${n.lang||"en"}"><button class="act" data-a="closereader" style="float:right">✕ Close</button>${kick(n)}<h2 class="rdh">${esc(n.title)}</h2>${readerMedia(n)}
 <div class="meta">${esc(n.source)} · ${d.toLocaleString([],{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"})} · <span class="t-${n.tone}">${n.tone}</span></div>
 <p class="rdt" id="rdt">${esc(body)||"The publisher did not include any text for this story."}</p>
 <p class="meta" id="rdc">Text from ${esc(n.source)}'s news feed. Publishers only share an excerpt, so this is not the full article.</p>${also(n)}${acts(n)}<div class="acts"><button class="act" data-a="tts" data-l="${encodeURIComponent(n.link)}">🔊 Listen</button></div>
 <p><a class="orig" href="${esc(n.link)}" target="_blank" rel="noopener">${n.video?"Watch the video at ":"Read the full article at "}${esc(n.source)} ↗</a></p></div>`;
 popPush();document.getElementById("reader").classList.add("show");if(document.body)document.body.style.overflow="hidden";
 const cur=(n.text||n.summary||"").length,cut=!n.text&&(n.summary||"").endsWith("…");readerLink=n.link;if(wantTr&&body&&(n.text||n.s0===undefined))trBody(n.link,body);
 const apply=t=>{if(readerLink!==n.link||!t||(!cut&&t.length<=cur+20)||t.length<60)return;const a=document.getElementById("rdt"),c=document.getElementById("rdc");
  if(a)a.textContent=t;if(wantTr)trBody(n.link,t);if(c)c.textContent="Preview text from "+n.source+"'s page (the description the publisher shows when a story is shared). This is not the full article."};
 if(prevCache[n.link]!==undefined)apply(prevCache[n.link]);
 else if(cur<580)fetch("/api/preview?url="+encodeURIComponent(n.link)).then(r=>r.json()).then(d=>{prevCache[n.link]=d.text||"";apply(prevCache[n.link])}).catch(()=>{})}
// swipe left on a popup (story or match) to close it; the phone's back gesture or button closes it too
(function(){const R=document.getElementById("reader");let x0=0,y0=0,t0=0,mode=0,rdEl=null;
 const reset=el=>{el.style.transition="transform .18s ease-out,opacity .18s";el.style.transform="";el.style.opacity=""};
 R.addEventListener("touchstart",e=>{rdEl=null;if(!R.classList.contains("show")||e.touches.length!==1)return;
  if(e.target.closest&&e.target.closest("video,iframe,input,textarea,select"))return; // do not steal drags on the video bar etc.
  const t=e.touches[0];x0=t.clientX;y0=t.clientY;t0=Date.now();mode=0;rdEl=R.querySelector(".rd")},{passive:true});
 R.addEventListener("touchmove",e=>{if(!rdEl||e.touches.length!==1)return;const t=e.touches[0],dx=t.clientX-x0,dy=t.clientY-y0;
  if(mode===0){if(Math.abs(dx)>10&&Math.abs(dx)>Math.abs(dy))mode=1;else if(Math.abs(dy)>10&&Math.abs(dy)>=Math.abs(dx))mode=3}
  if(mode===1){const m=Math.min(0,dx);rdEl.style.transition="none";rdEl.style.transform="translateX("+m+"px)";rdEl.style.opacity=String(Math.max(.35,1+m/450))}},{passive:true});
 R.addEventListener("touchend",e=>{if(!rdEl)return;const el=rdEl;rdEl=null;if(mode!==1)return;
  const dx=e.changedTouches[0].clientX-x0,dy=e.changedTouches[0].clientY-y0,fast=Date.now()-t0<400&&dx<-40;
  if((dx<-70||fast)&&Math.abs(dx)>Math.abs(dy)*0.8){el.style.transition="transform .18s ease-out,opacity .18s";el.style.transform="translateX(-110%)";el.style.opacity="0";
   setTimeout(()=>{closeReader();el.style.transition=el.style.transform=el.style.opacity=""},170)}else reset(el)},{passive:true});
 R.addEventListener("touchcancel",()=>{if(rdEl&&mode===1)reset(rdEl);rdEl=null},{passive:true});
})();
document.addEventListener("keydown",e=>{if(e.key==="Escape"){closeReader();closeSheet();closeLang()}});
// ---- match details: loaded when you tap a game; a live game refreshes every 20s and the timer stops when the popup closes
function openMatch(key){
 mOpen.clear();
 const [path,id]=key.split("|"),R=document.getElementById("reader");clearInterval(matchTimer);matchTimer=null;mkey=key;
 R.innerHTML=`<div class="rd nomove"><button class="act" data-a="closereader" style="float:right">✕ Close</button><p class="meta">Loading match…</p></div>`;
 popPush();R.classList.add("show");if(document.body)document.body.style.overflow="hidden";
 const g=scores.find(x=>x.path===path&&x.id===id);
 const load=()=>fetch("/api/match?path="+encodeURIComponent(path)+"&id="+encodeURIComponent(id)).then(r=>r.json()).then(d=>{if(mkey===key)R.innerHTML=matchHtml(d,g)}).catch(()=>{});
 load();if(g&&g.state==="in")matchTimer=setInterval(()=>{if(mkey===key)load();else{clearInterval(matchTimer);matchTimer=null}},20000)}
const mOpen=new Set();
const tlogo=(u,c)=>u&&/^https:\/\//.test(u)?`<img class="${c||"tl"}" src="${esc(u)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">`:"";
// cleaner match popup: teams + score, scorers and assists, then short key events (tap one for its commentary), stats bars
function matchHtml(d,g){const close=`<button class="act" data-a="closereader" style="float:right">✕ Close</button>`;
 if(!d||d.error)return `<div class="rd nomove">${close}<p class="meta">Details for this match are not available right now.</p></div>`;
 const hlg=d.hl||(g&&g.h_logo)||"",alg=d.al||(g&&g.a_logo)||"";
 const head=`<div class="mh notranslate"><div class="mt">${tlogo(hlg,"tlb")}<div class="mn">${esc(d.home)}</div></div><div><div class="ms">${esc(d.status)}</div><div class="msc">${esc(d.hs)} – ${esc(d.as)}</div></div><div class="mt">${tlogo(alg,"tlb")}<div class="mn">${esc(d.away)}</div></div></div>`;
 const ev=d.events||[],goals=d.soccer?ev.filter(e=>e.k==="goal"):[];
 const gl=s=>goals.filter(e=>e.s===s).map(e=>`<div>${esc(e.w)} <span class="mm">${esc(e.t)}</span>${e.x?`<div class="mm">${esc(e.x)}</div>`:""}</div>`).join("");
 const scorers=goals.length?`<div class="sc2 notranslate"><div class="r">${gl("h")}</div><div>⚽</div><div>${gl("a")}</div></div>`:"";
 const evHtml=ev.length?ev.map((e,i)=>[e,i]).reverse().map(([e,i])=>{const id=String(i);
  return `<div class="kwrap notranslate"><div class="kev ${e.s==="a"?"away":""}" data-a="kev" data-l="${id}"><span class="mm">${esc(e.t)}</span><span class="ki">${e.i}</span><div class="kn"><div>${esc(e.w)}</div>${e.x?`<div class="mm">${esc(e.x)}</div>`:""}</div></div><div class="ktx" data-id="${id}" style="display:${mOpen.has(id)?"block":"none"}">${esc(e.tx||"No commentary for this event.")}</div></div>`}).join(""):"<p class='meta'>No key events yet.</p>";
 const bar=r=>{const a=parseFloat(r[1])||0,b=parseFloat(r[2])||0,t=a+b||1;return `<div class="sb"><div class="sbt"><span>${esc(r[1])}</span><span class="mm">${esc(r[0])}</span><span>${esc(r[2])}</span></div><div class="sbb"><i style="width:${(a/t*100).toFixed(1)}%"></i></div></div>`};
 const sts=d.stats&&d.stats.length?`<h3 class="lg">Stats</h3><div class="notranslate">${d.stats.map(bar).join("")}</div>`:"";
 const com=(d.commentary||[]).length?`<details class="also"><summary>Live commentary (${d.commentary.length})</summary>${d.commentary.map(c=>`<div class="row"><span class="meta">${esc(c.t)}</span> ${esc(c.x)}</div>`).join("")}</details>`:"";
 const lu=(d.lineups||[]).length?`<details class="also"><summary>Line-ups</summary>${d.lineups.map(l=>`<h3 class="lg">${esc(l.team)}${l.formation?" · "+esc(l.formation):""}</h3><p class="meta notranslate">${l.starters.map(esc).join(" · ")}</p>`).join("")}</details>`:"";
 const bc=(d.broadcasts||[]).length?`<p class="meta">Watch on (depends on your country): ${d.broadcasts.map(b=>b.u?`<a class="orig" href="${esc(b.u)}" target="_blank" rel="noopener">${esc(b.n)} ↗</a>`:esc(b.n)).join(" · ")}</p>`:"";
 const hls=(d.highlights||[]).map(h=>`<a class="vwrap" href="${esc(h.u)}" target="_blank" rel="noopener">${h.img?`<img loading="lazy" referrerpolicy="no-referrer" src="${esc(h.img)}" alt="">`:`<div class="vph"></div>`}<span class="play">▶</span></a><p class="meta">${esc(h.t)} (opens at ${esc(h.src||"the publisher")})</p>`).join("");
 return `<div class="rd nomove">${close}<div class="kick">${esc(d.league)}${d.venue?" · "+esc(d.venue):""}</div>${head}${scorers}${g&&g.state==="in"?`<p class="meta" style="justify-content:center">updates every 20 seconds</p>`:""}${bc}${hls}<h3 class="lg">Key events <span class="mm" style="text-transform:none;letter-spacing:0">· tap one for the commentary</span></h3>${evHtml}${sts}${com}${lu}</div>`}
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
const lapTxt=l=>{const n=Number(l.lap);if(!n)return "";if(!l.total)return " · Lap "+n;const left=l.total-n;return " · Lap "+n+" of "+l.total+(left>0?" · "+left+" to go":left===0?" · final lap":"")};
function f1LiveHtml(){const l=f1live&&f1live.live;if(!l)return "";
 return `<div class="livecov"><h3 class="lg"><span class="livedot"></span>Live now · ${esc(l.name)}${lapTxt(l)}</h3>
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
const WXC={0:"Clear ☀️",1:"Mostly clear 🌤️",2:"Partly cloudy ⛅",3:"Overcast ☁️",45:"Fog 🌫️",48:"Fog 🌫️",51:"Light drizzle 🌦️",53:"Drizzle 🌦️",55:"Heavy drizzle 🌧️",56:"Freezing drizzle 🌧️",57:"Freezing drizzle 🌧️",61:"Light rain 🌧️",63:"Rain 🌧️",65:"Heavy rain 🌧️",66:"Freezing rain 🌧️",67:"Freezing rain 🌧️",71:"Light snow 🌨️",73:"Snow 🌨️",75:"Heavy snow ❄️",77:"Snow grains 🌨️",80:"Showers 🌦️",81:"Showers 🌦️",82:"Heavy showers ⛈️",85:"Snow showers 🌨️",86:"Snow showers 🌨️",95:"Thunderstorm ⛈️",96:"Thunderstorm, hail ⛈️",99:"Thunderstorm, hail ⛈️"};
const wxFrom=d=>{const c=d.current,dl=d.daily;return {now:{temp:c.temperature_2m,feels:c.apparent_temperature,humidity:c.relative_humidity_2m,wind:c.wind_speed_10m,text:WXC[c.weather_code]||""},
 days:dl.time.map((t,i)=>({date:t,text:WXC[dl.weather_code[i]]||"",max:dl.temperature_2m_max[i],min:dl.temperature_2m_min[i],rain:dl.precipitation_probability_max?dl.precipitation_probability_max[i]:null}))}};
// the server is the backup: one city at a time
function serverWx(p){const fail=m=>{wx[pk(p)]={error:m,t:Date.now()};if(view==="weather")render();setTimeout(()=>{if(view==="weather")loadWx()},25000)};
 fetch("/api/weather?lat="+p[1]+"&lon="+p[2]).then(r=>r.json()).then(d=>{if(d.error)return fail(d.error);wx[pk(p)]={...d,t:Date.now()};if(view==="weather")render()}).catch(()=>fail("server not reachable"))}
// the phone asks Open-Meteo directly, for all cities in a single request, so the server's shared address is never rate-limited
async function loadWx(){const need=places.filter(p=>{const c=wx[pk(p)];return !(c&&Date.now()-c.t<(c.error?20000:600000))});if(!need.length)return;
 try{const u="https://api.open-meteo.com/v1/forecast?latitude="+need.map(p=>p[1]).join(",")+"&longitude="+need.map(p=>p[2]).join(",")+"&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=auto&forecast_days=7";
  const r=await fetch(u);if(!r.ok)throw new Error("HTTP "+r.status);let d=await r.json();if(!Array.isArray(d))d=[d];
  need.forEach((p,i)=>{if(d[i]&&d[i].current&&d[i].daily)wx[pk(p)]={...wxFrom(d[i]),t:Date.now()};else serverWx(p)});if(view==="weather")render()}
 catch(e){need.forEach(serverWx)}}
async function geoSearch(q){let d=null;
 try{const r=await fetch("https://geocoding-api.open-meteo.com/v1/search?name="+encodeURIComponent(q)+"&count=6&language=en&format=json");if(!r.ok)throw 0;const j=await r.json();d=(j.results||[]).map(x=>({n:[x.name,x.admin1,x.country].filter(Boolean).join(", "),lat:x.latitude,lon:x.longitude}))}
 catch(e){try{d=await fetch("/api/geocode?q="+encodeURIComponent(q)).then(r=>r.json())}catch(e2){d=[]}}
 wres=Array.isArray(d)?d:[];if(!wres.length)toast("No place found");render()}
function wxCard(p){const d=wx[pk(p)],ico=t=>(t||"").split(" ").pop(),rm=`<button class="act" data-a="wrm" data-l="${encodeURIComponent(pk(p))}">✕</button>`;
 if(!d)return `<div class="wxc"><h3>${esc(p[0])}${rm}</h3><p class="meta">Loading…</p></div>`;
 if(d.error)return `<div class="wxc"><h3>${esc(p[0])}${rm}</h3><p class="meta">Weather is unavailable right now (${esc(d.error)}). Trying again in a few seconds…</p></div>`;
 return `<div class="wxc notranslate"><h3>${esc(p[0])}${rm}</h3><div><span class="wxn">${Math.round(d.now.temp)}°</span> ${esc(d.now.text)}</div>
 <div class="meta">Feels ${Math.round(d.now.feels)}° · wind ${Math.round(d.now.wind)} km/h · humidity ${d.now.humidity}%</div>
 <div class="wxd">${d.days.map(x=>`<div>${new Date(x.date+"T12:00").toLocaleDateString([],{weekday:"short"})}<b>${ico(x.text)}</b>${Math.round(x.max)}°/${Math.round(x.min)}°${x.rain!=null?`<br>${x.rain}%`:""}</div>`).join("")}</div></div>`}
function loadLeagues(){fetch("/api/leagues").then(r=>r.json()).then(d=>{leagues=d;if(view==="sports")render();else updateLive()}).catch(()=>{})}
function loadHealth(){fetch("/api/health").then(r=>r.json()).then(d=>{health=d;if(view==="health")render()}).catch(()=>{})}
document.getElementById("today").textContent=new Date().toLocaleDateString([],{weekday:"long",day:"numeric",month:"long",year:"numeric"});
fromHash();render();load(true);loadScores();loadLeagues();if("serviceWorker" in navigator)navigator.serviceWorker.register("/sw.js").catch(()=>{});setInterval(()=>load(false),60000);setInterval(loadScores,30000);setInterval(()=>{if(view==="sports"&&sub==="f1")loadF1Live()},10000);
function gt(){new google.translate.TranslateElement({pageLanguage:"en",autoDisplay:false,includedLanguages:"en,de,it,fr,es,pt,nl,pl,tr,ru,uk,ar,zh-CN,ja,ko,hi"},"google_translate_element")}
</script>
<script src="https://translate.google.com/translate_a/element.js?cb=gt"></script>
</body></html>"""


def make_icon(name):
    """The app icons (your globe + cloud logo), stored inside this file so the site needs no extra files."""
    return base64.b64decode(ICONS.get(name) or ICONS["192"])


MANIFEST = json.dumps({"name": "The World Desk", "short_name": "World Desk", "start_url": "/", "display": "standalone",
                       "background_color": "#fbfaf7", "theme_color": "#b3121b",
                       "icons": [{"src": "/icon-m192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
                                 {"src": "/icon-m512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]}).encode()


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
            body, ctype = make_icon(self.path.split("/icon-", 1)[1].split(".")[0]), "image/png"
        elif self.path.startswith("/api/countries"):
            body, ctype = json.dumps(countries_api()).encode(), "application/json"
        elif self.path.startswith("/api/place"):
            body, ctype = json.dumps(place_api(self.path)).encode(), "application/json"
        elif self.path.startswith("/api/route"):
            body, ctype = json.dumps(route_api(self.path)).encode(), "application/json"
        elif self.path.startswith("/api/cryptonews"):
            body, ctype = json.dumps(crypto_news()).encode(), "application/json"
        elif self.path.startswith("/api/movers"):
            body, ctype = json.dumps(movers_api(self.path)).encode(), "application/json"
        elif self.path.startswith("/api/stocknews"):
            body, ctype = json.dumps(stocknews_api(self.path)).encode(), "application/json"
        elif self.path.startswith("/api/stocksearch"):
            body, ctype = json.dumps(stocksearch_api(self.path)).encode(), "application/json"
        elif self.path.startswith("/api/stock"):
            body, ctype = json.dumps(stock_api(self.path)).encode(), "application/json"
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

    def do_POST(self):
        if not self.authorized():
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="The World Desk"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if not self.path.startswith("/api/translate"):
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 60000)
            req = json.loads(self.rfile.read(n) or b"{}")
            texts = [str(x)[:1500] for x in (req.get("texts") or [])][:60]
            out = translate_batch(texts, str(req.get("to") or "en"))
        except Exception as e:
            print("translate failed:", e)
            out = []
        body = json.dumps({"out": out}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


ICONS = {
    "m512": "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",
    "m192": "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",
    "192": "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",
    "180": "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",
}


if __name__ == "__main__":
    print(f"Fetching news... then open http://localhost:{PORT}" + ("  (password protected)" if PASSWORD else ""))
    threading.Thread(target=refresher, daemon=True).start()
    threading.Thread(target=score_refresher, daemon=True).start()
    threading.Thread(target=get_countries, daemon=True).start()  # load the country list in the background so the Globe tab is ready
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
