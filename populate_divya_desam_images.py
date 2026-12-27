import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

DATA_FILE = "divya_desams.json"
API = "https://commons.wikimedia.org/w/api.php"
# Identify the project and provide a public contact URL, as required by Wikimedia.
UA = "DivyaDesamImageCurator/1.1 (https://github.com/saisurya2112006-star/divya-desam-bot)"
MIN_REQUEST_INTERVAL = 6.5
_last_request = 0.0

def api(params):
    global _last_request
    params = {**params, "format": "json", "maxlag": 5}
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(9):
        wait = MIN_REQUEST_INTERVAL - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(
            url,
            headers={"User-Agent": UA, "Accept": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=40) as response:
                _last_request = time.monotonic()
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            _last_request = time.monotonic()
            if exc.code not in (429, 503) or attempt == 8:
                raise
            retry_after = exc.headers.get("Retry-After")
            delay = None
            if retry_after:
                try:
                    delay = max(1, int(retry_after))
                except ValueError:
                    try:
                        delay = max(1, (parsedate_to_datetime(retry_after) - datetime.now(timezone.utc)).total_seconds())
                    except Exception:
                        delay = None
            if delay is None:
                delay = min(300, 15 * (2 ** attempt))
            print(f"Wikimedia returned HTTP {exc.code}; respecting backoff for {delay:.0f}s (attempt {attempt + 1}/9).", flush=True)
            time.sleep(delay)
    raise RuntimeError("Wikimedia API retry limit reached")

def words(text):
    ignored = {
        "thiru", "temple", "perumal", "kovil", "sri", "shri", "the",
        "and", "of", "at", "in", "divya", "desam", "nadu", "near"
    }
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 4 and w not in ignored}

def license_is_reusable_without_credit(meta):
    short = re.sub(r"<[^>]+>", "", meta.get("LicenseShortName", {}).get("value", "")).strip()
    # Discord posts do not currently show image credits. Only select no-attribution
    # licences; never silently use CC BY / CC BY-SA files.
    return bool(re.search(r"public\s*domain|\bCC0\b|\bPDM\b", short, re.I))

def find_image(item):
    is_celestial = item.get("region") == "Celestial (Vinnulagam)"
    if is_celestial:
        query = "Kshira Sagara Vishnu Anantashayana" if item["number"] == 107 else "Vaikuntha Vishnu traditional painting"
        anchors = set()
    else:
        query = " ".join([
            item.get("name", ""),
            item.get("original_name", ""),
            item.get("perumal", ""),
            item.get("location", ""),
            "Vishnu temple"
        ])
        anchors = words(" ".join([
            item.get("name", ""),
            item.get("original_name", ""),
            item.get("location", "")
        ]))
    data = api({
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": 6,
        "gsrlimit": 20,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 1200,
    })
    pages = data.get("query", {}).get("pages", [])
    if isinstance(pages, dict):
        pages = list(pages.values())
    ranked = []
    for page in pages:
        title = page.get("title", "")
        title_words = words(title)
        overlap = len(anchors & title_words)
        if not is_celestial and overlap == 0:
            continue
        infos = page.get("imageinfo", [])
        if not infos:
            continue
        info = infos[0]
        meta = info.get("extmetadata", {})
        if not license_is_reusable_without_credit(meta):
            continue
        url = info.get("thumburl") or info.get("url", "")
        if not url.startswith("https://"):
            continue
        ranked.append((overlap, url, title))
    ranked.sort(key=lambda x: x[0], reverse=True)
    if ranked:
        score, url, title = ranked[0]
        print(f"Selected for #{item['number']} {item['name']}: {title} (name/location match={score})", flush=True)
        return url
    return ""

with open(DATA_FILE, encoding="utf-8") as f:
    desams = json.load(f)

# Optional small-batch mode for safe manual testing. Default is the full list.
limit = int(os.environ.get("MAX_ITEMS", "0") or "0")
processed = 0
added = 0
missing = []
for item in desams:
    if item.get("image_url"):
        continue
    if limit and processed >= limit:
        break
    processed += 1
    try:
        url = find_image(item)
        if url:
            item["image_url"] = url
            added += 1
            print(f"Added image for #{item['number']}: {item['name']}", flush=True)
        else:
            missing.append(f"#{item['number']} {item['name']}")
            print(f"No verified no-credit image found for #{item['number']}: {item['name']}", flush=True)
    except Exception as exc:
        missing.append(f"#{item['number']} {item['name']} (lookup error: {exc})")
        print(f"#{item['number']} lookup error: {exc}", flush=True)
    # Save after each item so progress survives an interrupted run.
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(desams, f, ensure_ascii=False, indent=2)
        f.write("\n")

total_with_images = sum(bool(x.get("image_url")) for x in desams)
print(f"Processed this run: {processed}; added: {added}; total with images: {total_with_images}/{len(desams)}; missing: {len(desams) - total_with_images}", flush=True)
if missing:
    print("Still missing or needing manual review:", flush=True)
    print("\n".join(missing), flush=True)
