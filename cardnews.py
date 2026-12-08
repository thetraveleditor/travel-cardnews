"""12월 국내 겨울 축제 카드뉴스 만들기 (1단계: 게시 없이 이미지와 캡션만 저장)"""
import calendar
import io
import json
import os
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote

import requests
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
API = "https://apis.data.go.kr/B551011/KorService2"
W, H = 1080, 1350
MAX_FESTIVALS = 6
KEYWORDS = ["겨울", "눈", "얼음", "빙", "크리스마스", "산타", "빛", "송어", "산천어", "해넘이", "해맞이", "윈터"]


def load_env():
    env = BASE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def fetch_festivals(key, today):
    params = {
        "serviceKey": unquote(key), "MobileOS": "ETC", "MobileApp": "cardnews",
        "_type": "json", "numOfRows": 1000, "pageNo": 1, "arrange": "A",
        # 이미 시작해서 진행 중인 축제도 잡으려고 넉넉히 과거부터 조회
        "eventStartDate": (today - timedelta(days=120)).strftime("%Y%m%d"),
    }
    try:
        r = requests.get(f"{API}/searchFestival2", params=params, timeout=30)
    except requests.RequestException as e:
        sys.exit(f"TourAPI 연결 실패: {type(e).__name__}")  # 키가 노출되지 않게 URL은 출력 안 함
    try:
        body = r.json()["response"]["body"]
    except (ValueError, KeyError, TypeError):
        sys.exit(f"TourAPI 응답 오류 (HTTP {r.status_code}): {r.text[:300]}")
    items = body.get("items") or {}
    return items.get("item", [])


def has_free_photo(it):
    """사용 가능한 사진인지 확인. Type1은 편집 가능, Type3은 변경 없이만 사용."""
    return it.get("cpyrhtDivCd") in ("Type1", "Type3") and bool(it.get("firstimage"))


def load_photo(it):
    if not has_free_photo(it):
        return None
    try:
        res = requests.get(it["firstimage"], timeout=30)
        res.raise_for_status()
        photo = Image.open(io.BytesIO(res.content)).convert("RGB")
    except (requests.RequestException, OSError):
        return None
    if photo.width < 500:  # 너무 작으면 흐려짐
        return None
    photo.info["keep"] = it["cpyrhtDivCd"] == "Type3"  # 변경 금지 표시
    return photo


def select(items, today):
    """오늘 ~ 이번 달 말 사이에 열리는 축제. 겨울 키워드, 편집 가능한 사진 순으로 우선."""
    month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    picked = []
    for it in items:
        try:
            start = datetime.strptime(it["eventstartdate"], "%Y%m%d").date()
            end = datetime.strptime(it["eventenddate"], "%Y%m%d").date()
        except (KeyError, ValueError):
            continue
        if end < today or start > month_end:
            continue
        score = (sum(k in it["title"] for k in KEYWORDS), has_free_photo(it))
        picked.append((score, start, end, it))
    picked.sort(key=lambda x: (-x[0][0], -x[0][1], x[2]))
    return [(s, e, it) for _, s, e, it in picked]


def font(size, bold=False):
    candidates = [
        "C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold
        else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    sys.exit("한글 글꼴을 찾지 못했습니다.")


def wrap(draw, text, f, width, max_lines):
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=f) > width and cur:
            lines.append(cur.strip())
            cur = ch
        else:
            cur += ch
    lines.append(cur.strip())
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def cover_crop(img):
    scale = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    left, top = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((left, top, left + W, top + H))


def shade(img, start_y):
    """아래쪽을 어둡게 해서 글자가 잘 보이게 함."""
    mask = Image.new("L", (1, H), 0)
    for y in range(start_y, H):
        mask.putpixel((0, y), min(225, int((y - start_y) / 300 * 225)))
    return Image.composite(Image.new("RGB", (W, H), (8, 14, 30)), img, mask.resize((W, H)))


def make_card(photo, title, lines, out):
    if photo and photo.info.get("keep"):
        # 3유형: 자르거나 덮지 않고 원본 비율 그대로 위쪽에 배치, 글자는 사진 밖에 작성
        img = Image.new("RGB", (W, H), (18, 29, 50))
        scale = min(W / photo.width, 800 / photo.height)
        small = photo.resize((round(photo.width * scale), round(photo.height * scale)), Image.LANCZOS)
        img.paste(small, ((W - small.width) // 2, (820 - small.height) // 2))
    else:
        base = cover_crop(photo) if photo else Image.new("RGB", (W, H), (38, 70, 122))
        img = shade(base, 600)
    d = ImageDraw.Draw(img)
    title_font, body_font = font(70, True), font(38)
    y = 850
    for line in wrap(d, title, title_font, W - 140, 2):
        d.text((70, y), line, font=title_font, fill="white")
        y += 92
    y += 20
    for text in lines:
        for line in wrap(d, text, body_font, W - 140, 2):
            d.text((70, y), line, font=body_font, fill=(225, 232, 245))
            y += 56
    d.text((70, H - 60), "사진·정보: 한국관광공사" if photo else "정보: 한국관광공사", font=font(24), fill=(180, 190, 205))
    img.save(out, "JPEG", quality=92)


def intro_text(festivals, month):
    """Groq는 도입 문구만 작성. 날짜·장소는 API 값을 그대로 사용."""
    fallback = f"{month}월, 어디로 떠날까요? 저장해 두고 주말 계획에 참고하세요."
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return fallback
    names = ", ".join(it["title"] for _, _, it in festivals)
    prompt = (f"인스타그램 게시물 도입 문구를 한국어 2문장으로 써줘. 주제: {month}월 국내 축제. "
              f"목록: {names}. 숫자, 날짜, 가격, 목록에 없는 사실은 쓰지 마. 문구만 출력해.")
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": "openai/gpt-oss-120b", "reasoning_effort": "low",
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=60,
        )
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"].strip()
    except (requests.RequestException, KeyError, IndexError, ValueError) as e:
        print(f"Groq 실패({type(e).__name__}), 기본 문구 사용")
        return fallback
    return text if text and not re.search(r"\d", text) else fallback


def main():
    load_env()
    key = os.environ.get("TOUR_API_KEY")
    if not key:
        sys.exit(".env 파일에 TOUR_API_KEY를 넣어주세요.")
    today = date.today()
    out = BASE / "output" / today.isoformat()
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.jpg"):
        old.unlink()

    items = fetch_festivals(key, today)
    picked = select(items, today)
    free = sum(has_free_photo(it) for _, _, it in picked)
    print(f"조회 {len(items)}건 / 이번 달 {len(picked)}건 / 사용 가능 사진 {free}건")
    print("사진 유형:", dict(Counter(it.get("cpyrhtDivCd") or "표시없음" for _, _, it in picked)))

    history = BASE / "posted.json"
    if history.exists():  # 이미 게시한 축제는 제외
        done = {i for rec in json.loads(history.read_text(encoding="utf-8")) for i in rec["ids"]}
        picked = [p for p in picked if p[2].get("contentid") not in done]

    season = {12: "겨울", 1: "겨울", 2: "겨울", 3: "봄", 4: "봄", 5: "봄",
              6: "여름", 7: "여름", 8: "여름"}.get(today.month, "가을")
    chosen, cover = [], None
    for start, end, it in picked:
        if len(chosen) == MAX_FESTIVALS:
            break
        photo = load_photo(it)
        if photo is None:  # 사진 없는 축제는 건너뛰고 다음 후보로
            continue
        cover = cover or photo
        period = f"{start:%Y.%m.%d} ~ {end:%Y.%m.%d}"
        chosen.append((start, end, it))
        make_card(photo, it["title"], [period, it.get("addr1", "")], out / f"{len(chosen):02d}.jpg")
    if chosen:
        make_card(cover, f"{today.month}월 국내 {season} 축제", ["넘겨서 일정과 장소 확인하기 →"], out / "00_cover.jpg")

    if not chosen:
        sys.exit("조건에 맞는 축제가 없습니다.")

    listing = "\n".join(f"📍 {it['title']} ({s:%m.%d}~{e:%m.%d})" for s, e, it in chosen)
    caption = (f"{intro_text(chosen, today.month)}\n\n{listing}\n\n"
               "※ 일정은 바뀔 수 있으니 방문 전 공식 안내를 확인하세요.\n"
               f"사진·정보: 한국관광공사\n\n#국내여행 #{season}축제 #{season}여행 #주말나들이 #여행스타그램")
    (out / "caption.txt").write_text(caption, encoding="utf-8")
    ids = [it.get("contentid") for _, _, it in chosen]
    (out / "ids.json").write_text(json.dumps(ids), encoding="utf-8")
    print(f"완료: 축제 {len(chosen)}개 → {out}")


if __name__ == "__main__":
    main()
