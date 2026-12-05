"""Pre-renders job listings into plain HTML so the site shows jobs without JavaScript
(search engines, link previews, slow phones). Run after fetch_jobs.py; it is called from there too.
Standard library only."""
import html
import json
import re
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
    tags = '<span class="tags"><span class="badge%s">%s</span>%s%s</span>' % (
        " ngo" if ngo else "", "NGO / other" if ngo else "UN system",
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
    return new != page


if __name__ == "__main__":
    print("index.html updated" if build() else "index.html unchanged (markers missing or same content)")
