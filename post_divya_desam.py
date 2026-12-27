import json
import re
import os
import sys
import urllib.parse
import urllib.request

WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL")
DATA_FILE = "divya_desams.json"
STATE_FILE = "state.json"
USER_AGENT = "DivyaDesamDailyBot/2.0 (Wikimedia Commons image lookup)"

if not WEBHOOK_URL:
    print("Error: DISCORD_WEBHOOK_URL secret is not set.")
    sys.exit(1)


def api_json(base_url, params, timeout=15):
    url = base_url + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def meaningful_words(value):
    ignored = {
        "thiru", "thir", "temple", "perumal", "kovil", "kovil", "sri",
        "shri", "the", "and", "of", "at", "in", "koil", "divya", "desam"
    }
    return {
        word for word in re.findall(r"[a-z0-9]+", value.lower())
        if len(word) >= 5 and word not in ignored
    }


def fetch_commons_image(desam):
    """Find a relevant temple-specific image on Wikimedia Commons."""
    if desam.get("region") == "Celestial (Vinnulagam)":
        if desam["number"] == 107:
            searches = ["Kshira Sagara Vishnu Anantashayana painting"]
        else:
            searches = ["Vaikuntha Vishnu Paramapada traditional painting"]
        required_words = set()
    else:
        searches = [
            f'"{desam["name"]}" temple',
            f'"{desam["perumal"]}" {desam["location"]}',
            f'{desam["name"]} {desam["location"]} Vishnu temple',
        ]
        required_words = meaningful_words(
            desam["name"] + " " + desam["perumal"] + " " + desam["location"]
        )

    for search_text in searches:
        try:
            search_data = api_json(
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "list": "search",
                    "srnamespace": 6,
                    "srsearch": search_text,
                    "srlimit": 8,
                    "format": "json",
                },
            )
            results = search_data.get("query", {}).get("search", [])
            for result in results:
                title = result.get("title", "")
                if not title.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    continue

                title_words = meaningful_words(title)
                if required_words and not (title_words & required_words):
                    continue

                image_data = api_json(
                    "https://commons.wikimedia.org/w/api.php",
                    {
                        "action": "query",
                        "titles": title,
                        "prop": "imageinfo",
                        "iiprop": "url|extmetadata",
                        "iiurlwidth": 1200,
                        "format": "json",
                    },
                )
                pages = image_data.get("query", {}).get("pages", {})
                for page in pages.values():
                    info_list = page.get("imageinfo", [])
                    if not info_list:
                        continue
                    info = info_list[0]
                    image_url = info.get("thumburl") or info.get("url", "")
                    if not image_url.startswith("https://"):
                        continue

                    return image_url
        except Exception as error:
            print(f"Commons lookup skipped for '{search_text}': {error}")

    return ""



with open(DATA_FILE, "r", encoding="utf-8") as file:
    data = json.load(file)

if not isinstance(data, list) or not data:
    print("Error: divya_desams.json must contain a non-empty JSON list.")
    sys.exit(1)

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r", encoding="utf-8") as file:
        state = json.load(file)
    idx = int(state.get("index", 0))
else:
    idx = 0

idx %= len(data)
desam = data[idx]

# Prefer an explicitly supplied image; otherwise find a relevant Commons image.
image_url = desam.get("image_url", "").strip()
if not image_url:
    image_url = fetch_commons_image(desam)

importance_text = desam.get("importance", "A sacred Divya Desam praised by the Azhwars.")
if len(importance_text) > 1024:
    importance_text = importance_text[:1020] + "..."

fields = [
    {"name": "Perumal", "value": desam["perumal"], "inline": True},
    {"name": "Thayar", "value": desam["thayar"], "inline": True},
    {"name": "Thirukkolam", "value": desam["posture"], "inline": False},
    {"name": "Importance & Sthala Puranam", "value": importance_text, "inline": False},
    {"name": "Google Maps", "value": f'[Open temple location]({desam["maps_url"]})', "inline": False},
]

embed = {
    "title": f'Divya Desam #{desam["number"]}: {desam["name"]}',
    "description": (
        f'**Original Name:** {desam["original_name"]}\n'
        f'**Region:** {desam["region"]} • **Location:** {desam["location"]}'
    ),
    "color": 15114812,
    "fields": fields,
    "footer": {"text": "Śrīraṅgapādukāśrīḥ • Daily Divya Desam Darshan"},
}
if image_url:
    embed["image"] = {"url": image_url}
    credit = desam.get("image_credit") or {}
    if credit.get("author") and credit.get("license") and credit.get("source_url"):
        license_link = credit.get("license_url", "")
        license_text = f'[{credit["license"]}]({license_link})' if license_link else credit["license"]
        fields.append({
            "name": "Photo credit",
            "value": f'{credit["author"]} • [Source]({credit["source_url"]}) • {license_text}',
            "inline": False,
        })
else:
    print(f'No verified image found for #{desam["number"]} {desam["name"]}; posting without an image.')

payload = {
    "username": "Divya Desam Darshan",
    "embeds": [embed],
}

request = urllib.request.Request(
    WEBHOOK_URL,
    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
    headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    method="POST",
)

with urllib.request.urlopen(request, timeout=20) as response:
    print(f'Posted Divya Desam #{desam["number"]} ({desam["name"]}) — HTTP {response.status}')

# Advance only after Discord accepts the post.
next_index = (idx + 1) % len(data)
with open(STATE_FILE, "w", encoding="utf-8") as file:
    json.dump({"index": next_index}, file, indent=2)
