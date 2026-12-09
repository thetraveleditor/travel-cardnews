"""해외 행사를 자동으로 찾아 events.csv에 추가 (Tavily 검색 + Groq 추출)"""
import json
import os
import re
import sys
import time
from datetime import date, timedelta

import requests

import store
from cardnews import ask_groq, load_env

ENOUGH = 15  # 지역별 대기 행사가 이만큼 있으면 검색하지 않음
COUNTRIES = {
    "asia": ["Japan", "Taiwan", "Thailand", "Vietnam", "Hong Kong", "Singapore", "Philippines",
             "China", "India", "Malaysia", "Indonesia", "Laos"],
    "world": ["France", "Germany", "Spain", "Italy", "United Kingdom", "Switzerland", "Czech Republic",
              "Mexico", "United States", "Canada", "Australia", "Peru", "Brazil", "Morocco"],
}


def search(query):
    try:
        r = requests.post("https://api.tavily.com/search", timeout=60,
                          headers={"Authorization": f"Bearer {os.environ['TAVILY_API_KEY']}"},
                          json={"query": query, "max_results": 4, "include_raw_content": True})
        r.raise_for_status()
        return r.json()["results"]
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"Tavily 실패({type(e).__name__}): {query}")
        return []


def extract(text, group, today):
    prompt = (
        f"Today is {today}. From the web page below, pick at most ONE festival or seasonal event held in "
        f"{'Asia (not South Korea)' if group == 'asia' else 'a country outside Asia'} whose exact dates for the "
        "upcoming edition are written on the page. Never guess or reuse last year's dates. "
        "Reply with JSON only, or {} if there is none. Keys: "
        "name_ko, country_ko, city_ko, start (YYYY-MM-DD), end (YYYY-MM-DD), "
        "summary_ko (one Korean sentence under 40 characters, no numbers), "
        "name_en, city_en, date_quote (the exact sentence copied from the page that states the dates).\n\n"
        + text)
    match = re.search(r"\{.*\}", ask_groq(prompt), re.S)
    try:
        return json.loads(match.group()) if match else {}
    except ValueError:
        return {}


def flat(text):
    return re.sub(r"\W+", "", str(text)).lower()


def check(item, page, today):
    """AI가 지어낸 값을 거르는 검사. 통과하지 못하면 이유를 돌려줌."""
    try:
        start, end = date.fromisoformat(item["start"]), date.fromisoformat(item["end"])
        for key in ("name_ko", "country_ko", "city_ko", "summary_ko", "name_en", "city_en", "date_quote"):
            if not str(item[key]).strip():
                return "빈 항목"
    except (KeyError, ValueError, TypeError):
        return "형식 오류"
    quote = str(item["date_quote"])
    if not (today + timedelta(days=3) <= end and start <= today + timedelta(days=60) and start <= end):
        return "기간이 맞지 않음"
    if (end - start).days > 150:
        return "기간이 너무 김"
    if flat(quote) not in flat(page):
        return "날짜 문장이 원문에 없음"
    if not re.search(rf"(?<!\d)0?{start.day}(?!\d)", quote):
        return "날짜 문장에 시작일이 없음"
    if str(start.year) not in page and str(end.year) not in page:
        return "원문에 연도가 없음"
    if item["country_ko"] in ("한국", "대한민국"):
        return "국내 행사"
    return ""


def main():
    load_env()
    for name in ("TAVILY_API_KEY", "GROQ_API_KEY"):
        if not os.environ.get(name):
            sys.exit(f"{name} 값이 없습니다.")
    today = date.today()
    store.sync_status()
    rows = store.load()
    month = (today + timedelta(days=14)).strftime("%B %Y")
    added = 0
    for group, countries in COUNTRIES.items():
        waiting = sum(r["group"] == group and r["status"] == "대기" and r["end"] >= today.isoformat()
                      for r in rows)
        if waiting >= ENOUGH:
            continue
        week = today.isocalendar().week
        for n in range(5):  # 매주 다른 나라를 돌아가며 검색
            country = countries[(week * 5 + n) % len(countries)]
            for result in search(f"{country} local festival {month} dates")[:3]:
                page = f"{result.get('title', '')}\n{result.get('raw_content') or result.get('content', '')}"[:5000]
                item = extract(page, group, today)
                time.sleep(20)  # Groq 무료 분당 한도 보호
                if not item:
                    continue
                reason = check(item, page, today)
                if reason:
                    print(f"제외({reason}): {item.get('name_en')}")
                    continue
                key = flat(item["name_en"])
                if any(flat(r["query"]) == key or (r["name"] == item["name_ko"]) for r in rows
                       if r["end"][:4] >= item["start"][:4]):
                    continue
                rows.append({**dict.fromkeys(store.FIELDS, ""),
                             "id": f"{key[:30]}-{item['start'][:4]}", "group": group,
                             "country": item["country_ko"], "city": item["city_ko"], "name": item["name_ko"],
                             "start": item["start"], "end": item["end"], "info": "자세한 시간은 공식 안내 확인",
                             "summary": item["summary_ko"], "query": item["name_en"],
                             "area_query": f"{item['city_en']} {country}",
                             "keywords": f"{item['city_en']}|{item['name_en']}".lower(),
                             "photo_skip": "0", "source": result.get("url", ""), "status": "대기"})
                added += 1
                print(f"추가: {item['name_ko']} {item['start']}~{item['end']} {result.get('url')}")
    store.save(rows)
    print(f"완료: {added}개 추가")


if __name__ == "__main__":
    main()
