"""해외편 카드뉴스 만들기. 사용법: python overseas.py asia  /  python overseas.py world"""
import csv
import io
import json
import re
import sys
from datetime import date, timedelta

import requests
from PIL import Image, ImageDraw

from cardnews import BASE, H, W, cover_crop, font, shade, wrap

MAX_EVENTS = 5
HEADERS = {"User-Agent": "travel-cardnews/1.0 (https://github.com/thetraveleditor/travel-cardnews)"}
LABEL = {"asia": ("아시아 축제 여행", "#아시아여행"), "world": ("세계 축제 여행", "#해외여행 #세계여행")}


def download(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
    except (requests.RequestException, OSError):
        return None
    return img if img.width >= 700 else None


# 얼굴이 크게 나오는 인물 사진은 피함
PEOPLE = ("portrait", "girl", "boy", "woman", "model", "selfie", "child", "wedding", "face")


def search(query, keywords, skip=0):
    """상업적 이용과 편집이 가능한 사진(CC0, PDM, CC BY) 중 핵심단어가 맞는 것만."""
    try:
        r = requests.get("https://api.openverse.org/v1/images/", headers=HEADERS, timeout=30,
                         params={"q": query, "license": "cc0,pdm,by", "page_size": 20, "mature": "false"})
        r.raise_for_status()
        results = r.json()["results"]
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"Openverse 검색 실패({type(e).__name__}): {query}")
        return None, None
    for item in results:
        text = " ".join([item.get("title") or ""] + [t.get("name", "") for t in item.get("tags") or []]).lower()
        if not any(k in text for k in keywords) or any(re.search(rf"\b{w}\b", text) for w in PEOPLE):
            continue
        if skip > 0:  # events.csv의 photo_skip 만큼 앞의 사진을 건너뜀
            skip -= 1
            continue
        img = download(item["url"])
        if img:
            lic = item.get("license", "").upper()
            lic = lic if lic in ("CC0", "PDM") else f"CC {lic} {item.get('license_version') or ''}".strip()
            credit = f"{item.get('creator') or '작자 미상'} / {lic}"
            return img, {"credit": credit, "page": item.get("foreign_landing_url") or item["url"]}
    return None, None


def find_photo(event):
    if event["photo_url"]:  # 직접 지정한 사진이 있으면 우선 사용
        img = download(event["photo_url"])
        if img:
            return img, {"credit": "", "page": event["photo_url"]}, False
    keywords = event["keywords"].lower().split("|")
    for query, is_area in ((event["query"], False), (event["area_query"], True)):
        img, meta = search(query, keywords, int(event.get("photo_skip") or 0))
        if img:
            return img, meta, is_area
    return None, None, False


def place(e):
    return e["city"] if e["city"] == e["country"] else f"{e['country']} {e['city']}"


def card(photo, title, summary, lines, footer, out):
    img = shade(cover_crop(photo), 560)
    d = ImageDraw.Draw(img)
    y = 830
    for text, f, color, height, max_lines in (
            [(title, font(58, True), "white", 76, 2), (summary, font(34), (255, 214, 120), 48, 2)]
            + [(line, font(30), (225, 232, 245), 44, 1) for line in lines]):
        for line in wrap(d, text, f, W - 140, max_lines):
            d.text((70, y), line, font=f, fill=color)
            y += height
        y += 6
    d.text((70, H - 45), wrap(d, footer, font(22), W - 140, 1)[0], font=font(22), fill=(180, 190, 205))
    img.save(out, "JPEG", quality=92)


def main():
    group = sys.argv[1] if len(sys.argv) > 1 else ""
    if group not in LABEL:
        sys.exit("asia 또는 world 를 지정하세요.")
    today = date.today()
    history = BASE / "posted.json"
    done = set()
    if history.exists():
        done = {i for rec in json.loads(history.read_text(encoding="utf-8")) for i in rec["ids"]}
    with open(BASE / "events.csv", encoding="utf-8-sig", newline="") as f:
        events = [e for e in csv.DictReader(f)
                  if e["group"] == group and e["id"] not in done
                  and e.get("status", "대기") in ("", "대기")
                  and date.fromisoformat(e["end"]) >= today
                  and date.fromisoformat(e["start"]) <= today + timedelta(days=30)]
    events.sort(key=lambda e: e["end"])  # 곧 끝나는 행사부터

    out = BASE / "output" / today.isoformat()
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.jpg"):
        old.unlink()

    chosen, cover = [], None
    for e in events:
        if len(chosen) == MAX_EVENTS:
            break
        photo, meta, is_area = find_photo(e)
        if photo is None:
            print(f"사진 없음, 건너뜀: {e['name']}")
            continue
        cover = cover or (photo, meta)
        start, end = date.fromisoformat(e["start"]), date.fromisoformat(e["end"])
        period = f"{start:%Y.%m.%d}" if start == end else f"{start:%Y.%m.%d} ~ {end:%Y.%m.%d}"
        kind = "지역 참고 사진" if is_area else "사진"
        chosen.append((e, period, meta))
        card(photo, e["name"], e["summary"],
             [f"일정  {period}", f"장소  {place(e)}", f"안내  {e['info']}"],
             f"{kind}: {meta['credit']}", out / f"{len(chosen):02d}.jpg")
        print(f"{len(chosen):02d}. {e['name']} - {kind} {meta['page']}")

    if not chosen:
        sys.exit("올릴 수 있는 행사가 없습니다.")
    title, tags = LABEL[group]
    card(cover[0], f"{today.month}월 {title}", "저장해 두고 여행 계획에 참고하세요",
         ["넘겨서 일정과 장소 확인하기 →"], f"사진: {cover[1]['credit']}", out / "00_cover.jpg")

    blocks = [f"📍 {e['name']} ({place(e)})\n{e['summary']}\n· 일정: {period}\n· {e['info']}"
              for e, period, _ in chosen]
    credits = "\n".join(f"{n}) {m['credit']}" for n, (_, _, m) in enumerate(chosen, 1))
    caption = (f"{today.month}월 {title}\n\n" + "\n\n".join(blocks)
               + "\n\n※ 일정은 바뀔 수 있으니 방문 전 공식 안내를 확인하세요."
               + f"\n\n사진(Openverse, 크기·밝기 편집)\n{credits}"
               + f"\n\n{tags} #해외축제 #여행스타그램")
    (out / "caption.txt").write_text(caption[:2200], encoding="utf-8")
    (out / "ids.json").write_text(json.dumps([e["id"] for e, _, _ in chosen]), encoding="utf-8")
    print(f"완료: 행사 {len(chosen)}개 → {out}")


if __name__ == "__main__":
    main()
