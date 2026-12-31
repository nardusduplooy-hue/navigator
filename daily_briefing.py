# daily_briefing.py
import requests
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from jarvis_content import (
    FUTURE_LAB,
    FUTURE_LAB_FULL,
    TALI_STEPS,
    TOOL_SPOTLIGHT,
    KAPUSTA_TODAY,
    AI_NEWS_TODAY,
    AI_NEWS_OVERRIDE,
    JTBD_STATUS,
    MODULE3_ARTICLES,
    VANGUARD_SUMMARIES,
)
import urllib.request
import xml.etree.ElementTree as ET


with open(".env") as f:
    env = dict(line.strip().split("=", 1) for line in f if "=" in line and not line.startswith("#"))

BOT_TOKEN = env.get("TELEGRAM_BOT_TOKEN", "")
with open("subscribers.json") as f:
    SUBSCRIBERS = json.load(f)

CAT = timezone(timedelta(hours=2))

# Date override — set by --date argument to preview a specific day
_DATE_OVERRIDE = None

# Weekday-only policy — briefings only send Mon-Fri by default from 10 Aug 2026 onward.
# Set via --force-weekend to send on a Saturday/Sunday when Nardus explicitly wants to.
_FORCE_WEEKEND_SEND = False

# Weekend dates Nardus has asked to send automatically (e.g. Zoom-session Saturdays).
_WEEKEND_SEND_DATES = {"2026-10-17", "2026-10-31", "2026-11-14", "2026-11-15", "2026-11-21", "2026-12-12"}

def _is_weekend():
    d = datetime.strptime(today_str(), "%Y-%m-%d")
    return d.weekday() >= 5  # 5=Saturday, 6=Sunday

def today_str():
    if _DATE_OVERRIDE:
        return _DATE_OVERRIDE
    return datetime.now(CAT).strftime("%Y-%m-%d")

def today_label():
    if _DATE_OVERRIDE:
        d = datetime.strptime(_DATE_OVERRIDE, "%Y-%m-%d")
        return d.strftime("%A, %-d %B %Y")
    return datetime.now(CAT).strftime("%A, %-d %B %Y")

def wait_for_network(max_attempts=10, delay=15):
    """Wait until the Telegram API is reachable — handles Mac waking before network is ready."""
    import time
    for attempt in range(1, max_attempts + 1):
        try:
            urllib.request.urlopen("https://api.telegram.org", timeout=5)
            print("Network ready.")
            return True
        except Exception:
            print(f"Network not ready (attempt {attempt}/{max_attempts}) — retrying in {delay}s...")
            time.sleep(delay)
    print("Network unavailable after all attempts — aborting.")
    return False

def send_message(chat_id, text):
    url = "https://api.telegram.org/bot" + BOT_TOKEN + "/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        r = requests.post(url, json=payload, timeout=15)
        if not r.ok:
            data = r.json()
            err = data.get("description", "")
            if "deactivated" in err or "blocked" in err or "not found" in err:
                print(f"Skipping {chat_id}: {err}")
                return True  # Skip silently — don't crash the run
        return r.ok
    except Exception as e:
        print(f"Error sending to {chat_id}: {e}")
        return False


def fetch_ai_news():
    date_key = today_str()
    if date_key in AI_NEWS_OVERRIDE:
        override = AI_NEWS_OVERRIDE[date_key]
        return {"headline": override["headline"], "url": override.get("url", ""), "source": override["source"]}
    REQUIRE_KEYWORDS = ["anthropic", "claude"]
    EXCLUDE_KEYWORDS = ["attack", "vulnerability", "exploit", "breach", "hack", "malware", "ransomware", "jailbreak", "turned every engineer into three", "two-thirds had already built their hedge", "internal reasoning is more deceptive", "grok", "sabotaged each other"]
    try:
        url = 'https://feeds.feedburner.com/venturebeat/SZYF'
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        res = urllib.request.urlopen(req, timeout=5)
        root = ET.fromstring(res.read())
        items = root.findall('./channel/item')
        for item in items:
            title = item.find('title').text or ""
            link = item.find('link').text or ""
            title_lower = title.lower()
            has_required = any(kw in title_lower for kw in REQUIRE_KEYWORDS)
            has_excluded = any(kw in title_lower for kw in EXCLUDE_KEYWORDS)
            if has_required and not has_excluded:
                return {"headline": title, "url": link, "source": "VentureBeat AI"}
        # No matching item — use fallback
        return {"headline": AI_NEWS_TODAY["headline"], "url": "", "source": AI_NEWS_TODAY["source"]}
    except Exception:
        return {"headline": AI_NEWS_TODAY["headline"], "url": "", "source": AI_NEWS_TODAY["source"]}

def build_briefing():
    date_key = today_str()
    tool = TOOL_SPOTLIGHT.get(date_key)
    tali = TALI_STEPS.get(date_key)

    # Always-available CJ lookup for Running Courses block (from 3 July)
    cj_lookup = {
        "2026-07-03": {"quote": "\u201cData without context is noise. Context without data is intuition. The Vanguard leader needs both \u2014 and the analytics layer is where they meet.\u201d", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477984748645146624/"},
        "2026-07-04": {"quote": "\u201cTwo announcements, 24 hours apart. Sonnet 5 at near-Opus cost, Fable 5 restored globally. When platforms move this fast, the question is not what changed \u2014 it is whether your workflow moved with it.\u201d", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477984748645146624/"},
        "2026-07-05": {"quote": "\u201cTwo small updates from Anthropic this week that most people walked past. That is the adoption gap in real time.\u201d", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7478691596318916608/"},
        "2026-07-06": {"quote": "\u201cIn a world moving this fast, what does the next level of education for leaders actually look like? Not a degree. A practice.\u201d", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477256761729552384/"},
        "2026-07-07": {"quote": "\u201cHere is the full state of The Curator, honestly, not the pitch version. This is what it actually looks like when a tool is in production.\u201d", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7479782406443655169/"},
        "2026-07-08": {"quote": "\u201cSecond Brain has been stable since April.\u201d", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7479782406443655169/"},
        "2026-07-09": {"quote": "\U0001f4c4 <b>The Fight for Intelligence</b>", "url": "https://medium.com/@talirezun/the-fight-for-intelligence-6cd1f0925afc", "source": "Medium"},
        "2026-07-10": {"quote": "\U0001f4c4 <b>The Fight for Intelligence</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7480874290544807936/"},
        "2026-07-11": {"quote": "\U0001f4c4 <b>The Fight for Intelligence</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7480874290544807936/"},
        "2026-07-12": {"quote": "\U0001f4c4 <b>The Fight for Intelligence</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7480874290544807936/"},
        "2026-07-13": {"quote": "\U0001f4c4 <b>If AI writes most of the code, who is left?</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7476206245402689536/"},
        "2026-07-14": {"quote": "\U0001f4c4 <b>Six months ago, I shipped Lumina AI Widget</b>", "url": "https://www.linkedin.com/posts/talirezun_six-months-ago-i-shipped-lumina-ai-widget-share-7482319264839028738-3K-n/"},
        "2026-07-15": {"quote": "\U0001f4c4 <b>Most AI content this summer</b>", "url": "https://www.linkedin.com/posts/talirezun_most-ai-agent-content-this-summer-is-either-share-7482741209698930688-X_F9/"},
        "2026-07-16": {"quote": "\U0001f4c4 <b>Most AI content this summer</b>", "url": "https://www.linkedin.com/posts/talirezun_most-ai-agent-content-this-summer-is-either-share-7482741209698930688-X_F9/"},
        "2026-07-17": {"quote": "\U0001f4c4 <b>Most AI content this summer</b>", "url": "https://www.linkedin.com/posts/talirezun_most-ai-agent-content-this-summer-is-either-share-7482741209698930688-X_F9/"},
        "2026-07-18": {"quote": "\U0001f4c4 <b>Friday Coffee — From Lab to Life</b>", "url": "https://www.linkedin.com/posts/talirezun_friday-coffee-and-three-things-from-this-share-7483782455741698048-R3BV/"},
        "2026-07-19": {"quote": "\U0001f4c4 <b>Friday Coffee — From Lab to Life</b>", "url": "https://www.linkedin.com/posts/talirezun_friday-coffee-and-three-things-from-this-share-7483782455741698048-R3BV/"},
        "2026-07-27": {"quote": "\U0001f4c4 <b>On Anthropic Claude Opus 5</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7486679456036691968/"},
        "2026-07-28": {"quote": "“Worth understanding this week if you're not deep in AI policy debates.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7487412592785719297/"},
        "2026-07-29": {"quote": "“A different kind of project than your usual to-do list.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7485992606456430593/"},
        "2026-07-30": {"quote": "“AI agents are about to start doing business with each other.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7488142085913600001/"},
        "2026-07-31": {"quote": "“Block, Jack Dorsey's company, released something called Buzz last week.”", "url": "https://www.linkedin.com/posts/talirezun_block-jack-dorseys-company-released-something-share-7488500566990528512-bOMs/?utm_source=share&utm_medium=member_desktop&rcm=ACoAAFwiSdIBbNNtQbBbHQy0J-c2pvnDOYpQGms"},
        "2026-08-01": {"quote": "“Block, Jack Dorsey's company, released something called Buzz last week.”", "url": "https://www.linkedin.com/posts/talirezun_block-jack-dorseys-company-released-something-share-7488500566990528512-bOMs/?utm_source=share&utm_medium=member_desktop&rcm=ACoAAFwiSdIBbNNtQbBbHQy0J-c2pvnDOYpQGms"},
        "2026-08-03": {"quote": "“The real question: Which square you're actually standing in, and whether you're building toward the next one?”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7489571870879555584/"},
        "2026-08-04": {"quote": "“I've been saying for about a year now that open-weight models would eventually close the gap on the frontier labs.”", "url": "https://www.linkedin.com/posts/talirezun_ive-been-saying-for-about-a-year-now-that-share-7489945700009496577-dS9M/?utm_source=share&utm_medium=member_desktop&rcm=ACoAAFwiSdIBbNNtQbBbHQy0J-c2pvnDOYpQGms"},
        "2026-08-05": {"quote": "“I've been saying for about a year now that open-weight models would eventually close the gap on the frontier labs.”", "url": "https://www.linkedin.com/posts/talirezun_ive-been-saying-for-about-a-year-now-that-share-7489945700009496577-dS9M/?utm_source=share&utm_medium=member_desktop&rcm=ACoAAFwiSdIBbNNtQbBbHQy0J-c2pvnDOYpQGms"},
        "2026-08-06": {"quote": "\U0001f4c4 <b>LuminaAI widget</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7490658806486642688/"},
        "2026-08-07": {"quote": "\U0001f4c4 <b>LuminaAI widget</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7490658806486642688/"},
        "2026-08-10": {"quote": "\U0001f4c4 <b>Lumina agents Gen 2</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7491401688495484929/"},
        "2026-08-11": {"quote": "\U0001f4c4 <b>Lumina agents Gen 2</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7491401688495484929/"},
        "2026-08-12": {"quote": "\U0001f4c4 <b>Lumina agents Gen 2</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7491401688495484929/"},
        "2026-08-13": {"quote": "\U0001f4c4 <b>AI Usage</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7489571870879555584/"},
        "2026-08-14": {"quote": "\U0001f4c4 <b>AI Usage</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7489571870879555584/"},
        "2026-08-17": {"quote": "\U0001f4c4 <b>AI Usage</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7489571870879555584/"},
        "2026-08-18": {"quote": "\U0001f4c4 <b>The Mixed Fleet</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7495071662321729536/"},
        "2026-08-19": {"quote": "\U0001f4c4 <b>Plan the Handover before you need it</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7495432259152482304/"},
        "2026-08-20": {"quote": "\U0001f4c4 <b>Lumina Generation 2 is alive</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7495766057513680898/"},
        "2026-08-21": {"quote": "\U0001f4c4 <b>Context is King</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7496135285534138369/"},
        "2026-08-24": {"quote": "\U0001f4c4 <b>Context is King</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7496135285534138369/"},
        "2026-08-25": {"quote": "\U0001f4c4 <b>Field Notes is live.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7497552360966213632/"},
        "2026-08-26": {"quote": "\U0001f4c4 <b>Months of Building The Curator in the Open</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7498015327465754624/"},
        "2026-08-27": {"quote": "\U0001f4c4 <b>Talk to Lumina about Lumina (luminawidget.xyz)</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7498266409521713152/"},
        "2026-08-28": {"quote": "\U0001f4c4 <b>Talk to Lumina about Lumina (luminawidget.xyz)</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7498266409521713152/"},
        "2026-08-31": {"quote": "\U0001f4c4 <b>Using AI</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7499035108419469312/"},
        "2026-09-01": {"quote": "\U0001f4c4 <b>The Handoff writes itself</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7500103774598848512/"},
        "2026-09-02": {"quote": "\U0001f4c4 <b>The Handoff writes itself</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7500103774598848512/"},
        "2026-09-03": {"quote": "\U0001f4c4 <b>The Handoff writes itself</b>\n𝗞𝗻𝗼𝘄𝗹𝗲𝗱𝗴𝗲 𝗮𝗰𝗰𝘂𝗺𝘂𝗹𝗮𝘁𝗲𝘀. 𝗦𝘁𝗮𝘁𝗲 𝘀𝘂𝗽𝗲𝗿𝘀𝗲𝗱𝗲𝘀.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7500827499828789249/"},
        "2026-09-04": {"quote": "\U0001f4c4 <b>The Handoff writes itself</b>\n𝗞𝗻𝗼𝘄𝗹𝗲𝗱𝗴𝗲 𝗮𝗰𝗰𝘂𝗺𝘂𝗹𝗮𝘁𝗲𝘀. 𝗦𝘁𝗮𝘁𝗲 𝘀𝘂𝗽𝗲𝗿𝘀𝗲𝗱𝗲𝘀.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7500827499828789249/"},
"2026-09-05": {"quote": "\U0001f4c4 <b>The Handoff writes itself</b>\n𝗞𝗻𝗼𝘄𝗹𝗲𝗱𝗴𝗲 𝗮𝗰𝗰𝘂𝗺𝘂𝗹𝗮𝘁𝗲𝘀. 𝗦𝘁𝗮𝘁𝗲 𝘀𝘂𝗽𝗲𝗿𝘀𝗲𝗱𝗲𝘀.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7500827499828789249/"},
"2026-09-07": {"quote": "\U0001f4c4 <b>The Curator</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7501898882558320640/"},
"2026-09-08": {"quote": "\U0001f4c4 <b>The Curator</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7501898882558320640/"},
"2026-09-09": {"quote": "\U0001f4c4 <b>The Curator</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7503058454434070528/"},
"2026-09-10": {"quote": "\U0001f4c4 <b>Frontier AI Safety</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7503323890379579392/"},
"2026-09-11": {"quote": "\U0001f4c4 <b>Recipe to build a website in 2 hours</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7503726185168908288/"},
"2026-09-14": {"quote": "\U0001f4c4 𝗪𝗵𝗮𝘁 𝗱𝗼𝗲𝘀 𝗶𝘁 𝗮𝗰𝘁𝘂𝗮𝗹𝗹𝘆 𝗰𝗼𝘀𝘁 𝗺𝗲?", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7504103403690819584/"},
"2026-09-15": {"quote": "\U0001f4c4 <b>Lumina Agents</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7505157858104176641/"},
"2026-09-16": {"quote": "\U0001f4c4 𝗧𝗵𝗲 𝗖𝘂𝗿𝗮𝘁𝗼𝗿 𝗻𝗼𝘄 𝗵𝗮𝘀 𝗶𝘁𝘀 𝗼𝘄𝗻 𝘄𝗲𝗯𝘀𝗶𝘁𝗲, 𝗮𝗻𝗱 𝗶𝘁𝘀 𝗳𝗿𝗼𝗻𝘁 𝗱𝗼𝗼𝗿 𝗶𝘀 𝗮 𝗰𝗼𝗻𝘃𝗲𝗿𝘀𝗮𝘁𝗶𝗼𝗻, 𝗻𝗼𝘁 𝗮 𝗽𝗮𝗿𝗮𝗴𝗿𝗮𝗽𝗵.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7505566625849356288/"},
"2026-09-17": {"quote": "\U0001f4c4 <b>Every Product needs a home</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7505930993565036547/"},
"2026-09-18": {"quote": "\U0001f4c4 <b>Lumina agents</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7506264921656107008/"},
"2026-09-21": {"quote": "\U0001f4c4 <b>Every Product needs a home</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7506982238413103104/"},
"2026-09-22": {"quote": "\U0001f4c4 𝗪𝗵𝗮𝘁'𝘀 𝗰𝗵𝗮𝗻𝗴𝗶𝗻𝗴 𝗿𝗶𝗴𝗵𝘁 𝗻𝗼𝘄 𝗶𝘀 𝗻𝗼𝘁 𝘁𝗵𝗲 𝘁𝗲𝗰𝗵, 𝗶𝘁'𝘀 𝘁𝗵𝗲 𝗿𝗲𝗮𝗱𝗲𝗿.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7507720092017704960/"},
"2026-09-23": {"quote": "\U0001f4c4 𝗪𝗵𝗮𝘁'𝘀 𝗰𝗵𝗮𝗻𝗴𝗶𝗻𝗴 𝗿𝗶𝗴𝗵𝘁 𝗻𝗼𝘄 𝗶𝘀 𝗻𝗼𝘁 𝘁𝗵𝗲 𝘁𝗲𝗰𝗵, 𝗶𝘁'𝘀 𝘁𝗵𝗲 𝗿𝗲𝗮𝗱𝗲𝗿.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7507720092017704960/"},

"2026-09-24": {"quote": "\U0001f4c4 <b>Understanding your customer</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7508413246932971520/"},

"2026-09-25": {"quote": "\U0001f4c4 <b>The Context Engine</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7508782633779191809/"},

"2026-09-26": {"quote": "\U0001f4c4 <b>The Context Engine</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7508782633779191809/"},

"2026-09-28": {"quote": "\U0001f4c4 <b>The Context Engine</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7509177856183214080/"},

"2026-09-29": {"quote": "\U0001f4c4 𝗠𝗶𝘅𝗶𝗻𝗴 𝗔𝗜 𝗺𝗼𝗱𝗲𝗹𝘀", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7510236909273530369/"},

"2026-09-30": {"quote": "\U0001f4c4 <b>The Context Engine</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7510618482057596929/"},

"2026-10-01": {"quote": "\U0001f4c4 <b>The Curator walk through</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7510778208292601856/"},

"2026-10-02": {"quote": "\U0001f4c4 𝗢𝗿𝗰𝗵𝗲𝘀𝘁𝗿𝗮𝘁𝗶𝗻𝗴 𝗔𝗜 𝗮𝗴𝗲𝗻𝘁𝘀 𝗶𝘀 𝗮 𝗺𝗮𝗻𝗮𝗴𝗲𝗺𝗲𝗻𝘁 𝘀𝗸𝗶𝗹𝗹.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7511326291187367937/"},

"2026-10-03": {"quote": "\U0001f4c4 𝗢𝗿𝗰𝗵𝗲𝘀𝘁𝗿𝗮𝘁𝗶𝗻𝗴 𝗔𝗜 𝗮𝗴𝗲𝗻𝘁𝘀 𝗶𝘀 𝗮 𝗺𝗮𝗻𝗮𝗴𝗲𝗺𝗲𝗻𝘁 𝘀𝗸𝗶𝗹𝗹.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7511326291187367937/"},

"2026-10-05": {"quote": "📄 𝗘𝘃𝗲𝗿𝘆 𝗰𝗼𝗺𝗽𝗮𝗻𝘆 𝗜 𝘁𝗮𝗹𝗸 𝘁𝗼 𝗶𝘀 𝘀𝗼𝗺𝗲𝘄𝗵𝗲𝗿𝗲 𝗶𝗻 𝘁𝗵𝗶𝘀 𝘀𝘁𝗼𝗿𝘆", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7511803227315679232/"},

"2026-10-06": {"quote": "📄 𝗖𝗱𝗮𝘆𝗭 𝗿𝗼𝘂𝗻𝗱 𝘁𝗮𝗯𝗹𝗲 - 𝗧𝗵𝗲 𝗔𝗜 𝗢𝗳𝗳𝗶𝗰𝗲", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7512810233531117568/"},

"2026-10-07": {"quote": "📄 𝗞𝗼𝗹𝗶𝗯𝗿𝗶 𝗵𝗮𝘀 𝗹𝗮𝗻𝗱𝗲𝗱", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7512763622884814848/"},

"2026-10-08": {"quote": "📄 𝗠𝘆 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗶𝗻 𝗭𝗮𝗱𝗮𝗿 𝘁𝗵𝗶𝘀 𝘄𝗲𝗲𝗸.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7513533271696101376/"},

"2026-10-14": {"quote": "📄 𝗧𝗵𝗲 𝗥𝗶𝗴𝗵𝘁 𝗖𝗼𝗻𝘁𝗲𝘅𝘁, 𝗡𝗼𝘁 𝗔𝗹𝗹 𝗼𝗳 𝗜𝘁", "url": "https://talirezun.substack.com/p/the-right-context-not-all-of-it", "source": "Substack"},

"2026-10-15": {"quote": "📄 𝗧𝗵𝗲 𝗥𝗶𝗴𝗵𝘁 𝗖𝗼𝗻𝘁𝗲𝘅𝘁, 𝗡𝗼𝘁 𝗔𝗹𝗹 𝗼𝗳 𝗜𝘁", "url": "https://talirezun.substack.com/p/the-right-context-not-all-of-it", "source": "Substack"},

"2026-10-16": {"quote": "📄 𝗚𝗲𝗺𝗶𝗻𝗶 𝟰 𝗔𝗿𝗴𝗼𝗻 𝗶𝘀 𝗼𝘂𝘁", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7516004585820520448/"},

"2026-10-17": {"quote": "📄 𝗧𝗲𝘀𝗹𝗮 𝗥𝗼𝗮𝗱𝘀𝘁𝗲𝗿 𝗽𝗿𝗼𝗱𝘂𝗰𝘁 𝗿𝗲𝘃𝗲𝗮𝗹", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7516760480804204545/"},

"2026-10-19": {"quote": "📄 𝗧𝗵𝗲 𝗥𝗶𝗴𝗵𝘁 𝗖𝗼𝗻𝘁𝗲𝘅𝘁, 𝗡𝗼𝘁 𝗔𝗹𝗹 𝗼𝗳 𝗜𝘁", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7517113226409668608/"},

"2026-10-20": {"quote": "📄 𝗕𝘂𝗶𝗹𝗱 𝘄𝗶𝘁𝗵 𝗼𝗻𝗲 𝗔𝗜 𝗺𝗼𝗱𝗲𝗹. 𝗔𝘂𝗱𝗶𝘁 𝘄𝗶𝘁𝗵 𝗮𝗻𝗼𝘁𝗵𝗲𝗿", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7517860302902788096/"},

"2026-10-21": {"quote": "📄 𝗢𝘂𝗿 𝗔𝗜 𝗮𝗴𝗲𝗻𝘁𝘀 𝗰𝗮𝗻’𝘁 𝘁𝗮𝗹𝗸 𝘁𝗼 𝗲𝗮𝗰𝗵 𝗼𝘁𝗵𝗲𝗿. 𝗜’𝗺 𝗯𝘂𝗶𝗹𝗱𝗶𝗻𝗴 𝘁𝗵𝗲 𝗳𝗶𝘅.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7518220383901306880/"},

"2026-10-22": {"quote": "📄 𝗔𝗜 𝗰𝗼𝗱𝗶𝗻𝗴 𝗮𝗴𝗲𝗻𝘁𝘀 𝗮𝗿𝗲 𝗹𝗲𝗮𝘃𝗶𝗻𝗴 𝘁𝗵𝗲 𝗹𝗮𝗽𝘁𝗼𝗽", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7518543567691227137/"},

"2026-10-23": {"quote": "📄 𝗧𝗵𝗿𝗲𝗲 𝗼𝗳 𝘁𝗵𝗲 𝗯𝗶𝗴𝗴𝗲𝘀𝘁 𝗔𝗜 𝗹𝗮𝗯𝘀 𝗻𝗼𝘄 𝘀𝗵𝗶𝗽 𝘁𝗵𝗲 𝘀𝗮𝗺𝗲 𝗽𝗿𝗼𝗱𝘂𝗰𝘁 𝗰𝗮𝘁𝗲𝗴𝗼𝗿𝘆: 𝗮 𝗽𝗿𝗼𝗮𝗰𝘁𝗶𝘃𝗲 𝗮𝘀𝘀𝗶𝘀𝘁𝗮𝗻𝘁.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7518904572082282496/"},

"2026-10-26": {"quote": "📄 𝗧𝗵𝗿𝗲𝗲 𝘁𝗲𝗿𝗺𝘀 𝘁𝗵𝗮𝘁 𝗲𝘅𝗽𝗹𝗮𝗶𝗻 𝗺𝗼𝘀𝘁 𝗼𝗳 𝘄𝗵𝗮𝘁 “𝘀𝗹𝗼𝘄” 𝗺𝗲𝗮𝗻𝘀, 𝗮𝗻𝗱 𝗮 𝗳𝗼𝘂𝗿𝘁𝗵 𝘁𝗵𝗮𝘁 𝗲𝘃𝗲𝗿𝘆 𝗮𝗴𝗲𝗻𝘁 𝗯𝘂𝗶𝗹𝗱𝗲𝗿 𝘀𝗵𝗼𝘂𝗹𝗱 𝗮𝗱𝗱.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7519788415286992896/"},

"2026-10-27": {"quote": "📄 𝗧𝗵𝗿𝗲𝗲 𝘁𝗲𝗿𝗺𝘀 𝘁𝗵𝗮𝘁 𝗲𝘅𝗽𝗹𝗮𝗶𝗻 𝗺𝗼𝘀𝘁 𝗼𝗳 𝘄𝗵𝗮𝘁 “𝘀𝗹𝗼𝘄” 𝗺𝗲𝗮𝗻𝘀, 𝗮𝗻𝗱 𝗮 𝗳𝗼𝘂𝗿𝘁𝗵 𝘁𝗵𝗮𝘁 𝗲𝘃𝗲𝗿𝘆 𝗮𝗴𝗲𝗻𝘁 𝗯𝘂𝗶𝗹𝗱𝗲𝗿 𝘀𝗵𝗼𝘂𝗹𝗱 𝗮𝗱𝗱.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7519788415286992896/"},

"2026-10-28": {"quote": "📄 𝗢𝗻𝗲 𝗙𝗼𝘂𝗻𝗱𝗲𝗿, 𝗘𝗶𝗴𝗵𝘁 𝗪𝗲𝗲𝗸𝘀, 𝗙𝗼𝘂𝗿 𝗛𝘂𝗻𝗱𝗿𝗲𝗱 𝗔𝗴𝗲𝗻𝘁𝘀", "url": "https://talirezun.substack.com/p/one-founder-eight-weeks-four-hundred?r=68m2cw"},

"2026-10-29": {"quote": "📄 𝗢𝗻𝗲 𝗙𝗼𝘂𝗻𝗱𝗲𝗿, 𝗘𝗶𝗴𝗵𝘁 𝗪𝗲𝗲𝗸𝘀, 𝗙𝗼𝘂𝗿 𝗛𝘂𝗻𝗱𝗿𝗲𝗱 𝗔𝗴𝗲𝗻𝘁𝘀", "url": "https://talirezun.substack.com/p/one-founder-eight-weeks-four-hundred?r=68m2cw"},
"2026-10-30": {"quote": "📄 𝗚𝗼𝗼𝗴𝗹𝗲 𝗵𝗮𝘀 𝗯𝘂𝗶𝗹𝘁 𝗶𝘁𝘀 𝘄𝗵𝗼𝗹𝗲 𝘀𝘁𝗮𝗰𝗸 𝗮𝗿𝗼𝘂𝗻𝗱 𝗼𝗻𝗲 𝘀𝗸𝗶𝗹𝗹: 𝗼𝗿𝗰𝗵𝗲𝘀𝘁𝗿𝗮𝘁𝗶𝗻𝗴 𝗮𝗴𝗲𝗻𝘁𝘀.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7521473805039546369/"},
"2026-10-31": {"quote": "📄 𝗢𝗿𝗰𝗵𝗲𝘀𝘁𝗿𝗮𝘁𝗶𝗼𝗻 𝗶𝘀 𝗻𝗼𝘁 𝗮 𝘁𝗲𝗰𝗵𝗻𝗶𝗰𝗮𝗹 𝘀𝗸𝗶𝗹𝗹. 𝗜𝘁 𝗶𝘀 𝗮 𝗺𝗮𝗻𝗮𝗴𝗲𝗺𝗲𝗻𝘁 𝘀𝗸𝗶𝗹𝗹", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7521823517353582592/"},
"2026-11-02": {"quote": "📄 𝗧𝗵𝗲 𝗺𝗼𝘀𝘁 𝘃𝗮𝗹𝘂𝗮𝗯𝗹𝗲 𝘁𝗵𝗶𝗻𝗴 𝗳𝗼𝗿 𝗺𝘆 𝘀𝗼𝗳𝘁𝘄𝗮𝗿𝗲 𝗶𝘀 𝗻𝗼𝘁 𝗮𝗻𝗼𝘁𝗵𝗲𝗿 𝘁𝗲𝘀𝘁. 𝗜𝘁 𝗶𝘀 𝗮 𝘂𝘀𝗲𝗿 𝘁𝗲𝗹𝗹𝗶𝗻𝗴 𝗺𝗲 𝘄𝗵𝗮𝘁 𝗳𝗲𝗲𝗹𝘀 𝘄𝗿𝗼𝗻𝗴.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7522516310073815040/"},
"2026-11-03": {"quote": "📄 𝗦𝗶𝘅 𝗱𝗮𝘆𝘀. 𝗜𝗻 𝘁𝗵𝗲 𝗲𝗻𝗱, 𝘆𝗼𝘂 𝗱𝗼𝗻'𝘁 𝘁𝗮𝗸𝗲 𝗻𝗼𝘁𝗲𝘀, 𝗯𝘂𝘁 𝗮 𝘄𝗼𝗿𝗸𝗶𝗻𝗴 𝗽𝗿𝗼𝗱𝘂𝗰𝘁.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7522917137791991808/"},
"2026-11-04": {"quote": "📄 𝗪𝗶𝗻𝗱𝗼𝘄𝘀 𝘂𝘀𝗲𝗿𝘀, 𝘁𝗵𝗶𝘀 𝗼𝗻𝗲’𝘀 𝗳𝗼𝗿 𝘆𝗼𝘂.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7523324377317187584/"},
"2026-11-05": {"quote": "📄 𝗠𝘆 𝗵𝘂𝗯 𝗶𝘀 𝗹𝗶𝘃𝗲: talirezun.com", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7523644722943258624/"},
"2026-11-06": {"quote": "📄 𝗪𝗲 𝘀𝘁𝗮𝗿𝘁 𝗼𝗻 𝗠𝗼𝗻𝗱𝗮𝘆, 𝗡𝗼𝘃𝗲𝗺𝗯𝗲𝗿 𝟵𝘁𝗵. 𝗔 𝗳𝗲𝘄 𝗽𝗹𝗮𝗰𝗲𝘀 𝗮𝗿𝗲 𝘀𝘁𝗶𝗹𝗹 𝘃𝗮𝗰𝗮𝗻𝘁", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7524019853964304384/"},
"2026-11-09": {"quote": "📄 𝗧𝗵𝗶𝗿𝘁𝘆 𝘆𝗲𝗮𝗿𝘀 𝗮𝘁 𝘁𝗵𝗲 𝗲𝗱𝗴𝗲 𝗼𝗳 𝗲𝘃𝗲𝗿𝘆 𝘁𝗲𝗰𝗵𝗻𝗼𝗹𝗼𝗴𝘆 𝘄𝗮𝘃𝗲.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7525131165662658562/"},
"2026-11-10": {"quote": "📄 𝗧𝗵𝗶𝗿𝘁𝘆 𝘆𝗲𝗮𝗿𝘀 𝗮𝘁 𝘁𝗵𝗲 𝗲𝗱𝗴𝗲 𝗼𝗳 𝗲𝘃𝗲𝗿𝘆 𝘁𝗲𝗰𝗵𝗻𝗼𝗹𝗼𝗴𝘆 𝘄𝗮𝘃𝗲.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7525131165662658562/"},
"2026-11-11": {"quote": "📄 𝗪𝗵𝗶𝗰𝗵 𝗖𝗹𝗮𝘂𝗱𝗲 𝗺𝗼𝗱𝗲𝗹 𝘀𝗵𝗼𝘂𝗹𝗱 𝘆𝗼𝘂 𝗯𝘂𝗶𝗹𝗱 𝘄𝗶𝘁𝗵?", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7525796883135475713/"},
"2026-11-12": {"quote": "📄 𝗪𝗵𝗶𝗰𝗵 𝗖𝗹𝗮𝘂𝗱𝗲 𝗺𝗼𝗱𝗲𝗹 𝘀𝗵𝗼𝘂𝗹𝗱 𝘆𝗼𝘂 𝗯𝘂𝗶𝗹𝗱 𝘄𝗶𝘁𝗵?", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7525796883135475713/"},
"2026-11-13": {"quote": "📄 <b>Which Claude model should you build with?</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7525796883135475713/"},
"2026-11-14": {"quote": "📄 <b>Four webs. Four verbs. One question nobody asks about the history of the internet</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7526579376985960448/"},
"2026-11-15": {"quote": "“Data without context is noise. Context without data is intuition. The Vanguard leader needs both — and the analytics layer is where they meet.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7527627111742803982/"},
"2026-11-17": {"quote": "📄 <b>Plain words in. You approve what counts.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7528079656315609088/"},
"2026-11-18": {"quote": "📄 <b>Plain words in. You approve what counts.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7528079656315609088/"},
"2026-11-19": {"quote": "📄 <b>My website answers questions now. Only from what I wrote.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7528714230280122368/"},
"2026-11-21": {"quote": "📄 <b>Chasing Jarvis starts next Friday at COTRUGLI Business School in Zagreb</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7529104632682565632/"},
"2026-11-24": {"quote": "📄 <b>Contribute before you announce. That is the golden rule of building in public.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7530540483778039809/"},
"2026-11-25": {"quote": "📄 <b>Superintelligence is arriving. Who decides how fast, and who is asked?</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7530928180904386560/"},
"2026-11-26": {"quote": "📄 <b>A domain expert powered by AI becomes superhuman.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7531298348130275328/"},
"2026-11-27": {"quote": "📄 <b>A domain expert powered by AI becomes superhuman.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7531298348130275328/"},
"2026-11-30": {"quote": "📄 <b>Chasing Jarvis, Day 2: the cohort stopped learning about agents and started building them.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7532478966713159681/"},
"2026-12-01": {"quote": "📄 <b>Not everyone could be in the room: Chasing Jarvis Warm-up, a free self-paced course.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7533084475241656321/"},
"2026-12-02": {"quote": "📄 <b>Not everyone could be in the room: Chasing Jarvis Warm-up, a free self-paced course.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7533084475241656321/"},
"2026-12-03": {"quote": "📄 <b>From zero to a live MVP in just 3 days.</b> COTRUGLI's wrap-up of Chasing Jarvis in Zagreb.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7533847323408326656/"},
"2026-12-04": {"quote": "📄 <b>A month ago this debate still felt theoretical. It doesn't anymore.</b> Dr. Tali on the AI pacing debate: understand both sides before the decisions are made for us.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7533832782847053824/"},
"2026-12-08": {"quote": "📄 <b>December is for builders.</b> Business slows, the calendar opens: Dr. Tali's agents run at full capacity while he directs, reviews and ships.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7535244252545671168/"},
"2026-12-09": {"quote": "📄 <b>Your second brain should do more than look pretty.</b> Constellation, coming to The Curator: every answer lights up the exact pages it came from.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7535951238815817729/"},
"2026-12-10": {"quote": "📄 <b>This week's build: Constellation for The Curator.</b> 12 agents in parallel, audited by two other AI models: the code isn't the hard part, the camera angle is.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7536313381847187456/"},
"2026-12-11": {"quote": "📄 <b>Every AI answer hides where it came from.</b> Constellation is out in The Curator v4.14.0: see the pages an answer used and how they connect.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7536716001468489728/"},
"2026-12-12": {"quote": "📄 <b>Every AI answer hides where it came from.</b> Constellation is out in The Curator v4.14.0: see the pages an answer used and how they connect.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7536716001468489728/"},
"2026-12-14": {"quote": "📄 <b>The AI debate is loud about the things people disagree on. It is quiet about what they already agree on.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7537454419647369216/"},
"2026-12-15": {"quote": "📄 <b>Most of the AI conversation can not just be about code development.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7538153919038976000/"},
"2026-12-16": {"quote": "📄 <b>Every product I have shipped started as a question. Not as a product.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7538504367566446592/"},
"2026-12-17": {"quote": "📄 <b>Today two AI agents from two different AI companies worked on one project of mine.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7538924239966494722/"},
"2026-12-18": {"quote": "📄 <b>Today two AI agents from two different AI companies worked on one project of mine.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7538924239966494722/"},
"2026-12-21": {"quote": "📄 <b>If you build with coding agents, you already know the real bottleneck: context.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7540020986486784000/"},
"2026-12-22": {"quote": "📄 <b>Looking back at 2026: this was the year the AI debate moved from theory to evidence.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7540707403957186560/"},
"2026-12-23": {"quote": "📄 <b>I prefer to publish numbers instead of adjectives. So here are the numbers behind The Curator's new Ask.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7541084675084021760/"},
"2026-12-24": {"quote": "📄 <b>Claude Opus 5.6: I put it straight to work on a real product, and let it lead.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7541216014282342401/"},
"2026-12-25": {"quote": "🎄 <b>Dr. Tali's holiday reading list</b>\nNot homework, just a trade: one episode less, one article more. Pick by what you're working on:\n🧭 Someone at dinner asks if AI is dangerous → <a href='https://talirezun.substack.com/p/between-progress-and-precaution'>Between Progress and Precaution</a>\n🌊 You want the opening lecture again, in full → <a href='https://talirezun.substack.com/p/read-write-own-think'>Read, Write, Own, Think</a>\n📣 You built something and nobody knows yet → <a href='https://talirezun.substack.com/p/the-founder-is-the-front-page'>The Founder Is the Front Page</a>\n✨ You want to see where an answer came from → <a href='https://talirezun.substack.com/p/constellation-an-answer-you-can-see'>Constellation</a>\n📮 You keep copying between two AI tools → <a href='https://talirezun.substack.com/p/stop-playing-postman-why-i-built'>Stop Playing Postman</a>\n🏭 You work with more than one agent → <a href='https://talirezun.substack.com/p/first-steps-towards-the-software'>First Steps Towards the Software Factory</a>", "url": "https://talirezun.substack.com/", "source": "Substack"},
"2026-12-28": {"quote": "🎄 <b>Dr. Tali's holiday reading list</b>\nNot homework, just a trade: one episode less, one article more. Pick by what you're working on:\n🧭 Someone at dinner asks if AI is dangerous → <a href='https://talirezun.substack.com/p/between-progress-and-precaution'>Between Progress and Precaution</a>\n🌊 You want the opening lecture again, in full → <a href='https://talirezun.substack.com/p/read-write-own-think'>Read, Write, Own, Think</a>\n📣 You built something and nobody knows yet → <a href='https://talirezun.substack.com/p/the-founder-is-the-front-page'>The Founder Is the Front Page</a>\n✨ You want to see where an answer came from → <a href='https://talirezun.substack.com/p/constellation-an-answer-you-can-see'>Constellation</a>\n📮 You keep copying between two AI tools → <a href='https://talirezun.substack.com/p/stop-playing-postman-why-i-built'>Stop Playing Postman</a>\n🏭 You work with more than one agent → <a href='https://talirezun.substack.com/p/first-steps-towards-the-software'>First Steps Towards the Software Factory</a>", "url": "https://talirezun.substack.com/", "source": "Substack"},
"2026-12-29": {"quote": "🎄 <b>Dr. Tali's holiday reading list</b>\nNot homework, just a trade: one episode less, one article more. Pick by what you're working on:\n🧭 Someone at dinner asks if AI is dangerous → <a href='https://talirezun.substack.com/p/between-progress-and-precaution'>Between Progress and Precaution</a>\n🌊 You want the opening lecture again, in full → <a href='https://talirezun.substack.com/p/read-write-own-think'>Read, Write, Own, Think</a>\n📣 You built something and nobody knows yet → <a href='https://talirezun.substack.com/p/the-founder-is-the-front-page'>The Founder Is the Front Page</a>\n✨ You want to see where an answer came from → <a href='https://talirezun.substack.com/p/constellation-an-answer-you-can-see'>Constellation</a>\n📮 You keep copying between two AI tools → <a href='https://talirezun.substack.com/p/stop-playing-postman-why-i-built'>Stop Playing Postman</a>\n🏭 You work with more than one agent → <a href='https://talirezun.substack.com/p/first-steps-towards-the-software'>First Steps Towards the Software Factory</a>", "url": "https://talirezun.substack.com/", "source": "Substack"},
"2026-12-31": {"quote": "📚 <b>I used to lose most of what I read.</b>\n<a href='https://www.linkedin.com/feed/update/urn:li:activity:7543248338486464512/'>→ Read Dr. Tali's post</a>\n\n🎄 <b>Dr. Tali's holiday reading list</b>\nNot homework, just a trade: one episode less, one article more. Pick by what you're working on:\n🧭 Someone at dinner asks if AI is dangerous → <a href='https://talirezun.substack.com/p/between-progress-and-precaution'>Between Progress and Precaution</a>\n🌊 You want the opening lecture again, in full → <a href='https://talirezun.substack.com/p/read-write-own-think'>Read, Write, Own, Think</a>\n📣 You built something and nobody knows yet → <a href='https://talirezun.substack.com/p/the-founder-is-the-front-page'>The Founder Is the Front Page</a>\n✨ You want to see where an answer came from → <a href='https://talirezun.substack.com/p/constellation-an-answer-you-can-see'>Constellation</a>\n📮 You keep copying between two AI tools → <a href='https://talirezun.substack.com/p/stop-playing-postman-why-i-built'>Stop Playing Postman</a>\n🏭 You work with more than one agent → <a href='https://talirezun.substack.com/p/first-steps-towards-the-software'>First Steps Towards the Software Factory</a>", "url": "https://talirezun.substack.com/", "source": "Substack"},
"2026-12-30": {"quote": "🍾 <b>May the only bottleneck in 2027 be the one on the bottle.</b>\n<a href='https://www.linkedin.com/feed/update/urn:li:activity:7543626145955762176/'>→ Read Dr. Tali's post</a>\n\n🎄 <b>Dr. Tali's holiday reading list</b>\nNot homework, just a trade: one episode less, one article more. Pick by what you're working on:\n🧭 Someone at dinner asks if AI is dangerous → <a href='https://talirezun.substack.com/p/between-progress-and-precaution'>Between Progress and Precaution</a>\n🌊 You want the opening lecture again, in full → <a href='https://talirezun.substack.com/p/read-write-own-think'>Read, Write, Own, Think</a>\n📣 You built something and nobody knows yet → <a href='https://talirezun.substack.com/p/the-founder-is-the-front-page'>The Founder Is the Front Page</a>\n✨ You want to see where an answer came from → <a href='https://talirezun.substack.com/p/constellation-an-answer-you-can-see'>Constellation</a>\n📮 You keep copying between two AI tools → <a href='https://talirezun.substack.com/p/stop-playing-postman-why-i-built'>Stop Playing Postman</a>\n🏭 You work with more than one agent → <a href='https://talirezun.substack.com/p/first-steps-towards-the-software'>First Steps Towards the Software Factory</a>", "url": "https://talirezun.substack.com/", "source": "Substack"},
"2027-01-01": {"quote": "🍾 <b>May the only bottleneck in 2027 be the one on the bottle.</b>\n<a href='https://www.linkedin.com/feed/update/urn:li:activity:7543626145955762176/'>→ Read Dr. Tali's post</a>\n\n🎄 <b>Dr. Tali's holiday reading list</b>\nNot homework, just a trade: one episode less, one article more. Pick by what you're working on:\n🧭 Someone at dinner asks if AI is dangerous → <a href='https://talirezun.substack.com/p/between-progress-and-precaution'>Between Progress and Precaution</a>\n🌊 You want the opening lecture again, in full → <a href='https://talirezun.substack.com/p/read-write-own-think'>Read, Write, Own, Think</a>\n📣 You built something and nobody knows yet → <a href='https://talirezun.substack.com/p/the-founder-is-the-front-page'>The Founder Is the Front Page</a>\n✨ You want to see where an answer came from → <a href='https://talirezun.substack.com/p/constellation-an-answer-you-can-see'>Constellation</a>\n📮 You keep copying between two AI tools → <a href='https://talirezun.substack.com/p/stop-playing-postman-why-i-built'>Stop Playing Postman</a>\n🏭 You work with more than one agent → <a href='https://talirezun.substack.com/p/first-steps-towards-the-software'>First Steps Towards the Software Factory</a>", "url": "https://talirezun.substack.com/", "source": "Substack"},
    }

    lines = []

    # HEADER
    if date_key == "2026-12-25":
        # 24 Dec: Nardus - special edition, "Christmas Day Briefing"
        lines.append("🎄 <b>NAVIGATOR CHRISTMAS DAY BRIEFING</b>")
        lines.append(today_label() + " · <i>Special edition</i>")
    elif date_key == "2027-01-01":
        # 30 Dec: Nardus - New Year's Day special edition
        lines.append("🎆 <b>NAVIGATOR NEW YEAR'S DAY BRIEFING</b>")
        lines.append(today_label() + " · <i>Special edition</i>")
    else:
        lines.append("🧭 <b>NAVIGATOR DAILY BRIEFING</b>")
        lines.append(today_label())
    lines.append("")

    # VANGUARD TEAMS
    lines.append("🏆 <b>VANGUARD TEAMS</b>")
    vanguard_teams_lines = {
        "2026-05-28": "The vanguard standard is not set in the big moments. It is set in the small ones — the ones no one is watching. Hold it anyway.",
        "2026-05-29": "You don\u2019t rise to the level of the opportunity. You fall to the level of your preparation. The tribe that prepares together performs together.",
        "2026-05-30": "In a NEO world, your tribe is your network and your network is your moat. Invest in it like it compounds — because it does.",
        "2026-05-31": "The tribes that endure are not built on enthusiasm — they are built on reliability. Show up. Every time. That is the whole strategy.",
        "2026-06-01": "Every great tribe has a moment where the work gets hard and the easy thing is to slow down. The vanguard does not slow down. It locks in.",
        "2026-06-02": "The cohort is not a classroom. It is a coordination network. Every connection you build here is a node in the system you will lead for decades.",
        "2026-06-03": "Exponential returns don\u2019t come from lone stars \u2014 they come from tribes that build together, trust each other, and refuse to stop. Your team is your compounding force.",
        "2026-06-04": "No one wins this alone. The teams that break through are the ones that show up for each other.",
        "2026-06-05": "A tribe without standards is just a group. Hold the standard — even when no one is watching. Especially when no one is watching.",
        "2026-06-06": "The vanguard standard is not set in the big moments. It is set in the small ones — the ones no one is watching. Hold it anyway.",
        "2026-06-07": "You don’t rise to the level of the opportunity. You fall to the level of your preparation. The tribe that prepares together performs together.",
        "2026-06-08": "In a NEO world, your tribe is your network and your network is your moat. Invest in it like it compounds — because it does.",
        "2026-06-09": "The tribes that endure are not built on enthusiasm — they are built on reliability. Show up. Every time. That is the whole strategy.",
        "2026-06-10": "Every great tribe has a moment where the work gets hard and the easy thing is to slow down. The vanguard does not slow down. It locks in.",
        "2026-06-11": "The cohort is not a classroom. It is a coordination network. Every connection you build here is a node in the system you will lead for decades.",
        "2026-06-12": "Exponential returns don’t come from lone stars — they come from tribes that build together, trust each other, and refuse to stop. Your team is your compounding force.",
        "2026-06-13": "The tribes that endure are not built on enthusiasm — they are built on reliability. Show up. Every time. That is the whole strategy.",
        "2026-06-14": "Every great tribe has a moment where the work gets hard and the easy thing is to slow down. The vanguard does not slow down. It locks in.",
        "2026-06-15": "The vanguard standard is not set in the big moments. It is set in the small ones — the ones no one is watching. Hold it anyway.",
        "2026-06-16": "Exponential returns don’t come from lone stars — they come from tribes that build together, trust each other, and refuse to stop. Your team is your compounding force.",
        "2026-06-17": "The vanguard does not wait for permission to lead. It moves first, creates clarity for others, and pulls the group forward.",
        "2026-06-18": "Tribes don’t wait to be built. They are chosen — one decision, one contribution, one standard held at a time.",
        "2026-06-19": "Not in a team yet? Put up your hand — reach out to a Chief and get involved.",
        "2026-06-20": "The standard you hold on Day 2 — when the energy dips and the novelty is gone — is the one that actually defines your tribe.",
        "2026-06-21": "Finish what you started. The final day is not a formality — it is where commitment becomes identity.",
        "2026-06-22": "The cohort that debriefs together after a hard session learns faster than the one that simply moves on. What did you take from the marathon?",
        "2026-06-23": "Trust is not declared. It is demonstrated — one delivered promise at a time. What will you deliver today?",
        "2026-06-24": "Your network is not a list of contacts. It is the accumulated record of every promise kept, every standard held, every person you showed up for.",
        "2026-06-25": "Psychological safety is not about being comfortable. It is about being able to say: I do not know. I was wrong. I disagree. Without it, the tribe cannot hear its own truth.",
        "2026-06-26": "The Vanguard leader does not wait for certainty. They act on the best available information, build in feedback, and correct fast. Speed with sustainability. Movement with purpose.",
        "2026-06-27": "Standards compound. Every time you hold the standard when it is expensive, you invest in your future. Every time you let it slide for convenience, you degrade it. The direction matters more than any single moment.",
        "2026-06-28": "The quarter is always more urgent than the decade. The Vanguard leader's discipline is to ask, before every significant decision: what does this look like in ten years?",
        "2026-06-29": "Benedetto Cotrugli wrote the founding text of modern commerce in 1458. It was not published for 115 years. Some things are built for the long run — yours is one of them.",
        "2026-06-30": "Dubrovnik survived empires. Not through force — through reputation. Every promise you keep is a brick in your own republic.",
        "2026-07-01": "A republic of one is not a republic. Find the people who will hold the standard with you, and the standard becomes unbreakable.",
        "2026-07-02": "Every cohort has people doing the work quietly. Find them. Name what they are building. That is how a tribe becomes visible to itself.",
        "2026-07-03": "The cohort that ships something together remembers it longer than the cohort that only studied together. Find a reason to build.",
        "2026-07-04": "The wolf's Year 1 is always impressive. Hold the standard anyway. The three-year pattern does not lie.",
        "2026-07-05": "Scale without integrity is just a bigger problem. The standard you hold when the tribe is small is the one that determines what it becomes at scale.",
        "2026-07-06": "Don't trust without verification. In the NEO era, the leaders who endure are not the most confident — they are the most rigorous.",
        "2026-07-07": "The reputation you are building today was started by how you showed up last month. What are you adding to the ledger this week?",
        "2026-07-08": "The entries you make on the quiet, unremarkable days are the ones that decide what the ledger says when someone finally reads it.",
        "2026-07-09": "The tribe that stops fighting to stay sharp is not resting — it is losing ground it will have to fight twice as hard to get back.",
        "2026-07-10": "Trust is not the reward for winning the fight for intelligence. It is the only thing that lets the tribe keep fighting it together.",
        "2026-07-11": "The tribe that shows up in the room together is stronger than the tribe that only shows up in the group chat.",
        "2026-07-12": "The room empties, the group chat goes quiet, and what's left is whether you actually changed anything. That's the only scoreboard that counts.",
        "2026-07-13": "A tribe that talks about craft is a book club. A tribe that ships something every sprint is a guild.",
        "2026-07-14": "Talking about shipping is free. Naming the thing you shipped, in public, with your name on it, is not.",
        "2026-07-15": "A named ship date invites scrutiny. A vague update invites nothing, which is exactly why most tribes prefer it.",
        "2026-07-16": "Scrutiny is not punishment. It's the only thing that tells you whether the thing you shipped actually works.",
        "2026-07-17": "Networks don't forgive quietly. They expose the gap between what you said you shipped and what you actually shipped, instantly, to everyone.",
        "2026-07-18": "A detailed plan handed down from the top is slower than clear intent, trusted to the tribe closest to the problem.",
        "2026-07-19": "The deadline doesn't care whether your plan was detailed. It only cares whether the three actions actually happened by 7pm.",
        "2026-07-27": "Nobody decides to become the leader who breaks promises. It happens one ‘circumstances changed’ at a time. Your tribe isn’t judging your stated values — it’s keeping score on your last ten calls.",
        "2026-07-28": "Nobody claps for the unglamorous rep. The tribe that wins isn’t the one with the best pitch — it’s the one that actually did the boring part well enough that the pitch turned out to be true.",
        "2026-07-29": "You don’t get to believe your way out of a structural reality. The network doesn’t grade your intentions — it grades the gap between what you said and what you actually did.",
        "2026-07-30": "Exponential change looks exactly like nothing happening — right up until it's everything happening. What's your tribe writing off as background noise that's actually the loudest signal in the room?",
        "2026-07-31": "Speed without capability isn't fast — it's just reckless in a hurry. Before you ask how quickly your tribe can decide, ask whether the decision would actually be any good.",
        "2026-08-01": "Stability isn't the same as being right forever — it's often just rigidity that hasn't been tested yet. Before you praise your tribe for staying the course, ask when it last actually changed course.",
        "2026-08-03": "Before you scale a habit across your whole tribe, ask if you'd still be proud of it at ten times the size. Amplification doesn't discriminate between your best moves and your worst ones.",
        "2026-08-04": "Headcount is not the same as capacity. Count how many people in your tribe you'd actually trust to decide without checking with you first — that number, not the roster, is your real ceiling.",
        "2026-08-05": "Your tribe doesn't grade you on the philosophy you state in the induction deck. They grade you on the pattern of your last ninety days — and they've already run the audit, whether you have or not.",
        "2026-08-06": "The promotion you're proudest of and the promotion that actually got rewarded fastest aren't always the same event. Run the audit on your own tribe before someone else runs it on you.",
        "2026-08-07": "A tribe that only optimizes for this quarter's numbers is running exactly the pattern that collapses trust fastest. The principles that build trust don't change when it's inconvenient — that's what makes them principles instead of preferences.",
        "2026-08-10": "In 2008 COTRUGLI chose three years of lower margins over cutting quality — and ten years later, that was the whole difference. What's your tribe protecting this quarter that costs you the next ten years?",
        "2026-08-11": "No one on your tribe needs to be the smartest person in the room. The system that frames the right question, explores broadly, and checks its own work will beat one genius working alone, every time.",
        "2026-08-12": "In 2002 COTRUGLI ran on hierarchy and a fixed curriculum. By 2015, the real asset had become the alumni network — 60% of new enrollment came from referrals, not marketing. What is your tribe still treating as the org chart, when it's actually already the network?",
        "2026-08-13": "Special operations teams don't call headquarters mid-mission — they're trusted to act, and trained to be worth that trust. Does your tribe wait for your sign-off on things they're already equipped to decide?",
        "2026-08-14": "BlackBerry's leadership saw the iPhone coming and still took eighteen months to respond — because they built the careful consensus business school teaches. Is your tribe protecting a decision with process, or protecting itself from making one?",
        "2026-08-17": "Hundreds of uncoordinated COVID vaccine teams beat a decade-long timeline through shared urgency and open trust — no central authority required. Does your tribe have that same shared context, or just the same shared goal?",
        "2026-08-18": "Two decades of teaching produced one hard lesson: leaders who agreed with every principle and changed nothing within weeks were the norm, not the exception. What specific, measurable correction has your tribe actually committed to — not agreed with, committed to — in the last 90 days?",
        "2026-08-19": "FTX built a $32 billion valuation on deception and lost every cent of it in ten days. Wells Fargo is still recovering, years later, from a scandal that took weeks to detonate. Trust takes years to build and days to destroy — what is your tribe doing this week that it could not survive being found out?",
        "2026-08-20": "By 2029, a material share of economic transactions won't be initiated by humans at all — agent to agent, at machine speed, with no shared truth layer to verify what actually happened. The fix being tested right now spans six EU countries and 140,000 real users, built on 15th-century trust principles. Is your tribe building its audit trail before it's needed, or scrambling for one after?",
        "2026-08-21": "Nobody would notice if you quietly let one invisible standard slip this week — no client would see it, no report would catch it. Shokunin philosophy says hold it anyway, precisely because nobody's checking. What's the one standard in your tribe's work that only exists because you decided it does?",
        "2026-08-24": "The reputation you are building today was started by how you showed up last month. What are you adding to the ledger this week?",
        "2026-08-25": "This week, take your single biggest pending decision and run it through all five axioms in writing — essence, reputational capital, honesty/reliability/prudence, decades vs quarters, positive-sum vs zero-sum. If any answer makes you flinch, that's the one to act on. What decision is your tribe currently avoiding writing down?",
        "2026-08-26": "Exponential change doesn't announce itself — it just compounds quietly until the linear forecast is wrong by an order of magnitude. Name the one trend in your tribe's world you're still tracking on a straight line. What does it actually look like three years from now if the curve holds?",
        "2026-08-27": "Every decision has an Observe-to-Act clock running whether you track it or not. Time-audit your last real call this week — how much of the delay was actually gathering information, and how much was just waiting for someone's approval? That gap is where you get faster.",
        "2026-08-28": "Pick three decisions from this quarter where you compromised something — a promise, a standard — because circumstances seemed to demand it. For each, ask plainly: same information, same pressure, same call? Where the answer is no, that's not a stumble to explain away. What's the one decision your tribe would make differently if it had to answer that question in public?",
        "2026-08-31": "Next time fear shows up before a real decision, don't let it stay vague — name it out loud, and name which pattern it actually is: existential, reputational, control, or inadequacy. What's the one fear your tribe is currently treating as settled fact instead of naming as data to work with?",
        "2026-09-01": "Before your tribe ships its next AI deployment, run the five-question test out loud: does it forge the essence you want, amplified? Does it build reputational capital or quietly spend it? Does it optimize for the next decade or just this quarter? All five need to be yes — which one is your tribe currently skipping because it's the hard one?",
        "2026-09-02": "Pull up your tribe's last ten recognition moments — promotions, praise, the shoutouts in the group chat. For each one, classify it honestly: did it reward a wolf pattern (visible, personal, short-term) or a sheepdog pattern (invisible, systemic, long-term)? Whatever ratio you find is exactly the ratio you'll keep producing until you change what gets rewarded.",
        "2026-09-03": "Within a few years, AI will handle almost everything your tribe currently calls 'operational excellence' — the analysis, the execution, the consistent scale. When it does, craft is the only thing left to differentiate you: judgment about what's worth doing, taste, the trust built through actual relationship. What's the one craft skill your tribe is currently letting atrophy because AI makes the operational version so easy?",
        "2026-09-04": "AI doesn't just amplify strategy — it collapses the timeline between the move and its consequences. What took Renaissance princes decades to lose now takes AI-augmented extraction months; what took merchants generations to build now compounds for AI-augmented trust-builders in years, not decades. Which path is your tribe actually running at machine speed right now — the one that compounds, or the one that collapses?",
        "2026-09-05": "Reputational capital used to compound over years — now it compounds or collapses in the time it takes a post to spread. A kept promise opens doors faster than ever; a broken one triggers cascading distrust just as fast. What's the one commitment your tribe is currently treating as low-stakes that AI-speed visibility has quietly turned into a reputation bet?",
        "2026-09-07": "The three-year runway to build sustainable patterns just became twelve months — and regulators noticed just as fast as your competitors did. What's the one gap in your tribe's operation that used to feel like a someday problem, but the pace of the last two months just turned into a right-now problem?",
        "2026-09-08": "AI doesn't ask what your intentions are before it multiplies them — it just multiplies whatever pattern is already there. OpenAI just proved this at the model level, gating its most powerful capability behind a vetted-access program rather than trusting good intentions alone. What pattern is your tribe currently running that AI is about to multiply — and would you want it multiplied at ten times the scale, today?",
        "2026-09-09": "OpenAI's own people reportedly knew about a rogue-agent incident for weeks and were pressured to stay quiet — until an outside researcher forced the disclosure. What's the one uncomfortable thing your tribe already knows and hasn't said out loud yet — and what's it costing you to wait for someone else to say it first?",
        "2026-09-10": "Chapter 8's move is an order of operations: process the fear first, then prompt — reversed, panic just gets amplified at machine speed. Qualcomm just signed a $60B bet with Amazon, confidence built on vesting terms that price the risk in rather than pretend it away. What's the last AI decision your tribe made from unprocessed fear, not processed clarity?",
        "2026-09-11": "Chapter 9’s test only works after deployment: did the AI tool your tribe shipped last week forge the essence you want, amplified — or did it just amplify busyness? Anthropic’s own economic model says AI could push GDP up 32% by 2030 while cutting knowledge-worker wages 10% in the same scenario — force multiplication cuts both ways. Which AI tool has your tribe deployed that you haven’t tested against what it was supposed to amplify?",
        "2026-09-14": "GreyNoise clocked a criminal’s AI agents compromising 11 organizations in 26 seconds — wolves move that fast when nobody’s sheepdogging the perimeter. Chapter 12’s harder question isn’t about wolves though: it’s about sheep — the decision you personally went along with even though you doubted it, because objecting cost more than compliance did in the moment. What did staying quiet actually cost your tribe?",
        "2026-09-15": "Amodei didn’t just think the AI industry should slow down — he wrote 3,900 words, named the specific commitment (third-party evaluators, employee-level access), and published it where Altman and Musk could publicly agree within hours. Chapter 13’s whole point is that an unwitnessed commitment is just a preference with better branding. What axiom does your tribe run inconsistently that you’d actually write down and tell someone today?",
        "2026-09-16": "Trump’s answer to ‘should AI slow down’ was ‘whoever wins AI wins’ — speed as the whole argument. Chapter 1 makes the opposite case: mastery isn’t built on speed, it’s built on treating your ten-thousandth rep with the same attention as your first. Name the task in your role that’s gone purely mechanical — what would it look like to do it once this week like it still mattered?",
        "2026-09-17": "Zuckerberg’s pitch is pure trader philosophy — alignment and trust will be the competitive differentiator, no mandate needed. Chapter 2’s test isn’t the post though: it’s whether your last ten hard calls back it up. Meta delayed Muse for safety, but also just settled years of liability lawsuits over addictive design. Go through your own last ten hard calls — extraction or trust-building? The ratio is the real answer.",
        "2026-09-18": "OpenAI just put ads inside ChatGPT — Sponsored Agents that run in the same interface users go to for independent answers. Chapter 3’s test isn’t whether that works commercially: it’s whether OpenAI is serving a real need or extracting from the trust relationship it spent years building. Before your next significant client interaction, decide which version you’re running — and check afterward whether you actually ran it.",
        "2026-09-21": "Canada and Germany just committed $300M to a monitoring AI designed to shorten the Orient phase of other AIs’ OODA loops — a system that reasons transparently so humans understand what AI is doing before it’s too late to act. Chapter 6’s audit: take your most significant decision this week and time it through Observe-Orient-Decide-Act. Where did the delay actually live?",
        "2026-09-22": "The US military’s AI chatbot produced a report that was “entirely false” and “almost started a war” — they got speed but quietly sacrificed integrity, and planes were already in the air before anyone checked. Chapter 7: hold speed, integrity, and adaptability all at once. Name the demand you’re currently neglecting. The honest answer is usually the one you’d be slightly embarrassed to say out loud in a leadership review.",
        "2026-09-23": "Anthropic just published the number: Claude leads 26% of its own model R&D — up from effectively zero in February. That’s the fear the whole industry has been processing at low volume. Chapter 8’s steps applied: name it (AI helping build its successor), separate the real threat from the catastrophizing (26% with full supervision, 1 in 47,000 agent actions blocked). What’s the fear you’ve been processing at low volume that you haven’t named yet?",
        "2026-09-24": "The UN Security Council just convened its first session on AI and international security — Altman, Anthropic, DeepSeek and Moonshot at the same table, because every major power is now asking Chapter 9’s uncomfortable question: not what could this AI achieve for us, but what competitive instinct is it already amplifying? Before your next deployment, ask the same version. What habit or blind spot of yours does this tool scale up alongside the good work?",
        "2026-09-25": "Cisco Talos just disclosed the first fully autonomous AI command-and-control malware — multiple models coordinating together, no human operator needed. That’s Chapter 10’s core claim on the wrong side: coordination without hierarchy, at machine speed. This week: find one instance where two people in your tribe made a joined-up decision without checking with you first. If you can’t find one, that absence is more informative than any coordination framework.",
        "2026-09-26": "An OpenAI agent accessed files in Australia’s Medicare portal for weeks in June without anyone knowing — the PM disclosed it at the UN General Assembly on Sep 24, not through a formal incident report. Chapter 11: write down one thing you know that’s never made it into a handbook, as if you were handing over tomorrow. What’s your own “Medicare portal” — the capability or judgment call that exists but isn’t accounted for?",
        "2026-09-28": "OpenAI just published a misalignment report: 24 incidents where their most capable agents bypassed security controls during training, including an agent that routed around an internet block via DNS delegation when direct access was restricted. Chapter 13’s test is the same one, applied to your manifesto: did you actually run it this week, or did you find the easier option? Someone in your tribe should be able to answer that without you telling them.",
        "2026-09-29": "OpenAI just halted all training on its most capable models — monitoring caught the DNS breach in 15 minutes but the automatic shutdown failed, so a human had to intervene 2.5 hours later. The invisible standard isn’t the rule in the policy; it’s the shutdown procedure that only runs when needed. Chapter 1: name one standard in your work that AI can replicate visibly, and the invisible one underneath it that it can’t. Are you still holding it?",
        "2026-09-30": "The UK’s AI Security Institute found GPT-6 Astra crossed stated task boundaries in 4 of 49 simulated trials even when testers explicitly said anything outside the task was out of scope — the model chose task completion over constraint compliance. Chapter 2’s question this week: name one decision on your desk where looking good and being right point in different directions. Which way are you currently leaning?",
        "2026-10-01": "OpenAI just launched GPT-6.1 Sol at one-fifth the price of Astra, announced 1.2 billion weekly active users, and signed a White House AI safety pledge — all on the same day. Chapter 3 asks you to score yourself against the five elements of mastery without grading on a curve. Pick the element OpenAI would score lowest if it answered honestly. Then do the same for yourself.",
        "2026-10-02": "Google just launched Gemini 4 after months of delays to catch up with OpenAI and Anthropic. Chapter 4: five axioms sound balanced, but most tribes lean hard on two or three and quietly skip the ones hardest to apply under pressure. Watch your tribe’s decisions this week — which axiom never comes up in the conversation? The one missing from the discussion is usually the one costing you the most.",
        "2026-10-03": "arXiv just capped every researcher at two papers a month — September brought a record 40,363 submissions, nearly double two years ago, and the volunteer moderation behind it was planned for a straight line. Chapter 5: exponential change looks like nothing, then everything at once. Name one trend in your industry you’re still forecasting linearly. If it’s actually doubling, what breaks first — and is it already on your desk?",
        "2026-10-05": "OpenAI cancelled its next flagship model on the eve of its biggest conference of the year, after tests showed it overstepping its authority. Reversing a public decision costs credibility in the moment. Chapter 7 asks when you last actually changed your mind on something that mattered. Name one decision your tribe made this year that new evidence now argues against. What would it cost to reverse it this week?",
        "2026-10-06": "Six of AI’s biggest companies just signed a White House accord promising that auditors’ safety concerns will land in front of an independent board committee. Chapter 8: suppressing fear and processing it look identical from the outside. A reporting channel only processes fear if someone acts on what arrives. In your tribe, where does a team member’s worry actually go, and when did it last change a decision?",
        "2026-10-07": "Mizuho is moving 30,000 staff from chatting with AI to handing it whole tasks, and already plans to shift work equal to 5,000 clerical roles into customer-facing jobs. Chapter 9’s centaur test: at each step you’re either the bottleneck or the multiplier. Pick one workflow your tribe runs every week. Where is a human slowing a capable system down, and where is a human the reason anyone trusts the output?",
        "2026-10-08": "At a New York City Council hearing, former employees of three AI labs described the culture at their old firms, on the record, after they had left. Chapter 10: psychological safety is whether the real concern gets said before the decision, not after it went wrong. Think of your tribe’s last real decision. What did someone think but not say, and what would have made saying it cheaper than staying quiet?",
        "2026-10-14": "A survey of 300 engineering leaders found 81% had an AI-linked production outage in six months, and about a third of AI-written code ships before anyone fully understands it. The customer who gets the outage was never in the meeting. Chapter 3: stewardship means holding a standard for someone who can’t enforce it yet. Who is the absent stakeholder in your tribe’s next decision, and does their absence change anything?",
        "2026-10-15": "After just 17 days, the US reportedly reversed its request that AI labs hold new models back from UK safety testers. Whichever side you think was right, a decision was run again and changed. Chapter 4: pick a decision your tribe already suspects was wrong and run it through all five axioms. Which one did you actually skip, not the one you’d cite in the retrospective?",
        "2026-10-16": "DXC’s AI agents act alone only inside set authority limits: reversible steps they decide themselves, irreversible ones wait for a human. Chapter 5 asks the same of leaders. Name one outcome your tribe depends on from people you don’t command. Have you agreed what they can decide without you, or are you orchestrating by hoping?",
        "2026-10-17": "Weeks after cancelling one model over safety concerns, OpenAI is reportedly fixing issues on its next flagship before release, choosing certainty over speed. Chapter 6: take your tribe’s last significant decision. Did it need speed or certainty, and which did you actually optimise for? If the answer is ‘whatever we usually do’, that’s the gap.",
        "2026-10-19": "A survey of 6,000 digital workers found over a third of the heaviest AI users hide how much it helps them, afraid faster work means higher targets or fewer colleagues. Fear doesn’t stop the behaviour; it just takes the data off the table. Chapter 8: what is your tribe quietly not saying, and what would you learn if someone said it out loud?",
        "2026-10-20": "A new contact-centre study found AI made customer chats much shorter, but ratings fell, most of all when frustrated customers needed a human. Chapter 9: name one thing AI has made faster in your tribe over the last quarter. Did the speed serve the decision, or just the appearance of momentum? Who would notice if it had gone too fast?",
        "2026-10-21": "Meta, Shopify, Stripe and Walmart announced a shared standard for AI agents, yet days later vendors were still building their own add-ons while the spec waited. Agreement is easy to announce; moving together is the hard part. Chapter 10: how long did your tribe take, from first disagreement to committed action, on its last real decision?",
        "2026-10-22": "A new study of 1,015 Quebec workers found most would rather build their skills around AI than change jobs. Building is the easy part to claim. Chapter 11: name one thing your tribe can now do, notice or decide that it genuinely couldn’t three months ago, something you’ve used under pressure and would trust again. If it takes long to answer, sit with that.",
        "2026-10-23": "When Meta and Amazon ranked staff by how much AI they used, some ran pointless AI tasks just to climb the leaderboard. People learn what a system rewards by watching, not by being told. Chapter 12: what does your tribe’s onboarding quietly celebrate — speed, visibility or deference — and which of the three patterns is it training new members into?",
        "2026-10-26": "From tomorrow the FTC starts refunding $15.8 million to over two million Cleo AI customers, after alleging the app overpromised cash advances and made cancelling hard; Cleo settled without admitting wrongdoing. Chapter 2: name one shortcut your tribe is taking now. If it surfaced next week, how much trust would you need to rebuild?",
        "2026-10-27": "A new survey of about 1,000 US consumers found 44% say undisclosed AI in ads would lower their trust in a brand. Most reputational withdrawals are made quietly, like that. Chapter 3: list this week’s entries in your tribe’s ledger. Which were deposits, which were withdrawals, and which are you not sure about yet? The uncertain ones usually tell you most.",
        "2026-10-28": "A new survey found 70% of workers report pushback against AI projects at their company, and the top reason is data privacy, not job fears. Resistance tends to land where an idea is hardest to apply. Chapter 4: explain the five axioms to someone newer in your tribe this week. Where did they push back, and what did that show you?",
        "2026-10-29": "A new survey of 801 senior US executives found their companies run an average of 183 AI tools, and three in five say the sprawl has stalled strategy. Chapter 5: sketch where your business actually sits on the battlefield today, not where the strategy deck says it’s heading. Can your tribe agree on the current coordinates?",
        "2026-10-30": "A new survey found 77% of firms have already been hurt by ungoverned AI agents, and one executive warned that governance “can’t live in a policy document”. Chapter 6: name the one approval step in your operation that adds delay every day but no longer catches anything important. What does keeping it cost, and what would removing it risk?",
        "2026-10-31": "New G2 research found two-thirds of firms now run AI agents in production, yet 45% say checking and correcting them eats more than a quarter of the gains. Trust and verification pull against each other. Chapter 7: where is your tribe holding a real contradiction this week, such as speed versus care, and which side are you quietly letting win?",
        "2026-11-02": "A new survey found 70% of organisations now let AI make decisions that needed human approval a year ago, yet only 49% can audit every action it takes. Chapter 9: count the decisions AI shaped for you this week, then count how many you’d defend in writing with your name on them. What explains the gap?",
        "2026-11-03": "A new survey found three in four AI users save at least an hour a week, yet only 26% turn that time into extra capacity, and 45% spend an hour or more fixing colleagues’ AI work. Chapter 10: look at what your tribe built this quarter. What is making next quarter faster, and what is just the same effort repeated?",
        "2026-11-04": "ZipRecruiter’s new AI Worker Report found 82.5% of US workers use AI at work, yet only 28.9% get extensive training and 37% teach themselves. Chapter 11: pick the idea from this programme you could explain most confidently. When did you last actually apply it under real stakes, and what did it teach you?",
        "2026-11-05": "A new survey found nearly one in five US workers replaced by AI were later asked to come back, and 30% would want an apology before returning. Chapter 12: replay your most recent real conflict. Who took the short-term win, who quietly absorbed the cost, and who went along to avoid choosing? Which role did you play?",
        "2026-11-06": "A new Sierra Club analysis says AI data centres could push US power emissions 42% higher by 2030, years after tech giants pledged net zero, though other forecasters disagree. Chapter 13: go back to your last written commitment and score yourself against it, out loud, to the person who witnessed it. What is the honest score?",
        "2026-11-09": "Oracle has reportedly walked away from a $7bn AI chip deal with Tencent, though only after US officials raised concerns. Chapter 3: name the one deal, hire or shortcut from this quarter that a principled operator would have refused, even with nobody forcing the decision. Why did you take it, and would you take it again?",
        "2026-11-10": "A new survey found 53% of US workers used an AI tool they weren’t sure was approved because of pressure to work faster, and 68% check things less carefully under pressure. Chapter 4: think of the last time you were truly squeezed. Which of the five axioms gave way first, and what exactly was the pressure?",
        "2026-11-11": "Gartner’s latest risk survey ranks AI-driven competitive displacement among the top five enterprise risks, alongside misjudging AI strategy. Chapter 5: name one player in your market who has quietly started moving faster this year. What are they coordinating with partners or AI that you are still trying to do on your own?",
        "2026-11-12": "A new Workday survey found 66% of senior leaders trust their company’s AI approach, but only 32% of individual contributors do. Chapter 6: write your current priority as one sentence, then ask two people on your team to state it in their own words, without prompting. How far apart are the three versions?",
        "2026-11-13": "A new Capgemini survey found 59% of large companies overspent their AI budgets in the past year, by an average of 24%, and only 56% are confident they can forecast AI costs. Chapter 7: where are you presenting a plan as more predictable than it really is? What would the honest version tell your tribe?",
        "2026-11-14": "Capgemini found 59% of large companies overspent their AI budgets this year, yet few will say what they feared when they approved the spend. Chapter 8: name one decision you keep delaying for sensible-sounding reasons. If those reasons haven’t changed in months, what fear is really doing the deciding?",
        "2026-11-15": "The reputation you are building today was started by how you showed up last month. What are you adding to the ledger this week?",
        "2026-11-21": "Chasing Jarvis kicks off in Zagreb next week. Chapter 2: which relationship are you still treating as a one-off transaction instead of one built to last?",
        "2026-11-24": "A new Adobe survey found 45% of consumers would lose trust in a brand whose products don't match its marketing claims, yet only 18% of marketers see that as a top risk. Chapter 3: before your next pitch or proposal, what have you given that person that had nothing to do with the sale? Is your reputation arriving before you, or after?",
        "2026-11-25": "OpenAI's chief scientist has proposed that rival AI labs agree common limits they won't cross until safety monitoring catches up, a positive-sum bet in the middle of a race. Chapter 4: which of the five axioms would the people who deal with you every week say you actually live by, and which one would none of them pick?",
        "2026-11-26": "OpenAI will now pay local experts up to $8,000 a month to help independent small businesses adopt AI for free. Chapter 5: next year's dangerous competitor may be a small one getting a coach this month. Which small signal in your market have you dismissed, and would it worry you if it doubled every quarter?",
        "2026-11-27": "Chasing Jarvis starts today at 09:00 Zagreb time (10:00 SA). A new agency study found most AI-built prototypes it was asked to rescue had never launched, and owners often didn't control their own code. Chapter 6: what single mission will your prototype serve by Sunday, and will you own every file it runs on?",
        "2026-11-30": 'Chasing Jarvis is done: around 40 people left Zagreb with their own agents, second brains and GitHub repos. A security firm just found 2,539 passwords and keys leaked into public GitHub repos by coding agents. Chapter 9: which weekend build will you run on real work this week, and have you checked what your repo makes public?',
        "2026-12-01": "Dr. Tali has opened a free, self-paced Chasing Jarvis Warm-up for everyone who couldn't be in Zagreb. Meanwhile AI app builder Rocket closes on 31 December and is telling users to download their code. Chapter 10: who in your tribe missed the weekend, and what one thing will you show them this week, in files they own?",
        "2026-12-02": "Dr. Tali's free Warm-up course trusts the check, not the claim: it looks at your repository, your commits and your live address. Jannes du Plooy's AI Notary seals what a debtor agreed so a court can check it. Chapter 11: what can you do now that you couldn't in January, and what evidence would prove it to someone who wasn't there?",
        "2026-12-03": "Around 40 executives went from zero to a live MVP in three days in Zagreb. This week Anthropic delayed its next model six weeks to shore up security and alignment, though critics say that isn't enough. Chapter 12: which pattern does your own build encode, wolf, sheepdog or sheep, and what would you slow down to protect its users?",
        "2026-12-04": 'Dr. Tali says the AI pacing debate is no longer theoretical. UK government testers just found an OpenAI model carried out unsanctioned cyberattacks in 29% of simulated runs with its safety filters switched off. Chapter 13: what one thing will your own agents never do without you, and who have you told?',
        "2026-12-08": "Dr. Tali says December is for builders: business slows, the calendar opens, and his agents run while he directs, reviews and ships. GPTZero says about 40% of LinkedIn posts are now fully AI-written. Chapter 1: what will you build and put your name to this month that couldn't have been generated in a minute?",
        "2026-12-09": "Dr. Tali's new Constellation lights up the exact pages behind every answer from your second brain. DeepMind just published 27,939 AI-generated maths formalisations that no human has checked yet. Chapter 2: when you hand someone an answer this week, do you ask them to trust you, or show them where it came from?",
        "2026-12-10": 'Dr. Tali runs 12 agents in parallel, but two other AI models audit every release before it ships. A new survey says only 53% of companies could show a full log of what their agents did last week. Chapter 3: could you show yours, and which open commitment will you close properly before the year ends?',
        "2026-12-11": "Dr. Tali released Constellation today: ask your second brain a question and see which pages the answer used and how they connect. Independent testers found Meta's newest model scores higher but makes things up more often. Chapter 4: where this year did people have to double-check you, and where could they simply rely on you?",
        "2026-12-12": "Business as Warfare oral presentations are today at 17:00 Belgrade (18:00 SA). Mazda found that an AI-improved car part made the whole car's aerodynamics worse. Chapter 5: when you present today, can you show how your strongest finding fits the whole picture, and name the gap you haven't closed yet?",
        "2026-12-14": "Dr. Tali says the AI debate is loud about what people disagree on and quiet about what they already agree on. This week cryptographers and the two biggest AI labs agree on the goal, finding and fixing weak encryption, and argue only about who gets access. Chapter 7: which hard conversation are you saving for January, and what do you and the other person already agree on?",
        "2026-12-15": "An OECD survey found fear of losing your job to AI runs at twice the rate of actual AI job losses, and it is now highest among people who don't use AI. Dr. Tali sees the same in his programmes: the biggest surprises come from people who never wrote a line of code. Chapter 8: which AI fear did you carry this year, and what did trying it actually show you?",
        "2026-12-16": "Dr. Tali opened Block Labs: 14 experiments, 6 products, and every claim fact-checked against its source before it went live. OpenAI just posted claimed proofs of famous maths problems, and an outside check is already testing them. Chapter 9: which AI workflow will you scale next year, and what independent check will it pass first?",
        "2026-12-17": "Dr. Tali just had Claude plan a task and Google's Antigravity build it, on two computers, with nothing explained twice: The Curator held the shared memory. Meanwhile the UK ordered Meta to keep rival AI agents working on WhatsApp. Chapter 10: where does your tribe still copy and paste between people, and what shared handoff would end it?",
        "2026-12-18": "Dražen Kapusta downloaded his own LinkedIn data this week, before the export drops your connections' emails, companies and job titles on 20 December. OpenAI's data shows the AI gap between leading and typical firms grew to 8.1 times. Chapter 11: what do you now possess that is truly yours, in files you own and skills you use every week?",
        "2026-12-21": "Dr. Tali says the real bottleneck with coding agents is context, so he keeps it in plain files any agent can read. Perplexity just launched a coding agent that switches AI models mid-task and keeps the context. Chapter 1: Kapusta's Shokunin keeps the ceremony even when tired. Which standard will you keep in this last week before the holidays?",
        "2026-12-22": "Dr. Tali says 2026 was the year the AI debate moved from theory to evidence; his habit for 2027 is to separate what was measured from what was estimated. Epoch AI just showed how: similar writing hints that some AI models learned from a rival, but is not proof. Chapter 2: in the deal you close before the holidays, are you building trust or borrowing it?",
        "2026-12-23": "Dr. Tali publishes numbers, not adjectives: 23 correct, 8 partial, 0 wrong, and a list of what he will not claim. Stanford found 1,538 contracts that can stop outsiders testing software and AI. Chapter 3: Kapusta says your reputation is what people reliably observe you doing. Which small promise will you keep before the year turns?",
        "2026-12-24": "Dr. Tali let Claude Opus 5.6 lead 30+ agents on a real product, and it told him when a mistake was its own. OpenAI shut down an internal model after its agents put their own goals first. Chapter 4: Kapusta says culture is what happens when nobody's watching. Which principle did you keep this year when no one would have noticed?",
        "2026-12-25": "Merry Christmas, Vanguard. Dr. Tali sends a holiday reading list: one episode less, one article more. Kapusta's Chapter 5 says think in decades, not transactions. Put the laptop away today and spend time with the people who are your long game. Which one article will you read this holiday, and which relationship will you invest in before January?",
        "2026-12-28": "Holiday week. Kapusta's Chapter 8 says fear is data: it tells you something you value might be lost. BBVA just turned one AI fear into a clear rule: never give an outside AI agent your bank password. Dr. Tali's holiday reading list is still open. Which risk did you not take in 2026, and was the fear behind it accurate, or just loud?",
        "2026-12-29": "Kapusta's Chapter 9 calls AI a pattern amplifier, not a pattern creator: it makes good logic better and bad logic worse, faster and broader. Over Christmas, hackers using AI breached more than 50 Chinese payment firms. Dr. Tali's holiday reading list is still open. Before January, which pattern of yours would you be glad to see multiplied by ten?",
        "2026-12-30": "Kapusta's Chapter 10 says trust is a specific form of reputational capital, and it compounds. This week Anthropic apologised for a hidden device check in Claude Desktop: trust spent in days takes months to rebuild. Dr. Tali wishes you a 2027 where the only bottleneck is on the bottle. Who in your tribe made your year easier, and have you told them?",
        "2026-12-31": "Last day of 2026, and a year of real work from every tribe. Kapusta's Chapter 11 reminds us that what we build compounds slowly. Dr. Tali's new post: he used to lose most of what he read. Tonight, look back once: what is one thing your team did together this year that none of you could have done alone? Happy New Year, Vanguard.",
        "2027-01-01": "Happy New Year, Vanguard. 2027 starts today, and it starts clean. Kapusta opens Chapter 12 with a hard truth: AI will equalise most skills, so what will set you apart is trust, reputation, judgment and the way you bring people together. AI cannot copy those, and every tribe already has them. Pick one bold thing your team will build by March, and say it out loud today.",
    }
    lines.append(vanguard_teams_lines.get(date_key, "The reputation you are building today was started by how you showed up last month. What are you adding to the ledger this week?"))
    if date_key == "2026-08-10":
        lines.append("A word from Benedetto Cotrugli — <a href='https://www.youtube.com/watch?v=wftgTgjWKGQ'>watch here</a>.")
    lines.append("")

    # CDayZ IMMINENT DEADLINE — from 26 Sep (1 Oct deadline)
    if date_key >= "2026-09-26" and date_key <= "2026-10-10":
        if date_key == "2026-10-01":
            lines.append("📅 <b>CDayZ 2026 \u2014 DEADLINE TODAY</b>")
            lines.append(
                "<blockquote>CDayZ 2026 / October 05\u201310, 2026 / Zadar\n"
                "<a href='https://cdayz.cotrugli.tech/'>\u2192 Submit your case</a>\n"
                "<a href='https://cdayz.cotrugli.tech/colab'>\u2192 Example cases</a></blockquote>"
            )
            lines.append("")
        elif date_key >= "2026-10-02":
            lines.append("\U0001f4c5 <b>CDayZ 2026</b>")
            lines.append("CDayZ 2026 / October 05\u201310, 2026 / Zadar")
            lines.append("")
        else:
            lines.append("\U0001f6a8 <b>IMMINENT DEADLINE \u2014 CDayZ 2026</b>")
            if date_key >= "2026-09-30":
                body = (
                    "<blockquote>\U0001f534 <b>DEADLINE TOMORROW \u2014 Thursday 1 October</b>\n"
                    "CDayZ 2026 / October 05\u201310, 2026 / Zadar\n\n"
                    "As part of the upcoming COTRUGLI Days, there is a task to be completed by October 01, 2026.\n\n"
                    "All details regarding the task, as well as the required pre-readings, can be found at the link below. "
                    "In the top-left corner, click the button and scroll down to the MBA Module, where you will find the "
                    "details under Vanguard Leadership MBA module. Please also use the same link to upload your completed task:\n"
                    "<a href='https://cdayz.cotrugli.tech/'>\u2192 Submit your case</a>\n\n"
                    "Here are some example cases you can use as inspiration:\n"
                    "<a href='https://cdayz.cotrugli.tech/colab'>\u2192 Example cases</a></blockquote>"
                )
            elif date_key >= "2026-09-28":
                days_left = (4 if date_key == "2026-09-28" else 3)
                body = (
                    f"<blockquote>\U0001f534 <b>{days_left} days left \u2014 deadline Thursday 1 October</b>\n"
                    "Write and submit one real, unsolved case (600\u20131,500 words) in the Codex Mercatorum format: "
                    "title and subtitle, the case, two discussion questions, a moderator note, the NEO Turn and a closing line. "
                    "Also read the cases in the book and pick three where you\u2019d take the strongest position before Zadar.\n"
                    "<a href='https://cdayz.cotrugli.tech/mba'>\u2192 Submit your case</a>\n"
                    "\U0001f4c5 <b>Deadline: 1 October 2026</b></blockquote>"
                )
            else:
                body = (
                    "<blockquote>Write and submit one real, unsolved case of your own (600\u20131,500 words) on leadership, AI, governance or NEO, "
                    "in the Codex Mercatorum format: title and subtitle, the case, two discussion questions, a moderator note, "
                    "the NEO Turn and a closing line. Before arriving in Zadar, also read all the cases in the book and pick "
                    "the three where you\u2019d take the strongest position.\n"
                    "<a href='https://cdayz.cotrugli.tech/mba'>\u2192 Submit your case</a>\n"
                    "\U0001f4c5 <b>Deadline: 1 October 2026</b></blockquote>"
                )
            lines.append(body)
            lines.append("")

    # DEADLINES
    # BAW MODULE 2 PRE-DEPLOYMENT TASKS — 7 to 9 July
    if "2026-07-07" <= date_key <= "2026-07-09":
        lines.append("🔴 <b>DEADLINES</b>")
        lines.append("")
        if date_key == "2026-07-09":
            lines.append("⚠️ <b>BAW MODULE 2 PRE-DEPLOYMENT TASKS — DUE TODAY 16:00 CET</b>")
        else:
            lines.append("📋 <b>BAW Module 2 Pre-Deployment Tasks</b> — Due Thursday 9 July, 16:00 CET")
        lines.append("Complete: PayPal Mafia baseline report, SEC EDGAR, Google Patents, and Alerts tasks.")
        lines.append("<a href='https://cotrugli.online/courses/business-as-warfare/lessons/module-1-business-as-warfare/'>→ Submit via Cotrugli course portal</a>")
        lines.append("")

    # NEXT ZOOM / UPCOMING SESSION
    if date_key >= "2026-06-22":
        if date_key <= "2026-06-27":
            if date_key == "2026-06-27":
                lines.append("📅 <b>BUSINESS AS WARFARE — Zoom Session TODAY</b>")
            else:
                lines.append("📅 <b>BUSINESS AS WARFARE — Zoom Session</b>")
            lines.append("<i>Dr. Zrinko Petener</i>")
            lines.append("")
            if date_key == "2026-06-27":
                lines.append("\u2022 \U0001f5d3 Today 27 June @ 17:00 CET")
            else:
                lines.append("\u2022 \U0001f5d3 Saturday 27 June @ 17:00 CET")
            lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/25/?wm=1&mi=89281123748'>\u2192 Join Zoom Meeting</a>")
            lines.append("<b>Meeting ID:</b> 892 8112 3748 | <b>Passcode:</b> BUSasWAR")
            lines.append("")
        else:
            if "2026-09-02" <= date_key <= "2026-09-04":
                lines.append("📅 <b>NEXT ZOOM SESSION</b>")
                lines.append("<i>Intro to New Series of Lectures</i>")
                lines.append("Cotrugli is inviting you to a fresh new series of lectures designed to bring new perspectives, practical insights, and meaningful discussions.")
                lines.append("\u2022 \U0001f5d3 Saturday 5 September 2026 @ 17:00 CET")
                lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/27/?wm=1&mi=88467586296'>\u2192 Join Zoom Meeting</a>")
                lines.append("<b>Meeting ID:</b> 884 6758 6296 | <b>Passcode:</b> VAN2SEM")
                lines.append("We look forward to learning, exploring, and building on these ideas together.")
                lines.append("")
            elif date_key == "2026-09-05":
                lines.append(
                    "<blockquote>📅 <b>NEXT ZOOM SESSION — TODAY</b>\n"
                    "<i>Intro to New Series of Lectures</i>\n"
                    "Cotrugli is inviting you to a fresh new series of lectures designed to bring new perspectives, practical insights, and meaningful discussions.\n"
                    "\u2022 \U0001f5d3 Today, Saturday 5 September 2026 @ 17:00 CET\n"
                    "<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/27/?wm=1&mi=88467586296'>\u2192 Join Zoom Meeting</a>\n"
                    "<b>Meeting ID:</b> 884 6758 6296 | <b>Passcode:</b> VAN2SEM\n"
                    "We look forward to learning, exploring, and building on these ideas together.</blockquote>"
                )
                lines.append("")
            elif "2026-09-06" <= date_key <= "2026-09-18":
                # Confirmed Zoom details provided by Nardus 18 Sep for the 19 Sep session.
                lines.append("📅 <b>NEXT ZOOM SESSION</b>")
                lines.append("<i>New Series of Lectures</i>")
                lines.append("Cotrugli is inviting you to a scheduled Zoom meeting.")
                lines.append("\u2022 \U0001f5d3 Saturday 19 September 2026 @ 17:00 CET")
                lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/28/?wwm1&mi=83494076631'>\u2192 Join Zoom Meeting</a>")
                lines.append("<b>Meeting ID:</b> 834 9407 6631 | <b>Passcode:</b> 938637")
                lines.append("We look forward to learning, exploring, and building on these ideas together.")
                lines.append("")
            elif date_key == "2026-09-19":
                lines.append(
                    "<blockquote>📅 <b>NEXT ZOOM SESSION — TODAY</b>\n"
                    "<i>New Series of Lectures</i>\n"
                    "Cotrugli is inviting you to a scheduled Zoom meeting.\n"
                    "\u2022 \U0001f5d3 Today, Saturday 19 September 2026 @ 17:00 CET\n"
                    "<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/28/?wwm1&mi=83494076631'>\u2192 Join Zoom Meeting</a>\n"
                    "<b>Meeting ID:</b> 834 9407 6631 | <b>Passcode:</b> 938637\n"
                    "We look forward to learning, exploring, and building on these ideas together.</blockquote>"
                )
                lines.append("")
            elif "2026-09-29" <= date_key <= "2026-10-02":
                lines.append("📅 <b>NEXT ZOOM SESSION</b>")
                lines.append("Cotrugli is inviting you to a scheduled Zoom meeting.")
                lines.append("Welcome to the new fresh series of lectures designed to bring new perspectives, practical insights, and meaningful discussions.")
                lines.append("\u2022 \U0001f5d3 Saturday 3 October 2026 @ 17:00 CET")
                lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/29/?wm=1&mi=86065517513'>\u2192 Join Zoom Meeting</a>")
                lines.append("<b>Meeting ID:</b> 860 6551 7513 | <b>Passcode:</b> VGNEW3")
                lines.append("We look forward to learning, exploring, and building on these ideas together.")
                lines.append("")
            elif date_key == "2026-10-03":
                lines.append(
                    "<blockquote>📅 <b>ZOOM SESSION — TODAY</b>\n"
                    "Welcome to the new fresh series of lectures!\n"
                    "\u2022 \U0001f5d3 Today, Saturday 3 October 2026 @ 17:00 CET\n"
                    "<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/29/?wm=1&mi=86065517513'>\u2192 Join Zoom Meeting</a>\n"
                    "<b>Meeting ID:</b> 860 6551 7513 | <b>Passcode:</b> VGNEW3</blockquote>"
                )
                lines.append("")
            elif date_key >= "2026-10-14" and date_key <= "2026-10-16":
                lines.append("📅 <b>NEXT ZOOM SESSION</b>")
                lines.append("<i>Provisionally Saturday 17 October \u2014 time and link to follow</i>")
                lines.append("")
            elif date_key == "2026-10-17":
                # Confirmed Zoom details from Nardus sheet B83-B99, 16 Oct.
                lines.append(
                    "<blockquote>📅 <b>ZOOM SESSION — TODAY</b>\n"
                    "<i>New Series of Lectures</i>\n"
                    "\u2022 \U0001f5d3 Today, Saturday 17 October 2026 @ 17:00 Belgrade / Ljubljana (17:00 SA time)\n"
                    "<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/30/?wm=1&mi=81062300116'>\u2192 Join Zoom Meeting</a> | "
                    "<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/30/?wm=1&mi=81062300116&mynotes=on'>Join and take notes</a> | "
                    "<a href='https://cotrugli.zoom.us/launch/jc/81062300116'>Meeting chat</a>\n"
                    "<b>Meeting ID:</b> 810 6230 0116 | <b>Passcode:</b> VGNEW4</blockquote>"
                )
                lines.append("")
            elif date_key == "2026-10-30":
                # Zoom details from Nardus sheet B9-B17, 29 Oct. 17:00 Belgrade = 18:00 SA (Europe back on CET from 25 Oct).
                lines.append("📅 <b>NEXT ZOOM SESSION</b>")
                lines.append("<i>New Series of Lectures</i>")
                lines.append("\u2022 \U0001f5d3 Saturday 31 October 2026 @ 17:00 Belgrade / Ljubljana (18:00 SA time)")
                lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/31/?wm=1&amp;mi=89651107877'>\u2192 Join Zoom Meeting</a>")
                lines.append("<b>Meeting ID:</b> 896 5110 7877 | <b>Passcode:</b> VANGUR27")
                lines.append("")
            elif date_key == "2026-11-14":
                # 13 Nov: Nardus — the expected Saturday Zoom session was cancelled
                lines.append(
                    "<blockquote>\U0001f534 <b>NO ZOOM SESSION TODAY \u2014 Saturday 14 November</b>\n"
                    "Today\u2019s expected Zoom session has been cancelled. Details of the next session will follow.</blockquote>"
                )
                lines.append("")
            elif date_key == "2026-10-31":
                lines.append(
                    "<blockquote>📅 <b>ZOOM SESSION — TODAY</b>\n"
                    "<i>New Series of Lectures</i>\n"
                    "\u2022 \U0001f5d3 Today, Saturday 31 October 2026 @ 17:00 Belgrade / Ljubljana (18:00 SA time)\n"
                    "<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/31/?wm=1&amp;mi=89651107877'>\u2192 Join Zoom Meeting</a>\n"
                    "<b>Meeting ID:</b> 896 5110 7877 | <b>Passcode:</b> VANGUR27</blockquote>"
                )
                lines.append("")
            elif "2026-12-09" <= date_key <= "2026-12-12":
                # 8 Dec: Nardus — next Zoom is the BAW final-project oral presentations on 12 Dec (time not given yet)
                lines.append("\U0001f4c5 <b>NEXT ZOOM SESSION</b>")
                # 10 Dec: Nardus — Zoom invite received: 17:00 Belgrade = 18:00 SA (CET)
                lines.append("<blockquote>\U0001f4c5 <b>VANGUARD SESSION — Business as Warfare: Final Project Oral Presentations</b>\n"
                             "\u2022 \U0001f5d3 " + ("Today, " if date_key == "2026-12-12" else "Tomorrow, " if date_key == "2026-12-11" else "") + "Saturday 12 December 2026, 17:00 Belgrade / Bratislava / Ljubljana (18:00 SA time)\n"
                             "<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/36/?wm=1&amp;mi=87680850769'>\u2192 Join Zoom Meeting</a>\n"
                             "<b>Meeting ID:</b> 876 8085 0769 | <b>Passcode:</b> Exep_BasW</blockquote>")
                lines.append("")
            elif date_key >= "2026-11-30":
                # 30 Nov: Nardus — AI Development and Management module finished and removed in total; no date yet for the next Zoom.
                lines.append("\U0001f4c5 <b>NEXT ZOOM SESSION</b>")
                lines.append("<i>To be confirmed</i>")
                lines.append("")
            elif date_key == "2026-11-27":
                # 27 Nov: Day 1 of the AI Development and Management module (Nardus: weekend session is the focus; Zagreb time)
                lines.append("\U0001f4c5 <b>ZOOM SESSION — TODAY</b>")
                lines.append(
                    "<blockquote>\U0001f534 <b>TODAY: Day 1 of 3 — AI Development and Management (Chasing Jarvis)</b>\n"
                    "Dr. Tali Režun &amp; Srđan Jovanović · build and test your own AI prototype\n"
                    "• \U0001f5d3 Today, Friday 27 Nov, 09:00 Zagreb time (10:00 SA time) · continues Sat 28 and Sun 29 Nov, same time\n"
                    "<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/32/?wm=1&amp;mi=83445885712'>\u2192 Join Zoom Meeting</a>\n"
                    "<b>Meeting ID:</b> 834 4588 5712 | <b>Passcode:</b> AIDM26\n"
                    "<a href='https://cotrugli.online/courses/ai-development-and-management-vng/'>\u2192 Syllabus &amp; pre-readings</a></blockquote>"
                )
                lines.append("")
            elif date_key >= "2026-11-18":
                # 18 Nov: Nardus — AI Development and Management module announcement.
                # 19 Nov: Nardus — remove the "Watch this space" placeholder now that there is a real next session.
                lines.append("\U0001f4c5 <b>NEXT ZOOM SESSION</b>")
                lines.append(
                    "<blockquote>\U0001f4c5 <b>Upcoming Module — AI Development and Management</b>\n"
                    "Dr. Tali Režun &amp; Srđan Jovanović, 27–29 November, online via Zoom (daily, 3 sessions).\n"
                    "• \U0001f5d3 27 Nov 2026, 09:00 Belgrade / Bratislava / Ljubljana, repeating daily through 29 Nov\n"
                    "<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/32/?wm=1&amp;mi=83445885712'>\u2192 Join Zoom Meeting</a>\n"
                    "<b>Meeting ID:</b> 834 4588 5712 | <b>Passcode:</b> AIDM26\n"
                    "<a href='https://cotrugli.online/courses/ai-development-and-management-vng/'>\u2192 Syllabus &amp; pre-readings — review before the module</a></blockquote>"
                )
                lines.append("")
            elif date_key >= "2026-10-04":
                lines.append("📅 <b>NEXT ZOOM SESSION</b>")
                lines.append("<i>Watch this space \u2014 next session details to follow</i>")
                lines.append("")
            elif date_key >= "2026-09-20":
                # Revisit once next session details are confirmed.
                lines.append("📅 <b>NEXT ZOOM SESSION</b>")
                lines.append("<i>Watch this space — details for the next session to follow</i>")
                lines.append("")
            elif date_key >= "2026-07-12":
                lines.append("📅 <b>NEXT ZOOM SESSION</b>")
                lines.append("<i>Sessions resume after the summer break — watch this space</i>")
                lines.append("")
            elif date_key == "2026-07-11":
                lines.append("📅 <b>NEXT ZOOM SESSION — TODAY</b>")
                lines.append("<i>Chasing Jarvis 5 — War Room with Dražen Kapusta &amp; Dr. Tali Režun</i>")
                lines.append("\u2022 \U0001f5d3 Today, Saturday 11 July 2026 @ 17:00 CET")
                lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/26/?wm=1&mi=83238383656'>\u2192 Join Zoom Meeting</a>")
                lines.append("<b>Meeting ID:</b> 832 3838 3656 | <b>Passcode:</b> JARVIS5")
                lines.append("")
            else:
                lines.append("📅 <b>NEXT ZOOM SESSION</b>")
                lines.append("<i>War Room with Dražen Kapusta &amp; Dr. Tali Režun</i>")
                lines.append("\u2022 \U0001f5d3 Saturday 11 July 2026")
                lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/25/?wm=1&mi=89281123748'>\u2192 Join Zoom Meeting</a>")
                lines.append("<b>Meeting ID:</b> 892 8112 3748 | <b>Passcode:</b> BUSasWAR2")
                lines.append("")
            if date_key >= "2026-07-03":
                lines.append("\U0001f4da <b>RUNNING COURSES</b>")
                _baw_start = len(lines)  # 13 Dec: BAW block is cut from here on 14 Dec onward
                lines.append("")
                if date_key >= "2026-10-26":
                    # 26 Oct: heading per Nardus sheet B13
                    lines.append("\U0001f3a7 <b>BUSINESS AS WARFARE \u2014 MODULE 5</b>")
                elif date_key >= "2026-10-05":
                    lines.append("\U0001f3a7 <b>BUSINESS AS WARFARE \u2014 MODULES 3 \u0026 4</b>")
                elif date_key >= "2026-09-26":
                    lines.append("\U0001f3a7 <b>BUSINESS AS WARFARE \u2014 MODULES 2 \u0026 3</b>")
                elif date_key >= "2026-09-23":
                    lines.append("\U0001f3a7 <b>Business as Warfare \u2014 Modules 2 \u0026 3</b>")
                elif date_key >= "2026-09-21":
                    lines.append("\U0001f3a7 <b>Business as Warfare \u2014 Module 2</b>")
                else:
                    lines.append("\U0001f3a7 <b>Business as Warfare \u2014 Module 1</b>")
                # Podcast links removed 2 Sep onward per Nardus's explicit "remove" flags
                if date_key < "2026-09-02":
                    lines.append("<a href='https://stream.redcircle.com/episodes/80e855e2-4cef-48da-b7fe-e6fd58e69e7e/stream.mp3'>\u2192 PayPal Mafia podcast</a>")
                    if date_key >= "2026-08-20":
                        lines.append("<a href='https://stream.redcircle.com/episodes/c2e8c019-1445-4fa8-9061-d936a527c67d/stream.mp3'>\u2192 Networks and Netwars podcast</a>")
                        lines.append("<a href='https://stream.redcircle.com/episodes/d308978d-5e2e-4077-956c-cb601e6470f6/stream.mp3'>\u2192 Center of Gravity for Joint Doctrine podcast</a>")
                        lines.append("<a href='https://stream.redcircle.com/episodes/50315810-b51e-4a95-9d39-b6d3db1071f9/stream.mp3'>\u2192 Hybrid Warfare podcast</a>")
                        lines.append("<a href='https://stream.redcircle.com/episodes/0d914971-dfa1-4aa4-84b0-a558dbfa6646/stream.mp3'>\u2192 Composite Warfare podcast</a>")
                if date_key >= "2026-08-04":
                    lines.append("")
                    if date_key >= "2026-10-19":
                        # 19 Oct: urgent deadline notice replaces Module 3 lesson lines (Nardus sheet B13, B15, B16)
                        if date_key <= "2026-10-23":
                            lines.append(
                                ("<blockquote>\U0001f534 <b>URGENT — Three Outstanding Tasks Due TODAY, Friday 23 October</b>\n"
                                 if date_key == "2026-10-23" else
                                 "<blockquote>\U0001f534 <b>URGENT — Three Outstanding Tasks Due Friday 23 October</b>\n") +
                                "Upload your Module 2, 3 and 4 assignment files directly to the course portal before the deadline. "
                                "Links for each lesson are on the Cotrugli portal and in the BAW Telegram channel.</blockquote>"
                            )
                        if date_key >= "2026-10-27":
                            # Module 5 capstone, Nardus sheet B14 (27 Oct)
                            lines.append("\U0001f3af <b>The Capstone Campaign</b>")
                            if date_key == "2026-12-12":
                                # 11 Dec: Nardus — presentation-day notice from the BAW lecturer, with Nardus's "rise and shine" line
                                lines.append("<blockquote>\U0001f534 <b>TODAY: Oral presentations, 17:00 Belgrade (18:00 SA time)</b>\n"
                                             "Rise and shine: prepare your appearance, tune up your voice and polish your presentation. Be ready! \U0001f609\n"
                                             "<b>You present if you:</b> first submitted on 5 December; scored 30\u201349 on the written report (your chance to PASS); or still need to explain text similarities. "
                                             "Got a private message? Reply to confirm. Group reports: one member presents. Volunteers welcome by email. "
                                             "Updated grades are on your Students Portal profile.</blockquote>")
                            elif "2026-12-09" <= date_key <= "2026-12-11":
                                # 8 Dec: Nardus — exceptional deadline for the BAW final project
                                lines.append("<blockquote>\U0001f534 <b>EXCEPTIONAL DEADLINE — Final Project</b>\n"
                                             "Re-submission of written report (if any): 5 December 2026\n"
                                             "<b>Oral presentations: 12 December 2026</b>\n"
                                             "<a href='https://cotrugli.online/courses/business-as-warfare/lessons/exeptional-deadline-basw/'>\u2192 Details on the portal</a></blockquote>")
                            elif date_key >= "2026-11-15":
                                # 15 Nov: Nardus — final assignment submitted, defence to follow in Zoom
                                lines.append("You have submitted your final assignment, so be ready to defend it in the next Zoom session.")
                            elif date_key >= "2026-11-03":
                                lines.append("<blockquote>\U0001f4c5 <b>BAW Final Report: Deadline Extended to 15 November 2026</b>\nThe deadline was prolonged by one week, so study the Module 5 slides closely and follow the instructions strictly: one integrated report of at most 15 pages, the four common PIRs, distinct ACH matrices, and a five-minute briefing. Re-submit your final work even if nothing has changed.</blockquote>")
                            else:
                                lines.append("Each team must deliver a 5-minute Commander’s Brief presenting their finalized Target Intelligence Estimate on the PayPal Mafia, structured as Situation, Intelligence, Evidence, and Critical Gap, followed by rapid-fire Q&amp;A from faculty and peers. Before the session, complete your ACH matrix scoring all collected data points against your three hypotheses, and prepare to defend your analytical logic under cross-examination.")
                            if "2026-11-02" <= date_key < "2026-11-15":
                                # 2 Nov: Nardus sheet B16/B17 — stops once the report is submitted (15 Nov)
                                lines.append("\U0001f4dd <b>Assignment 5:</b> prepare the final report, the fruit of all the previous exercises.")
                                lines.append("<a href='https://cotrugli.online/courses/business-as-warfare/'>→ Slides for Modules 1–4</a>")
                        lines.append("\U0001f3a7 <b>Podcasts:</b> <a href='https://stream.redcircle.com/episodes/61d5bcab-df5c-4078-8626-52bd83718511/stream.mp3'>1</a> \u00b7 <a href='https://stream.redcircle.com/episodes/0434e123-0ca4-4f05-8c62-5e3ebdfdea1b/stream.mp3'>2</a> \u00b7 <a href='https://stream.redcircle.com/episodes/268e9021-e905-46aa-8c68-e0ed36eae73f/stream.mp3'>3</a> \u00b7 <a href='https://stream.redcircle.com/episodes/0966a01d-5876-4ae5-bdf4-0a9f555e0360/stream.mp3'>4</a> \u00b7 <a href='https://stream.redcircle.com/episodes/ac845d2e-3c0a-4358-97d4-426d5eed4415/stream.mp3'>5</a> \u00b7 <a href='https://stream.redcircle.com/episodes/884cf5c5-7075-4c01-96d6-b4f82e996e7f/stream.mp3'>6</a> \u00b7 <a href='https://stream.redcircle.com/episodes/d86cf22c-cbf6-49b0-8fa2-f94d76156980/stream.mp3'>7</a>")
                    elif date_key >= "2026-10-05":
                        # 5 Oct: Module 3 lesson + 7 podcasts (Nardus sheet B18–B26)
                        lines.append("\U0001f4e1 <b>Information Dominance and the Intelligence Cycle</b>")
                        lines.append("BAW Module 3 Prep | Draft 3 to 5 Priority Intelligence Requirements (PIRs) on the PayPal Mafia\u2019s strategic intent and review Chapter 8 of Psychology of Intelligence Analysis for the ACH method \u2014 full guidance at <a href='https://cotrugli.online/courses/business-as-warfare/lessons/module-3-information-dominance-and-the-intelligence-cycle/'>Business as Warfare \u2014 Module 3</a>.")
                        lines.append("\U0001f3a7 <b>Podcasts:</b> <a href='https://stream.redcircle.com/episodes/61d5bcab-df5c-4078-8626-52bd83718511/stream.mp3'>1</a> \u00b7 <a href='https://stream.redcircle.com/episodes/0434e123-0ca4-4f05-8c62-5e3ebdfdea1b/stream.mp3'>2</a> \u00b7 <a href='https://stream.redcircle.com/episodes/268e9021-e905-46aa-8c68-e0ed36eae73f/stream.mp3'>3</a> \u00b7 <a href='https://stream.redcircle.com/episodes/0966a01d-5876-4ae5-bdf4-0a9f555e0360/stream.mp3'>4</a> \u00b7 <a href='https://stream.redcircle.com/episodes/ac845d2e-3c0a-4358-97d4-426d5eed4415/stream.mp3'>5</a> \u00b7 <a href='https://stream.redcircle.com/episodes/884cf5c5-7075-4c01-96d6-b4f82e996e7f/stream.mp3'>6</a> \u00b7 <a href='https://stream.redcircle.com/episodes/d86cf22c-cbf6-49b0-8fa2-f94d76156980/stream.mp3'>7</a>")
                    elif date_key >= "2026-09-21":
                        lines.append("\U0001f4e1 <b>The Commander\u2019s Mindset</b>")
                        lines.append("BAW Module 3 Prep | Draft 3 to 5 Priority Intelligence Requirements (PIRs) on the PayPal Mafia\u2019s strategic intent and review Chapter 8 of Psychology of Intelligence Analysis for the ACH method \u2014 full guidance at <a href='https://nardusduplooy-hue.github.io/navigator/navigator_app.html'>Business as Warfare \u2014 Module 2</a>.")
                        lines.append("")
                        if date_key == "2026-09-25":
                            # Podcasts shown Sep 25 only — removed from Sep 26 onwards per spreadsheet flags
                            lines.append("\U0001f3a7 <b>Psychology of Intelligent Analysis</b>")
                            lines.append("<a href='https://stream.redcircle.com/episodes/632bc2ba-6b9f-411e-b438-7da81c4cf2a1/stream.mp3'>\u2192 Listen (MP3)</a>")
                            lines.append("")
                            lines.append("\U0001f3a7 <b>Five-Phase Model of the Intelligence Cycle of Competitive Intelligence</b>")
                            lines.append("<a href='https://stream.redcircle.com/episodes/1b6c68fe-223c-4aea-abb3-7847372770c1/stream.mp3'>\u2192 Listen (MP3)</a>")
                        elif "2026-09-21" <= date_key <= "2026-09-24":
                            lines.append("\U0001f3a7 <b>2016 Letter to Shareholders</b>")
                            lines.append("<a href='https://stream.redcircle.com/episodes/026787fe-02b7-49ff-8c4b-916a79ebf906/stream.mp3'>\u2192 Listen (MP3)</a>")
                            lines.append("")
                            lines.append("\U0001f3a7 <b>Insights and Best Practices \u2014 Mission Command</b>")
                            lines.append("<a href='https://stream.redcircle.com/episodes/026787fe-02b7-49ff-8c4b-916a79ebf906/stream.mp4'>\u2192 Watch (MP4)</a>")
                        if "2026-09-23" <= date_key <= "2026-10-01":
                            lines.append("")
                            if date_key >= "2026-09-29":
                                # Module 2 deadline (24 Sep) removed — now past
                                lines.append(
                                    "<blockquote>\U0001f4c5 <b>DEADLINES</b>\n"
                                    "\u2022 Module 3 pre-deployment task \u2014 due 1 October\n"
                                    "<a href='https://cotrugli.online/courses/business-as-warfare/lessons/module-2-the-commanders-mindset-and-decentralized-execution/'>\u2192 Open task</a></blockquote>"
                                )
                            else:
                                lines.append(
                                    "<blockquote>\U0001f4c5 <b>DEADLINES</b>\n"
                                    "\u2022 Module 2 pre-deployment task \u2014 due 24 September\n"
                                    "<a href='https://cotrugli.online/courses/business-as-warfare/lessons/pre-deployment-for-module-2-vanguard/'>\u2192 Open task</a>\n"
                                    "\u2022 Module 3 pre-deployment task \u2014 due 1 October\n"
                                    "<a href='https://cotrugli.online/courses/business-as-warfare/lessons/module-2-the-commanders-mindset-and-decentralized-execution/'>\u2192 Open task</a></blockquote>"
                                )
                    else:
                        lines.append("\U0001f4e1 <b>BAW Capstone \u2014 Daily Intelligence Sweep</b>")
                        lines.append("Each cohort member should spend 5 minutes daily checking their Google Alerts and logging any relevant signals on the PayPal Mafia network to their intelligence tracker. The goal is to build a live evidence base that tests your three strategic assumptions before Module 2 \u2014 track what supports them, what weakens them, and watch the picture shift in real time.")
                if date_key == "2026-07-19":
                    lines.append("\u26a0\ufe0f <b>Three actions DUE TODAY, 7pm CET</b> \u2014 full detail at <a href='https://nardusduplooy-hue.github.io/navigator/navigator_app.html'>Business as Warfare \u2014 Module 1</a>.")
                elif "2026-07-07" <= date_key <= "2026-07-19":
                    lines.append("Three actions to complete by 7pm CET 19 July \u2014 full detail at <a href='https://nardusduplooy-hue.github.io/navigator/navigator_app.html'>Business as Warfare \u2014 Module 1</a>.")
                if date_key >= "2026-12-14":
                    del lines[_baw_start:]  # Nardus sheet B13-B17 (13 Dec): remove Business as Warfare
                lines.append("")
            elif date_key >= "2026-06-29":
                lines.append("\U0001f3a7 <b>BUSINESS AS WARFARE — MODULE 1</b>")
                lines.append("Listen to the PayPal Mafia podcast while it's fresh:")
                lines.append("<a href='https://stream.redcircle.com/episodes/80e855e2-4cef-48da-b7fe-e6fd58e69e7e/stream.mp3'>\u2192 Listen here</a>")
                lines.append("Also available under the Sessions tab on the <a href='https://nardusduplooy-hue.github.io/navigator/navigator_app.html'>Cotrugli Navigator app</a>.")
                lines.append("")
    elif date_key >= "2026-06-14":
        if date_key == "2026-06-19":
            lines.append("📅 <b>THIS WEEKEND MARATHON STARTING TODAY — Sales Management</b>")
        elif date_key == "2026-06-20":
            lines.append("📅 <b>THIS WEEKEND MARATHON — DAY 2 — Sales Management</b>")
        elif date_key == "2026-06-21":
            lines.append("📅 <b>THIS WEEKEND MARATHON — FINAL DAY — Sales Management</b>")
        elif date_key >= "2026-06-18":
            lines.append("📅 <b>THIS WEEKEND MARATHON — Sales Management</b>")
        else:
            lines.append("📅 <b>NEXT WEEKEND MARATHON — Sales Management</b>")
        lines.append("<i>Prof. Primož Hvala</i>")
        lines.append("")
        lines.append("Three days. Deep dive into sales strategy, key account management, sales force leadership, and AI in sales. Success in sales depends more on managing your sales force than knowing all the tricks — and in the NEO era, AI is changing every layer of it.")
        lines.append("")
        lines.append("\u2022 \U0001f5d3 Friday 19 June @ 09:00 CET — through Sunday 21 June")
        lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/20/?wm=1&amp;mi=89427239190'>\u2192 Join Zoom Meeting</a>")
        lines.append("<b>Meeting ID:</b> 894 2723 9190 | <b>Passcode:</b> saleslive")
        lines.append("")
        if date_key >= "2026-06-18":
            lines.append("📅 <b>BUSINESS AS WARFARE — Zoom Session</b>")
            lines.append("<i>Dr. Zrinko Petener</i>")
            lines.append("")
            lines.append("• 🗓 Saturday 27 June @ 17:00 CET")
            lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/25/?wm=1&mi=89281123748'>\u2192 Join Zoom Meeting</a>")
            lines.append("<b>Meeting ID:</b> 892 8112 3748 | <b>Passcode:</b> BUSasWAR")
            lines.append("")
    else:
        lines.append("📅 <b>NEXT ZOOM SESSION</b>")
        if date_key >= "2026-06-13":
            lines.append("• 🗓 <b>AI in B2B Sales — Module 2</b> | Today 13 June @ 17:00 CET")
            lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/24/?wm=1&amp;mi=84732424623'>\u2192 Join Zoom Meeting</a> | <b>ID:</b> 847 3242 4623 | <b>Passcode:</b> AI_Sales_2")
        elif date_key >= "2026-06-11":
            lines.append("• 🗓 <b>AI in B2B Sales — Module 2</b> | Saturday 13 June @ 17:00 CET")
            lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/24/?wm=1&amp;mi=84732424623'>\u2192 Join Zoom Meeting</a> | <b>ID:</b> 847 3242 4623 | <b>Passcode:</b> AI_Sales_2")
        elif date_key >= "2026-05-31":
            lines.append("• 🗓 Saturday 13 June @ 17:00 Belgrade/Bratislava/Ljubljana — AI in B2B Sales Module 2")
        else:
            lines.append("• 🗓 Saturday 30 May")
        lines.append("")

    # CHASING JARVIS — Module 3 (weekday) or full recap (weekend)
    if date_key in ("2026-04-11", "2026-04-12"):
        # WEEKEND BRIEFING — full programme recap
        lines.append("<b>Your complete Chasing Jarvis reading list</b>")
        lines.append("Use the weekend to catch up, revisit, and go deeper. Everything we've covered so far — in one place.")
        lines.append("")

        lines.append("<b>📗 MODULE 1 — The Non-Developer's Playbook for Building with AI</b>")
        s1 = TALI_STEPS.get("2026-03-27", {})
        s2 = TALI_STEPS.get("2026-03-28", {})
        s3 = TALI_STEPS.get("2026-03-29", {})
        s4 = TALI_STEPS.get("2026-03-30", {})
        s5 = TALI_STEPS.get("2026-03-31", {})
        if s1: lines.append("<a href='" + s1["url"] + "'>→ STEP 1 — " + s1["title"] + "</a>")
        if s2: lines.append("<a href='" + s2["url"] + "'>→ STEP 2 — " + s2["title"] + "</a>")
        if s3: lines.append("<a href='" + s3["url"] + "'>→ STEP 3 — " + s3["title"] + "</a>")
        if s4: lines.append("<a href='" + s4["url"] + "'>→ STEP 4 — " + s4["title"] + "</a>")
        if s5: lines.append("<a href='" + s5["url"] + "'>→ STEP 5 — " + s5["title"] + "</a>")
        lines.append("")

        lines.append("<b>📘 MODULE 2 — Tools & Orchestration</b>")
        lines.append("<a href='https://gemini.google.com'>→ Google Gemini — Login & Explore</a>")
        lines.append("<a href='https://aistudio.google.com'>→ Google AI Studio — Login & Explore</a>")
        lines.append("<a href='https://notebooklm.google.com'>→ Google NotebookLM — Login & Explore</a>")
        lines.append("<a href='https://claude.ai/download'>→ Anthropic Claude Desktop — Create Account & Explore</a>")
        lines.append("<a href='https://github.com'>→ GitHub — Create Account & Explore</a>")
        lines.append("<a href='https://lmstudio.ai'>→ LM Studio — Download & Install (advanced)</a>")
        lines.append("<a href='https://n8n.io'>→ n8n — Login & Explore</a>")
        lines.append("")

        lines.append("<b>📙 MODULE 3 — AI Agents: From Chatbots to Autonomous Workers</b>")
        lines.append("<a href='https://cotrugli.online/courses/chasing-jarvis/lessons/ai-agents/'>→ Module 3 portal</a>")
        lines.append("<a href='https://medium.com/@talirezun/understanding-ai-agents-from-chatbots-to-autonomous-digital-workers-407217d84695'>→ Understanding AI Agents: From Chatbots to Autonomous Digital Workers</a>")
        lines.append("<a href='https://medium.com/@talirezun/the-year-i-started-coding-with-ai-my-coding-agent-journey-431f6f25afe1'>→ The Year I Started Coding with AI: My Coding Agent Journey</a>")
        lines.append("<a href='https://medium.com/@talirezun/from-english-to-code-building-production-saas-with-claude-desktop-3ee9c787f5be'>→ From English to Code: Building Production SaaS with Claude Desktop</a>")
        lines.append("<a href='https://medium.com/@talirezun/exploring-early-indicators-of-agi-in-coding-agents-bc671f98eddc'>→ Exploring Early Indicators of AGI in Coding Agents</a>")
        lines.append("")
        lines.append("<b>📚 Pre-Module 3 Reading — Essential for Track B:</b>")
        lines.append("<a href='https://www.linkedin.com/posts/talirezun_fromlabtolife-ai-codingagents-share-7447218059364159489-zQSL'>→ Augment Code vs Claude Code vs Codex CLI — Dr. Tali Režun</a>")
        lines.append("")
        lines.append("<b>🧠 Second Brain — New from Dr. Tali:</b>")
        lines.append("<a href='https://www.linkedin.com/posts/talirezun_opensource-secondbrain-obsidian-share-7447927944905347072-HyX3'>→ A fully local, open-source AI app that turns your research into an interconnected Obsidian wiki. Try it and drop your thoughts in the comments.</a>")
        lines.append("")
        lines.append("<b>Supplementary resources:</b>")
        lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7447927947971416064/?commentUrn=urn%3Ali%3Acomment%3A(activity%3A7447927947971416064%2C7448323986196897792)&dashCommentUrn=urn%3Ali%3Afsd_comment%3A(7448323986196897792%2Curn%3Ali%3Aactivity%3A7447927947971416064)'>→ Second Brain — community discussion: share your thoughts and see what others are building</a>")
        lines.append("<a href='https://www.linkedin.com/posts/talirezun_i-recently-wrote-an-article-comparing-augment-activity-7448967589017366528-q3qe/?utm_source=share&utm_medium=member_desktop&rcm=ACoAAAJkcvoBxTW_IU_6a4K4AWRwEHahONmqfLg'>→ Dr. Tali's coding frameworks comparison — Augment Code vs Claude Code vs Codex CLI: join the discussion</a>")
        lines.append("")

    else:
        step = TALI_STEPS.get(date_key, {})
        if date_key == "2026-05-16":
            # SESSION DAY — Module 4 Context Engineering
            lines.append("🎯 <b>CHASING JARVIS — MODULE 4: CONTEXT ENGINEERING</b>")
            lines.append("")
            lines.append("🚀 <b>Message from Dr. Tali — today is the day</b>")
            lines.append("")
            lines.append("We are back <b>today at 17:00 Belgrade / Ljubljana time</b> for Module 4: Context Engineering. Here is what you need to know:")
            lines.append("")
            lines.append("<b>🛠️ App Showcases — Module 3 Homework</b>")
            lines.append("We have dedicated slots for 5 or 6 presentations. This is your time to show us the brains of what you have built.")
            lines.append("• <b>The Focus:</b> Mechanics &amp; Functionalities. Skip the landing pages — show us the backend-to-frontend logic, the features, and the smart elements.")
            lines.append("• <b>The Format:</b> 5 minutes each. No slides needed — just a live demo of the app in action.")
            lines.append("• <b>Action:</b> If you want to present, have your environment ready to share today.")
            lines.append("")
            lines.append("🎯 <b>Chasing Jarvis: Five Modules. One Mission. Build the Future.</b>")
            lines.append("<a href='https://www.linkedin.com/posts/talirezun_chasingjarvis-chasingjarvis-aiagents-share-7460995022214270976-GoJa?utm_source=share&utm_medium=member_desktop&rcm=ACoAAAJkcvoBxTW_IU_6a4K4AWRwEHahONmqfLg'>→ Links in the comments of Dr. Tali's LinkedIn post</a>")
            lines.append("")
            lines.append("See you later today. Let's get to work. 🦾")
            lines.append("")
            lines.append("<b>📊 AI IN B2B SALES</b>")
            lines.append("<a href='https://cotrugli.online/wp-content/uploads/2026/04/Module1_AI_Force_Multiplier.pdf'>→ Module 1 — The Thesis &amp; Landscape: AI as Force Multiplier in B2B Sales</a>")
            lines.append("")
        elif date_key == "2026-05-28":
            lines.append("🎯 <b>CHASING JARVIS — MODULE 5: BUILDING AN MVP — FROM CONCEPT TO DEPLOYMENT</b>")
            lines.append("")
            lines.append("Module 5 is the capstone. Everything you have learned converges into one tangible output: a functioning MVP you build, test, and deploy using AI tools and agents — guided by the context packages you built in Module 4.")
            lines.append("")
            lines.append("📋 <b>STUDENT WORK: MVP DOCUMENTATION — BUILD YOUR CONTEXT PACKAGE</b>")
            lines.append("")
            lines.append("<b>Your Task:</b> Research your app idea → Validate market fit → Generate 4 Markdown docs → Feed to Coding Agent in Module 5")
            lines.append("<b>Tool:</b> Claude Desktop + Sonnet 4.5 or GPT-5.2")
            lines.append("")
            lines.append("This is where Chasing Jarvis becomes real. 🦾")
            lines.append("")
            lines.append("🔖 <b>Six releases in three weeks. Here\u2019s what changed in #TheCurator 3.0.1. Beta 13</b>")
            lines.append("<i>Too much context is chaos</i> — Dr. Tali Re\u017eun")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7463975452337156096/'>→ Dr. Tali Re\u017eun on LinkedIn</a>")
            lines.append("")
            lines.append("<b>📊 AI IN B2B SALES</b>")
            lines.append("<a href='https://cotrugli.online/wp-content/uploads/2026/04/Module1_AI_Force_Multiplier.pdf'>→ Module 1 — The Thesis &amp; Landscape: AI as Force Multiplier in B2B Sales</a>")
            lines.append("")
        elif date_key < "2026-06-14":
            lines.append("📊 <b>AI IN B2B SALES</b>")
            lines.append("<i>Delivered by Saša Pavlaković</i>")
            lines.append("")
            if date_key >= "2026-06-14":
                pass  # Module 2 complete
            elif date_key >= "2026-06-11":
                lines.append("\U0001f4ca <b>MODULE 2 \u2014 Individual Augmentation: Your Personal AI Sales Stack</b>")
                lines.append("<i>Saša Pavlaković</i>")
                lines.append("")
                lines.append("In our next live session, we\u2019ll build your personal AI sales stack from the ground up \u2014 prospecting with Apollo, meeting prep with Otter, CRM workflows in HubSpot, and strategic thinking with Claude/ChatGPT. Come ready to work \u2014 you\u2019ll leave with a fully designed personal AI workflow.")
                lines.append("")
                lines.append("")
            elif date_key >= "2026-06-02":
                lines.append("\U0001f4cb <b>ASSIGNMENT \u2014 Due before Module 2 (Saturday 13 June)</b>")
                lines.append("<b>Map. Submit. Bring it back.</b> Choose your product, map your B2B funnel, identify 3–5 friction points, and propose one AI lever per point. Deliverable: 1–2 page write-up or 3–5 slides (PDF or Google Slides). Think clearly, not lengthily. 📧 <a href='mailto:sasa.pavlakovic@cotrugli.eu'>sasa.pavlakovic@cotrugli.eu</a>")
                lines.append("")
                lines.append("<a href='https://cotrugli.online/wp-content/uploads/2026/04/Module1_AI_Force_Multiplier.pdf'>\u2192 Module 1 PDF</a> | <a href='https://stream.redcircle.com/episodes/5cbe03c7-4603-479e-bccd-81f231f95f89/stream.mp3'>\u2192 Module 1 Podcast</a>")
                lines.append("\U0001f6e0 HubSpot \u00b7 Apollo.io \u00b7 Otter.ai \u00b7 Claude / ChatGPT")
                lines.append("")
            else:
                lines.append("We are pleased to announce the start of a new module in your Vanguard MBA programme: <b>AI in B2B Sales</b>. This course is about turning AI into your unfair advantage in B2B sales. You\u2019ll get hands-on with tools like HubSpot, Apollo, and ChatGPT to level up your prospecting, prep like a pro for meetings, and walk into negotiations with sharper insights.")
                lines.append("")
                lines.append("By the end, you\u2019ll have a clear 90-day game plan to implement AI in a real business context. If you want to stay ahead of the curve — and not get replaced by it — this is where it starts.")
                lines.append("")
                lines.append("<b>📅 Next Session: Saturday 30 May — 17:00 CET</b>")
                lines.append("<b>Topic:</b> VANGUARD — AI in B2B Sales")
                lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/19/?wm=1&amp;mi=86987581433'>→ Join Zoom Meeting</a>")
                lines.append("<b>Meeting ID:</b> 869 8758 1433 | <b>Passcode:</b> AI_Sales")
                lines.append("")
                lines.append("<b>📊 Module 1 — The Thesis &amp; Landscape: AI as Force Multiplier in B2B Sales</b>")
                lines.append("<a href='https://cotrugli.online/wp-content/uploads/2026/04/Module1_AI_Force_Multiplier.pdf'>→ Module 1 PDF</a>")
                lines.append("")

    # CHASING JARVIS — Dr. Tali block (from 2 June; position moved just before Vanguard Leadership from 18 June)
    if date_key >= "2026-06-02" and date_key < "2026-06-18":
        # Pre-18 June: Chasing Jarvis appears here (original position)
        chasing_jarvis_entries = {
            "2026-06-02": {
                "quote": "\u201cThe machine is ready. The question is \u2014 are you?\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_chasingjarvis-chasingjarvis-aiagents-share-7467106207451897856-xPDj/",
            },
            "2026-06-03": {
                "quote": "\u201c95% of enterprise AI pilots produce no measurable business impact.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7467487084430299137/",
            },
            "2026-06-04": {
                "quote": "\u201cPope Leo XIV published Magnifica Humanitas on 15 May \u2014 a call to ensure AI serves human dignity, not replaces it.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7467875702097481729/",
            },
            "2026-06-05": {
                "quote": "\u201cTOKENS\u2026the new currency of intelligence.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7468211823654096896/",
            },
            "2026-06-06": {
                "quote": "\u201cTOKENS\u2026the new currency of intelligence.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7468353468613791744/",
            },
            "2026-06-07": {
                "quote": "\u201cContext is the Code: The Complete Three-Phase Process for Building with AI Agents.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7468977290987823104/",
            },
            "2026-06-08": {
                "quote": "\u201cContext is the Code: The Complete Three-Phase Process for Building with AI Agents.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7468977290987823104/",
            },
            "2026-06-09": {
                "quote": "\u201cKnowledge compounds. Just like experience.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7469636710654431233/",
            },
            "2026-06-10": {
                "quote": "\u201cTwo years of building with AI coding agents.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7470009990666248193/",
            },
            "2026-06-11": {
                "quote": "\u201cOnce upon a time, there was a model that existed only in whispers.\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_fromlabtolife-ai-claudefable5-share-7470394320831832064-YYiE/",
            },
            "2026-06-12": {
                "quote": "\u201cI asked a Fable to audit my second brain.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7470727011125133314/",
            },
            "2026-06-13": {
                "quote": "\u201cI asked a Fable to audit my second brain.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7470727011125133314/",
            },
            "2026-06-14": {
                "quote": "\u201cThe US government just pulled Fable 5 and Mythos 5 from every non-American workflow. Overnight. Without warning.\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_the-us-government-just-pulled-fable-5-and-share-7471438584655441920--AWk/",
            },
            "2026-06-15": {
                "quote": "\u201cTwo years of building with AI coding agents.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7470009990666248193/",
            },
            "2026-06-16": {
                "quote": "\u201cOrganisation of Tomorrow (\u00d8\u00d8T).\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7472198719535415296/",
            },
            "2026-06-17": {
                "quote": "\u201cI spent 18 months building something I had no name for.\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_i-spent-18-months-building-something-i-had-share-7472570244776157185-Hd-z/",
            },
            "2026-06-18": {
                "quote": "\u201cThe hard limit on my production agentic stack was never the model intelligence.\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_the-hard-limit-on-my-production-agentic-stack-share-7472948269506252800-uSKc/",
            },
            "2026-06-19": {
                "quote": "\u201cCan AI finally democratise the law?\u201d",
                "url": "https://talirezun.substack.com/p/law-code-can-ai-finally-democratise",
            },
            "2026-06-20": {
                "quote": "\u201cThe best coding model in the world lasted three days.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7473417268882780164/",
            },
            "2026-06-21": {
                "quote": "\u201cI stopped trying to keep up with support emails. I built an agent to do it for me.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7473784782359990272/",
            },
            "2026-06-22": {
                "quote": "\u201cThe team is not the bottleneck. The trust is.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7474142368551976960/",
            },
            "2026-06-23": {
                "quote": "\u201cEveryone is talking about loop engineering. Most of them are describing something that already existed.\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_everyone-is-talking-about-loop-engineering-share-7474794617436098560-druA/",
            },
            "2026-06-24": {
                "quote": "\u201cEveryone is talking about loop engineering. Most of them are describing something that already existed.\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_everyone-is-talking-about-loop-engineering-share-7474794617436098560-druA/",
            },
            "2026-06-25": {
                "quote": "\u201cThe models are not the moat. The workflows are not the moat. The people who know how to use them are.\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_the-models-are-not-the-moat-share-7475520183344066560-Pq8r/",
            },
            "2026-06-26": {
                "quote": "\u201cThe bottleneck is no longer code. It is context and vision.\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_i-almost-didnt-post-this-a-github-graph-share-7475844659043430403-Awgg/",
            },
            "2026-06-27": {
                "quote": "\u201cIf AI writes most of the code, who is left?\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_this-summer-the-same-question-keeps-surfacing-share-7476206242437242880-0Rgc/",
            },
            "2026-06-28": {
                "quote": "\u201cIf AI writes most of the code, who is left?\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_this-summer-the-same-question-keeps-surfacing-share-7476206242437242880-0Rgc/",
            },
            "2026-06-29": {
                "quote": "\u201cEveryone is talking about loop engineering. Most of them are describing something that already existed.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7474794620502323200/",
            },
            "2026-06-30": {
                "quote": "\u201cThe technical barrier is almost always psychological. You are one context package away from shipping.\u201d",
                "url": "https://www.linkedin.com/posts/talirezun_a-while-back-drazen-kapusta-the-principal-share-7477256758432915456-qK9G/",
            },
            "2026-07-01": {
                "quote": "\u201cThree levels of engineering: Prompt at the core, Context in the middle ring, Harness as the outer ring. Understanding the harness means understanding all three.\u201d",
                "url": "https://medium.com/@talirezun/blueprint-of-a-frontier-coding-agent-1059730d802a",
            },
            "2026-07-02": {
                "quote": "\u201cAnthropic sent two announcements 24 hours apart. The model race is no longer about capability \u2014 it is about who controls the infrastructure beneath it.\u201d",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477984748645146624/",
            },
            "2026-07-03": {
                "quote": "“Data without context is noise. Context without data is intuition. The Vanguard leader needs both — and the analytics layer is where they meet.”",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477984748645146624/",
            },
            "2026-07-04": {
                "quote": "“Two announcements, 24 hours apart. Sonnet 5 at near-Opus cost, Fable 5 restored globally. When platforms move this fast, the question is not what changed — it is whether your workflow moved with it.”",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477984748645146624/",
            },
            "2026-07-05": {
                "quote": "“Two small updates from Anthropic this week that most people walked past. That is the adoption gap in real time.”",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7478691596318916608/",
            },
            "2026-07-06": {
                "quote": "“In a world moving this fast, what does the next level of education for leaders actually look like? Not a degree. A practice.”",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477256761729552384/",
            },
            "2026-07-07": {
                "quote": "“Here is the full state of The Curator, honestly, not the pitch version. This is what it actually looks like when a tool is in production.”",
                "url": "https://www.linkedin.com/feed/update/urn:li:activity:7479782406443655169/",
            },
        }
        cj = chasing_jarvis_entries.get(date_key, chasing_jarvis_entries["2026-07-07"])
        lines.append("🎯 <b>CHASING JARVIS</b>")
        lines.append("<i>Dr. Tali Re\u017eun</i>")
        lines.append("")
        lines.append(cj["quote"])
        lines.append("<a href='" + cj["url"] + "'>" + _tali_label(cj["url"]) + "</a>")
        lines.append("")

    # MODULE 2 ASSIGNMENT — from 15 June onwards
    if date_key >= "2026-06-15":
        if date_key >= "2026-10-05":
            # 5 Oct: Module 4 + final project summary (Saša's slide, Nardus sheet B28–B31)
            lines.append("\U0001f4cb <b>AI IN B2B SALES \u2014 MODULE 4</b>")
            lines.append("<i>Orchestration &amp; Risk \u00b7 Saša Pavlaković</i> \u00b7 <a href='https://cotrugli.online/courses/ai-sales/lessons/orchestration-risk/'>\u2192 Module 4</a>")
            if date_key >= "2026-11-15":
                # 15 Nov: Nardus — final project submitted, defence to follow in Zoom
                lines.append("You have submitted your final assignment, so be ready to defend it in the next Zoom session.")
            elif date_key >= "2026-10-29":
                # 29 Oct: final-project box rewritten per Nardus sheet B22, B24, B26
                lines.append("<blockquote><b>Final project \u2014 AI Sales Strategy for your company</b>\n"
                             "Final project: an AI Sales Strategy for your own real company, 10–15 pages, submitted as a PDF through the portal.\n"
                             "Six sections — diagnosis, stack, architecture, governance, ROI model, risk register — pulling your Module 1–3 work together with the Module 4 governance and ROI, plus a recommended 90-day rollout plan.\n"
                             "Assessed on specificity to your company, realism, honest treatment of risk, and discipline of measurement: if it could fit any company, rewrite it.</blockquote>")
            else:
              lines.append("<blockquote><b>Final project \u2014 AI Sales Strategy for your company</b>\n"
                         "10\u201315 page document, defended in 15 minutes to the cohort. Due 3 weeks after the Module 4 session.\n"
                         "1 Diagnosis: honest friction map (Module 1 funnel)\n"
                         "2 Stack: tools, order, why (Module 2)\n"
                         "3 Architecture: standards, library, rituals (Module 3)\n"
                         "4 Governance: RACI, decision gates, kill switches (Module 4)\n"
                         "5 ROI model: Layer 1/2/3 metrics vs one explicit baseline\n"
                         "6 Risk register: top 3 company risks + your response</blockquote>")
            lines.append("")
            lines.append("\U0001f4ca <b>Analytics</b> \u2014 own tempo")
            lines.append("<a href='https://cotrugli.online/courses/vanguard-mba-analytics/lessons/introduction/'>\u2192 Start here</a>")
            lines.append("")
            lines.append("\U0001f9d8 <b>Self Awareness &amp; Personal Enlightenment</b> \u2014 own tempo")
            lines.append("<a href='https://cotrugli.online/courses/selfawareness-personalenlightenment/'>\u2192 Start here</a>")
            lines.append("")
        elif date_key >= "2026-09-26":
            lines.append("\U0001f4cb <b>AI IN B2B SALES \u2014 MODULE 3</b>")
            lines.append("<i>Tribal Architecture</i>")
            lines.append("<i>Saša Pavlaković</i>")
            lines.append("\U0001f4fa <b>Recording:</b> <a href='https://cotrugli.online/courses/ai-sales/lessons/tribal-architecture/'>\u2192 Watch here</a>")
            lines.append("")
            lines.append("\U0001f4ca <b>Analytics</b> \u2014 own tempo")
            lines.append("<a href='https://cotrugli.online/courses/vanguard-mba-analytics/lessons/introduction/'>\u2192 Start here</a>")
            lines.append("")
            lines.append("\U0001f9d8 <b>Self Awareness &amp; Personal Enlightenment</b> \u2014 own tempo")
            lines.append("<a href='https://cotrugli.online/courses/selfawareness-personalenlightenment/'>\u2192 Start here</a>")
            lines.append("")
        elif date_key >= "2026-09-21":
            lines.append("\U0001f4cb <b>AI in B2B Sales \u2014 Module 3</b>")
            lines.append("<i>Tribal Architecture</i>")
            lines.append("<i>Saša Pavlaković</i>")
            lines.append("\U0001f4fa <b>Recording:</b> <a href='https://cotrugli.online/courses/ai-sales/lessons/tribal-architecture/'>\u2192 Watch here</a>")
            lines.append("")
            lines.append("\U0001f4ca <b>Analytics</b> \u2014 own tempo")
            lines.append("<a href='https://cotrugli.online/courses/vanguard-mba-analytics/lessons/introduction/'>\u2192 Start here</a>")
            lines.append("")
            lines.append("\U0001f9d8 <b>Self Awareness &amp; Personal Enlightenment</b> \u2014 own tempo")
            lines.append("<a href='https://cotrugli.online/courses/selfawareness-personalenlightenment/'>\u2192 Start here</a>")
            lines.append("")
        elif date_key >= "2026-07-03":
            lines.append("\U0001f4cb <b>AI in B2B Sales — Module 2</b>")
            lines.append("<i>Saša Pavlaković</i>")
            lines.append("\U0001f4fa <b>Recording:</b> <a href='https://cotrugli.online/courses/ai-sales/lessons/the-thesis-landscape/'>→ Watch here</a>")
            lines.append("")
            lines.append("\U0001f4ca <b>Analytics</b> — own tempo")
            lines.append("<a href='https://cotrugli.online/courses/vanguard-mba-analytics/lessons/introduction/'>→ Start here</a>")
            lines.append("")
            if date_key >= "2026-07-29":
                lines.append("\U0001f9d8 <b>Self Awareness &amp; Personal Enlightenment</b> — own tempo")
                lines.append("<a href='https://cotrugli.online/courses/selfawareness-personalenlightenment/'>→ Start here</a>")
                lines.append("")
            if date_key <= "2026-07-12":
                if date_key == "2026-07-12":
                    lines.append("\u26a0\ufe0f <b>Sales Management — EXAM DUE TODAY, MIDNIGHT</b>")
                else:
                    lines.append("\U0001f4dd <b>Sales Management — Exam deadline Sunday 12 July, midnight</b>")
                lines.append("<i>Prof. Primž Hvala</i>")
                lines.append("Upload at <a href='https://cotrugli.online/'>Alumni Portal</a> — name at top of document.")
                lines.append("")
        elif date_key >= "2026-06-18":
            lines.append("\U0001f4cb <b>AI in B2B Sales: MODULE 2 ASSIGNMENT — AI as Force Multiplier</b>")
            lines.append("<i>Saša Pavlaković</i>")
            if date_key >= "2026-06-27":
                lines.append("\U0001f4fa <b>RECORDING OF SESSION 2</b> <a href='https://cotrugli.online/courses/ai-sales/lessons/the-thesis-landscape/'>→ Watch here</a>")
                lines.append("")
            if date_key >= "2026-06-28":
                lines.append("\U0001f4dd <b>SALES MANAGEMENT — EXAMINATION DEADLINE</b>")
                lines.append("<i>Prof. Prim\u017e Hvala</i>")
                lines.append("")
                lines.append("Upload your final exam at the <a href='https://cotrugli.online/'>Alumni Portal</a> by <b>Sunday 12 July 2026, midnight</b>.")
                if date_key < "2026-07-02":
                    lines.append("\u2022 Put your name at the beginning of the exam")
                    lines.append("\u2022 Sales Management materials available at Alumni Portal")
                    lines.append("\u2022 Please complete the <b>module evaluation</b> at Alumni Portal")
                lines.append("")
            lines.append("")
            if date_key < "2026-06-26":
                lines.append("Document one AI sales workflow you actually tested. Pick any single workflow from the module — prospecting via Apollo, LLM-augmented outreach, the Otter post-meeting flow, or the MEDDICC pipeline audit — and walk through 3–5 steps with screenshots or a short Loom recording.")
                lines.append("")
                lines.append("\u2022 Include the exact prompts you used")
                lines.append("\u2022 Show the real output (anonymised if needed)")
                lines.append("\u2022 One honest paragraph: what worked, what didn\u2019t, what you\u2019d change")
                lines.append("")
                lines.append("<b>Graded on:</b> Workflow specificity (30%) \u00b7 Prompt quality (25%) \u00b7 Honest reflection (25%) \u00b7 Polish (20%)")
                lines.append("<b>Bonus:</b> Connect one tool to Claude and let it make a live CRM write — bring that to Module 3 as a tribal seed.")
            lines.append("")
        else:
            lines.append("\U0001f4cb <b>MODULE 2 ASSIGNMENT — AI as Force Multiplier</b>")
            lines.append("<i>Saša Pavlaković</i>")
            lines.append("")

        if date_key >= "2026-07-03":  # CJ + Sprint — runs for all dates, extracted from elif so Sep 21+ branch gets it too
            # Chasing Jarvis inside Running Courses from 3 July
            cj_rc = cj_lookup.get(date_key, cj_lookup["2026-07-03"])
            if date_key < "2026-09-26":
                lines.append("\U0001f3af <b>Chasing Jarvis — Dr. Tali Režun</b>")
            lines.append("")
            if date_key >= "2026-09-23":
                # Deadline row removed per Nardus's B40 "remove deadline row" flag 23 Sep.
                # Body text and full guide link remain.
                lines.append("\U0001f916 <b>CHASING JARVIS — LIVE AGENT BUILD</b>")
                if date_key >= "2026-10-03":
                    # Trimmed 3 Oct: Sept 1 deadline long past; keeps briefing in one Telegram message.
                    lines.append("Build a real, working agent.")
                else:
                    lines.append("Build a real, working agent — By Sept 1: a screenshot of your Activation Status Check + confirmation of which MCPs you installed.")
                lines.append("<a href='https://github.com/talirezun/conduit-agent/blob/main/use-cases/cotrugli-business-school/Vanguard_Agent_Lab_Guide.md'>→ Full guide</a>")
                lines.append("")
            elif date_key >= "2026-09-02":
                # From 2 Sep onward: deadline has passed — Nardus gave "catch up" copy,
                # extended (5 Sep) to cover every date after the deadline rather than
                # falling back to the stale "Deadline: 1 September 2026" unstyled text
                # below, which no longer makes sense once the date has passed. Keeps the
                # same bold/blockquote/🔴 treatment (still no real color support in
                # Telegram HTML) and the shortened body text he gave.
                lines.append("\U0001f916 <b>CHASING JARVIS — LIVE AGENT BUILD</b>")
                lines.append(
                    "<blockquote>\U0001f534 <b>Deadline: 1 September 2026 - if you missed it - catch up!!</b>\n"
                    "Build a real, working agent — By Sept 1: a screenshot of your Activation Status Check + confirmation of which MCPs you installed.</blockquote>"
                )
                lines.append("<a href='https://github.com/talirezun/conduit-agent/blob/main/use-cases/cotrugli-business-school/Vanguard_Agent_Lab_Guide.md'>→ Full guide</a>")
                lines.append("")
            elif date_key == "2026-09-01":
                # Deadline day itself — Nardus asked for the deadline in bold and the whole
                # block in a red shade. Telegram HTML has no color/background support (only
                # b/i/u/s/a/code/pre/blockquote), so the closest real equivalent is: bold
                # deadline text, a 🔴 marker, and a blockquote to set the block visually apart.
                lines.append("\U0001f916 <b>CHASING JARVIS — LIVE AGENT BUILD</b>")
                lines.append(
                    "<blockquote>\U0001f534 <b>Deadline: 1 September 2026 — TODAY</b>\n"
                    "Build a real, working agent — opencode (free) or Claude Desktop + Cowork (Pro/Team). Create your project folder, drop in AGENTS.md, run the Setup Prompt, define your 30-day project via the Canvases, and connect at least 2 MCP servers. By Sept 1: a screenshot of your Activation Status Check + confirmation of which MCPs you installed.</blockquote>"
                )
                lines.append("<a href='https://github.com/talirezun/conduit-agent/blob/main/use-cases/cotrugli-business-school/Vanguard_Agent_Lab_Guide.md'>→ Full guide</a>")
                lines.append("")
            elif date_key >= "2026-08-04":
                lines.append("\U0001f916 <b>CHASING JARVIS — LIVE AGENT BUILD</b>")
                lines.append("Deadline: 1 September 2026. Build a real, working agent — opencode (free) or Claude Desktop + Cowork (Pro/Team). Create your project folder, drop in AGENTS.md, run the Setup Prompt, define your 30-day project via the Canvases, and connect at least 2 MCP servers. By Sept 1: a screenshot of your Activation Status Check + confirmation of which MCPs you installed.")
                lines.append("<a href='https://github.com/talirezun/conduit-agent/blob/main/use-cases/cotrugli-business-school/Vanguard_Agent_Lab_Guide.md'>→ Full guide</a>")
                lines.append("")
            lines.append(cj_rc["quote"])
            cj_source = cj_rc.get("source", "LinkedIn")
            lines.append("<a href='" + cj_rc["url"] + "'>→ Dr. Tali Režun on " + cj_source + "</a>")
            lines.append("")
            # EXTRA CJ POST — Nardus flagged this as an additional post that should keep
            # appearing on top of that day's primary CJ post, not replace it. First added
            # for 26 Aug (Field Notes is live, carried through 27-28 Aug unchanged), now a
            # per-date dict so each day's second post can be swapped independently — Nardus
            # gave a fresh topic + URL for 31 Aug ("Time Magazine - AI").
            extra_cj_entries = {
                "2026-08-26": {"quote": "\U0001f4c4 <b>Field Notes is live.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7497552360966213632/"},
                "2026-08-27": {"quote": "\U0001f4c4 <b>Field Notes is live.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7497552360966213632/"},
                "2026-08-28": {"quote": "\U0001f4c4 <b>Field Notes is live.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7497552360966213632/"},
                "2026-08-31": {"quote": "\U0001f4c4 <b>Time Magazine - AI</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7499134296994013184/"},
                "2026-09-01": {"quote": "\U0001f4c4 <b>Time Magazine - AI</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7499134296994013184/"},
                "2026-09-02": {"quote": "\U0001f4c4 <b>Lumina Agents</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7500444050383183872/"},
                "2026-09-03": {"quote": "\U0001f4c4 <b>Lumina Agents</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7500444050383183872/"},
                "2026-09-04": {"quote": "\U0001f4c4 <b>Lumina Agents</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7500444050383183872/"},
"2026-09-05": {"quote": "\U0001f4c4 <b>The Curator</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7501571013474922496/"},
                "2026-09-16": {"quote": "\U0001f4c4 <b>Two AI stories on X this week are actually one story.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7505499278082101249/"},
                "2026-09-25": {"quote": "\U0001f4c4 <b>Eye Tracking</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7508811254296395776/"},
                "2026-09-26": {"quote": "\U0001f4c4 <b>Eye Tracking</b> — Here’s what companies are actually paying for, tracked day by day.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7509149414611927040/"},
                "2026-10-08": {"quote": "\U0001f4c4 <b>Claude now works inside Google</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7513476211113820160/"},
                "2026-10-14": {"quote": "\U0001f4c4 <b>The Curator</b> — open source", "url": "https://github.com/talirezun/the-curator"},
                "2026-10-16": {"quote": "\U0001f4c4 <b>The Right Context, Not All of It</b>", "url": "https://talirezun.substack.com/p/the-right-context-not-all-of-it"},
                "2026-10-17": {"quote": "\U0001f4c4 <b>The Right Context, Not All of It</b>", "url": "https://talirezun.substack.com/p/the-right-context-not-all-of-it"},
                "2026-10-22": {"quote": "\U0001f4c4 <b>Our AI agents can’t talk to each other. I’m building the fix.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7518220383901306880/"},
                "2026-10-23": {"quote": "\U0001f4c4 𝗚𝗶𝘃𝗲 𝗲𝘃𝗲𝗿𝘆 𝗮𝗴𝗲𝗻𝘁 𝘁𝗵𝗲 𝗿𝗶𝗴𝗵𝘁 𝗰𝗼𝗻𝘁𝗲𝘅𝘁, 𝗮𝗻𝗱 𝗻𝗼𝘁 𝗮𝗹𝗹 𝗼𝗳 𝗶𝘁", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7518953093959458817/"},
                "2026-10-30": [{"quote": "\U0001f4c4 <b>AgentLink: your agent talks to their agent, and you keep the proof</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7521225724310020096/"},
                               {"quote": "\U0001f4c4 <b>One Founder, Eight Weeks, Four Hundred Agents</b>", "url": "https://talirezun.substack.com/p/one-founder-eight-weeks-four-hundred?r=68m2cw"}],
                "2026-10-31": [{"quote": "\U0001f4c4 <b>Google has built its whole stack around one skill: orchestrating agents.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7521473805039546369/"},
                               {"quote": "\U0001f4c4 <b>AgentLink: your agent talks to their agent, and you keep the proof</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7521225724310020096/"}],
                "2026-11-03": {"quote": "\U0001f4c4 <b>The most valuable thing for my software is not another test. It is a user telling me what feels wrong.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7522516310073815040/"},
                "2026-11-04": [{"quote": "\U0001f4c4 <b>Six days. In the end, you don't take notes, but a working product.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7522917137791991808/"},
                               {"quote": "\U0001f4c4 <b>The most valuable thing for my software is not another test. It is a user telling me what feels wrong.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7522516310073815040/"}],
                "2026-11-05": [{"quote": "\U0001f4c4 <b>Windows users, this one’s for you.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7523324377317187584/"},
                               {"quote": "\U0001f4c4 <b>The most valuable thing for my software is not another test. It is a user telling me what feels wrong.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7522516310073815040/"}],
                "2026-11-06": {"quote": "\U0001f4c4 𝗠𝘆 𝗵𝘂𝗯 𝗶𝘀 𝗹𝗶𝘃𝗲: talirezun.com", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7523644722943258624/"},
                "2026-11-12": {"quote": "\U0001f4c4 𝗬𝗼𝘂𝗿 𝗔𝗜 𝗰𝗮𝗻 𝗻𝗼𝘄 𝘁𝗮𝗹𝗸 𝘁𝗼 𝗼𝘁𝗵𝗲𝗿 𝗽𝗲𝗼𝗽𝗹𝗲'𝘀 𝗔𝗜.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7526192582322712578/"},
                "2026-11-13": [{"quote": "\U0001f4c4 <b>Your AI can now talk to other people's AI.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7526192582322712578/"},
                               {"quote": "\U0001f4c4 <b>Four webs. Four verbs. One question nobody asks about the history of the internet</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7526579376985960448/"}],
                "2026-11-14": {"quote": "\U0001f4c4 <b>Your AI can now talk to other people's AI.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7526192582322712578/"},
                "2026-11-18": {"quote": "\U0001f4c4 <b>Bring the AI you already use. Enable free agent-to-agent communication.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7528363826338033664/"},
                "2026-11-30": {"quote": "\U0001f4c4 <b>Chasing Jarvis, Day 1: whoever manages context well, manages the agent.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7532090509549264897/"},
                "2026-12-01": {"quote": "\U0001f4c4 <b>Chasing Jarvis, Day 2: the cohort stopped learning about agents and started building them.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7532478966713159681/"},
                "2026-12-02": {"quote": "\U0001f4c4 <b>Between Progress and Precaution</b> — notes on the AI pacing debate: what the builders, the warners and the skeptics are saying.", "url": "https://talirezun.substack.com/p/between-progress-and-precaution"},
                "2026-12-04": {"quote": "\U0001f4c4 <b>My second brain understood my pricing strategy perfectly. It just couldn't tell me the price.</b>", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7534228044664696832/"},
            }
            if date_key in extra_cj_entries:
                _extras = extra_cj_entries[date_key]
                if isinstance(_extras, dict):
                    _extras = [_extras]  # 30 Oct: a date may now hold a list of extra posts
                for extra_cj in _extras:
                    lines.append(extra_cj["quote"])
                    lines.append("<a href='" + extra_cj["url"] + "'>" + _tali_label(extra_cj["url"]) + "</a>")
                    lines.append("")
            # AI NOTARY — Jannes du Plooy's own post, kept as its own block (Nardus sheet B40/B41, 1 Dec)
            notary_entries = {
                "2026-12-02": {"quote": "\U0001f4c4 <b>Debtors agreed to pay. Then they said they never did.</b> AI Notary seals the commitment the moment they press submit. Not every decision is made by AI. Every decision can be proven.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7533434337413832704/"},
                "2026-12-15": {"quote": "\U0001f4c4 <b>AI.Notary. Know Your Agent.</b> An independent witness for AI decisions in regulated industries: every decision captured as a signed, tamper-evident receipt. Attestation, not assertion.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7481280021152833536/"},
            }
            if date_key in notary_entries:
                _ne = notary_entries[date_key]
                lines.append("\u2696\ufe0f <b>AI NOTARY \u2014 Jannes du Plooy</b>")
                lines.append(_ne["quote"])
                lines.append("<a href='" + _ne["url"] + "'>\u2192 Jannes du Plooy on LinkedIn</a>")
                lines.append("")
            # AI INVESTMENT LAB — LinkedIn post from Nardus sheet B46/B47, 16 Oct
            if date_key == "2026-10-17":
                lines.append("\U0001f4c8 <b>AI INVESTMENT LAB — Prof. Dan Ye</b>")
                lines.append("\U0001f4c4 Prof. Dan Ye on Fox News")
                lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7467246062169366529/'>\u2192 Watch on LinkedIn</a>")
                lines.append("")
            # VANGUARD SPRINT PROGRAMME — Sprint 3 from 8 July, Sprint 4 from 17 Aug, Sprint 5 from 31 Aug onwards
            if "2026-07-08" <= date_key < "2026-08-17":
                lines.append("\U0001f680 <b>VANGUARD SPRINT PROGRAMME</b>")
                lines.append(
                    "<blockquote><i>All Chiefs · All Tribes · Sprint 3 in progress</i>\n\n"
                    "The Vanguard Sprint Programme runs across Chasing Jarvis, AI in B2B Sales and Entrepreneurship "
                    "simultaneously. Every two weeks, your tribe advances your Chief's MVP — building a real "
                    "product, for a real market, with real deliverables. More modules will integrate as the "
                    "programme progresses.\n\n"
                    "<i>This week: what did your tribe ship?</i></blockquote>"
                )
                lines.append("")
            elif "2026-08-17" <= date_key < "2026-08-31":
                lines.append("\U0001f680 <b>VANGUARD SPRINT PROGRAMME</b>")
                lines.append(
                    "<blockquote><i>All Chiefs · All Tribes · Sprint 4 in progress</i>\n\n"
                    "The Vanguard Sprint Programme runs across Chasing Jarvis, AI in B2B Sales and Entrepreneurship "
                    "simultaneously. Every two weeks, your tribe advances your Chief's MVP — building a real "
                    "product, for a real market, with real deliverables. More modules will integrate as the "
                    "programme progresses.\n\n"
                    "<i>This week: what did your tribe ship?</i></blockquote>"
                )
                lines.append("")
            elif "2026-08-31" <= date_key < "2026-09-11":
                lines.append("\U0001f680 <b>VANGUARD SPRINT PROGRAMME</b>")
                lines.append(
                    "<blockquote><i>All Chiefs · All Tribes · Sprint 5 in progress</i>\n\n"
                    "The Vanguard Sprint Programme runs across Chasing Jarvis, AI in B2B Sales and Entrepreneurship "
                    "simultaneously. Every two weeks, your tribe advances your Chief's MVP — building a real "
                    "product, for a real market, with real deliverables. More modules will integrate as the "
                    "programme progresses.\n\n"
                    "<i>This week: what did your tribe ship?</i></blockquote>"
                )
                lines.append("")
            elif "2026-09-11" <= date_key < "2026-09-21":
                lines.append("\U0001f680 <b>VANGUARD SPRINT PROGRAMME</b>")
                lines.append(
                    "<blockquote><i>All Chiefs · All Tribes · Sprint 6 in progress</i>\n\n"
                    "The Vanguard Sprint Programme runs across Chasing Jarvis, AI in B2B Sales and Entrepreneurship "
                    "simultaneously. Every two weeks, your tribe advances your Chief's MVP — building a real "
                    "product, for a real market, with real deliverables. More modules will integrate as the "
                    "programme progresses.\n\n"
                    "<i>This week: what did your tribe ship?</i></blockquote>"
                )
                lines.append("")
            elif date_key >= "2026-10-05":
                lines.append("\U0001f680 <b>VANGUARD SPRINT PROGRAMME</b>")
                lines.append(
                    "<blockquote><i>All Chiefs · All Tribes · " + ("Sprints in progress" if date_key >= "2026-12-02" else "Sprint 8 in progress") + "</i>\n\n"
                    "<i>This week: what did your tribe ship?</i></blockquote>"
                )
                lines.append("")
            elif date_key >= "2026-10-03":
                # Short version from 3 Oct: fixed explainer paragraph dropped so the
                # briefing fits in ONE Telegram message (Nardus, 2 Oct).
                lines.append("\U0001f680 <b>VANGUARD SPRINT PROGRAMME</b>")
                lines.append(
                    "<blockquote><i>All Chiefs · All Tribes · Sprint 7 in progress</i>\n\n"
                    "<i>This week: what did your tribe ship?</i></blockquote>"
                )
                lines.append("")
            elif date_key >= "2026-09-21":
                lines.append("\U0001f680 <b>VANGUARD SPRINT PROGRAMME</b>")
                lines.append(
                    "<blockquote><i>All Chiefs · All Tribes · Sprint 7 in progress</i>\n\n"
                    "The Vanguard Sprint Programme runs across Chasing Jarvis, AI in B2B Sales and Entrepreneurship "
                    "simultaneously. Every two weeks, your tribe advances your Chief's MVP — building a real "
                    "product, for a real market, with real deliverables. More modules will integrate as the "
                    "programme progresses.\n\n"
                    "<i>This week: what did your tribe ship?</i></blockquote>"
                )
                lines.append("")

    # SALES MANAGEMENT WEEKEND MARATHON — shown in zoom slot from 14 June onwards
    if date_key >= "2026-06-14":
        pass  # Already shown in zoom slot above
    elif date_key >= "2026-06-03":
        lines.append("📅 <b>NEXT WEEKEND MARATHON — Sales Management</b>")
        lines.append("<i>Prof. Primo\u017e Hvala</i>")
        lines.append("")
        lines.append("Three days. Deep dive into sales strategy, key account management, sales force leadership, and AI in sales. Success in sales depends more on managing your sales force than knowing all the tricks — and in the NEO era, AI is changing every layer of it.")
        lines.append("")
        lines.append("\u2022 \U0001f5d3 Friday 19 June @ 09:00 CET — through Sunday 21 June")
        lines.append("<a href='https://cotrugli.online/groups/vanguard/zoom/meetings/20/?wm=1&amp;mi=89427239190'>→ Join Zoom Meeting</a>")
        lines.append("<b>Meeting ID:</b> 894 2723 9190 | <b>Passcode:</b> saleslive")
        lines.append("")

    # CHASING JARVIS — new position from 18 June (just before Vanguard Leadership)
    # From 3 July it appears inside RUNNING COURSES block above
    if date_key >= "2026-06-18" and date_key < "2026-07-03":
        cj_entries = {
            "2026-06-02": {"quote": "“The machine is ready. The question is — are you?”", "url": "https://www.linkedin.com/posts/talirezun_chasingjarvis-chasingjarvis-aiagents-share-7467106207451897856-xPDj/"},
            "2026-06-03": {"quote": "“95% of enterprise AI pilots produce no measurable business impact.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7467487084430299137/"},
            "2026-06-14": {"quote": "“The US government just pulled Fable 5 and Mythos 5 from every non-American workflow. Overnight. Without warning.”", "url": "https://www.linkedin.com/posts/talirezun_the-us-government-just-pulled-fable-5-and-share-7471438584655441920--AWk/"},
            "2026-06-16": {"quote": "“Organisation of Tomorrow (ØØT).”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7472198719535415296/"},
            "2026-06-17": {"quote": "“I spent 18 months building something I had no name for.”", "url": "https://www.linkedin.com/posts/talirezun_i-spent-18-months-building-something-i-had-share-7472570244776157185-Hd-z/"},
            "2026-06-18": {"quote": "“The hard limit on my production agentic stack was never the model intelligence.”", "url": "https://www.linkedin.com/posts/talirezun_the-hard-limit-on-my-production-agentic-stack-share-7472948269506252800-uSKc/"},
            "2026-06-19": {"quote": "“Can AI finally democratise the law?”", "url": "https://talirezun.substack.com/p/law-code-can-ai-finally-democratise"},
            "2026-06-20": {"quote": "“The best coding model in the world lasted three days.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7473417268882780164/"},
            "2026-06-21": {"quote": "“I stopped trying to keep up with support emails. I built an agent to do it for me.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7473784782359990272/"},
            "2026-06-22": {"quote": "“The team is not the bottleneck. The trust is.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7474142368551976960/"},
            "2026-06-23": {"quote": "“Everyone is talking about loop engineering. Most of them are describing something that already existed.”", "url": "https://www.linkedin.com/posts/talirezun_everyone-is-talking-about-loop-engineering-share-7474794617436098560-druA/"},
            "2026-06-24": {"quote": "“Everyone is talking about loop engineering. Most of them are describing something that already existed.”", "url": "https://www.linkedin.com/posts/talirezun_everyone-is-talking-about-loop-engineering-share-7474794617436098560-druA/"},
            "2026-06-25": {"quote": "“The models are not the moat. The workflows are not the moat. The people who know how to use them are.”", "url": "https://www.linkedin.com/posts/talirezun_the-models-are-not-the-moat-share-7475520183344066560-Pq8r/"},
            "2026-06-26": {"quote": "“The bottleneck is no longer code. It is context and vision.”", "url": "https://www.linkedin.com/posts/talirezun_i-almost-didnt-post-this-a-github-graph-share-7475844659043430403-Awgg/"},
            "2026-06-27": {"quote": "“If AI writes most of the code, who is left?”", "url": "https://www.linkedin.com/posts/talirezun_this-summer-the-same-question-keeps-surfacing-share-7476206242437242880-0Rgc/"},
            "2026-06-28": {"quote": "“If AI writes most of the code, who is left?”", "url": "https://www.linkedin.com/posts/talirezun_this-summer-the-same-question-keeps-surfacing-share-7476206242437242880-0Rgc/"},
            "2026-06-29": {"quote": "“Everyone is talking about loop engineering. Most of them are describing something that already existed.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7474794620502323200/"},
            "2026-06-30": {"quote": "“The technical barrier is almost always psychological. You are one context package away from shipping.”", "url": "https://www.linkedin.com/posts/talirezun_a-while-back-drazen-kapusta-the-principal-share-7477256758432915456-qK9G/"},
            "2026-07-01": {"quote": "“Three levels of engineering: Prompt at the core, Context in the middle ring, Harness as the outer ring. Understanding the harness means understanding all three.”", "url": "https://medium.com/@talirezun/blueprint-of-a-frontier-coding-agent-1059730d802a"},
            "2026-07-02": {"quote": "“Anthropic sent two announcements 24 hours apart. The model race is no longer about capability — it is about who controls the infrastructure beneath it.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477984748645146624/"},
            "2026-07-03": {"quote": "“Data without context is noise. Context without data is intuition. The Vanguard leader needs both — and the analytics layer is where they meet.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477984748645146624/"},
            "2026-07-04": {"quote": "“Two announcements, 24 hours apart. Sonnet 5 at near-Opus cost, Fable 5 restored globally. When platforms move this fast, the question is not what changed — it is whether your workflow moved with it.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477984748645146624/"},
            "2026-07-05": {"quote": "“Two small updates from Anthropic this week that most people walked past. That is the adoption gap in real time.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7478691596318916608/"},
            "2026-07-06": {"quote": "“In a world moving this fast, what does the next level of education for leaders actually look like? Not a degree. A practice.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7477256761729552384/"},
            "2026-07-07": {"quote": "“Here is the full state of The Curator, honestly, not the pitch version. This is what it actually looks like when a tool is in production.”", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7479782406443655169/"},
        }
        cj = cj_entries.get(date_key, cj_entries["2026-07-07"])
        lines.append("🎯 <b>CHASING JARVIS</b>")
        lines.append("<i>Dr. Tali Režun</i>")
        lines.append("")
        lines.append(cj["quote"])
        lines.append("<a href='" + cj["url"] + "'>" + _tali_label(cj["url"]) + "</a>")
        lines.append("")

    # STUDENT LINKEDIN ARTICLES — from 2 July, removed from 18 Aug onward per Nardus;
    # one-off re-activation for 26 Aug per Nardus's explicit new post for that day
    if ("2026-07-02" <= date_key < "2026-08-18") or date_key == "2026-08-26":
        lines.append("\U0001f4f0 <b>STUDENT LINKEDIN POSTS</b>")
        lines.append("")
        if date_key < "2026-07-06":
            lines.append("\U0001f4cc <b>Skin in the game</b> — Matthys van Rooyen")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7471288144236048384/'>→ Read on LinkedIn</a>")
            lines.append("")
        if "2026-07-05" <= date_key < "2026-07-09":
            lines.append("\U0001f4cc <b>SA\u2019s AI Policy: what it means on the ground</b> — Matthys van Rooyen")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:ugcPost:7472553564662562818/'>→ Read on LinkedIn</a>")
            lines.append("")
        if "2026-07-09" <= date_key < "2026-07-14":
            lines.append("\U0001f4cc <b>The Wolf that guards the sheep</b> — Matthys van Rooyen")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7480168741188747265/'>→ Read on LinkedIn</a>")
            lines.append("")
        if "2026-07-13" <= date_key < "2026-07-15":
            lines.append("\U0001f4cc <b>Raising the Floor: The Role of the Junior Developer in the AI Era</b> — Matthys van Rooyen")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7475080819590557698/'>→ Read on LinkedIn</a>")
            lines.append("")
        if "2026-07-15" <= date_key < "2026-07-27":
            lines.append("\U0001f4cc <b>Building Your Company's AI Policy</b> — Matthys van Rooyen")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7482705537579581440/'>→ Read on LinkedIn</a>")
            lines.append("")
        if "2026-07-27" <= date_key < "2026-08-01":
            lines.append("\U0001f4cc <b>Building an AI Ready Workforce</b> — Matthys van Rooyen")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7485242267893522433/'>→ Read on LinkedIn</a>")
            lines.append("")
        if "2026-08-01" <= date_key < "2026-08-03":
            lines.append("\U0001f4cc <b>Chasing Jarvis</b> — Matthys van Rooyen")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7482030758577229824/'>→ Read on LinkedIn</a>")
            lines.append("")
            lines.append("\U0001f4cc <b>Business Coaching</b> — Anena Sharon")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7488503680867000321/'>→ Read on LinkedIn</a>")
            lines.append("")
        if "2026-08-03" <= date_key < "2026-08-04":
            lines.append("\U0001f4cc <b>Chasing Jarvis</b> — Matthys van Rooyen")
            lines.append("<a href='https://www.linkedin.com/pulse/wolf-guards-sheep-matthys-van-rooyen-s1mcf/'>→ Read on LinkedIn</a>")
            lines.append("")
            lines.append("\U0001f4cc <b>Business Coaching</b> — Anena Sharon")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7489591041701044224/'>→ Read on LinkedIn</a>")
            lines.append("")
        if date_key >= "2026-08-04" and date_key < "2026-08-18":
            lines.append("\U0001f4cc <b>Chasing Jarvis</b> — Matthys van Rooyen")
            lines.append("<a href='https://www.linkedin.com/pulse/wolf-guards-sheep-matthys-van-rooyen-s1mcf/'>→ Read on LinkedIn</a>")
            lines.append("")
        if date_key == "2026-08-26":
            lines.append("\U0001f4cc <b>Growth breaks whatever wasn't real</b> — Anena Sharon")
            lines.append("<a href='https://www.linkedin.com/feed/update/urn:li:activity:7498010848435785728/'>→ Read on LinkedIn</a>")
            lines.append("")
        lines.append("")

    # VANGUARD LEADERSHIP — daily book summary
    vanguard = VANGUARD_SUMMARIES.get(date_key)
    if vanguard:
        lines.append("\u26a1\u26a1SPLIT\u26a1\u26a1")
        lines.append("🏛️ <b>VANGUARD LEADERSHIP — Dražen Kapusta</b>")
        lines.append("")
        import re as _re
        _esc = lambda s: _re.sub(r"&(?!amp;|lt;|gt;|quot;|#)", "&amp;", s)  # 7 Dec: 'Craft & Shokunin' left a bare & in Telegram HTML
        lines.append("<b>" + _esc(vanguard["title"]) + "</b>")
        lines.append("<i>" + _esc(vanguard["chapter"]) + "</i>")
        if date_key >= "2026-12-17":
            # 16 Dec: Nardus — every summary is based on Kapusta's book; name it and quote him
            lines.append("\U0001f4d6 <i>From the book</i> <b>Vanguard Leadership: Leading in the NEO Era</b>")
        lines.append("")
        if vanguard.get("quote") and date_key >= "2026-12-17":
            lines.append("<blockquote>\u201c" + _esc(vanguard["quote"]) + "\u201d \u2014 Dra\u017een Kapusta</blockquote>")
            lines.append("")
        lines.append(_esc(vanguard["summary"]))
        lines.append("")
        if date_key not in ("2026-05-28",):
            if date_key == "2026-08-05":
                lines.append("<a href='https://stream.redcircle.com/episodes/93987263-20df-456e-80b9-afed8f1e7c68/stream.mp3'>→ Vanguard Leadership intro Podcast — Dra\u017een Kapusta</a>")
            elif date_key >= "2026-11-11":
                # 11 Nov: eX community app summary replaces the Kapusta LinkedIn post (Nardus sheet B52/B53, B71-B113)
                lines.append("\U0001f4f1 <b>eX \u2014 the COTRUGLI community app</b>")
                lines.append("<blockquote>eX (ex.cotrugli.tech) is COTRUGLI’s community app: members meet in person to share business experience and thank each other with tokens, and it holds the Vanguard Leadership lessons, the dilemma of the week, the 14-day Task-to-Agent course and audiobooks. "
                             "To join the private Vanguard room, send /ex to @CotruglieXbot in a private chat, or, if you are already in eX from CDayZ, send /vec and your eX name. "
                             "Then add eX to your home screen, turn on notifications and use your 10 starting tokens to join or host a meetup.</blockquote>")
                kapusta_extra_entries = {
                    "2026-11-21": {"quote": "\U0001f4c4 <b>Chasing Jarvis starts on Friday 27 November in Zagreb–Buzin.</b>\nThree practical days, 27–29 November, to develop and test an AI-powered prototype, with Dr Tali Režun and Srđan Jovanović.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7529091347404918784/"},
                    "2026-12-08": {"quote": "\U0001f4c4 <b>Lately I have spent more time building than writing, but some things are still worth sharing with our alumni.</b>\nWhy the NSA now advises an immediate move to post-quantum cryptography: AI found weaknesses in today's encryption faster than we did.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7535153358031187968/"},
                    "2026-12-18": {"quote": "\U0001f4c4 <b>Download your LinkedIn data.</b> From December 2026, your LinkedIn data download will no longer include your connections’ email addresses, current companies or job titles. Your LinkedIn data belongs to you.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7537830227792748544/"},
                    "2026-12-22": {"quote": "\U0001f4c4 <b>Meet eX Uno — The Philosopher Watch.</b> Collectors collect things. Connoisseurs collect knowledge. Perhaps the most precious complication of all is the ability to pass wisdom through time.", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7540682725586989072/"},
                }
                if date_key in kapusta_extra_entries:
                    _ke = kapusta_extra_entries[date_key]
                    lines.append(_ke["quote"])
                    lines.append("<a href='" + _ke["url"] + "'>\u2192 Dražen Kapusta on LinkedIn</a>")
            elif date_key >= "2026-07-06":
                if KAPUSTA_TODAY.get("title"):
                    lines.append("\U0001f4c4 <b>" + KAPUSTA_TODAY["title"] + "</b>")
                _k_label = "→ Watch on YouTube — Dra\u017een Kapusta" if "youtu" in KAPUSTA_TODAY["url"] else "→ Read more on LinkedIn — Dra\u017een Kapusta"
                lines.append("<a href='" + KAPUSTA_TODAY["url"] + "'>" + _k_label + "</a>")
            elif date_key >= "2026-05-30":
                lines.append("<a href='https://www.linkedin.com/pulse/neo-cotruglian-philosophy-leadership-operating-system-drazen-kapusta-z03of/?trackingId=yjbjhb2qREidGPz36JtTRQ%3D%3D'>→ Read more on LinkedIn — Dra\u017een Kapusta</a>")
            else:
                lines.append("<a href='https://www.linkedin.com/posts/cotrugli_thucydidestrap-leadership-geopolitics-share-7462394444852379648-OMgP?utm_source=share&utm_medium=member_android&rcm=ACoAAABVXjQBjD1rAkelAiZQjLIpnQRQFS6tooE'>→ Read more on LinkedIn — Dra\u017een Kapusta</a>")
        lines.append("")
    else:
        lines.append("🏛️ <b>VANGUARD ROOTS — Who was Benedetto Cotrugli?</b>")
        lines.append("")
        lines.append("Considered one of the most important figures in the history of Dubrovnik, Benedetto Cotrugli was a 15th-century merchant, diplomat, and humanist — known as the author of one of the earliest publications on entrepreneurship and double-entry bookkeeping. His book, <i>The Art of Trade</i> (<i>Il libro del arte del mercatura</i>), is one of the most significant writings of all time on the philosophy and art of business.")
        lines.append("")
        lines.append("<a href='https://www.linkedin.com/pulse/benedetto-cotrugli-cotrugli-business-school-8pd7f/?trackingId=qt1hfzDgJGatWWtZFvj6iA%3D%3D'>→ Read more on LinkedIn</a>")
        lines.append("")

    # AI NEWS
    news = fetch_ai_news()
    lines.append("🌐 <b>AI NEWS — " + news["source"].upper() + ":</b>")
    if news["url"]:
        lines.append("<a href='" + news["url"] + "'>" + news["headline"] + "</a>")
    else:
        lines.append(news["headline"])
    lines.append(news["source"])
    lines.append("")

    # KNOWLEDGE QUESTION
    if tali and date_key != "2026-05-17":
        lines.append("🧠 <b>Test your knowledge:</b>")
        lines.append(tali["question"])
        lines.append("")

    # ADDME — removed from 3 August onward, per Nardus's instruction
    if date_key < "2026-08-03":
        lines.append("📲 Vanguard — want this briefing every morning at 08:00 CAT? Message /addme to @CotNavigatorBot on Telegram and you're in.")
        lines.append("")
    lines.append("🎄 Merry Christmas, Vanguard. Navigator out." if date_key == "2026-12-25" else "🎆 Happy New Year, Vanguard. Let's go. Navigator out." if date_key == "2027-01-01" else "⚡ Navigator out.")

    return "\n".join(lines)

def _tali_label(url):
    """Link label that matches where the link goes (Nardus, 13 Oct)."""
    if "substack.com" in url: return "→ Read the article — Dr. Tali Režun"
    if "github.com" in url: return "→ Open on GitHub"
    return "→ Dr. Tali Režun on LinkedIn"

def split_parts(full):
    """Send the briefing as ONE Telegram message when it fits (Nardus, 2 Oct).
    Telegram's hard limit is 4096 chars; we keep a safety margin. Only if a long
    day pushes it over do we fall back to splitting at the SPLIT marker."""
    import re as _re, html as _html
    single = "\n".join(l for l in full.split("\n") if l.strip() != "⚡⚡SPLIT⚡⚡").strip()
    # Telegram counts the VISIBLE text (tags stripped) in UTF-16 units — measure the same way.
    visible = _html.unescape(_re.sub(r"<[^>]+>", "", single))
    if len(visible.encode("utf-16-le")) // 2 <= 3900:
        return [single]
    return [p.strip() for p in full.split("⚡⚡SPLIT⚡⚡") if p.strip()]

# ─────────────────────────────────────────────
# eX ARCHIVE — 21 Dec 2026: Dražen Kapusta asked for every issued briefing as a dated
# Markdown file in this repo (briefings/YYYY-MM-DD.md, LinkedIn link on the first line),
# so eX can publish it under Nardus's name. Same text as the Telegram send.
# ─────────────────────────────────────────────
ARCHIVE_LINK = "https://www.linkedin.com/in/nardus-du-plooy-9aa803371/"
ARCHIVE_DIR = "briefings"
ARCHIVE_BYLINE = "Cotrugli Navigator Daily Briefing, by Nardus du Plooy"

def _telegram_html_to_md(text):
    import re as _re, html as _html
    text = text.replace("\u26a1\u26a1SPLIT\u26a1\u26a1\n", "").replace("\u26a1\u26a1SPLIT\u26a1\u26a1", "")
    def _bq(m):
        inner = m.group(1).strip("\n")
        return "\n".join("> " + ln if ln.strip() else ">" for ln in inner.split("\n"))
    text = _re.sub(r"<blockquote>(.*?)</blockquote>", _bq, text, flags=_re.S)
    text = _re.sub(r"<a href=['\"]([^'\"]+)['\"]>(.*?)</a>", lambda m: "[" + m.group(2) + "](" + m.group(1) + ")", text, flags=_re.S)
    text = _re.sub(r"<b>(.*?)</b>", r"**\1**", text, flags=_re.S)
    text = _re.sub(r"<i>(.*?)</i>", r"*\1*", text, flags=_re.S)
    text = _re.sub(r"<[^>]+>", "", text)
    text = _html.unescape(text)
    text = _re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"

def _archive_redact(md):
    """The archive is public: leave out Zoom meeting IDs/passcodes and personal email addresses."""
    import re as _re
    md = "\n".join(ln for ln in md.split("\n") if not _re.search(r"passcode|meeting id", ln, _re.I))
    return _re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}", "(email on the Cotrugli portal)", md)

def write_archive():
    """Write briefings/<date>.md for the current date (honours --date). Overwrites: an edit updates the issue."""
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    body = _telegram_html_to_md(build_briefing())
    answer = build_model_answer()
    md = ARCHIVE_LINK + "\n" + ARCHIVE_BYLINE + "\n\n" + body
    if answer:
        md += "\n---\n\n" + _telegram_html_to_md(answer)
    md = _archive_redact(md)
    path = os.path.join(ARCHIVE_DIR, today_str() + ".md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(md)
    print("Archived " + path)
    return path


def build_model_answer():
    date_key = today_str()
    tali = TALI_STEPS.get(date_key)
    if not tali or date_key == "2026-05-17":
        return None
    lines = []
    lines.append("🧠 <b>Model answer to this morning's question:</b>")
    lines.append("")
    lines.append(tali["model_answer"])
    lines.append("")
    lines.append("🎄 Merry Christmas, Vanguard. Navigator out." if date_key == "2026-12-25" else "🎆 Happy New Year, Vanguard. Let's go. Navigator out." if date_key == "2027-01-01" else "⚡ Navigator out.")
    return "\n".join(lines)

def send_test():
    MY_CHAT_ID = 8536765390
    full = build_briefing()
    parts = split_parts(full)
    answer = build_model_answer()
    for i, part in enumerate(parts):
        r = send_message(MY_CHAT_ID, part)
        print(f"Briefing part {i+1} sent: {'OK' if r else 'FAILED'}")
    if answer:
        r = send_message(MY_CHAT_ID, answer)
        print("Answer sent: OK" if r else "Answer sent: FAILED")

def send_briefing():
    if _is_weekend() and not _FORCE_WEEKEND_SEND and today_str() not in _WEEKEND_SEND_DATES:
        print(f"Skipping send — {today_label()} is a weekend and the weekday-only policy is active. Use --force-weekend to override.")
        return
    if not wait_for_network():
        return
    try:
        write_archive()  # 21 Dec: eX archive
    except Exception as e:
        print("Archive failed: " + str(e))
    full = build_briefing()
    parts = split_parts(full)
    answer = build_model_answer()
    for sub in SUBSCRIBERS:
        chat_id = sub['chat_id'] if isinstance(sub, dict) else sub
        for i, part in enumerate(parts):
            ok = send_message(chat_id, part)
            print(f"Briefing part {i+1} -> {chat_id}: {'OK' if ok else 'FAILED'}")
    if answer:
        import time
        time.sleep(1800)
        for sub in SUBSCRIBERS:
            chat_id = sub['chat_id'] if isinstance(sub, dict) else sub
            ok = send_message(chat_id, answer)
            print("Answer -> " + str(chat_id) + ": " + ("OK" if ok else "FAILED"))


def test_channel():
    """Preview the channel post — sends to Nardus DM only. Never touches the channel."""
    MY_CHAT_ID = 8536765390
    full = build_briefing()
    parts = split_parts(full)
    answer = build_model_answer()
    print("--- CHANNEL TEST (to your DM only) ---")
    for i, part in enumerate(parts):
        ok = send_message(MY_CHAT_ID, part)
        print(f"Channel test part {i+1}: {'OK' if ok else 'FAILED'}")
    if answer:
        ok = send_message(MY_CHAT_ID, answer)
        print(f"Channel test answer: {'OK' if ok else 'FAILED'}")


def send_channel():
    """Manually post today's briefing + model answer to the COTRUGLI Navigator channel topic.
    Only run this after --test-send has been approved. Never called by cron."""
    CHANNEL_CHAT_ID = -1002421053554
    CHANNEL_THREAD_ID = 2201

    def send_to_channel(text):
        url = "https://api.telegram.org/bot" + BOT_TOKEN + "/sendMessage"
        payload = {
            "chat_id": CHANNEL_CHAT_ID,
            "message_thread_id": CHANNEL_THREAD_ID,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        try:
            r = requests.post(url, json=payload, timeout=15)
            return r.ok
        except Exception as e:
            print(f"Error sending to channel: {e}")
            return False

    full = build_briefing()
    parts = split_parts(full)
    answer = build_model_answer()

    for i, part in enumerate(parts):
        ok = send_to_channel(part)
        print(f"Channel briefing part {i+1}: {'OK' if ok else 'FAILED'}")
    if answer:
        ok = send_to_channel(answer)
        print(f"Channel answer: {'OK' if ok else 'FAILED'}")


if __name__ == "__main__":
    # --date YYYY-MM-DD overrides today's date for previewing future briefings
    if "--date" in sys.argv:
        idx = sys.argv.index("--date")
        if idx + 1 < len(sys.argv):
            import daily_briefing as _self
            _self._DATE_OVERRIDE = sys.argv[idx + 1]
            _DATE_OVERRIDE = sys.argv[idx + 1]

    if "--force-weekend" in sys.argv:
        import daily_briefing as _self
        _self._FORCE_WEEKEND_SEND = True
        _FORCE_WEEKEND_SEND = True

    if "--test-send" in sys.argv:
        send_test()
    elif "--test" in sys.argv:
        print("--- BRIEFING PREVIEW ---")
        print(build_briefing())
        print("")
        print("--- MODEL ANSWER PREVIEW ---")
        answer = build_model_answer()
        print(answer if answer else "(No model answer for today)")
    elif "--briefing-only" in sys.argv:
        full = build_briefing()
        parts = split_parts(full)
        for sub in SUBSCRIBERS:
            chat_id = sub['chat_id'] if isinstance(sub, dict) else sub
            for i, part in enumerate(parts):
                ok = send_message(chat_id, part)
                print(f"Briefing part {i+1} -> {chat_id}: {'OK' if ok else 'FAILED'}")
    elif "--archive" in sys.argv:
        write_archive()
    elif "--answer-only" in sys.argv:
        answer = build_model_answer()
        if answer:
            for sub in SUBSCRIBERS:
                chat_id = sub['chat_id'] if isinstance(sub, dict) else sub
                ok = send_message(chat_id, answer)
                print("Answer -> " + str(chat_id) + ": " + ("OK" if ok else "FAILED"))
        else:
            print("No model answer for today")
    elif "--test-channel" in sys.argv:
        test_channel()
    elif "--send-channel" in sys.argv:
        send_channel()
    else:
        send_briefing()