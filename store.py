"""events.csv 읽기/쓰기와 게시 상태 기록"""
import csv
import json

from cardnews import BASE

FIELDS = ("id,group,country,city,name,start,end,info,summary,query,area_query,keywords,"
          "photo_url,photo_skip,source,status,posted_date").split(",")


def load():
    with open(BASE / "events.csv", encoding="utf-8-sig", newline="") as f:
        return [{k: row.get(k) or "" for k in FIELDS} for row in csv.DictReader(f)]


def save(rows):
    with open(BASE / "events.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)


def sync_status():
    """posted.json 기록을 events.csv의 상태 칸에 반영."""
    history = BASE / "posted.json"
    records = json.loads(history.read_text(encoding="utf-8")) if history.exists() else []
    posted = {i: rec["date"] for rec in records for i in rec["ids"]}
    rows = load()
    for row in rows:
        if row["id"] in posted:
            row["status"], row["posted_date"] = "게시완료", posted[row["id"]]
        elif not row["status"]:
            row["status"] = "대기"
        elif row["status"] == "게시완료":
            row["status"] = "대기"  # 기록에 없으면 되돌림
    save(rows)
