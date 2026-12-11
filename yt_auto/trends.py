"""Trend toplama: (1) YouTube'da en popüler videolar, (2) son 48 saatte hızla izlenen videolar
("potansiyel popüler"), (3) Google Trends günlük aramalar. Sadece KONU ilhamı için kullanılır;
hiçbir videonun içeriği kopyalanmaz."""
from __future__ import annotations

import datetime as dt
import xml.etree.ElementTree as ET

import requests

from . import config

YT = "https://www.googleapis.com/youtube/v3"


def _yt_get(path: str, **params):
    params["key"] = config.YOUTUBE_API_KEY
    r = requests.get(f"{YT}/{path}", params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def youtube_most_popular(n: int = 30) -> list[dict]:
    data = _yt_get(
        "videos",
        part="snippet,statistics",
        chart="mostPopular",
        regionCode=config.REGION,
        maxResults=min(n, 50),
    )
    out = []
    for it in data.get("items", []):
        out.append(
            {
                "source": "yt_most_popular",
                "title": it["snippet"]["title"],
                "channel": it["snippet"]["channelTitle"],
                "views": int(it["statistics"].get("viewCount", 0)),
                "tags": it["snippet"].get("tags", [])[:6],
            }
        )
    return out


def youtube_rising(n: int = 25) -> list[dict]:
    """Son 48 saatte yüklenen videolar arasından saatlik izlenmesi en yüksek olanlar."""
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = _yt_get(
        "search",
        part="snippet",
        type="video",
        order="viewCount",
        publishedAfter=since,
        regionCode=config.REGION,
        relevanceLanguage=config.LANGUAGE,
        maxResults=50,
    )
    ids = [i["id"]["videoId"] for i in found.get("items", [])]
    if not ids:
        return []
    stats = _yt_get("videos", part="snippet,statistics", id=",".join(ids))
    now = dt.datetime.now(dt.timezone.utc)
    rows = []
    for it in stats.get("items", []):
        pub = dt.datetime.fromisoformat(it["snippet"]["publishedAt"].replace("Z", "+00:00"))
        hours = max((now - pub).total_seconds() / 3600, 1.0)
        views = int(it["statistics"].get("viewCount", 0))
        rows.append(
            {
                "source": "yt_rising",
                "title": it["snippet"]["title"],
                "channel": it["snippet"]["channelTitle"],
                "views": views,
                "views_per_hour": round(views / hours),
                "tags": it["snippet"].get("tags", [])[:6],
            }
        )
    rows.sort(key=lambda r: r["views_per_hour"], reverse=True)
    return rows[:n]


def google_trends(n: int = 20) -> list[dict]:
    """Google Trends günlük trend aramalar (RSS). Başarısız olursa boş liste döner."""
    try:
        r = requests.get(
            f"https://trends.google.com/trending/rss?geo={config.REGION}",
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        r.raise_for_status()
        root = ET.fromstring(r.content)
    except Exception as e:  # noqa: BLE001
        print(f"[trends] Google Trends alınamadı: {e}")
        return []
    ns = {"ht": "https://trends.google.com/trending/rss"}
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        traffic = (item.findtext("ht:approx_traffic", namespaces=ns) or "").strip()
        news = [n_.findtext("ht:news_item_title", namespaces=ns) for n_ in item.findall("ht:news_item", ns)][:2]
        if title:
            out.append({"source": "google_trends", "title": title, "traffic": traffic, "news": news})
    return out[:n]


def collect() -> dict:
    result: dict[str, list] = {}
    sources = [("youtube_most_popular", youtube_most_popular)]
    if not config.SAVE_QUOTA:  # search.list çağrısı 100 kota birimi harcar
        sources.append(("youtube_rising", youtube_rising))
    sources.append(("google_trends", google_trends))
    for name, fn in sources:
        try:
            result[name] = fn()
        except Exception as e:  # noqa: BLE001
            print(f"[trends] {name} başarısız: {e}")
            result[name] = []
    total = sum(len(v) for v in result.values())
    if total == 0:
        raise RuntimeError("Hiç trend verisi alınamadı (YOUTUBE_API_KEY'i kontrol et).")
    return result
