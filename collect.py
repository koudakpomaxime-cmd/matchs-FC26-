"""Collecte les résultats FC 26 Ligue Europa (équipe 1, équipe 2, score final)
et les ajoute à data/matchs.csv sans doublons."""
import csv
import datetime
import os
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = os.environ.get("TARGET_URL") or "https://1xbet.com/fr/results"
OUT = Path("data/matchs.csv")
DBG = Path("debug")
DATE = re.compile(r"(\d{2}\.\d{2}\.\d{4})\s*\((\d{2}:\d{2})\)")
FIELDS = ["date", "heure", "equipe1", "equipe2", "score1", "score2", "collecte"]


def parse_text(text):
    toks = [t.strip() for t in text.splitlines() if t.strip()]
    rows, i = [], 0
    while i < len(toks):
        m = DATE.fullmatch(toks[i])
        if not m or i + 3 >= len(toks):
            i += 1
            continue
        a, j = toks[i + 1], i + 2
        m2 = re.fullmatch(r"(\d+)\s*:\s*(\d+)", toks[j])
        if m2:
            sa, sb = m2.groups()
            j += 1
        elif (j + 2 < len(toks) and re.fullmatch(r"\d+", toks[j])
              and toks[j + 1] == ":" and re.fullmatch(r"\d+", toks[j + 2])):
            sa, sb = toks[j], toks[j + 2]
            j += 3
        else:
            i += 1
            continue
        if j >= len(toks):
            break
        rows.append((m.group(1), m.group(2), a, toks[j], sa, sb))
        i = j + 1
    return rows


def load_keys():
    keys = set()
    if OUT.exists():
        with OUT.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                keys.add((r["date"], r["heure"], r["equipe1"], r["equipe2"]))
    return keys


def main():
    DBG.mkdir(exist_ok=True)
    OUT.parent.mkdir(exist_ok=True)
    json_urls = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(
            **p.devices["Pixel 7"], locale="fr-FR", timezone_id="Europe/Paris"
        )
        page = ctx.new_page()

        def on_response(resp):
            try:
                if "json" in (resp.headers.get("content-type") or ""):
                    json_urls.append(resp.url)
            except Exception:
                pass

        page.on("response", on_response)
        page.goto(URL, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(3000)
        for _ in range(15):  # fait défiler pour charger tous les matchs
            page.mouse.wheel(0, 3000)
            page.wait_for_timeout(500)
        text = page.inner_text("body")
        page.screenshot(path=str(DBG / "page.png"), full_page=False)
        browser.close()

    (DBG / "page.txt").write_text(text[:30000], encoding="utf-8")
    (DBG / "json_urls.txt").write_text("\n".join(json_urls[:200]), encoding="utf-8")

    rows = parse_text(text)
    keys = load_keys()
    now = datetime.datetime.utcnow().isoformat(timespec="seconds")
    new = [r for r in rows if (r[0], r[1], r[2], r[3]) not in keys]

    write_header = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if write_header:
            w.writerow(FIELDS)
        for r in new:
            w.writerow([*r, now])
    print(f"{len(rows)} matchs trouvés, {len(new)} nouveaux.")


if __name__ == "__main__":
    main()
