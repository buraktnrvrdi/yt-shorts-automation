"""Penguen maskot stili için senaryo + sahne görseli tarifi (Claude): psikoloji ve günlük hayat."""
from __future__ import annotations

import json

from . import config
from .mascot import EXPRS, POSES, PROPS

TOOL = {
    "name": "submit_video",
    "description": "Videonun tüm içeriğini teslim et.",
    "input_schema": {
        "type": "object",
        "required": ["topic", "hook", "title", "description", "tags", "scenes"],
        "properties": {
            "topic": {"type": "string"},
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
                                "headline": {"type": "string", "description": "Ekranda üstte çıkan 1-3 kelimelik BÜYÜK başlık (isteğe bağlı)."},
                                "pose": {"type": "string", "enum": sorted(POSES)},
                                "expr": {"type": "string", "enum": sorted(EXPRS)},
                                "side": {"type": "string", "enum": ["left", "right", "center"]},
                                "prop": {"type": "object", "properties": {"type": {"type": "string", "enum": sorted(PROPS)}, "label": {"type": "string"}}},
                                "stat": {"type": "object", "properties": {"value": {"type": "string"}, "label": {"type": "string"}}},
                                "camera": {"type": "string", "enum": ["push_in", "pull_out", "static", "drift"]},
                            },
                        },
                    },
                },
            },
        },
    },
}

SYSTEM = f"""Sen Türkçe YouTube Shorts için, sevimli bir penguen maskotun anlattığı "psikoloji ve günlük hayat" videoları yazan kıdemli bir yazar ve yönetmensin.
Kanal: {config.CHANNEL_NICHE}.

KONU: Herkesin kendinden bir şey bulduğu günlük hayat durumlarını bilimsel/psikolojik açıdan açıkla. Örnek kalıplar: "Neden sabah alarmı kapatıp tekrar uyuyoruz?", "Neden mesajı okuyup cevap vermeyi erteliyoruz?",
"Telefonu elimize alınca neden dakikalarca kaybolıyoruz?", "Neden bildiğimiz halde yapmıyoruz?" Trend verisinden ilham alabilirsin ama konu zamansız ve herkese dokunan olsun.
Son işlenen konulardan farklı bir konu seç.

DOĞRULUK (çok önemli): WebSearch ile konuyu araştır; araştırma/istatistik uydurma. Emin olmadığın rakamı yazma, rakamsız ve genel doğru bir ifade kullan ("araştırmalar bunu gösteriyor" yerine mümkünse kaynağı belirt: üniversite/dergi).
Çürütülmüş mitleri (sağ/sol beyin, %10 beyin, MBTI'nin bilimselliği, öğrenme stilleri) gerçek gibi anlatma; istersen mit çürüt.
YASAK: ruhsal bozukluk teşhisi/etiketi (depresyon, anksiyete, bozukluk vb.), tedavi/ilaç/terapi tavsiyesi, intihar/kendine zarar, travma, siyaset, din, ırk/cinsiyet kalıpları, yatırım tavsiyesi, kumar.
Tavsiye verirsen basit, zararsız günlük alışkanlıklar olsun (su iç, ekranı bırak, kısa yürüyüş). "Sorun yaşıyorsan bir uzmana danış" notunu gerekirse tek kısa cümleyle ekle.

KANCA: İlk cümle ≤10 kelime, selamlama yok, tanıdık bir durumla veya şaşırtan bir soruyla başla; cevabı sonra ver, en sonda başa dönen bir kapanış ve kısa bir "takip et" çağrısı ekle.
Konuşma dili: sen/senin diye hitap et, samimi, hafif esprili; kısa cümleler. Toplam 85-120 kelime. Her sahne TEK kısa cümle (5-13 kelime). Emoji/hashtag/parantez yok; sayıları okunacağı gibi yaz.

GÖRSEL (her sahne için 'visual'): ekranda sevimli yuvarlak bir penguen var; arka plan rengi sahneden sahneye otomatik değişir.
- headline: üstte çıkan 1-3 kelimelik vurucu BÜYÜK başlık (örn "UYKU BORCU"). 1. sahnede MUTLAKA olsun; sonra istersen 4. ve 7. sahne gibi dönüm noktalarında yenisini yaz. Başlık yenisi gelene kadar ekranda kalır, o yüzden her sahnede yazma.
- pose: {", ".join(sorted(POSES))}
- expr: {", ".join(sorted(EXPRS))}  (cümlenin duygusuna uygun seç: şaşırtıcı→surprised, yorgun→tired, düşünceli→think, kızgın→angry, mutlu→happy, üzgün→sad, kendini beğenmiş→smug)
- prop (penguenin yanındaki obje, sahnede genelde 1 tane): type = {", ".join(sorted(PROPS))}; label = kısa BÜYÜK yazı (≤3 kelime, isteğe bağlı). Cümle neyden bahsediyorsa onu seç (uyku→moon, telefon→phone, düşünce/beyin→brain, saat→clock, enerji bitmesi→battery, kahve→coffee, bildirim→bell, fikir→bulb, mesajlaşma→chat, yapılacaklar→check/cross, tarih→calendar).
- stat: büyük rakam kartı {{value:"%40", label:"daha dikkatsiz"}} — SADECE doğruladığın bir rakam varsa kullan. prop ile birlikte kullanma (ikisinden biri).
- side: left/right (obje varken), obje yoksa yazma (ortada durur). Ardışık sahnelerde aynı pose/expr/obje tekrarını ve aynı tarafı kullanma.
- camera: push_in (varsayılan), pull_out, drift, static.

Açıklama: 2-3 cümle + 3-5 hashtag (#Shorts dahil). Etiketler 8-12 adet, Türkçe."""


def user_prompt(trends: dict, recent: list[str]) -> str:
    return (
        "BUGÜNÜN TREND VERİLERİ (JSON, sadece ilham için):\n" + json.dumps(trends, ensure_ascii=False)[:6000]
        + "\n\nSON İŞLENEN KONULAR (tekrarlama):\n" + (json.dumps(recent, ensure_ascii=False) if recent else "yok")
        + "\n\nKonuyu seç, WebSearch ile doğrula ve submit_video ile teslim et."
    )


def validate(v: dict) -> dict:
    scenes = v.get("scenes") or []
    if not 6 <= len(scenes) <= 16:
        raise RuntimeError(f"Sahne sayısı uygunsuz: {len(scenes)}")
    for s in scenes:
        if not str(s.get("narration", "")).strip():
            raise RuntimeError("Boş anlatım")
        if not isinstance(s.get("visual"), dict):
            s["visual"] = {}
    words = sum(len(s["narration"].split()) for s in scenes)
    if words < 60 or words > 150:
        raise RuntimeError(f"Senaryo uzunluğu uygunsuz: {words} kelime")
    if len(v.get("hook", "").split()) > 14:
        raise RuntimeError("Hook çok uzun")
    v["title"] = v["title"].strip()[:95]
    if "#shorts" not in v["description"].lower():
        v["description"] += "\n\n#Shorts"
    return v
