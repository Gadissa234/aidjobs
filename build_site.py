"""Pre-renders job listings into plain HTML so the site shows jobs without JavaScript
(search engines, link previews, slow phones). Run after fetch_jobs.py; it is called from there too.
Standard library only."""
import html
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE_LINKS = {"UN Careers": "https://careers.un.org", "ReliefWeb": "https://reliefweb.int",
                "UNvacancies": "https://unvacancies.org"}
START, END = "<!--JOBS_START-->", "<!--JOBS_END-->"
HOME_LIMIT = 20


def safe_url(u):
    return u if re.match(r"^https?://", u or "", re.I) else "#"


def e(x):
    return html.escape(x or "", quote=True)


def card_html(j):
    ngo = j.get("org_type") == "NGO / other"
    parts = ['<article class="job%s">' % (" ngo" if ngo else "")]
    parts.append('<h2><a href="%s" target="_blank" rel="noopener noreferrer">%s</a></h2>' % (e(safe_url(j.get("url"))), e(j.get("title"))))
    meta = []
    if j.get("organization"):
        meta.append('<span class="org">%s</span>' % e(j["organization"]))
    if j.get("location"):
        meta.append("<span>\U0001F4CD %s</span>" % e(j["location"]))
    if j.get("category"):
        meta.append("<span>%s</span>" % e(j["category"]))
    parts.append('<div class="meta">%s</div>' % "".join(meta))
    src = j.get("source", "")
    via = ('<a class="via" href="%s" target="_blank" rel="noopener noreferrer">via %s</a>' % (e(SOURCE_LINKS[src]), e(src))
           if src in SOURCE_LINKS else '<span class="via">via %s</span>' % e(src))
    ct = j.get("contract_type")
    tags = '<span class="tags"><span class="badge%s">%s</span>%s%s%s</span>' % (
        " ngo" if ngo else "", "NGO / other" if ngo else "UN system",
        '<span class="badge">%s</span>' % e(ct) if ct and ct not in ("Staff", "Not stated") else "",
        '<span class="badge">%s</span>' % e(j["level"]) if j.get("level") else "", via)
    if j.get("deadline"):
        dl = "Closes " + e(j["deadline"])
        if j.get("deadline_time"):
            dl += "<small>at %s</small>" % e(j["deadline_time"])
    else:
        dl = "No deadline listed"
    parts.append('<div class="row">%s<span class="deadline">%s</span><a class="apply" href="%s" target="_blank" rel="noopener noreferrer">View &amp; apply →</a></div>'
                 % (tags, dl, e(safe_url(j.get("url")))))
    parts.append("</article>")
    return "".join(parts)


def open_jobs(jobs, today=None):
    today = today or date.today().isoformat()
    live = [j for j in jobs if not j.get("deadline") or j["deadline"] >= today]
    return sorted(live, key=lambda j: (j.get("deadline") or "9999-12-31", j["title"].lower()))


def list_block(jobs, limit=HOME_LIMIT, today=None):
    live = open_jobs(jobs, today)
    cards = "\n".join(card_html(j) for j in live[:limit])
    note = ('<p class="count">Showing the %d jobs closing soonest of %d open vacancies. '
            'Turn on JavaScript to search, filter and see them all, or follow the <a href="feed.xml">RSS feed</a>.</p>'
            % (min(limit, len(live)), len(live)))
    return "%s\n%s\n%s\n%s" % (START, cards, note, END)


def inject(page, block):
    """Replace everything between the markers; return the page unchanged if the markers are missing."""
    if START not in page or END not in page:
        return page
    a, b = page.index(START), page.index(END) + len(END)
    return page[:a] + block + page[b:]


def build(jobs=None):
    if jobs is None:
        jobs = json.loads((ROOT / "jobs.json").read_text(encoding="utf-8"))["jobs"]
    p = ROOT / "index.html"
    page = p.read_text(encoding="utf-8")
    new = inject(page, list_block(jobs))
    if new != page:
        p.write_text(new, encoding="utf-8")
    slugs = build_country_pages(jobs)
    write_sitemap(slugs)
    return new != page


# ---------- country pages: /jobs/<country>/ ----------
SITE = "https://aidjobhub.com/"
AFRICA = [
    "Algeria", "Angola", "Benin", "Botswana", "Burkina Faso", "Burundi", "Cabo Verde", "Cameroon",
    "Central African Republic", "Chad", "Comoros", "Congo", "Côte d'Ivoire", "Democratic Republic of the Congo",
    "Djibouti", "Egypt", "Equatorial Guinea", "Eritrea", "Eswatini", "Ethiopia", "Gabon", "Gambia", "Ghana",
    "Guinea", "Guinea-Bissau", "Kenya", "Lesotho", "Liberia", "Libya", "Madagascar", "Malawi", "Mali",
    "Mauritania", "Mauritius", "Morocco", "Mozambique", "Namibia", "Niger", "Nigeria", "Rwanda",
    "Sao Tome and Principe", "Senegal", "Seychelles", "Sierra Leone", "Somalia", "South Africa", "South Sudan",
    "Sudan", "Tanzania", "United Republic of Tanzania", "Togo", "Tunisia", "Uganda", "Zambia", "Zimbabwe"]
OTHER = [
    "Afghanistan", "Argentina", "Austria", "Azerbaijan", "Bangladesh", "Belgium", "Belize", "Brazil", "Canada",
    "Chile", "China", "Colombia", "Cyprus", "Czechia", "Denmark", "Fiji", "France", "Germany", "Guatemala",
    "Haiti", "India", "Iraq", "Italy", "Jamaica", "Jordan", "Lebanon", "Mexico", "Micronesia", "Myanmar",
    "Nepal", "Netherlands", "North Macedonia", "Pakistan", "Palestine", "Panama", "Paraguay", "Philippines",
    "Solomon Islands", "South Korea", "Spain", "Switzerland", "Syria", "Thailand", "Turkey",
    "Ukraine", "United Arab Emirates", "United States", "Uzbekistan", "Venezuela", "Yemen"]
KNOWN = set(AFRICA) | set(OTHER)
MIN_JOBS = 3        # a country page is created once it has this many open jobs
MAX_ON_PAGE = 100


def slugify(name):
    t = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def countries_of(job):
    parts = [p.strip() for p in (job.get("location") or "").split(",")]
    return [p for p in dict.fromkeys(parts) if p in KNOWN]


def group_by_country(jobs, today=None):
    groups = {}
    for j in open_jobs(jobs, today):
        for c in countries_of(j):
            groups.setdefault(c, []).append(j)
    return groups


FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%230a6ea6'/%3E"
           "%3Cpath d='M9 23 16 8l7 15M12 19h8' fill='none' stroke='white' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E")


def shell(prefix, path, title, desc, current, body):
    nav = " ".join('<a href="%s"%s>%s</a>' % (prefix + h, ' aria-current="page"' if k == current else "", t)
                   for h, t, k in [("./", "Jobs", "jobs"), ("jobs/", "Countries", "countries"),
                                   ("about.html", "About", "about"), ("contact.html", "Contact", "contact"),
                                   ("feed.xml", "RSS", "rss")]).replace('href="./"', 'href="%s"' % (prefix or "./"))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{SITE}{path}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="AidJobHub">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{SITE}{path}">
<meta name="twitter:card" content="summary">
<link rel="icon" href="{FAVICON}">
<link rel="stylesheet" href="{prefix}style.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="hero">
  <div class="hero-in">
    <div class="topbar">
      <a class="brand" href="{prefix or './'}">
        <svg class="logo" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8"></rect><path d="M9 23 16 8l7 15M12 19h8"></path></svg>
        <span><span class="name">AidJobHub</span><span class="tag">UN and NGO vacancies in one place, with a focus on Africa</span></span>
      </a>
      <nav class="nav" aria-label="Main">{nav}</nav>
    </div>
    <div class="notice" role="note"><strong>Beware of scams.</strong> The UN charges no fees at any stage of recruitment. Apply only through the official link on each posting. AidJobHub is independent and is not affiliated with the UN or any listed organization.</div>
  </div>
</header>
<main id="main">
{body}
</main>
<footer>
  <p class="foot-links">Built by Gadissa Gudissa · <a href="https://github.com/Gadissa234" target="_blank" rel="noopener noreferrer">GitHub</a><br>
    <a href="{prefix}about.html">About</a> · <a href="{prefix}contact.html">Contact</a> · <a href="{prefix}privacy.html">Privacy</a> · <a href="{prefix}terms.html">Terms</a> · <a href="{prefix}jobs/">Jobs by country</a> · <a href="{prefix}feed.xml">RSS feed</a></p>
</footer>
</body>
</html>
"""


def country_page(country, jobs, generated=None):
    slug = slugify(country)
    n = len(jobs)
    shown = jobs[:MAX_ON_PAGE]
    if n:
        title = "UN and NGO jobs in %s – AidJobHub" % country
        desc = "%d open UN and NGO vacancies in %s, collected from public sources. Each listing links to the official posting." % (n, country)
        cards = "\n".join(card_html(j) for j in shown)
        more = ('<p class="count">Showing the %d jobs closing soonest. <a href="../../#place=%s">Search all vacancies</a>.</p>' % (len(shown), e(country.replace(" ", "+")))) if n > len(shown) else ""
        lead = "%d open vacancies in %s, closing soonest first." % (n, e(country))
    else:
        title = "UN and NGO jobs in %s – AidJobHub" % country
        desc = "UN and NGO vacancies in %s collected by AidJobHub. There are no open listings at the moment." % country
        cards, more = "", ""
        lead = "There are no open vacancies in %s right now. Check back soon, or <a href=\"../../\">browse all jobs</a>." % e(country)
    body = ('  <div class="panel page">\n    <p class="muted"><a href="../">All countries</a></p>\n    <h1>UN and NGO jobs in %s</h1>\n'
            '    <p class="lead">%s</p>\n    <p class="muted">Collected automatically from public sources and refreshed about every 6 hours. Always apply through the official link.</p>\n  </div>\n'
            '  <div id="list">\n%s\n%s\n  </div>') % (e(country), lead, cards, more)
    return slug, shell("../../", "jobs/%s/" % slug, title, desc, "countries", body)


def hub_page(counts):
    def block(names):
        items = "".join('<li><a href="%s/">%s</a> <span class="muted">(%d)</span></li>' % (slugify(c), e(c), counts[c]) for c in names)
        return '<ul class="countries">%s</ul>' % items if items else "<p>None yet.</p>"
    africa = sorted((c for c in counts if c in AFRICA), key=lambda c: (-counts[c], c))
    other = sorted((c for c in counts if c not in AFRICA), key=lambda c: (-counts[c], c))
    body = ('  <div class="panel page">\n    <h1>UN and NGO jobs by country</h1>\n'
            '    <p class="lead">Open vacancies grouped by country. The number in brackets is how many are open now.</p>\n'
            '    <h2>Africa</h2>\n    %s\n    <h2>Other countries</h2>\n    %s\n'
            '    <p class="muted">A country appears here once it has at least %d open jobs. Many jobs have no country listed and are only on the <a href="../">main list</a>.</p>\n  </div>') % (block(africa), block(other), MIN_JOBS)
    return shell("../", "jobs/", "UN and NGO jobs by country – AidJobHub",
                 "Browse open UN and NGO vacancies by country, with Africa first.", "countries", body)


def build_country_pages(jobs, today=None):
    groups = group_by_country(jobs, today)
    jobs_dir = ROOT / "jobs"
    existing = {p.parent.name for p in jobs_dir.glob("*/index.html")} if jobs_dir.exists() else set()
    counts, written = {}, []
    names = {c for c, js in groups.items() if len(js) >= MIN_JOBS} | {c for c in KNOWN if slugify(c) in existing}
    for c in sorted(names):
        js = groups.get(c, [])
        slug, page = country_page(c, js)
        d = jobs_dir / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(page, encoding="utf-8")
        counts[c] = len(js)
        written.append(slug)
    if counts:
        (jobs_dir / "index.html").write_text(hub_page(counts), encoding="utf-8")
    return written


STATIC_PAGES = ["", "about.html", "contact.html", "privacy.html", "terms.html"]


def write_sitemap(slugs):
    urls = [SITE + p for p in STATIC_PAGES] + ([SITE + "jobs/"] + [SITE + "jobs/%s/" % s for s in sorted(slugs)] if slugs else [])
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s</urlset>\n' % "".join(
        "  <url>\n    <loc>%s</loc>\n  </url>\n" % e(u) for u in urls)
    (ROOT / "sitemap.xml").write_text(xml, encoding="utf-8")


if __name__ == "__main__":
    print("index.html updated" if build() else "index.html unchanged (markers missing or same content)")
