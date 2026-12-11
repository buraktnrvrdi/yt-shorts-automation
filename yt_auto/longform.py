"""Uzun video modu (python main.py --long): 6-9 dakikalık, yatay 16:9, bölümlü anlatım.

Akış: trend -> konu + uzun senaryo (Claude, web ile doğrulamalı) -> seslendirme -> yatay stok görüntü
      -> 1920x1080 render + altyazı + müzik -> küçük resim -> YouTube'a yükleme (bölüm zaman damgalarıyla).
Kanalın CHANNEL_STYLE ayarından bağımsız, her zaman stok görüntülü anlatım üretir."""
from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

from . import config, history, render, script_gen, trends, upload, visuals, voice
from .voice import Narration

TOOL = {
    "name": "submit_long_video",
    "description": "Uzun videonun tüm içeriğini teslim et.",
    "input_schema": {
        "type": "object",
        "required": ["topic", "why_now", "hook", "title", "thumb_text", "description", "tags", "scenes"],
        "properties": {
            "topic": {"type": "string", "description": "Kısa konu adı (tekrar kontrolü için)."},
            "why_now": {"type": "string", "description": "Konunun neden ilgi çekeceği (1 cümle)."},
            "hook": {"type": "string", "description": "Videonun ilk cümlesi (en fazla 14 kelime). scenes[0].narration bununla BAŞLAMALI."},
            "title": {"type": "string", "description": "Merak uyandıran Türkçe başlık, en fazla 70 karakter, vaadini videoda karşılamalı."},
            "thumb_text": {"type": "string", "description": "Küçük resim yazısı: en fazla 4 kelime, kısa ve vurucu (örn: 'BUNU BİLMİYORDUN')."},
            "description": {
                "type": "string",
                "description": "Türkçe açıklama: videonun neyi anlattığını 3-4 cümleyle özetle, boş satır, 3-5 hashtag. #Shorts yazma. Bölüm zaman damgalarını YAZMA, sistem ekler.",
            },
            "tags": {"type": "array", "items": {"type": "string"}, "description": "10-15 etiket."},
            "scenes": {
                "type": "array",
                "minItems": 40,
                "maxItems": 110,
                "items": {
                    "type": "object",
                    "required": ["narration", "stock_query_en"],
                    "properties": {
                        "narration": {"type": "string", "description": "Bu sahnenin Türkçe seslendirmesi: 1-2 kısa cümle (10-26 kelime). Emoji, hashtag, parantez, kısaltma yok."},
                        "stock_query_en": {"type": "string", "description": "Yatay stok video için 2-4 kelimelik İNGİLİZCE somut arama (örn: 'ocean waves'). Soyut kavram yazma."},
                        "chapter": {"type": "string", "description": "SADECE bir bölümün ilk sahnesinde: kısa Türkçe bölüm başlığı (2-5 kelime). Diğer sahnelerde boş bırak. En az 4 bölüm."},
                    },
                },
            },
        },
    },
}

SYSTEM = f"""Sen Türkçe bir YouTube kanalı için içerik editörü ve senaristsin.
Kanal nişi: {config.CHANNEL_NICHE}.

GÖREV: Verilen trend verilerinden TEK bir konu seç ve yaklaşık {config.LONG_TARGET_WORDS} kelimelik (7-8 dakika), yüzsüz,
seslendirmeli, bölümlere ayrılmış bir YATAY açıklayıcı video senaryosu yaz.

KONU SEÇİMİ
- Trend verisi sadece İLHAM kaynağıdır; başka videoların içeriğini/yapısını kopyalama, özgün bir bakış kur.
- 7-8 dakika boyunca ilgiyi tutacak derinlikte, 'neden/nasıl' sorusu soran, farklı yönleri olan bir konu seç.
- ŞUNLARDAN KAÇIN: siyaset, din, ölüm/kaza/felaket, şiddet, tıbbi/yatırım tavsiyesi, gerçek kişiler hakkında iddia/dedikodu, doğrulanamayan haberler, bahis/kumar.
- Daha önce işlenen konuları tekrar etme.

DOĞRULUK (EN ÖNEMLİ KURAL)
- web_search ile konuyu GERÇEKTEN araştır; birkaç kaynakta doğrulanan bilgiyi kullan. Emin olmadığın rakam/tarih/iddiayı yazma.
- Her bölümde en az bir somut, kontrol edilebilir bilgi (rakam, örnek, mekanizma) olsun. Yüzeysel genel geçer laf kalabalığı yazma:
  izleyiciye gerçekten yeni bir şey öğreten, özgün bir anlatım kur.

YAPI
- Kanca (ilk 15 saniye): en fazla 14 kelimelik çarpıcı ilk cümle; selamlama, "bugün anlatacağım", kanal tanıtımı YASAK.
  Videonun neyi cevaplayacağını vaat et ve bu vaat sonunda karşılansın.
- 5-7 bölüm. Her bölümün ilk sahnesinde "chapter" alanına kısa başlık yaz. İlk sahnede de bir chapter olsun (ör. "Giriş").
- Merak boşlukları: bir bölümün sonunda bir sonraki bölümün cevabını merak ettir. Her 60-90 saniyede yeni bir şaşırtıcı bilgi ver.
- Orta kısımda tek bir kısa çağrı (örn: "Beğendiysen kanalı takip edebilirsin."). Sonda kısa özet, hook'a geri dönüş ve
  izleyiciye bir soru (yorum için). Aşırı abone/beğeni isteme.

BİÇİM
- Toplam yaklaşık {config.LONG_TARGET_WORDS} kelime (±15%). 45-80 sahne; her sahne 1-2 kısa cümle (10-26 kelime).
- Konuşma dili, akıcı, kısa cümleler; TTS okuyacağı için rakamları ve birimleri okunabilir yaz, emoji/parantez/kısaltma kullanma.
- Her sahne için somut, görselleştirilebilir, 2-4 kelimelik İNGİLİZCE stok arama yaz; aynı aramayı tekrarlama, çeşitli ol.

İşin bitince submit_long_video aracını çağır."""


def user_prompt(trend_data: dict, recent: list[str]) -> str:
    return (
        "BUGÜNÜN TREND VERİLERİ (JSON):\n"
        + json.dumps(trend_data, ensure_ascii=False)[:14000]
        + "\n\nSON GÜNLERDE İŞLENEN KONULAR (tekrarlama):\n"
        + (json.dumps(recent, ensure_ascii=False) if recent else "yok")
        + "\n\nKonuyu seç, iyice araştır ve submit_long_video ile teslim et."
    )


def validate(v: dict) -> dict:
    words = sum(len(s["narration"].split()) for s in v["scenes"])
    lo, hi = int(config.LONG_TARGET_WORDS * 0.6), int(config.LONG_TARGET_WORDS * 1.5)
    if words < lo or words > hi:
        raise RuntimeError(f"Uzun senaryo uzunluğu uygunsuz: {words} kelime (beklenen {lo}-{hi})")
    if len(v.get("hook", "").split()) > 18:
        raise RuntimeError("Hook çok uzun")
    if sum(1 for s in v["scenes"] if s.get("chapter")) < 3:
        raise RuntimeError("En az 3 bölüm başlığı gerekli")
    if not v["scenes"][0].get("chapter"):
        v["scenes"][0]["chapter"] = "Giriş"
    v["title"] = v["title"].strip()[:95]
    v["thumb_text"] = " ".join(v.get("thumb_text", "").split()[:5]) or v["title"][:24]
    v["description"] = v["description"].replace("#Shorts", "").replace("#shorts", "").strip()
    return v


def generate(trend_data: dict, recent: list[str], use_search: bool = True) -> dict:
    prompt = user_prompt(trend_data, recent)
    if config.LLM_BACKEND == "api":
        return script_gen._generate_api(SYSTEM, TOOL, prompt, use_search, validate, max_tokens=20000)
    return script_gen._generate_cli(SYSTEM, TOOL, prompt, use_search, validate)


# ---------------------------------------------------------------- altyazı (yatay)
def _ass_time(t: float) -> str:
    return render._ass_time(t)


def build_ass_long(words: list[tuple[str, float, float]], total: float, path: Path) -> None:
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{config.SUBTITLE_FONT},62,&H00FFFFFF&,&H000000FF,&H00000000,&H78000000,-1,0,0,0,100,100,0,0,1,5,2,2,160,160,70,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    groups: list[list] = []
    cur: list = []
    for w in words:
        chars = sum(len(x[0]) for x in cur) + len(cur)
        if cur and (len(cur) >= 8 or chars + len(w[0]) > 44):
            groups.append(cur)
            cur = []
        cur.append(w)
        if w[0][-1:] in ".?!…" or (w[0][-1:] in ",;:" and len(cur) >= 4):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)

    lines: list[str] = []
    for gi, grp in enumerate(groups):
        toks = [t[0].replace("{", "(").replace("}", ")").replace("\\", "") for t in grp]
        text = " ".join(toks)
        if len(text) > 26 and len(toks) > 1:   # iki satıra böl (ortadaki boşluktan)
            half, acc, cut = len(text) / 2, 0, 1
            for k, t in enumerate(toks[:-1]):
                acc += len(t) + 1
                cut = k + 1
                if acc >= half:
                    break
            text = " ".join(toks[:cut]) + "\\N" + " ".join(toks[cut:])
        start = grp[0][1]
        nxt = groups[gi + 1][0][1] if gi + 1 < len(groups) else total
        stop = max(min(grp[-1][2] + 0.25, nxt), start + 0.3)
        lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(stop)},Default,,0,0,0,,{text}")
    path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- render
def _run(cmd: list[str], cwd: Path | None = None) -> None:
    subprocess.run(cmd, check=True, cwd=cwd, capture_output=True)


def render_long(narr: Narration, clips: list[Path], workdir: Path, out_path: Path) -> Path:
    scene_files: list[Path] = []
    for i, ((start, end), clip) in enumerate(zip(narr.scenes, clips)):
        dur = max(end - start, 0.8)
        sf = workdir / f"scene_{i:03d}.mp4"
        sign = 1 if i % 2 == 0 else -1
        vf = (
            "scale=w=2112:h=1188:force_original_aspect_ratio=increase,"
            f"crop=1920:1080:x='(iw-ow)/2+({sign}*50)*(2*t/{dur:.3f}-1)':y='(ih-oh)/2',"
            f"fps={config.FPS},format=yuv420p"
        )
        _run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(clip), "-t", f"{dur:.3f}",
              "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", str(sf)])
        scene_files.append(sf)
    concat_v = workdir / "concat_v.txt"
    concat_v.write_text("".join(f"file '{p.name}'\n" for p in scene_files), encoding="utf-8")
    raw = workdir / "video_raw.mp4"
    _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", concat_v.name, "-c", "copy", raw.name], cwd=workdir)
    return render.finalize(narr, raw, workdir, out_path, build_subs=build_ass_long)


# ---------------------------------------------------------------- küçük resim + bölümler
def make_thumbnail(clip: Path, text: str, workdir: Path) -> Path:
    words = [render._tr_upper(w) for w in text.split()]
    if len(words) > 2:
        half = (len(words) + 1) // 2
        text_ass = " ".join(words[:half]) + "\\N" + " ".join(words[half:])
    else:
        text_ass = " ".join(words)
    ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{config.SUBTITLE_FONT},118,&H0000E5FF&,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,11,0,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:05.00,Default,,0,0,0,,{text_ass}
"""
    (workdir / "thumb.ass").write_text(ass, encoding="utf-8")
    out = workdir / "thumb.jpg"
    _run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1.5", "-i", str(clip), "-frames:v", "1",
          "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,eq=brightness=-0.12:saturation=1.3,ass=thumb.ass",
          "-q:v", "2", out.name], cwd=workdir)
    return out


def _fmt(t: float) -> str:
    t = int(t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def chapters_text(scenes: list[dict], ranges: list[tuple[float, float]]) -> str:
    """YouTube bölümleri: ilk kayıt 0:00 olmalı, en az 3 bölüm, her biri en az 10 sn."""
    items: list[tuple[float, str]] = []
    for sc, (start, _) in zip(scenes, ranges):
        ch = (sc.get("chapter") or "").strip()
        if not ch:
            continue
        if not items:
            items.append((0.0, ch))
        elif start - items[-1][0] >= 12:
            items.append((start, ch))
    if len(items) < 3:
        return ""
    return "Bölümler:\n" + "\n".join(f"{_fmt(t)} {name}" for t, name in items)


# ---------------------------------------------------------------- ana akış
def run(no_upload: bool = False, no_search: bool = False) -> int:
    config.TTS_RATE = config.LONG_TTS_RATE
    config.TTS_PROVIDER = config.LONG_TTS_PROVIDER
    workdir = config.OUTPUT_DIR / (dt.datetime.now().strftime("%Y-%m-%d_%H%M") + "_long")
    workdir.mkdir(parents=True, exist_ok=True)

    print("1/7 Trendler toplanıyor...")
    data = trends.collect()

    print("2/7 Konu seçiliyor, uzun senaryo yazılıyor (birkaç dakika sürebilir)...")
    plan = generate(data, history.recent_topics(), use_search=not no_search)
    (workdir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"   Konu: {plan['topic']}\n   Başlık: {plan['title']}\n   Sahne: {len(plan['scenes'])}")

    print("3/7 Seslendirme...")
    narr = voice.synthesize(plan["scenes"], workdir)
    print(f"   Süre: {narr.duration / 60:.1f} dk")

    print("4/7 Yatay stok görüntüler indiriliyor...")
    clips = visuals.fetch_clips(plan["scenes"], workdir, landscape=True)

    print("5/7 Video render (1920x1080)...")
    video = render_long(narr, clips, workdir, workdir / "video.mp4")

    print("6/7 Küçük resim...")
    thumb = None
    try:
        thumb = make_thumbnail(clips[0], plan["thumb_text"], workdir)
    except Exception as e:  # noqa: BLE001
        print(f"[thumb] oluşturulamadı: {e}")

    desc = plan["description"].strip()
    chapters = chapters_text(plan["scenes"], narr.scenes)
    if chapters:
        desc = desc + "\n\n" + chapters
    (workdir / "description.txt").write_text(desc, encoding="utf-8")

    video_id = None
    if no_upload:
        print(f"7/7 Yükleme atlandı. Video: {video}")
    else:
        print("7/7 YouTube'a yükleniyor...")
        video_id = upload.upload(video, plan["title"], desc, plan["tags"])
        print(f"   Yayında: https://youtu.be/{video_id}")
        if thumb:
            try:
                upload.set_thumbnail(video_id, thumb)
                print("   Küçük resim ayarlandı.")
            except Exception as e:  # noqa: BLE001
                print(f"[thumb] yüklenemedi (kanal doğrulaması gerekebilir): {e}")

    history.add(plan["topic"], plan["title"], video_id)
    return 0
