import json
import os
import sys
import urllib.parse
import urllib.request

WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL")
DATA_FILE = "divya_desams.json"
STATE_FILE = "state.json"

if not WEBHOOK_URL:
    print("Error: DISCORD_WEBHOOK_URL secret is not set.")
    sys.exit(1)

with open(DATA_FILE, "r", encoding="utf-8") as f:
    data = json.load(f)

if not data:
    print("Error: divya_desams.json is empty.")
    sys.exit(1)

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        idx = json.load(f).get("index", 0)
else:
    idx = 0

idx = idx % len(data)
dd = data[idx]


def fetch_wiki_details(temple_name, perumal_name):
    """Automatically grabs the best temple photo URL and a detailed summary from Wikipedia."""
    queries = [
        f"{temple_name} {perumal_name} temple",
        f"{temple_name} temple",
        temple_name,
    ]
    for query in queries:
        url = (
            "https://en.wikipedia.org/w/api.php?"
            + urllib.parse.urlencode({
                "action": "query",
                "generator": "search",
                "gsrsearch": query,
                "gsrlimit": 1,
                "prop": "pageimages|extracts",
                "piprop": "thumbnail",
                "pithumbsize": 1200,
                "exintro": 1,
                "explaintext": 1,
                "exsentences": 5,
                "format": "json",
            })
        )
        req = urllib.request.Request(
            url, headers={"User-Agent": "DivyaDesamDailyBot/1.0"}
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                pages = (
                    json.loads(resp.read().decode("utf-8"))
                    .get("query", {})
                    .get("pages", {})
                )
                for page in pages.values():
                    img = page.get("thumbnail", {}).get("source", "")
                    extract = page.get("extract", "").strip()
                    if img or extract:
                        return img, extract
        except Exception as e:
            print(f"Wikipedia lookup skipped for '{query}': {e}")
    return "", ""


# 1. Fetch image & extra significance automatically
image_url = dd.get("image_url", "")
wiki_img, wiki_summary = fetch_wiki_details(dd["name"], dd["perumal"])

if not image_url and wiki_img:
    image_url = wiki_img

# 2. Combine your existing importance with the detailed Wikipedia overview
importance_text = dd["importance"]
if wiki_summary and len(importance_text) < 250:
    importance_text = f"{importance_text}\n\n{wiki_summary}"

# Discord embed field max length is 1024 characters
if len(importance_text) > 1024:
    importance_text = importance_text[:1020] + "..."

# 3. Build the Discord Embed
payload = {
    "username": "Divya Desam Darshan",
    "embeds": [
        {
            "title": f"Divya Desam #{dd['number']}: {dd['name']}",
            "description": (
                f"**Original Name:** {dd['original_name']}\n"
                f"**Region:** {dd['region']} • **Location:** {dd['location']}"
            ),
            "color": 15114812,  # Warm saffron/gold
            "fields": [
                {"name": "Perumal", "value": dd["perumal"], "inline": True},
                {"name": "Thayar", "value": dd["thayar"], "inline": True},
                {"name": "Thirukkolam", "value": dd["posture"], "inline": False},
                {"name": "Importance & Sthala Puranam", "value": importance_text, "inline": False},
                {"name": "Google Maps", "value": f"[Open temple location]({dd['maps_url']})", "inline": False},
            ],
            "footer": {
                "text": "Śrīraṅgapādukāśrīḥ • Daily Divya Desam Darshan"
            },
        }
    ],
}

if image_url:
    payload["embeds"][0]["image"] = {"url": image_url}

# 4. Send to Discord Webhook
req = urllib.request.Request(
    WEBHOOK_URL,
    data=json.dumps(payload).encode("utf-8"),
    headers={
        "Content-Type": "application/json",
        "User-Agent": "DivyaDesamBot/1.0",
    },
    method="POST",
)

with urllib.request.urlopen(req) as resp:
    print(f"Posted Divya Desam #{dd['number']} ({dd['name']}) — HTTP {resp.status}")

# 5. Advance state.json for tomorrow
next_idx = (idx + 1) % len(data)
with open(STATE_FILE, "w", encoding="utf-8") as f:
    json.dump({"index": next_idx}, f, indent=2)
