"""Neon çöp adam stili için senaryo + sahne görseli tarifi (Claude)."""
from __future__ import annotations

import json

from . import config
from .neon import ELEMENTS, POSES

TOOL = {
    "name": "submit_video",
    "description": "Videonun tüm içeriğini teslim et.",
    "input_schema": {
        "type": "object",
        "required": ["topic", "kind", "hook", "title", "description", "tags", "scenes"],
        "properties": {
            "topic": {"type": "string"},
            "kind": {"type": "string", "enum": ["what_if", "true_story"]},
            "hook": {"type": "string", "description": "İlk cümle (≤10 kelime)."},
            "title": {"type": "string", "description": "≤70 karakter, merak uyandıran."},
            "description": {"type": "string"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "scenes": {
                "type": "array", "minItems": 8, "maxItems": 14,
                "items": {
                    "type": "object", "required": ["narration", "visual"],
                    "properties": {
                        "narration": {"type": "string", "description": "Tek kısa cümle, 5-13 kelime."},
                        "visual": {
                            "type": "object",
                            "properties": {
                                "figure": {"type": "object", "properties": {
                                    "pose": {"type": "string", "enum": sorted(POSES)},
                                    "side": {"type": "string", "enum": ["left", "right", "center", "hidden"]}}},
                                "elements": {"type": "array", "maxItems": 3, "items": {"type": "object", "required": ["type"],
                                    "properties": {"type": {"type": "string", "enum": sorted(ELEMENTS)}}}},
                                "camera": {"type": "string", "enum": ["push_in", "pull_out", "static", "drift"]},
                            },
                        },
                    },
                },
            },
        },
    },
}

_MODE = {
    "what_if": "Sadece 'Ne olurdu?' (bilim/hayal: 'Dünya dönmeyi bırakırsa ne olur?') konuları.",
    "true_story": "Sadece gerçek olay / skandal / belgesel hikâyesi konuları.",
    "mix": "Konu türü karışık: bugün 'what_if' (bilim/hayal) veya 'true_story' (gerçek olay) — son işlenenlerden farklı olanı seç.",
}

SYSTEM = f"""Sen Türkçe YouTube Shorts için neon çöp adam animasyonlu anlatım videoları yazan kıdemli bir yazar ve yönetmensin.
Kanal: {config.CHANNEL_NICHE}. {_MODE.get(config.NEON_MODE, _MODE['mix'])}

KONU: Trend verisinden ilham al ama kanal tarzına uyan, merak uyandıran, anlatması görsel olan bir konu seç.
Yasak: siyaset, din, felaket/ölüm detayları, tıbbi/yatırım tavsiyesi, kumar, kanıtlanmamış iddialar.
Gerçek olay (true_story) ise: yalnızca iyi belgelenmiş, kamuya mal olmuş olayları anlat; WebSearch ile rakam ve tarihleri doğrula;
gerçek kişileri suçlama/iftira yok, "iddia edildi/mahkeme kararına göre" gibi temkinli dil kullan; şüphede kalırsan başka konu seç.
what_if ise: bilimsel olarak doğru ve etkileyici, rakamlı anlat (WebSearch ile doğrula).

KANCA: İlk cümle ≤10 kelime, selamlama yok, şok edici bir rakam/soru ile başla; cevabı en sonda ver; son cümle başa döndürsün ve kısa bir "takip et" çağrısı içersin.
Toplam 85-120 kelime. Her sahne TEK kısa cümle (5-13 kelime), emoji/hashtag/parantez yok, sayıları okunacağı gibi yaz.

GÖRSEL (her sahne için 'visual'): ekran 1080x1920; çöp adam solda/sağda/ortada durur, öğeler yanında/üstünde çıkar.
- figure.pose: {", ".join(sorted(POSES))} (duyguya uygun seç: şaşırma→surprised, anlatma→point, düşünme→think, üzüntü→sad, başarı→celebrate)
- figure.side: left/right/center/hidden. Öğe varken center kullanma; geniş öğede (crowd/graph/bars) hidden olabilir.
- elements (en fazla 3, sahne başına 1-2 ideal), alanlar:
  text{{text(≤20 harf,BÜYÜK),sub?,color?}}, counter{{from,to,label,color?}}, planet{{name:earth|moon|sun|mars|jupiter,size:s|m|l,label?}},
  beam{{label?,color?}}, bars{{items:[{{label(≤10 harf),value}}] (2-4)}}, crowd{{count 4-160,label?}}, stack{{layers 2-60,label?}},
  arrow{{direction:up|down|left|right}}, question{{}}, graph{{trend:up|down|crash|wave,label?}}, coin{{symbol?}}
  color: cyan|yellow|red|green|white|orange|purple|blue
- Her sahnenin görseli o cümleyi anlatmalı (rakam söyleniyorsa counter/text ile göster). Ardışık sahnelerde aynı yerleşimi tekrarlama.
- camera: push_in (varsayılan), pull_out, drift, static.

Açıklama: 2-3 cümle + 3-5 hashtag (#Shorts dahil). Etiketler 8-12 adet, Türkçe."""


def user_prompt(trends: dict, recent: list[str]) -> str:
    return (
        "BUGÜNÜN TREND VERİLERİ (JSON, ilham için):\n" + json.dumps(trends, ensure_ascii=False)[:9000]
        + "\n\nSON İŞLENEN KONULAR (tekrarlama):\n" + (json.dumps(recent, ensure_ascii=False) if recent else "yok")
        + "\n\nKonuyu seç, gerekirse web ile doğrula ve submit_video ile teslim et."
    )


def validate(v: dict) -> dict:
    scenes = v.get("scenes") or []
    if not 6 <= len(scenes) <= 16:
        raise RuntimeError(f"Sahne sayısı uygunsuz: {len(scenes)}")
    for s in scenes:
        if not str(s.get("narration", "")).strip():
            raise RuntimeError("Boş anlatım")
        if not isinstance(s.get("visual"), dict):
            s["visual"] = {}  # render varsayılana düşer
    words = sum(len(s["narration"].split()) for s in scenes)
    if words < 60 or words > 150:
        raise RuntimeError(f"Senaryo uzunluğu uygunsuz: {words} kelime")
    if len(v.get("hook", "").split()) > 14:
        raise RuntimeError("Hook çok uzun")
    v["title"] = v["title"].strip()[:95]
    if "#shorts" not in v["description"].lower():
        v["description"] += "\n\n#Shorts"
    return v
