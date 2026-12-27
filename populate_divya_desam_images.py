import json
import re
import time
import urllib.parse
import urllib.request

DATA_FILE = "divya_desams.json"
API = "https://commons.wikimedia.org/w/api.php"
UA = "DivyaDesamImageCurator/1.0 (repository image prefill)"

def api(params):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))

def words(text):
    ignored = {"thiru", "temple", "perumal", "kovil", "sri", "shri", "the", "and", "of", "at", "in", "divya", "desam"}
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 4 and w not in ignored}

def find_image(item):
    if item.get("region") == "Celestial (Vinnulagam)":
        query = "Kshira Sagara Vishnu Anantashayana" if item["number"] == 107 else "Vaikuntha Vishnu traditional painting"
        required = set()
    else:
        query = f'{item["name"]} {item["perumal"]} {item["location"]} Vishnu temple'
        required = words(item["name"] + " " + item["perumal"] + " " + item["location"])
    try:
        data = api({
            "action": "query", "list": "search", "srnamespace": 6,
            "srsearch": query, "srlimit": 20, "format": "json"
        })
        candidates = []
        for hit in data.get("query", {}).get("search", []):
            title = hit.get("title", "")
            if not title.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                continue
            title_words = words(title)
            overlap = len(required & title_words)
            if required and overlap == 0:
                continue
            candidates.append((overlap, title))
        candidates.sort(reverse=True)
        for _, title in candidates:
            info_data = api({
                "action": "query", "titles": title, "prop": "imageinfo",
                "iiprop": "url|extmetadata", "iiurlwidth": 1200, "format": "json"
            })
            for page in info_data.get("query", {}).get("pages", {}).values():
                infos = page.get("imageinfo", [])
                if not infos:
                    continue
                info = infos[0]
                meta = info.get("extmetadata", {})
                license_name = re.sub(r"<[^>]+>", "", meta.get("LicenseShortName", {}).get("value", ""))
                # With no visible attribution in Discord, only use files whose stated
                # licence does not require attribution.
                if not re.search(r"public domain|CC0|PDM", license_name, re.I):
                    continue
                url = info.get("thumburl") or info.get("url", "")
                if url.startswith("https://"):
                    return url
    except Exception as exc:
        print(f'#{item.get("number")} lookup error: {exc}')
    return ""

with open(DATA_FILE, encoding="utf-8") as f:
    desams = json.load(f)

added = 0
missing = []
for item in desams:
    if item.get("image_url"):
        continue
    url = find_image(item)
    if url:
        item["image_url"] = url
        added += 1
        print(f'Added image for #{item["number"]}: {item["name"]}')
    else:
        missing.append(f'#{item["number"]} {item["name"]}')
    time.sleep(0.15)

with open(DATA_FILE, "w", encoding="utf-8") as f:
    json.dump(desams, f, ensure_ascii=False, indent=2)
    f.write("\n")

print(f"New images added: {added}; still missing: {len(missing)}")
if missing:
    print("Needs manual image selection:")
    print("\n".join(missing))
