"""출처가 공식 사이트(정부·관광청·시청·행사 공식)인지 판별"""
import re
from urllib.parse import urlparse

GOV = re.compile(r"(\.|^)(go\.jp|lg\.jp|gov|gob\.[a-z]{2}|gouv\.fr|gov\.[a-z]{2}|go\.kr|go\.th|go\.id|"
                 r"gov\.tw|gov\.cn|gov\.hk|gov\.mo|gov\.sg|gov\.vn|nic\.in|admin\.ch|bund\.de|"
                 r"wien\.info|wien\.gv\.at|gv\.at|ibi\.es|comunitatvalenciana\.com)$")
TOURISM = re.compile(r"(^|\.)(visit[a-z\-]*|tourism[a-z\-]*|[a-z\-]*tourism|[a-z\-]*kanko[a-z\-]*|"
                     r"[a-z\-]*kankou[a-z\-]*|tatnews|taiwan\.net\.tw|japan\.travel|"
                     r"jnto\.go\.jp|visitkorea|bahamas|nuernberg|strasbourg)\.")
BLOG = re.compile(r"blog|guide|travel(hub)?|trip|calendar|events?\.|festivals?\.|festaroo|matsurimap|"
                  r"bkknews|explera|tripgacha|timesonline|wordpress|medium|tripadvisor|klook|kkday|"
                  r"agent|booking|viator", re.I)


def is_official(url):
    host = (urlparse(url or "").hostname or "").lower()
    if not host or BLOG.search(host):
        return False
    return bool(GOV.search(host) or TOURISM.search(host + "."))
