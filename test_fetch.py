import unittest
import fetch_jobs as fj

RSS = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>x</title>
<item>
<title><![CDATA[SENIOR PROGRAMME MANAGEMENT OFFICER]]></title>
<link>https://careers.un.org/jobSearchDescription/277199?language=en</link>
<guid>https://careers.un.org/jobSearchDescription/277199?language=en</guid>
<description><![CDATA[
  Level : P-5 <br>
  Job ID : 277199 <br>
  Job Network : Economic, Social and Development <br>
  Job Family : Programme Management <br>
  Department/Office : United Nations Environment Programme <br>
  Duty Station : GENEVA <br>
  Staffing Exercise : undefined <br>
  Posted Date : 06/09/2026 00:00:00 AM (New York time) <br>
  Deadline : 07/08/2026 23:59:59 PM (New York time)
]]></description>
</item>
<item>
<title><![CDATA[Telecommunications Assistant]]></title>
<link>https://careers.un.org/jobSearchDescription/278890?language=en</link>
<description><![CDATA[
  Level : CON <br>
  Job ID : 278890 <br>
  Job Network :  <br>
  Job Family :  <br>
  Department/Office : United Nations Truce Supervision Organisation <br>
  Duty Station : JERUSALEM <br>
  Posted Date : 06/17/2026 00:00:00 AM (New York time) <br>
  Deadline : 06/23/2026 23:59:59 PM (New York time)
]]></description>
</item>
<item><title>broken, no link or id</title></item>
</channel></rss>"""

RW = {"data": [{"id": "123", "fields": {
    "title": "Programme Officer", "url": "https://reliefweb.int/job/123/x",
    "date": {"created": "2026-11-20T10:00:00+00:00", "closing": "2026-12-20T23:59:59+00:00"},
    "source": [{"name": "United Nations Development Programme", "shortname": "UNDP"}],
    "country": [{"name": "Ethiopia"}], "city": ["Addis Ababa"],
    "type": [{"name": "Consultancy"}], "career_categories": [{"name": "Programme/Project Management"}],
    "experience": [{"name": "3-4 years"}]}}]}


UNV = """<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title>ICT Intern - ICT Operations &amp; Asset Management</title>
<link>https://unvacancies.org/jobs/abc123</link>
<guid isPermaLink="true">https://unvacancies.org/jobs/abc123</guid>
<pubDate>Tue, 01 Dec 2026 00:00:00 GMT</pubDate>
<description>x</description><category>IOM</category></item>
<item><title>Project Management Support Specialist</title>
<link>https://unvacancies.org/jobs/def456</link><pubDate>Mon, 30 Nov 2026 00:00:00 GMT</pubDate>
<category>UNOPS</category></item></channel></rss>"""


class Tests(unittest.TestCase):
    def test_unvacancies(self):
        jobs = fj.parse_unvacancies(UNV)
        self.assertEqual(len(jobs), 2)
        a, b = jobs
        self.assertEqual(a["id"], "unvacancies-abc123")
        self.assertEqual(a["title"], "ICT Intern - ICT Operations & Asset Management")
        self.assertEqual(a["organization"], "IOM")
        self.assertEqual(a["org_type"], "UN system")
        self.assertEqual(a["level_group"], "Internship")
        self.assertEqual(a["posted"], "2026-12-01")
        self.assertIsNone(a["deadline"])
        self.assertEqual(b["organization"], "UNOPS")

    def test_unvacancies_title_suffix(self):
        x = UNV.replace("Project Management Support Specialist</title>", "Project Management Support Specialist \u2013 UNOPS</title>")
        jobs = fj.parse_unvacancies(x)
        self.assertEqual(jobs[1]["title"], "Project Management Support Specialist")

    def test_dedupe(self):
        def J(i, src, title, org, url):
            return {"id": i, "source": src, "title": title, "organization": org, "url": url, "deadline": None}
        jobs = [J("un-careers-111111", "UN Careers", "Intern", "UNEP", "https://x/111111"),
                J("un-careers-222222", "UN Careers", "Intern", "UNEP", "https://x/222222"),
                J("unvacancies-a", "UNvacancies", "Other title", "UNEP", "https://unvacancies.org/jobs/other-title-111111"),
                J("unvacancies-b", "UNvacancies", "Intern", "UNEP", "https://unvacancies.org/jobs/intern-999999"),
                J("unvacancies-c", "UNvacancies", "Analyst", "WFP", "https://unvacancies.org/jobs/analyst-555555")]
        ids = [j["id"] for j in fj.dedupe(jobs, "2000-01-01")]
        # both UN Careers "Intern" posts stay; UNvacancies copies (by id, and by title+org) go
        self.assertEqual(ids, ["un-careers-111111", "un-careers-222222", "unvacancies-c"])

    def test_feed(self):
        import xml.etree.ElementTree as ET2
        jobs = [{"id": "a&1", "title": "Officer <P3>", "url": "https://x/y?a=1&b=2", "organization": "UNDP",
                 "location": "Nairobi, Kenya", "deadline": "2026-12-30", "posted": "2026-12-01"},
                {"id": "b", "title": "No date", "url": "https://x/z", "posted": None}]
        xml = fj.build_feed(jobs, "https://aidjobhub.com/")
        root = ET2.fromstring(xml)   # must be valid XML despite & and < in the data
        items = root.findall("./channel/item")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].findtext("title"), "Officer <P3>")
        self.assertEqual(items[0].findtext("link"), "https://x/y?a=1&b=2")

    def test_static_list(self):
        import build_site as bs
        jobs = [{"id": "1", "title": "<b>Officer</b> & Co", "url": "javascript:alert(1)", "organization": "UNDP", "location": "Nairobi, Kenya",
                 "source": "UN Careers", "org_type": "UN system", "level": "P-3", "deadline": "2026-12-30"},
                {"id": "2", "title": "Old", "url": "https://x/old", "source": "UNvacancies", "deadline": "2026-01-01"},
                {"id": "3", "title": "Open ended", "url": "https://x/3", "source": "UNvacancies", "org_type": "NGO / other"}]
        block = bs.list_block(jobs, today="2026-12-05")
        self.assertIn("&lt;b&gt;Officer&lt;/b&gt; &amp; Co", block)     # text is escaped
        self.assertNotIn("javascript:", block)                         # unsafe link replaced
        self.assertNotIn("Old", block)                                 # expired job left out
        self.assertIn("No deadline listed", block)
        page = "<div id='list'>" + bs.START + "old" + bs.END + "</div>"
        self.assertIn("Open ended", bs.inject(page, block))
        self.assertEqual(bs.inject("<p>no markers</p>", block), "<p>no markers</p>")

    def test_country_pages(self):
        import build_site as bs
        self.assertEqual(bs.slugify("Côte d'Ivoire"), "cote-d-ivoire")
        self.assertEqual(bs.slugify("South Sudan"), "south-sudan")
        j = lambda i, loc, dl="2026-12-30": {"id": i, "title": "T<%s>" % i, "url": "https://x/%s" % i, "location": loc,
                                              "source": "UN Careers", "deadline": dl}
        jobs = [j("1", "Addis Ababa, Ethiopia"), j("2", "Ethiopia"), j("3", "Dire Dawa, Ethiopia"),
                j("4", "Nairobi, Kenya"), j("5", "Nairobi, Kenya, Ethiopia"), j("6", "Juba, South Sudan", "2026-01-01"),
                j("7", "Remote")]
        groups = bs.group_by_country(jobs, "2026-12-05")
        self.assertEqual(sorted(groups), ["Ethiopia", "Kenya"])
        self.assertEqual(len(groups["Ethiopia"]), 4)        # job 5 lists both countries
        slug, page = bs.country_page("Ethiopia", groups["Ethiopia"])
        self.assertEqual(slug, "ethiopia")
        self.assertIn("T&lt;1&gt;", page)                    # escaped
        self.assertIn("4 open vacancies in Ethiopia", page)
        self.assertIn('href="../../style.css"', page)
        _, empty = bs.country_page("Kenya", [])
        self.assertIn("no open vacancies in Kenya", empty)

    def test_contract_type(self):
        for grp, title, want in [("Professional & Director", "Officer", "Staff"), ("General Service", "Clerk", "Staff"),
                                 ("National Officer", "NO", "Staff"), ("Staff / Other", "x", "Staff"),
                                 ("Consultant", "x", "Consultant"), ("Internship", "x", "Internship"),
                                 ("Volunteer", "x", "Volunteer"), ("Other", "UN Volunteer Programme Assistant", "Volunteer"),
                                 ("Other", "Volunteer Coordinator", "Not stated"), ("Other", "x", "Not stated"), (None, None, "Not stated")]:
            self.assertEqual(fj.contract_type({"level_group": grp, "title": title}), want, (grp, title))

    def test_field(self):
        for cat, title, want in [("Medical", "x", "Health & nutrition"), ("Logistics and Supply Chain", "x", "Logistics & supply chain"),
                                 ("Finance", "x", "Finance & audit"), ("HST", "Nurse", "Health & nutrition"),
                                 (None, "Senior Logistics Officer", "Logistics & supply chain"),
                                 ("", "Finance and Budget Assistant", "Finance & audit"),
                                 (None, "Child Protection Specialist", "Humanitarian & human rights"),
                                 (None, "Receptionist", "Other"), (None, None, "Other")]:
            self.assertEqual(fj.field_of({"category": cat, "title": title}), want, (cat, title))

    def test_country(self):
        self.assertEqual(fj.add_country("Addis Ababa"), "Addis Ababa, Ethiopia")
        self.assertEqual(fj.add_country("Tripoli (Libya)"), "Tripoli, Libya")
        self.assertEqual(fj.add_country("Abyei"), "Abyei")

    def test_un_careers(self):
        jobs = fj.parse_un_careers(RSS)
        self.assertEqual(len(jobs), 2)
        a, b = jobs
        self.assertEqual(a["id"], "un-careers-277199")
        self.assertEqual(a["level_group"], "Professional & Director")
        self.assertEqual(a["location"], "Geneva, Switzerland")
        self.assertEqual(a["posted"], "2026-06-09")
        self.assertEqual(a["deadline"], "2026-07-08")
        self.assertEqual(a["deadline_time"], "23:59 New York time")
        self.assertEqual(a["category"], "Programme Management")
        self.assertEqual(b["level_group"], "Consultant")
        self.assertEqual(b["category"], "")

    def test_deadline_time(self):
        self.assertEqual(fj.parse_deadline_time("07/08/2026 23:59:59 PM (New York time)"), "23:59 New York time")
        self.assertEqual(fj.parse_deadline_time("07/08/2026 11:30:00 PM (New York time)"), "23:30 New York time")
        self.assertEqual(fj.parse_deadline_time("07/08/2026 09:00:00 AM (Geneva time)"), "09:00 Geneva time")
        self.assertIsNone(fj.parse_deadline_time("07/08/2026"))
        self.assertIsNone(fj.parse_deadline_time(None))

    def test_levels(self):
        for lvl, grp in [("D-1", "Professional & Director"), ("G-7", "General Service"),
                         ("NO-C", "National Officer"), ("FS-5", "Field Service"),
                         ("I-1", "Internship"), ("CON", "Consultant"), ("", "Other")]:
            self.assertEqual(fj.level_group(lvl), grp, lvl)

    def test_org_type(self):
        for n, t in [("UNDP", "UN system"), ("United Nations Children's Fund", "UN system"),
                     ("UN Women", "UN system"), ("WFP", "UN system"), ("MONUSCO", "UN system"),
                     ("Save the Children", "NGO / other"), ("International Rescue Committee", "NGO / other"),
                     ("Mercy Corps", "NGO / other"), ("Danish Refugee Council", "NGO / other"),
                     ("Norwegian Refugee Council", "NGO / other"), ("Unite Aid", "NGO / other")]:
            self.assertEqual(fj.org_type(n), t, n)

    def test_reliefweb(self):
        jobs = fj.parse_reliefweb(RW)
        self.assertEqual(len(jobs), 1)
        j = jobs[0]
        self.assertEqual(j["organization"], "UNDP")
        self.assertEqual(j["location"], "Addis Ababa, Ethiopia")
        self.assertEqual(j["deadline"], "2026-12-20")
        self.assertEqual(j["level_group"], "Consultant")
        self.assertEqual(j["org_type"], "UN system")


if __name__ == "__main__":
    unittest.main()
