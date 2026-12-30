"""Daily bot: remote AI filmmaking jobs -> JOBS.md (and Telegram, if configured)."""
import html, json, os, re, sys, urllib.parse, urllib.request
from datetime import date

# Company career boards. Add or remove slugs (the last part of the careers-page URL).
ASHBY = ["runway", "pika", "higgsfield", "openart"]
GREENHOUSE = ["heygen"]

AI = re.compile(r"\b(ai|a\.i\.|gen ?ai|generative)\b", re.I)
FILM = re.compile(r"(film|video|cinemat|animat|vfx|motion|storyboard|director|editor|artist|producer|creator|creative|content)", re.I)
SKIP = re.compile(r"(engineer|research|scientist|developer|sales|account executive|recruit|counsel|finance)", re.I)


# Openings added by hand. They drop off the list after PICKS_UNTIL.
PICKS_UNTIL = date(2027, 1, 31)
PICKS = [
    ("AI Film Director (Music Videos)", "First December Films", "Any country, freelance",
     "https://1stdecember.com/careers/ai-film-director-music-videos"),
    ("AI Animation and Cartoon Director", "First December Films", "Any country, freelance",
     "https://1stdecember.com/careers/ai-animation-and-cartoon-director"),
    ("AI Video Editor (Remote India)", "Company not named (Vertical Drama Jobs)", "India, contract",
     "https://verticaldramajobs.com/jobs/early-VDJDEC0926OB9BH"),
    ("AI Filmmaker, Cinematic Storytelling", "EverAI (via JobLeads)", "Listed in the United States",
     "https://www.jobleads.com/us/job/remote-ai-filmmaker-cinematic-storytelling-generative-video--united-states--e1dd351d31a090d7a9d552ffb97b4dc68"),
]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ai-film-jobs-bot"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def job(title, company, where, url, source):
    return {"title": html.unescape(title or "").strip(), "company": html.unescape(company or ""),
            "where": where or "Not stated", "url": url or "", "source": source}


def jobicy():
    out = []
    for tag in ("video", "film", "animation", "generative"):
        data = get("https://jobicy.com/api/v2/remote-jobs?count=100&tag=" + tag)
        out += [job(j["jobTitle"], j["companyName"], j.get("jobGeo"), j["url"], "Jobicy")
                for j in data.get("jobs", [])]
    return out


def remotive():
    data = get("https://remotive.com/api/remote-jobs")
    return [job(j["title"], j["company_name"], j.get("candidate_required_location"), j["url"], "Remotive")
            for j in data.get("jobs", [])]


def ashby(slug):
    data = get("https://api.ashbyhq.com/posting-api/job-board/" + slug)
    return [job(j["title"], slug.title(), j.get("location"), j.get("jobUrl"), "Company site")
            for j in data.get("jobs", []) if j.get("isRemote")]


def greenhouse(slug):
    data = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    out = []
    for j in data.get("jobs", []):
        where = (j.get("location") or {}).get("name", "")
        if "remote" in where.lower():
            out.append(job(j["title"], slug.title(), where, j.get("absolute_url"), "Company site"))
    return out


def relevant(j, ai_company):
    t = j["title"]
    if SKIP.search(t) or not FILM.search(t):
        return False
    return ai_company or bool(AI.search(t))


def collect():
    sources = [("Jobicy", jobicy, False), ("Remotive", remotive, False)]
    sources += [(s, lambda s=s: ashby(s), True) for s in ASHBY]
    sources += [(s, lambda s=s: greenhouse(s), True) for s in GREENHOUSE]
    jobs, failed = {}, []
    for name, fetch, ai_company in sources:
        try:
            for j in fetch():
                if j["url"].startswith("https://") and relevant(j, ai_company):
                    jobs[j["url"]] = j
        except Exception as e:
            print(f"{name} failed: {e}", file=sys.stderr)
            failed.append(name)
    if date.today() <= PICKS_UNTIL:
        for title, company, where, url in PICKS:
            jobs.setdefault(url, job(title, company, where, url, "hand-picked 30 Dec 2026"))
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


def web_page(jobs, seen, head):
    e = html.escape
    cards = "".join(
        f'<a href="{e(j["url"])}" target="_blank" rel="noopener">'
        f'{"<mark>NEW</mark> " if j["url"] not in seen else ""}<b>{e(j["title"])}</b>'
        f'<small>{e(j["company"])} · {e(j["where"])} · via {e(j["source"])}</small></a>'
        for j in jobs) or "<p>No matching openings today. Check back tomorrow.</p>"
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI Filmmaking Remote Jobs</title>
<meta property="og:title" content="AI Filmmaking Remote Jobs">
<meta property="og:description" content="Remote openings, updated daily">
<style>
body{{font-family:system-ui,sans-serif;max-width:640px;margin:auto;padding:16px;background:#fff;color:#111}}
a{{display:block;border:1px solid #ddd;border-radius:10px;padding:12px;margin:10px 0;color:inherit;text-decoration:none}}
small{{display:block;color:#555;margin-top:4px}}
</style></head><body>
<h1>AI Filmmaking Remote Jobs</h1>
<p>{e(head)}</p>
<p><small>Check eligibility on the original listing. Never pay to apply.</small></p>
{cards}
</body></html>""")


def main():
    jobs, failed, total = collect()
    if len(failed) == total:
        telegram("Job bot: every source failed today. Check the Actions log.")
        sys.exit("All sources failed")
    try:
        with open("seen.json") as f:
            seen = set(json.load(f))
    except FileNotFoundError:
        seen = set()
    new = [j for j in jobs if j["url"] not in seen]
    jobs.sort(key=lambda j: j["url"] in seen)

    head = f"AI filmmaking remote jobs, {date.today()}: {len(jobs)} open, {len(new)} new"
    if failed:
        head += f"\nCould not check: {', '.join(failed)}"
    md = [f"# {head}", ""]
    for j in jobs:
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
