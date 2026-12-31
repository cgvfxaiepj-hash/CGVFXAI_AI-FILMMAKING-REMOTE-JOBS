"""CGVFXAI daily bot: remote AI, 3D/VFX, post and production jobs -> JOBS.md (and Telegram, if configured)."""
import csv, html, json, os, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import date

# Company career boards. Add or remove slugs (the last part of the careers-page URL).
ASHBY = ["runway", "pika", "openart", "synthesia", "elevenlabs"]
GREENHOUSE = ["heygen"]
STUDIO_BOARDS = ["riotgames", "epicgames", "scopely", "roblox", "bungie", "insomniac", "naughtydog",
                 "digitaldomain", "scanlinevfx", "framestore", "dneg", "sonypicturesimageworks"]

def rx(pattern):
    return re.compile(pattern, re.I)


SECTIONS = [("ai", "AI Jobs"), ("3d", "3D & VFX Jobs"),
            ("post", "Post Production Jobs"), ("production", "Production Support Jobs")]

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
            mode = "onsite" if (r.get("mode") or "").strip().lower() in ("onsite", "on-site", "hybrid") else "remote"
            j = job(r["title"], r.get("company"), r.get("location"), url, "CGVFXAI team", mode)
            out.append(dict(j, section=section))
    return out


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ai-film-jobs-bot"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def job(title, company, where, url, source, mode="remote"):
    return {"title": html.unescape(title or "").strip(), "company": html.unescape(company or ""),
            "where": where or "Not stated", "url": url or "", "source": source, "mode": mode}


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
    return [job(j["title"], slug.title(), j.get("location"), j.get("jobUrl"), "Company site",
                "remote" if j.get("isRemote") and j.get("workplaceType") not in ("OnSite", "Hybrid") else "onsite")
            for j in data.get("jobs", [])]


def greenhouse(slug):
    data = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    out = []
    for j in data.get("jobs", []):
        where = (j.get("location") or {}).get("name", "")
        out.append(job(j["title"], slug.title(), where, j.get("absolute_url"), "Company site",
                       "remote" if "remote" in where.lower() else "onsite"))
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
    # Studio boards to try. A missing board is skipped.
    for slug in STUDIO_BOARDS:
        try:
            for j in greenhouse(slug):
                section = section_for(j)
                if section and j["url"].startswith("https://"):
                    jobs[j["url"]] = dict(j, section=section)
            print(f"Studio board OK: {slug}")
        except Exception:
            print(f"Studio board not found: {slug}")
    for j in manual_jobs():
        jobs[j["url"]] = j
    return [j for j in jobs.values() if not gulf_only(j)], failed, len(sources)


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


GULF = re.compile(r"saudi(?: arabia)?|qatar|kuwait|bahrain|\boman\b|united arab emirates|\buae\b|abu dhabi|"
                  r"sharjah|riyadh|jeddah|dammam|doha|muscat|manama", re.I)

COUNTRIES = """Albania|Algeria|Andorra|Angola|Argentina|Armenia|Australia|Austria|Azerbaijan|Bahamas|Bangladesh|
Barbados|Belarus|Belgium|Belize|Benin|Bermuda|Bhutan|Bolivia|Bosnia and Herzegovina|Botswana|Brazil|Bulgaria|
Cambodia|Cameroon|Canada|Cayman Islands|Chile|China|Colombia|Costa Rica|Croatia|Cuba|Cyprus|Czechia|Denmark|
Dominican Republic|Ecuador|Egypt|El Salvador|Estonia|Ethiopia|Finland|France|Georgia|Germany|Ghana|Greece|
Guatemala|Haiti|Honduras|Hong Kong|Hungary|Iceland|India|Indonesia|Iraq|Ireland|Israel|Italy|Jamaica|Japan|
Jordan|Kazakhstan|Kenya|Kosovo|Latvia|Lebanon|Liechtenstein|Lithuania|Luxembourg|Madagascar|Malaysia|Malta|
Mauritius|Mexico|Moldova|Monaco|Mongolia|Montenegro|Morocco|Mozambique|Myanmar|Namibia|Nepal|Netherlands|
New Zealand|Nicaragua|Nigeria|North Macedonia|Norway|Pakistan|Panama|Paraguay|Peru|Philippines|Poland|Portugal|
Puerto Rico|Romania|Russia|Rwanda|Senegal|Serbia|Singapore|Slovakia|Slovenia|South Africa|South Korea|Spain|
Sri Lanka|Sweden|Switzerland|Taiwan|Tanzania|Thailand|Trinidad and Tobago|Tunisia|Turkey|Uganda|Ukraine|
United Kingdom|United States|Uruguay|Uzbekistan|Venezuela|Vietnam|Zambia|Zimbabwe""".replace("\n", "").split("|")

ALIASES = {
    "United States": r"\busa?\b|u\.s\.|los angeles|san francisco|san mateo|palo alto|new york|seattle|burbank|culver city|santa monica|austin",
    "United Kingdom": r"\buk\b|england|scotland|london",
    "Canada": r"vancouver|montr[eé]al|toronto",
    "South Korea": r"korea|seoul",
}


def countries(where):
    text = re.sub(r"new mexico", "", where, flags=re.I)
    found = [c for c in COUNTRIES if re.search(rf"\b{re.escape(c)}\b", text, re.I)
             or (c in ALIASES and re.search(ALIASES[c], text, re.I))]
    if "United States" in found and "Georgia" in found:
        found.remove("Georgia")
    if re.search(r"\bdubai\b", text, re.I):
        found.append("UAE (Dubai)")
    return found


def gulf_only(j):
    """True for a job located only in the Gulf, outside Dubai."""
    where = j["where"]
    return bool(GULF.search(where)) and not countries(GULF.sub("", where)) \
        and not re.search(r"dubai|worldwide|anywhere|any country", where, re.I)


def dashboard(jobs):
    count = {}
    for j in jobs:
        found = countries(j["where"])
        if len(found) > 3 or re.search(r"worldwide|anywhere|any country", j["where"], re.I):
            found = ["Worldwide / many countries"]
        for c in found or ["Country not specified"]:
            count[c] = count.get(c, 0) + 1
    last = ("Worldwide / many countries", "Country not specified")
    rows = sorted(count.items(), key=lambda kv: (kv[0] in last, -kv[1], kv[0]))
    top = max(count.values(), default=1)
    return "".join(
        f'<div class="row"><span>{html.escape(c)}</span><i><u style="width:{n * 100 // top}%"></u></i><b>{n}</b></div>'
        for c, n in rows)


def web_page(jobs, seen, head):
    e = html.escape
    try:
        with open("site.json", encoding="utf-8") as f:
            site = json.load(f)
    except (OSError, ValueError):
        site = {}
    code = re.sub(r"[^a-z0-9-]", "", site.get("goatcounter_code", "").lower())
    counter = (f'''<script data-goatcounter="https://{code}.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>''' if code else "")
    remote = sum(j["mode"] == "remote" for j in jobs)
    tabs = (f'<div class="tabs"><button class="on" data-f="">All ({len(jobs)})</button>'
            f'<button data-f="remote">Remote ({remote})</button>'
            f'<button data-f="onsite">On-site ({len(jobs) - remote})</button></div>')
    nav, body = "", f'<p style="text-align:center"><b>Total job openings: {len(jobs)}</b></p>'
    for key, title in SECTIONS:
        items = [j for j in jobs if j["section"] == key]
        nav += f'<a href="#{key}">{e(title.replace(" Jobs", ""))} ({len(items)})</a>'
        cards = "".join(
            f'<a class="job" data-mode="{j["mode"]}" data-s="{e(j["where"])}" href="{e(j["url"])}" target="_blank" rel="noopener">'
            f'{"<mark>NEW</mark> " if j["url"] not in seen else ""}<b>{e(j["title"])}</b>'
            f'{" <em>On-site</em>" if j["mode"] == "onsite" else " <em>Remote</em>"}'
            f'<small>{e(j["company"])} · {e(short(j["where"]))} · via {e(j["source"])}</small></a>'
            for j in items) or "<p><small>No openings found today.</small></p>"
        body += f'<section id="{key}"><h2>{e(title)} (Total: {len(items)})</h2>{cards}</section>'
    nav += '<a href="#featured">Featured</a><a href="#dashboard">Jobs Country Dashboard</a>'
    body += ('<section id="featured"><h2>Featured</h2>'
             '<p>This Feature is only for CGVFXAI Industry people. Per month charges will be $10 '
             'and Yearly Charges will be $100. Get noticed with top recruiters.</p>'
             '<p>Reach out <a href="mailto:cgvfxaiepj@gmail.com">cgvfxaiepj@gmail.com</a></p>'
             '<p><b>Get your profile and work visible.</b></p></section>')
    body += (f'<section id="dashboard"><h2>Jobs Country Dashboard</h2>'
             f'<p><b>Total openings: {len(jobs)}</b> ({remote} remote, {len(jobs) - remote} on-site)</p>'
             f'{dashboard(jobs)}<small>A job open in two or three countries counts under each, '
             f'so the rows can add up to more than the total.</small></section>')
    body += ('<footer><p><b>Sources and Credits</b></p><small>With thanks to <a href="https://himalayas.app" target="_blank" rel="noopener">Himalayas</a>, <a href="https://jobicy.com" target="_blank" rel="noopener">Jobicy</a>, <a href="https://remoteok.com" target="_blank" rel="noopener">Remote OK</a>, <a href="https://weworkremotely.com" target="_blank" rel="noopener">We Work Remotely</a>, <a href="https://remotive.com" target="_blank" rel="noopener">Remotive</a>, <a href="https://www.workingnomads.com" target="_blank" rel="noopener">Working Nomads</a>, and to the public career pages of the studios and AI companies listed. All job listings belong to their original publishers. CGVFXAI is not affiliated with or endorsed by them.</small></footer>')
    new = sum(j["url"] not in seen for j in jobs)
    post = "\n".join([f"{NAME}", f"Today's job openings: {len(jobs)}" + (f" ({new} new)" if new else "")]
                     + [f"- {t}: {sum(j['section'] == k for j in jobs)}" for k, t in SECTIONS]
                     + ["", f"See all jobs: {SITE}", "Free to browse. Beware of frauds in our name."])
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{NAME}</title>
<link rel="icon" href="logo.png">
<meta property="og:title" content="{NAME}">
<meta property="og:description" content="AI, 3D, VFX, post and production jobs, remote and on-site">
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
.tabs{{display:flex;gap:8px;margin:12px 0}}
button{{flex:1;padding:10px;border:2px solid #0b4fb3;border-radius:10px;background:#fff;color:#0b4fb3;font-size:.95rem}}
button.on{{background:#0b4fb3;color:#fff}}
em{{font-size:.75rem;color:#5b0aa0;margin-left:6px}}
.row{{display:flex;align-items:center;gap:8px;margin:7px 0;font-size:.85rem}}
.row span{{width:42%}}
.row i{{flex:1;background:#eee;border-radius:5px;height:10px}}
.row u{{display:block;height:10px;min-width:3px;border-radius:5px;background:#f4520d}}
.row b{{width:34px;text-align:right}}
.follow{{text-align:center;margin:10px 0 14px}}
.follow a{{display:inline-block;color:#fff;text-decoration:none;border-radius:20px;padding:9px 20px;margin:8px 4px 0}}
textarea{{box-sizing:border-box;width:100%;height:260px;font-size:.95rem}}
[hidden]{{display:none!important}}
</style></head><body>
<img src="logo.png" alt="CGVFXAI logo">
<h1>{NAME}</h1>
<div class="follow"><b>Follow for daily job updates</b><br>
<a style="background:#0f7a5a" href="https://whatsapp.com/channel/0029Vb8Pnp3IiRosvyMGIC36" target="_blank" rel="noopener">WhatsApp</a>
<a style="background:#0a66c2" href="https://www.linkedin.com/company/cgvfxai-education-and-production-jobs/" target="_blank" rel="noopener">LinkedIn</a></div>
<p style="text-align:center;font-size:.75rem;opacity:.75;margin:0 12px 12px"><b>DISCLAIMER</b><br>CGVFXAI EDUCATION AND PRODUCTION JOBS IS A FREE SERVICE FOR THE INDUSTRY. KINDLY BE AWARE OF ANY FRAUDS IN THIS NAME.</p>
{tabs}
<nav>{nav}</nav>
<div id="today" hidden><p><b>Today's post</b></p><textarea id="posttext" readonly>{e(post)}</textarea>
<p><button id="copy">Copy</button></p></div>
<input id="q" type="search" placeholder="Search anything: job, company, country" aria-label="Search jobs">
<p id="found" style="text-align:center;font-weight:bold"></p>
<p><small>Check eligibility on the original listing. Never pay to apply.</small></p>
{body}
<script>
var mode="",box=document.getElementById("q");
function show(){{
var words=box.value.toLowerCase().split(/\\s+/).filter(Boolean),found=0,any=false;
function hit(t){{t=t.toLowerCase();return words.every(function(w){{return t.indexOf(w)>=0}})}}
document.querySelectorAll("section,footer").forEach(function(sec){{
var h=sec.querySelector("h2"),whole=!!(words.length&&h&&hit(h.textContent));
var jobs=sec.querySelectorAll(".job"),rows=sec.querySelectorAll(".row"),n=0;
jobs.forEach(function(a){{
a.hidden=!(whole||hit(a.textContent+" "+a.dataset.s))||(mode!==""&&a.dataset.mode!==mode);
if(!a.hidden)n++}});
found+=n;
rows.forEach(function(r){{r.hidden=!(whole||hit(r.textContent));if(!r.hidden)n++}});
sec.hidden=words.length>0&&!whole&&!(jobs.length||rows.length?n:hit(sec.textContent));
if(!sec.hidden)any=true;
}});
document.getElementById("found").textContent=words.length?(found?"Matching jobs: "+found:any?"":"Nothing found"):"";
}}
box.addEventListener("input",show);
var post=document.getElementById("today"),copy=document.getElementById("copy");
function showPost(){{post.hidden=location.hash!=="#today"}}
window.addEventListener("hashchange",showPost);showPost();
copy.addEventListener("click",function(){{
var t=document.getElementById("posttext");t.select();
(navigator.clipboard?navigator.clipboard.writeText(t.value):Promise.reject()).catch(function(){{document.execCommand("copy")}});
copy.textContent="Copied"}});
document.querySelectorAll(".tabs button").forEach(function(b){{b.addEventListener("click",function(){{
mode=b.dataset.f;
document.querySelectorAll(".tabs button").forEach(function(x){{x.className=x===b?"on":""}});
show();
}})}});
</script>
{counter}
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
