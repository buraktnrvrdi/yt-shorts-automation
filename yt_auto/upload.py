"""YouTube Data API v3 ile video yükleme (resumable)."""
from __future__ import annotations

from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from . import config

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _service():
    creds = Credentials(
        token=None,
        refresh_token=config.YT_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=config.YT_CLIENT_ID,
        client_secret=config.YT_CLIENT_SECRET,
        scopes=SCOPES,
    )
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(video: Path, title: str, description: str, tags: list[str]) -> str:
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:15],
            "categoryId": config.CATEGORY_ID,
            "defaultLanguage": config.LANGUAGE,
            "defaultAudioLanguage": config.LANGUAGE,
        },
        "status": {
            "privacyStatus": config.PRIVACY,
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": config.SYNTHETIC_MEDIA,
        },
    }
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = _service().videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"[upload] %{int(status.progress() * 100)}")
    return resp["id"]


def set_thumbnail(video_id: str, image: Path) -> None:
    """Özel küçük resim (kanalın telefonla doğrulanmış olması gerekir; olmazsa hata verir)."""
    media = MediaFileUpload(str(image), mimetype="image/jpeg")
    _service().thumbnails().set(videoId=video_id, media_body=media).execute()
