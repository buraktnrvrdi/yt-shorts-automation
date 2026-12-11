"""Pexels ve/veya Pixabay'dan stok video indirir (ücretsiz API). Bulunamazsa düz renk yedek klip üretir."""
from __future__ import annotations

import subprocess
from pathlib import Path

import requests

from . import config

FALLBACK_COLORS = ["0x1b2a49", "0x3a1c71", "0x0f4c5c", "0x5f0f40", "0x1d3557"]


def _search_pexels(query: str, used: set[str], landscape: bool = False) -> tuple[str, str] | None:
    if not config.PEXELS_API_KEY:
        return None
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": config.PEXELS_API_KEY},
        params={"query": query, "orientation": "landscape" if landscape else "portrait", "size": "medium", "per_page": 15},
        timeout=30,
    )
    r.raise_for_status()
    for vid in r.json().get("videos", []):
        key = f"pexels:{vid['id']}"
        if key in used or vid.get("duration", 0) < 4:
            continue
        if landscape:
            files = [f for f in vid.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width", 0) > f.get("height", 0)]
        else:
            files = [f for f in vid.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("height", 0) >= f.get("width", 0)]
        if not files:
            continue
        files.sort(key=lambda f: abs((f.get("width") or 0) - (1920 if landscape else 1080)))  # hedef genişliğe en yakın
        return key, files[0]["link"]
    return None


def _search_pixabay(query: str, used: set[str], landscape: bool = False) -> tuple[str, str] | None:
    """Pixabay videoları genelde yataydır; render aşaması ortadan dikey kırpar."""
    if not config.PIXABAY_API_KEY:
        return None
    r = requests.get(
        "https://pixabay.com/api/videos/",
        params={"key": config.PIXABAY_API_KEY, "q": query, "video_type": "film", "per_page": 20, "safesearch": "true"},
        timeout=30,
    )
    r.raise_for_status()
    for hit in r.json().get("hits", []):
        key = f"pixabay:{hit['id']}"
        if key in used or hit.get("duration", 0) < 4:
            continue
        variants = [v for v in hit.get("videos", {}).values() if v.get("url") and v.get("height", 0) >= 720]
        if not variants:
            continue
        variants.sort(key=lambda v: abs((v.get("height") or 0) - 1080))  # ~1080p'ye en yakın
        return key, variants[0]["url"]
    return None


def _search(query: str, used: set[str], landscape: bool = False) -> tuple[str, str] | None:
    for fn in (_search_pexels, _search_pixabay):
        hit = fn(query, used, landscape)
        if hit:
            return hit
    return None


def _download(url: str, dest: Path) -> None:
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)


def _fallback_clip(dest: Path, idx: int, seconds: float = 8.0, landscape: bool = False) -> None:
    size = "1920x1080" if landscape else f"{config.WIDTH}x{config.HEIGHT}"
    color = FALLBACK_COLORS[idx % len(FALLBACK_COLORS)]
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
         f"color=c={color}:s={size}:d={seconds}:r={config.FPS}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dest)],
        check=True,
    )


def fetch_clips(scenes: list[dict], workdir: Path, landscape: bool = False) -> list[Path]:
    used: set[str] = set()
    clips: list[Path] = []
    for i, sc in enumerate(scenes):
        dest = workdir / f"clip_{i:02d}.mp4"
        hit = None
        # önce asıl arama, olmazsa ilk iki kelime ile geniş arama
        q = sc["stock_query_en"]
        for query in (q, " ".join(q.split()[:2])):
            try:
                hit = _search(query, used, landscape)
            except Exception as e:  # noqa: BLE001
                print(f"[visuals] Pexels hatası ({query}): {e}")
            if hit:
                break
        if hit:
            used.add(hit[0])
            try:
                _download(hit[1], dest)
            except Exception as e:  # noqa: BLE001
                print(f"[visuals] indirme hatası: {e}")
                hit = None
        if not hit:
            print(f"[visuals] sahne {i}: yedek arka plan kullanılıyor")
            _fallback_clip(dest, i, landscape=landscape)
        clips.append(dest)
    return clips
