# AidJobHub

A static job board that refreshes itself. A Python script collects vacancies into `jobs.json`; `index.html` displays them with search and filters.

## Files
- `fetch_jobs.py` – collects jobs from each source into `jobs.json` (standard library only)
- `config.json` – turn sources on or off, choose which agencies to pull from ReliefWeb
- `index.html`, `style.css`, `app.js` – the website (reads `jobs.json`). The list shows 20 jobs per page. Keep all three together; a security rule in `index.html` only allows scripts and styles from these files.
- `update-jobs.yml` – GitHub Actions schedule, every 6 hours and after changes to `fetch_jobs.py` or `config.json` (put it at `.github/workflows/update-jobs.yml`)
- `sitemap.xml`, `robots.txt` – for search engines; keep them at the top level of the repo
- `test_fetch.py` – offline parser tests (`python test_fetch.py`)

## Sources
1. **UN Careers RSS** (`https://careers.un.org/jobfeed`) – works with no key. Covers UN Secretariat and the many entities that post there.
2. **ReliefWeb API** – lists jobs from a very wide range of UN agencies and NGOs (UNDP, UNICEF, WFP, UNHCR and many more). By default the script pulls every organization ReliefWeb lists, up to `max_pages` x `page_size` jobs. To restrict it, put organization short names in `only_sources` in `config.json`. Each job is tagged "UN system" or "NGO / other" by matching names against a list of UN names and acronyms; this is a heuristic, so a few agencies may be tagged wrongly. Extend `UN_ACRONYM` in `fetch_jobs.py` if you spot one. ReliefWeb requires an approved `appname` on every request. Request one from ReliefWeb (see https://apidoc.reliefweb.int/), then set it as the `RELIEFWEB_APPNAME` environment variable. Without it, this source is skipped and the site still works with UN Careers only.
3. **UNvacancies.org RSS (switched off: `"enabled": false` in `config.json`)** (`https://unvacancies.org/feed.xml`) – a free public feed of the 50 newest vacancies, refreshed hourly, with no account needed. It has no deadline or location fields, so those jobs show "No deadline listed". Duplicates across sources are removed: UNvacancies links that end in a UN Careers id, and the same title + organization listed by two different sources, are shown once. Separate posts with the same title inside one source (for example several "Intern" posts at different duty stations) are all kept. Organization names differ between sources, so some duplicates can still slip through.

UN Careers gives only a city, so `COUNTRY` in `fetch_jobs.py` adds the country ("Addis Ababa, Ethiopia") to make country searches work. Cities not in that list show without a country; add them to the list.

## Sources checked and not used
- **Inspira (inspira.un.org):** I found no public job feed. The UN Secretariat's public listings are on careers.un.org, which feeds source 1. I could not confirm Inspira's current role beyond what UN HR pages say about it being a recruitment system for hiring managers and applicants with accounts.
- **UNjobnet.org:** its terms of use prohibit automated access and bulk copying.
- **UNICEF (PageUp portal):** an HTML listing with no feed that I could find; scraping it is possible but fragile, and I have not checked its terms.
- **UNDP, WFP, UNHCR portals:** no feed found. These agencies' jobs generally appear on ReliefWeb.

## Run locally
```
python fetch_jobs.py
python -m http.server 8000
```
Open http://localhost:8000. (Opening `index.html` directly will not work because browsers block `file://` loading.)

## Free hosting with automatic updates
1. Create a GitHub repository and upload all files, with the workflow at `.github/workflows/update-jobs.yml`.
2. Repository Settings > Secrets and variables > Actions: add `RELIEFWEB_APPNAME` (optional).
3. Settings > Pages: deploy from the main branch.
4. Run the "Update jobs" workflow once by hand (Actions tab). After that it refreshes every 6 hours.

## Adding another portal
Write a function that returns a list of job dicts (fields: `id, source, title, organization, location, level, level_group, category, posted, deadline, url`) and register it in `SOURCES` and `label` in `fetch_jobs.py`. Check each portal's terms of use and robots rules before scraping it.

## Things to verify
- The ReliefWeb request fields, the `offset` paging and the `only_sources` filter in `fetch_reliefweb` follow my understanding of the API; confirm them against https://api.reliefweb.int/v2/swagger/api once your appname is approved.
- Action versions in the workflow (`checkout@v4`, `setup-python@v5`) should be checked against current GitHub docs.

## Custom domain, email and Google (what this project used)
- GitHub Pages custom domain: verify the domain in your GitHub account settings (TXT record `_github-pages-challenge-USERNAME`), then set it in the repo's Settings > Pages. Cloudflare DNS: four A records on `@` and a `www` CNAME to `USERNAME.github.io`, all set to **DNS only** (the proxy made GitHub's check fail).
- Email: Cloudflare Email Routing forwards `contact@yourdomain` to your own inbox. It receives and forwards only. A DMARC TXT record (`_dmarc`, `v=DMARC1; p=quarantine; pct=100`) protects against fake mail from the domain.
- Google Search Console: add the domain as a Domain property (TXT record at `@`), submit the full sitemap address (`https://yourdomain/sitemap.xml`) and request indexing. Indexing takes days or weeks.

## Field filter

Each job gets a broad `field` (Health & nutrition, Logistics & supply chain, Finance & audit, and so on) in `fetch_jobs.py` (`field_of`).
It uses the UN Careers category when there is one, otherwise keywords in the title, otherwise "Other". Edit `CATEGORY_FIELD` and `TITLE_FIELD` to change the grouping.
The old Source filter was removed; each card still shows "via <source>".
