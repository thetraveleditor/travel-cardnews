"""오늘 만든 카드뉴스를 인스타그램에 캐러셀로 게시"""
import json
import os
import sys
import time
from datetime import date

import requests

import store
from cardnews import BASE, load_env

API = "https://graph.facebook.com"
HISTORY = BASE / "posted.json"


def call(method, path, **params):
    params["access_token"] = os.environ["IG_TOKEN"]
    try:
        kwargs = {"params": params} if method == "GET" else {"data": params}
        data = requests.request(method, f"{API}/{path}", timeout=60, **kwargs).json()
    except (requests.RequestException, ValueError) as e:
        sys.exit(f"연결 실패: {type(e).__name__}")  # 토큰이 노출되지 않게 URL은 출력 안 함
    if "error" in data:
        err = data["error"]
        sys.exit(f"인스타 오류: {err.get('message')} / {err.get('error_user_msg', '')}")
    return data


def wait_ready(container):
    for _ in range(30):
        status = call("GET", container, fields="status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            sys.exit(f"게시 준비 실패: {status}")
        time.sleep(5)
    sys.exit("게시 준비 시간 초과")


def main():
    load_env()
    for name in ("IG_TOKEN", "IG_USER_ID", "IMAGE_BASE_URL"):
        if not os.environ.get(name):
            sys.exit(f"{name} 값이 없습니다.")
    today = date.today().isoformat()
    out = BASE / "output" / today
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    if any(rec["date"] == today for rec in history):
        sys.exit("오늘은 이미 게시했습니다.")
    images = sorted(out.glob("*.jpg"))
    if len(images) < 2:
        sys.exit("게시할 이미지가 부족합니다.")

    user = os.environ["IG_USER_ID"]
    base = os.environ["IMAGE_BASE_URL"].rstrip("/")
    children = []
    for img in images:
        child = call("POST", f"{user}/media", image_url=f"{base}/output/{today}/{img.name}",
                     is_carousel_item="true")["id"]
        wait_ready(child)
        children.append(child)
    caption = (out / "caption.txt").read_text(encoding="utf-8")
    carousel = call("POST", f"{user}/media", media_type="CAROUSEL",
                    children=",".join(children), caption=caption)["id"]
    wait_ready(carousel)
    post = call("POST", f"{user}/media_publish", creation_id=carousel)["id"]

    ids = json.loads((out / "ids.json").read_text(encoding="utf-8"))
    history.append({"date": today, "post": post, "ids": ids})
    HISTORY.write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")
    store.sync_status()
    print(f"게시 완료: {post}")


if __name__ == "__main__":
    main()
