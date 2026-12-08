#!/usr/bin/env python3
"""Fetch UN-system vacancies from several sources and write jobs.json.

Sources (see config.json):
  * un_careers  - official UN Careers RSS feed (UN Secretariat + many entities)
  * reliefweb   - ReliefWeb jobs API, filtered to UN agencies (needs an approved appname)

Each source is isolated: if one fails, its previous entries are kept and the
error is recorded in jobs.json -> meta.sources.
"""
import json
import os
import re
import sys
import time
import html
from email.utils import parsedate_to_datetime
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "jobs.json"
FEED = ROOT / "feed.xml"
CONFIG = ROOT / "config.json"
UA = "AidJobHub/1.0 (+https://aidjobhub.com; contact@aidjobhub.com)"
TIMEOUT = 90
KEEP_EXPIRED_DAYS = 7


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def http(url, data=None, headers=None, retries=3):
    h = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        h.update(headers)
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers=h)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return r.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"request failed for {url}: {last}")


def tidy_place(s):
    """UN Careers sends duty stations in capitals; make them readable."""
    s = (s or "").strip()
    return s.title() if s.isupper() else s


COUNTRY = {
    "Abu Dhabi": "United Arab Emirates", "Addis Ababa": "Ethiopia", "Amman": "Jordan", "HQ Amman": "Jordan",
    "FO Jordan": "Jordan", "FO Syria": "Syria", "Daraa": "Syria", "Baku": "Azerbaijan", "Bamyan": "Afghanistan",
    "Kabul": "Afghanistan", "Bangkok": "Thailand", "Bangui": "Central African Republic", "Beijing": "China",
    "Beirut": "Lebanon", "LEB - Other cities": "Lebanon", "Belmopan": "Belize", "Bern": "Switzerland",
    "Geneva": "Switzerland", "Bogota": "Colombia", "Bonn": "Germany", "Brasilia": "Brazil",
    "Rio De Janeiro": "Brazil", "Brindisi": "Italy", "Rome": "Italy", "Brussels": "Belgium",
    "Buenos Aires": "Argentina", "Cairo": "Egypt", "Caracas": "Venezuela", "Copenhagen": "Denmark",
    "Dakar": "Senegal", "Entebbe": "Uganda", "Gebze": "Turkey", "Istanbul": "Turkey", "Gonaives": "Haiti",
    "Port-Au-Prince": "Haiti", "Guatemala City": "Guatemala", "Honiara": "Solomon Islands",
    "Incheon City": "South Korea", "Juba": "South Sudan", "Malakal": "South Sudan", "Khartoum": "Sudan",
    "Port Sudan": "Sudan", "Kingston": "Jamaica", "Mexico City": "Mexico", "Mogadishu": "Somalia",
    "Montreal": "Canada", "Mosul": "Iraq", "Nairobi": "Kenya", "New Delhi": "India", "New York": "United States",
    "Washington": "United States", "Nicosia": "Cyprus", "Panama City": "Panama", "PAN - Other cities": "Panama",
    "PAR - Other cities": "Paraguay", "Paris": "France", "Pohnpei (Ponape)": "Micronesia", "Prague": "Czechia",
    "Sabha": "Libya", "Tunis": "Tunisia", "Santiago": "Chile", "Sao Tome": "Sao Tome and Principe",
    "Skopje": "North Macedonia", "Suva": "Fiji", "Tashkent": "Uzbekistan", "The Hague": "Netherlands",
    "Valencia": "Spain", "Vienna": "Austria", "Gaza": "Palestine", "Hebron": "Palestine",
    "Ramallah": "Palestine", "FO West Bank": "Palestine",
}
# Left without a country on purpose: Abyei, Jerusalem, East Jerusalem, Other (disputed or unclear).


def add_country(place):
    """'Addis Ababa' -> 'Addis Ababa, Ethiopia' so country searches work. Unknown places stay as they are."""
    if place == "Tripoli (Libya)":
        return "Tripoli, Libya"
    c = COUNTRY.get(place)
    return f"{place}, {c}" if c else place


def level_group(level):
    l = (level or "").upper().strip()
    if l.startswith(("P-", "D-", "P", "D")) and re.match(r"^[PD]-?\d", l):
        return "Professional & Director"
    if re.match(r"^G-?\d", l):
        return "General Service"
    if l.startswith("NO"):
        return "National Officer"
    if l.startswith("FS"):
        return "Field Service"
    if l.startswith("CON"):
        return "Consultant"
    if re.match(r"^I-?\d", l):
        return "Internship"
    return "Other"


def type_to_group(t):
    t = (t or "").lower()
    if "consult" in t:
        return "Consultant"
    if "intern" in t:
        return "Internship"
    if "volunt" in t:
        return "Volunteer"
    if "job" in t:
        return "Staff / Other"
    return "Other"


STAFF_GROUPS = {"Professional & Director", "General Service", "National Officer", "Field Service", "Staff / Other"}


def contract_type(job):
    """Staff / Consultant / Internship / Volunteer / Not stated, from the level group (and an explicit UN Volunteer title)."""
    g = job.get("level_group") or ""
    if g in ("Consultant", "Internship", "Volunteer"):
        return g
    if re.search(r"\bUN Volunteers?\b|\bUNV\b", job.get("title") or ""):
        return "Volunteer"
    if g in STAFF_GROUPS:
        return "Staff"
    return "Not stated"


# Broad "field" groups for the Field filter. UN Careers gives a job category; other sources give none,
# so jobs without a mapped category are placed by keywords in the title, else "Other".
FIELD_ORDER = ["Programme & project management", "Health & nutrition", "Humanitarian & human rights",
               "Logistics & supply chain", "Finance & audit", "Administration & HR", "Legal, political & security",
               "Environment & climate", "Economics & development", "IT & data", "Communications & languages",
               "Engineering & facilities", "Education", "Other"]
CATEGORY_FIELD = {
    "Programme Management": 0, "Inspection and Evaluation": 0,
    "Medical": 1,
    "Humanitarian Affairs": 2, "Human Rights Affairs": 2,
    "Logistics and Supply Chain": 3, "Procurement": 3, "Transportation": 3, "Aviation": 3, "Property and Asset Management": 3,
    "Finance": 4, "Audit": 4, "Investment Management": 4,
    "Administration": 5, "Human Resources": 5, "Public Administration": 5, "Conference Services": 5, "Protocol": 5,
    "Legal Affairs": 6, "Political Affairs": 6, "Rule of Law": 6, "Investigation": 6, "Security": 6, "Safety": 6,
    "Drug Control and Crime Prevention": 6, "Ombudsman": 6,
    "Environmental Affairs": 7,
    "Economic Affairs": 8, "Statistics": 8, "Sustainable Development": 8, "Social Affairs": 8,
    "Population Affairs": 8, "Human Settlements": 8,
    "Information Management Systems and Technology": 9, "Telecommunications Technology": 9, "Data Analytics and Management": 9,
    "Public Information": 10, "Language": 10,
    "Engineering": 11, "Facilities Management": 11,
    "Education": 12,
}
TITLE_FIELD = [  # first match wins
    (1, r"health|medical|nurs|nutrition|doctor|physician|clinic|epidemi|immuni|vaccin|midwi|\bwash\b"),
    (3, r"logistic|supply|procurement|warehouse|fleet|\bdriver\b"),
    (4, r"financ|budget|account|audit|treasury|payroll"),
    (5, r"human resources?|\bhr\b|administrat"),
    (6, r"legal|counsel|lawyer|security|political|investigat"),
    (2, r"protection|humanitarian|human rights|refugee|gender|child|\bgbv\b|emergency|migration|\bcash\b"),
    (7, r"environment|climate|biodivers|forest|energy|\bwater\b"),
    (9, r"\bit\b|software|\bdata\b|digital|information (?:management|technology|systems)|developer|cyber|\bgis\b"),
    (10, r"communicat|public information|media|translat|interpret|editor|language|advocacy"),
    (11, r"engineer|construction|infrastructure|facilit"),
    (12, r"education|teacher|learning|school"),
    (8, r"econom|statistic|research|policy|development|urban|housing|demograph"),
    (0, r"programme|program\b|project|monitoring|evaluation|\bm&e\b"),
]


def field_of(job):
    """One broad field (see FIELD_ORDER) from the UN Careers category, else from keywords in the title."""
    i = CATEGORY_FIELD.get((job.get("category") or "").strip())
    if i is None:
        t = (job.get("title") or "").lower()
        for idx, pat in TITLE_FIELD:
            if re.search(pat, t):
                i = idx
                break
    return FIELD_ORDER[i] if i is not None else "Other"


UN_NAME = re.compile(r"united nations", re.IGNORECASE)
UN_ACRONYM = re.compile(  # case-sensitive on purpose: avoids matching words like "Unite"
    r"\b(UN|UNDP|UNICEF|WFP|UNHCR|FAO|WHO|ILO|IFAD|UNIDO|UNAIDS|UNRWA|UNODC|UNDRR|UNEP|"
    r"UNESCO|UNFPA|UNOPS|UNCDF|UNCTAD|UNV|OCHA|OHCHR|ITU|IAEA|WMO|ICAO|UPU|WIPO|IOM|"
    r"UNITAR|UNU|UNMAS|UNSSC|UNWTO|IMO|UNOG|UNON|UNOV|MONUSCO|UNMISS|UNIFIL|MINUSCA|"
    r"UNAMA|UNSOM|UNISFA)\b")


def org_type(*names):
    """Heuristic: UN system vs NGO/other. Names are matched against a list of UN names/acronyms."""
    hit = any(UN_NAME.search(n or "") or UN_ACRONYM.search(n or "") for n in names)
    return "UN system" if hit else "NGO / other"


def parse_mdy(text):
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", text or "")
    if not m:
        return None
    mo, d, y = map(int, m.groups())
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def parse_deadline_time(text):
    """UN Careers gives e.g. '07/08/2026 23:59:59 PM (New York time)'.
    Returns '23:59 New York time', or None if the time or zone is missing."""
    m = re.search(r"(\d{1,2}):(\d{2}):\d{2}\s*(AM|PM)?\s*\(([^)]+)\)", text or "", re.I)
    if not m:
        return None
    hour, minute, ampm, zone = int(m.group(1)), int(m.group(2)), (m.group(3) or "").upper(), m.group(4).strip()
    if hour <= 12 and ampm:   # a real 12-hour value; hours above 12 are already 24-hour
        hour = hour % 12 + (12 if ampm == "PM" else 0)
    if hour > 23:
        return None
    return f"{hour:02d}:{minute:02d} {zone}"


def iso_date(text):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", text or "")
    return m.group(0) if m else None


# --------------------------------------------------------------------------
# source 1: UN Careers RSS
# --------------------------------------------------------------------------
def parse_description(desc):
    """The feed description is 'Key : value <br>' lines inside CDATA."""
    text = re.sub(r"(?i)<br\s*/?>", "\n", desc or "")
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    out = {}
    for line in text.splitlines():
        m = re.match(r"^\s*([A-Za-z/ ]+?)\s*:\s*(.*?)\s*$", line)
        if m:
            out[m.group(1).strip()] = m.group(2).strip()
    return out


def parse_un_careers(xml_text):
    root = ET.fromstring(xml_text)
    jobs = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        f = parse_description(item.findtext("description"))
        job_id = f.get("Job ID") or (re.search(r"/(\d+)", link) or [None, None])[1]
        if not (title and link and job_id):
            continue
        level = f.get("Level", "")
        jobs.append({
            "id": f"un-careers-{job_id}",
            "source": "UN Careers",
            "org_type": "UN system",
            "title": title,
            "organization": f.get("Department/Office", "").strip(),
            "location": add_country(tidy_place(f.get("Duty Station"))),
            "level": level,
            "level_group": level_group(level),
            "category": f.get("Job Family") or f.get("Job Network") or "",
            "posted": parse_mdy(f.get("Posted Date")),
            "deadline": parse_mdy(f.get("Deadline")),
            "deadline_time": parse_deadline_time(f.get("Deadline")),
            "url": link,
        })
    return jobs


def fetch_un_careers(cfg):
    url = cfg.get("feed_url", "https://careers.un.org/jobfeed")
    return parse_un_careers(http(url))


# --------------------------------------------------------------------------
# source 2: ReliefWeb API (requires an approved appname)
# --------------------------------------------------------------------------
def _names(value):
    """ReliefWeb returns lists of objects or strings; flatten to names."""
    if not value:
        return []
    if not isinstance(value, list):
        value = [value]
    out = []
    for v in value:
        if isinstance(v, dict):
            n = v.get("name") or v.get("shortname")
            if n:
                out.append(str(n))
        elif v:
            out.append(str(v))
    return out


def parse_reliefweb(payload):
    jobs = []
    for entry in payload.get("data", []):
        f = entry.get("fields", {})
        title = (f.get("title") or "").strip()
        url = f.get("url") or ""
        if not (title and url):
            continue
        sources = f.get("source") or []
        org, full = "", ""
        if sources and isinstance(sources[0], dict):
            full = sources[0].get("name") or ""
            org = sources[0].get("shortname") or full
        countries = _names(f.get("country"))
        cities = _names(f.get("city"))
        place = ", ".join(x for x in [", ".join(cities), ", ".join(countries)] if x)
        types = _names(f.get("type"))
        dates = f.get("date") or {}
        jobs.append({
            "id": f"reliefweb-{entry.get('id')}",
            "source": "ReliefWeb",
            "org_type": org_type(org, full),
            "title": title,
            "organization": org,
            "location": place,
            "level": ", ".join(_names(f.get("experience"))),
            "level_group": type_to_group(types[0] if types else ""),
            "category": ", ".join(_names(f.get("career_categories"))),
            "posted": iso_date(dates.get("created")),
            "deadline": iso_date(dates.get("closing")),
            "url": url,
        })
    return jobs


def fetch_reliefweb(cfg):
    appname = os.environ.get(cfg.get("appname_env", "RELIEFWEB_APPNAME"), "").strip()
    if not appname:
        raise SkipSource("no ReliefWeb appname set (env var RELIEFWEB_APPNAME)")
    page = min(int(cfg.get("page_size", 1000)), 1000)
    max_pages = int(cfg.get("max_pages", 5))
    url = f"https://api.reliefweb.int/v2/jobs?appname={urllib.parse.quote(appname)}"
    only = cfg.get("only_sources") or []   # empty list = every organization
    jobs = []
    for n in range(max_pages):
        body = {
            "limit": page,
            "offset": n * page,
            "fields": {"include": [
                "title", "url", "date.created", "date.closing", "source",
                "country", "city", "type", "career_categories", "experience",
            ]},
            "sort": ["date.closing:asc"],
        }
        if only:
            body["filter"] = {"field": "source.shortname", "value": only, "operator": "OR"}
        text = http(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        batch = parse_reliefweb(json.loads(text))
        jobs += batch
        if len(batch) < page:
            break
    return jobs


# --------------------------------------------------------------------------
# source 3: UNvacancies.org RSS (free public feed, 50 newest vacancies)
# --------------------------------------------------------------------------
def parse_unvacancies(xml_text):
    root = ET.fromstring(xml_text)
    jobs = []
    for item in root.iter("item"):
        title = html.unescape((item.findtext("title") or "").strip())
        link = (item.findtext("link") or "").strip()
        if not (title and link):
            continue
        org = html.unescape((item.findtext("category") or "").strip())
        # titles end with " – ORG"; the organization is shown separately, so drop the repeat
        m = re.match(r"^(.*\S)\s+[\u2013\u2014]\s+(.+)$", title)
        if m and org and m.group(2).strip().lower() in (org.lower(), org.lower().replace("united nations", "un")):
            title = m.group(1)
        posted = None
        try:
            posted = parsedate_to_datetime(item.findtext("pubDate")).date().isoformat()
        except (TypeError, ValueError):
            pass
        t = title.lower()
        group = ("Internship" if "intern" in t else
                 "Consultant" if "consult" in t else "Other")
        jobs.append({
            "id": "unvacancies-" + (item.findtext("guid") or link).strip().rstrip("/").split("/")[-1],
            "source": "UNvacancies",
            "org_type": org_type(org),
            "title": title,
            "organization": org,
            "location": "",
            "level": "",
            "level_group": group,
            "category": "",
            "posted": posted,
            "deadline": None,
            "url": link,
        })
    return jobs


def fetch_unvacancies(cfg):
    return parse_unvacancies(http(cfg.get("feed_url", "https://unvacancies.org/feed.xml")))


class SkipSource(Exception):
    pass


SOURCES = {"un_careers": fetch_un_careers, "reliefweb": fetch_reliefweb,
           "unvacancies": fetch_unvacancies}


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def load_previous():
    try:
        return json.loads(OUT.read_text(encoding="utf-8")).get("jobs", [])
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def dedupe(collected, cutoff):
    def norm(x):
        return re.sub(r"[^a-z0-9]", "", (x or "").lower())

    # UN Careers ids, to spot the same posting that UNvacancies also lists (its links end in the UN Careers id)
    un_ids = {j["id"].rsplit("-", 1)[-1] for j in collected if j["source"] == "UN Careers"}
    seen, pair_source, final = set(), {}, []
    for j in collected:
        if j["id"] in seen or (j.get("deadline") and j["deadline"] < cutoff):
            continue
        if j["source"] == "UNvacancies":
            m = re.search(r"(\d{5,7})/?$", j["url"])
            if m and m.group(1) in un_ids:
                continue
        # Same title + organization already listed by a DIFFERENT source = duplicate.
        # (Same source with the same title is kept: those are usually separate posts for different duty stations.)
        pair = (norm(j["title"]), norm(j.get("organization")))
        if pair[1] and pair_source.get(pair, j["source"]) != j["source"]:
            continue
        seen.add(j["id"])
        pair_source.setdefault(pair, j["source"])
        final.append(j)
    return final


def load_previous_meta():
    try:
        return json.loads(OUT.read_text(encoding="utf-8")).get("meta", {}).get("sources", {})
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def build_feed(jobs, site_url, now=None):
    """RSS 2.0 feed of the newest jobs. Items link to the original posting; no descriptions are copied."""
    from xml.sax.saxutils import escape
    now = now or datetime.now(timezone.utc)
    newest = sorted((j for j in jobs if j.get("posted")), key=lambda j: j["posted"], reverse=True)[:50]
    items = []
    for j in newest:
        bits = [j.get("organization"), j.get("location")]
        if j.get("deadline"):
            bits.append("Closes " + j["deadline"])
        desc = " | ".join(b for b in bits if b)
        try:
            pub = datetime.strptime(j["posted"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            pub = pub.strftime("%a, %d %b %Y %H:%M:%S GMT")
        except ValueError:
            continue
        items.append(
            "<item><title>%s</title><link>%s</link><guid isPermaLink=\"false\">%s</guid>"
            "<pubDate>%s</pubDate><description>%s</description></item>"
            % (escape(j["title"]), escape(j["url"]), escape(j["id"]), pub, escape(desc)))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
            "<title>AidJobHub</title><link>%s</link>"
            "<description>Newest UN and NGO vacancies collected by AidJobHub. Links go to the original postings.</description>"
            "<lastBuildDate>%s</lastBuildDate>%s</channel></rss>\n"
            % (escape(site_url), now.strftime("%a, %d %b %Y %H:%M:%S GMT"), "".join(items)))


def run():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    previous = load_previous()
    prev_meta = load_previous_meta()
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    label = {"un_careers": "UN Careers", "reliefweb": "ReliefWeb", "unvacancies": "UNvacancies"}
    collected, status = [], {}

    for key, fn in SOURCES.items():
        cfg = config.get(key, {})
        name = label[key]
        if not cfg.get("enabled", True):
            status[name] = {"ok": None, "note": "disabled"}
            collected += [j for j in previous if j["source"] == name]
            continue
        try:
            jobs = fn(cfg)
            collected += jobs
            status[name] = {"ok": True, "count": len(jobs), "updated": now_iso}
            print(f"{name}: {len(jobs)} jobs")
        except SkipSource as e:
            status[name] = {"ok": None, "note": str(e)}
            collected += [j for j in previous if j["source"] == name]
            print(f"{name}: skipped - {e}")
        except Exception as e:  # keep going; keep stale data for this source
            status[name] = {"ok": False, "error": str(e)[:300]}
            collected += [j for j in previous if j["source"] == name]
            print(f"{name}: FAILED - {e}", file=sys.stderr)

    for name, st in status.items():
        if "updated" not in st and prev_meta.get(name, {}).get("updated"):
            st["updated"] = prev_meta[name]["updated"]

    cutoff = (date.today() - timedelta(days=KEEP_EXPIRED_DAYS)).isoformat()
    final = dedupe(collected, cutoff)
    for j in final:
        j["contract_type"] = contract_type(j)
        j["field"] = field_of(j)
    final.sort(key=lambda j: (j.get("deadline") or "9999-12-31", j["title"].lower()))

    out = {
        "meta": {
            "generated_at": now_iso,
            "sources": status,
            "total": len(final),
        },
        "jobs": final,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {len(final)} jobs to {OUT.name}")
    try:   # pre-render the list into index.html; never let this break the data update
        import build_site
        build_site.build(final)
    except Exception as e:
        print(f"static build skipped: {e}", file=sys.stderr)
    FEED.write_text(build_feed(final, config.get("site_url", "https://aidjobhub.com/")), encoding="utf-8")
    # fail the run only if every enabled source failed
    if status and all(s.get("ok") is False for s in status.values() if s.get("ok") is not None):
        sys.exit(1)


if __name__ == "__main__":
    run()
