"""CGVFXAI daily bot: remote AI, 3D/VFX, post and production jobs -> JOBS.md (and Telegram, if configured)."""
import csv, html, json, os, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import date

# Company career boards. Add or remove slugs (the last part of the careers-page URL).
ASHBY = ["runway", "pika", "openart", "synthesia", "elevenlabs"]
GREENHOUSE = ["heygen"]

def rx(pattern):
    return re.compile(pattern, re.I)


SECTIONS = [("ai", "AI Remote Jobs"), ("3d", "3D & VFX Remote Jobs"),
            ("post", "Post Production Remote Jobs"), ("production", "Production Support Remote Jobs")]

AI = rx(r"\b(ai|a\.i\.|gen ?ai|generative)\b")
FILM = rx(r"(film|video|cinemat|animat|vfx|motion|storyboard|director|editor|artist|producer|creator)")
NOT_AI_ROLE = rx(r"(engineer|research|scientist|developer|sales|account executive|recruit|counsel|finance)")

THREE_D = rx(r"(\bvfx\b|visual effects|(technical|environment|character|prop) artist|\b(3d|cg) (artist|generalist|animator|model)|model(l)?er\b|model(l)?ing artist"
             r"|textur(e|ing) artist|surfacing|groom(ing)? (artist|td)|rigging (artist|td)|character rig"
             r"|look[ -]?dev|lighting (artist|td)|layout artist|pre-?vi[sz]|match[ -]?mov|camera track"
             r"|\banimator\b|3d animat|(fx|cfx|simulation) (artist|td)|houdini|composit(or|ing)|\broto"
             r"|(digital )?paint artist|\bdmp\b|matte paint|(pipeline|creature) (td|technical director))")
POST = rx(r"((video|film|trailer|youtube|offline|online|assistant|post[ -]production) editor|editor\b.*video"
          r"|colou?rist|sound (designer|design|engineer|editor|mixer)|audio (engineer|editor)|re-?recording mixer"
          r"|post[ -]production|motion (designer|graphics))")
PRODUCER = rx(r"(line producer|(vfx|animation|post|film|video|cg|creative|executive|content) producer"
              r"|^(senior |associate |junior )?producer\b)")
SUPPORT = rx(r"(production (manager|coordinator|supervisor|assistant)|coordinator|department manager"
             r"|talent acquisition|recruiter)")
# Coordinators, managers and recruiters count only at film, VFX, animation or game companies.
STUDIO = rx(r"(\bvfx\b|visual effects|(technical|environment|character|prop) artist|animation|\bfilms?\b|pictures|studios?\b|entertainment|\bgames?\b|post[ -]production)")
NOT_FILM = rx(r"(insurance|manufactur|warehouse|plant|sales|clinical|software|developer|marketing)")


# Same words, different industries (IT systems, hair salons, insurance, building design).
WRONG_FIELD = rx(r"(workday|coupa|licensed colorist|salon|sally beauty|insurance|commercial lines|\bbim\b|revit|mechanical"
                 r"|electrical|\btutor\b|infrastructure|product manag|production support|voice artist)")

# Companies whose whole business is AI video: their creative roles count as AI jobs.
def section_for(j, ai_company=False):
    t, both = j["title"], j["title"] + " " + j["company"]
    if WRONG_FIELD.search(both):
        return None
    if (AI.search(t) or ai_company) and FILM.search(t) and not NOT_AI_ROLE.search(t):
        return "ai"
    if not NOT_FILM.search(t):
        if PRODUCER.search(t):
            return "production"
        if SUPPORT.search(t) and STUDIO.search(both):
            return "production"
    if THREE_D.search(t) and not re.search(r"(sales|financial|data model|business model)", t, re.I):
        return "3d"
    if POST.search(t):
        return "post"
    return None


# Add your own openings in jobs.csv: section,title,company,location,link
def manual_jobs():
    try:
        with open("jobs.csv", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    except FileNotFoundError:
        return []
    out = []
    for r in rows:
        section = (r.get("section") or "").strip().lower()
        url = (r.get("link") or "").strip()
        if section in dict(SECTIONS) and url.startswith("https://") and r.get("title"):
            j = job(r["title"], r.get("company"), r.get("location"), url, "CGVFXAI team")
            out.append(dict(j, section=section))
    return out


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ai-film-jobs-bot"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def job(title, company, where, url, source):
    return {"title": html.unescape(title or "").strip(), "company": html.unescape(company or ""),
            "where": where or "Not stated", "url": url or "", "source": source}


def jobicy():
    out = []
    for tag in ("video", "film", "animation", "generative", "vfx", "3d", "editor", "producer", "sound"):
        data = get("https://jobicy.com/api/v2/remote-jobs?count=100&tag=" + tag)
        out += [job(j["jobTitle"], j["companyName"], j.get("jobGeo"), j["url"], "Jobicy")
                for j in data.get("jobs", [])]
    return out


def remotive():
    data = get("https://remotive.com/api/remote-jobs")
    return [job(j["title"], j["company_name"], j.get("candidate_required_location"), j["url"], "Remotive")
            for j in data.get("jobs", [])]


def remoteok():
    data = get("https://remoteok.com/api")
    return [job(j.get("position"), j.get("company"), j.get("location"), j.get("url"), "Remote OK")
            for j in data if j.get("position")]


SEARCHES = ["vfx", "visual effects", "compositor", "3d artist", "3d animator", "3d modeler", "rigging",
            "texture artist", "lighting artist", "houdini", "matte painter", "roto artist", "technical artist",
            "environment artist", "character artist", "video editor", "film editor", "colorist", "sound designer",
            "sound engineer", "motion designer", "post production", "line producer", "vfx producer",
            "production coordinator", "production manager", "ai video", "generative video", "ai filmmaker", "ai artist"]


def himalayas():
    out = []
    for q in SEARCHES:
        for page in (1, 2):
            try:
                data = get("https://himalayas.app/jobs/api/search?" + urllib.parse.urlencode({"q": q, "page": page}))
            except Exception as e:
                if not out:
                    raise
                print(f"Himalayas stopped at '{q}': {e}", file=sys.stderr)
                return out
            found = data.get("jobs", [])
            for j in found:
                places = [x if isinstance(x, str) else x.get("name", "") for x in j.get("locationRestrictions") or []]
                out.append(job(j.get("title"), j.get("companyName"), ", ".join(places) or "Worldwide",
                               j.get("applicationLink"), "Himalayas"))
            time.sleep(1.5)
            if not found:
                break
    return out


def weworkremotely():
    req = urllib.request.Request("https://weworkremotely.com/remote-jobs.rss", headers={"User-Agent": "ai-film-jobs-bot"})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    out = []
    for item in root.iter("item"):
        company, sep, title = (item.findtext("title") or "").partition(": ")
        if sep:
            out.append(job(title, company, item.findtext("region"), item.findtext("link"), "We Work Remotely"))
    return out


def workingnomads():
    data = get("https://www.workingnomads.com/api/exposed_jobs/")
    return [job(j.get("title"), j.get("company_name"), j.get("location"), j.get("url"), "Working Nomads")
            for j in data]


def ashby(slug):
    data = get("https://api.ashbyhq.com/posting-api/job-board/" + slug)
    return [job(j["title"], slug.title(), j.get("location"), j.get("jobUrl"), "Company site")
            for j in data.get("jobs", []) if j.get("isRemote") and j.get("workplaceType") not in ("OnSite", "Hybrid")]


def greenhouse(slug):
    data = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    out = []
    for j in data.get("jobs", []):
        where = (j.get("location") or {}).get("name", "")
        if "remote" in where.lower():
            out.append(job(j["title"], slug.title(), where, j.get("absolute_url"), "Company site"))
    return out


def collect():
    sources = [("Jobicy", jobicy, False), ("Remotive", remotive, False), ("Remote OK", remoteok, False),
               ("Himalayas", himalayas, False), ("We Work Remotely", weworkremotely, False),
               ("Working Nomads", workingnomads, False)]
    sources += [(s, lambda s=s: ashby(s), True) for s in ASHBY]
    sources += [(s, lambda s=s: greenhouse(s), True) for s in GREENHOUSE]
    jobs, failed, titles = {}, [], set()
    for name, fetch, ai_company in sources:
        try:
            found, kept = fetch(), 0
            for j in found:
                section = section_for(j, ai_company)
                same = (j["title"].lower(), j["company"].lower())
                if section and j["url"].startswith("https://") and same not in titles:
                    titles.add(same)
                    jobs[j["url"]] = dict(j, section=section)
                    kept += 1
            print(f"{name}: {len(found)} read, {kept} kept")
        except Exception as e:
            print(f"{name} failed: {e}", file=sys.stderr)
            failed.append(name)
    for j in manual_jobs():
        jobs[j["url"]] = j
    return list(jobs.values()), failed, len(sources)


def telegram(text):
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return
    body = urllib.parse.urlencode({"chat_id": chat, "text": text,
                                   "disable_web_page_preview": "true"}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", body, timeout=30)


def chunks(blocks, limit=3800):
    cur = ""
    for b in blocks:
        if cur and len(cur) + len(b) > limit:
            yield cur
            cur = ""
        cur += b[:limit] + "\n\n"
    if cur:
        yield cur


NAME = "CGVFXAI EDUCATION AND PRODUCTION JOBS"
SITE = "https://cgvfxaiepj-hash.github.io/CGVFXAI_AI-FILMMAKING-REMOTE-JOBS/"


def short(text):
    return text if len(text) <= 70 else text[:67] + "..."


def web_page(jobs, seen, head):
    e = html.escape
    nav, body = "", ""
    for key, title in SECTIONS:
        items = [j for j in jobs if j["section"] == key]
        nav += f'<a href="#{key}">{e(title.replace(" Remote Jobs", ""))} ({len(items)})</a>'
        cards = "".join(
            f'<a class="job" href="{e(j["url"])}" target="_blank" rel="noopener">'
            f'{"<mark>NEW</mark> " if j["url"] not in seen else ""}<b>{e(j["title"])}</b>'
            f'<small>{e(j["company"])} · {e(short(j["where"]))} · via {e(j["source"])}</small></a>'
            for j in items) or "<p><small>No openings found today.</small></p>"
        body += f'<section id="{key}"><h2>{e(title)}</h2>{cards}</section>'
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{NAME}</title>
<link rel="icon" href="logo.png">
<meta property="og:title" content="{NAME}">
<meta property="og:description" content="AI, 3D, VFX, post and production remote jobs">
<meta property="og:image" content="{SITE}logo.png">
<style>
body{{font-family:system-ui,sans-serif;max-width:640px;margin:auto;padding:16px;background:#fff;color:#111}}
img{{display:block;width:220px;max-width:70%;margin:auto}}
h1{{text-align:center;font-size:1.3rem;color:#0b4fb3}}
h2{{font-size:1.1rem;color:#fff;background:linear-gradient(90deg,#0b4fb3,#5b0aa0);padding:10px 12px;border-radius:10px;margin-top:28px}}
nav{{display:flex;flex-wrap:wrap;gap:8px;justify-content:center}}
nav a{{border:2px solid #f4520d;border-radius:20px;padding:6px 12px;color:#111;text-decoration:none;font-size:.9rem}}
input{{box-sizing:border-box;width:100%;padding:12px;margin-top:14px;border:1px solid #bbb;border-radius:10px;font-size:1rem}}
.job{{display:block;border:1px solid #ddd;border-left:4px solid #f4520d;border-radius:10px;padding:12px;margin:10px 0;color:inherit;text-decoration:none}}
small{{display:block;color:#555;margin-top:4px}}
[hidden]{{display:none!important}}
</style></head><body>
<img src="logo.png" alt="CGVFXAI logo">
<h1>{NAME}</h1>
<p style="text-align:center"><small>{e(head)}</small></p>
<nav>{nav}</nav>
<input id="q" type="search" placeholder="Search job, company or country" aria-label="Search jobs">
<p><small>Check eligibility on the original listing. Never pay to apply.</small></p>
{body}
<script>
document.getElementById("q").addEventListener("input",function(){{
var q=this.value.toLowerCase();
document.querySelectorAll(".job").forEach(function(a){{a.hidden=a.textContent.toLowerCase().indexOf(q)<0}});
}});
</script>
</body></html>""")


def main():
    jobs, failed, total = collect()
    if len(failed) == total and not jobs:
        telegram("Job bot: every source failed today. Check the Actions log.")
        sys.exit("All sources failed")
    try:
        with open("seen.json") as f:
            seen = set(json.load(f))
    except FileNotFoundError:
        seen = set()
    new = [j for j in jobs if j["url"] not in seen]
    jobs.sort(key=lambda j: j["url"] in seen)

    head = f"Updated {date.today()}: {len(jobs)} open, {len(new)} new"
    if failed:
        print("Could not check:", ", ".join(failed), file=sys.stderr)
    md = [f"# {NAME}", "", head]
    for key, title in SECTIONS:
        md += ["", f"## {title}", ""]
        for j in jobs:
            if j["section"] == key:
                tag = "NEW: " if j["url"] not in seen else ""
                md.append(f"- {tag}[{j['title']}]({j['url']}), {j['company']} ({j['where']}), via {j['source']}")
    with open("JOBS.md", "w") as f:
        f.write("\n".join(md) + "\n")

    web_page(jobs, seen, head)

    blocks = [head] + [f"{j['title']}\n{j['company']} | {j['where']} | via {j['source']}\n{j['url']}" for j in new]
    for message in chunks(blocks):
        telegram(message)
    with open("seen.json", "w") as f:
        json.dump(sorted(seen | {j["url"] for j in jobs}), f, indent=1)
    print(head)


if __name__ == "__main__":
    main()
