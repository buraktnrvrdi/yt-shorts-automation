"""Claude ile: trend verisinden konu seç + web araması ile doğrula + Shorts senaryosu/başlık/açıklama yaz."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess

from . import config

SUBMIT_TOOL = {
    "name": "submit_video",
    "description": "Günün videosunun tüm içeriğini teslim et.",
    "input_schema": {
        "type": "object",
        "required": ["topic", "why_now", "hook", "title", "description", "tags", "scenes"],
        "properties": {
            "topic": {"type": "string", "description": "Kısa konu adı (tekrar kontrolü için)."},
            "why_now": {"type": "string", "description": "Bu konunun neden şimdi ilgi çekeceği (1 cümle)."},
            "hook": {"type": "string", "description": "Videonun ilk cümlesi (en fazla 10 kelime). scenes[0].narration bununla BAŞLAMALI."},
            "title": {"type": "string", "description": "Merak uyandıran Türkçe başlık, en fazla 70 karakter."},
            "description": {
                "type": "string",
                "description": "Türkçe YouTube açıklaması: 2-3 cümle özet, boş satır, 3-5 hashtag (#Shorts dahil).",
            },
            "tags": {"type": "array", "items": {"type": "string"}, "description": "8-12 etiket."},
            "scenes": {
                "type": "array",
                "minItems": 8,
                "maxItems": 13,
                "items": {
                    "type": "object",
                    "required": ["narration", "stock_query_en"],
                    "properties": {
                        "narration": {"type": "string", "description": "Bu sahnede seslendirilecek TEK kısa Türkçe cümle (6-13 kelime). Emoji, hashtag, parantez, kısaltma yok."},
                        "stock_query_en": {
                            "type": "string",
                            "description": "Pexels'te dikey stok video bulmak için 2-4 kelimelik İNGİLİZCE somut arama (örn: 'ocean waves', 'city night traffic'). Soyut kavram yazma.",
                        },
                    },
                },
            },
        },
    },
}

SYSTEM = f"""Sen Türkçe YouTube Shorts kanalı için içerik editörü ve senaristsin.
Kanal nişi: {config.CHANNEL_NICHE}.

GÖREV: Verilen trend verilerinden bugün için TEK bir konu seç ve 40-45 saniyelik, yüzsüz (kişi görünmeyen),
seslendirmeli bir Shorts senaryosu yaz.

KONU SEÇİMİ
- Trend verisi sadece İLHAM kaynağıdır. Başka bir videonun içeriğini, cümlelerini veya yapısını kopyalama; özgün bir bakış açısı kur.
- Hem şu an ilgi gören hem de 'neden/nasıl' sorusuna cevap veren, 40 saniyede anlatılabilir konuları tercih et.
- ŞUNLARDAN KAÇIN: siyaset, parti/siyasetçi, din, ölüm/kaza/felaket haberleri, şiddet, tıbbi/yatırım tavsiyesi,
  gerçek kişiler hakkında iddia/dedikodu, doğrulanamayan haberler, bahis/kumar. Güvenli alternatif bul.
- Daha önce işlenen konuları tekrar etme.

DOĞRULUK
- web_search aracıyla konuyu kısaca araştır. Sadece birden fazla kaynakta doğrulanan bilgileri kullan.
- Emin olmadığın rakam/iddiayı yazma. Abartı ve clickbait yalan yok; başlık merak uyandırsın ama vaadini videoda karşılasın.

KANCA (İLK 3 SANİYE HAYAT MEMAT MESELESİ)
- İlk cümle (hook) en fazla 10 kelime. Selamlama, giriş, "bugün size anlatacağım", kanal tanıtımı YASAK.
- Şu kalıplardan birini kullan: şaşırtıcı bir iddia ("X aslında Y değil."), yanlış bilinen bir şey, merak boşluğu ("Bunu yapınca ne olduğunu kimse bilmiyor."), net bir rakam/karşıtlık veya doğrudan izleyiciye sorulan keskin soru.
- Kanca bir vaat versin ve bu vaat videonun SONUNDA karşılansın (merak boşluğu). Ama yalan/abartı vaat etme.
- Hook'un hemen ardından cevabı geciktirip merakı sürdür; her 2-3 cümlede yeni bir bilgi/şaşırtıcı detay ver, tekrar yapma.
- Son cümle, hook'a geri bağlansın ve tekrar izlemeyi teşvik etsin (döngü), ardından en fazla 1 kısa çağrı (ör. "Sence hangisi doğru? Yorumlara yaz.").

SENARYO FORMATI
- Toplam anlatım yaklaşık {config.TARGET_WORDS} kelime (±15). 8-13 sahne; her sahne TEK kısa cümle (6-13 kelime) → görüntü her 2-4 saniyede değişir.
- Konuşma dili, kısa ve vurucu cümleler; yazı dili, resmi ifade ve uzun bileşik cümle yok. Seslendirme (TTS) tarafından okunacağı için rakamlar ve birimleri okunabilir yaz, kısaltma/emoji/parantez kullanma.
- Her sahne için somut, görselleştirilebilir, 2-4 kelimelik İNGİLİZCE stok arama yaz. İlk sahnede en çarpıcı/dinamik görüntüyü seç.

İşin bitince submit_video aracını çağır."""


def _user_prompt(trends: dict, recent: list[str]) -> str:
    return (
        "BUGÜNÜN TREND VERİLERİ (JSON):\n"
        + json.dumps(trends, ensure_ascii=False)[:14000]
        + "\n\nSON GÜNLERDE İŞLENEN KONULAR (tekrarlama):\n"
        + (json.dumps(recent, ensure_ascii=False) if recent else "yok")
        + "\n\nKonuyu seç, kısaca doğrula ve submit_video ile teslim et."
    )


def generate(trends: dict, recent_topics: list[str], use_search: bool = True, style: str | None = None) -> dict:
    """style: 'stock' (stok görüntülü Shorts), 'neon' (neon çöp adam) veya 'mascot' (penguen maskot)."""
    style = style or config.CHANNEL_STYLE
    if style in ("neon", "mascot"):
        if style == "neon":
            from . import script_neon as mod
        else:
            from . import script_mascot as mod

        system, tool = mod.SYSTEM, mod.TOOL
        prompt = mod.user_prompt(trends, recent_topics)
        validate = mod.validate
    else:
        system, tool, prompt, validate = SYSTEM, SUBMIT_TOOL, _user_prompt(trends, recent_topics), _validate
    if config.LLM_BACKEND == "api":
        return _generate_api(system, tool, prompt, use_search, validate)
    return _generate_cli(system, tool, prompt, use_search, validate)


def _generate_api(system: str, tool: dict, prompt: str, use_search: bool, validate, max_tokens: int = 6000) -> dict:
    import anthropic  # sadece api backend'inde gerekir

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    tools: list[dict] = [tool]
    if use_search:
        tools.insert(0, {"type": "web_search_20250305", "name": "web_search", "max_uses": 4})

    messages: list[dict] = [{"role": "user", "content": prompt}]
    for _ in range(4):
        resp = client.messages.create(
            model=config.CLAUDE_MODEL or "claude-sonnet-5-5",
            max_tokens=max_tokens,
            system=system,
            tools=tools,
            messages=messages,
        )
        for block in resp.content:
            if block.type == "tool_use" and block.name == tool["name"]:
                return validate(block.input)
        messages.append({"role": "assistant", "content": resp.content})
        messages.append({"role": "user", "content": f"Şimdi {tool['name']} aracıyla içeriği teslim et."})
    raise RuntimeError("Claude senaryo teslim etmedi.")


def _extract_json(text: str) -> dict:
    """Yanıttan JSON nesnesini çıkarır (```json çitleri veya çevresindeki metin olsa da)."""
    text = re.sub(r"```(?:json)?", "", text)
    i, j = text.find("{"), text.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("Yanıtta JSON bulunamadı")
    return json.loads(text[i : j + 1])


def _generate_cli(system: str, tool: dict, prompt: str, use_search: bool, validate) -> dict:
    """Abonelikle giriş yapılmış Claude Code'u başsız modda (claude -p) çağırır."""
    exe = shutil.which(config.CLAUDE_CLI)
    if not exe:
        raise RuntimeError("'claude' komutu bulunamadı. Claude Code'u kur ve bir kere 'claude' ile giriş yap.")
    schema = json.dumps(tool["input_schema"], ensure_ascii=False, indent=2)
    full_prompt = (
        prompt
        + "\n\nÇIKTI KURALI: Araştırmayı bitirince SADECE tek bir JSON nesnesi yaz (açıklama, markdown, kod çiti yok). "
        + "JSON şu şemaya uymalı:\n"
        + schema
    )
    cmd = [exe, "-p", "--output-format", "json", "--system-prompt", system]
    if use_search:
        cmd += ["--allowedTools", "WebSearch", "WebFetch"]
    if config.CLAUDE_MODEL:
        cmd += ["--model", config.CLAUDE_MODEL]

    # API anahtarı ortamda varsa CLI abonelik yerine API'yi (ücretli) kullanır; bilerek kaldırıyoruz.
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    cwd = str(config.ROOT / "output") if (config.ROOT / "output").exists() else None
    last_err: Exception | None = None
    for attempt in range(2):
        proc = subprocess.run(
            cmd, input=full_prompt, capture_output=True, text=True, encoding="utf-8",
            env=env, timeout=900, cwd=cwd,
        )
        if proc.returncode != 0:
            last_err = RuntimeError(f"claude -p hata kodu {proc.returncode}: {proc.stderr.strip()[:500]}")
            continue
        try:
            outer = json.loads(proc.stdout)
            if outer.get("is_error"):
                raise RuntimeError(f"claude hata döndürdü: {str(outer.get('result'))[:300]}")
            return validate(_extract_json(outer.get("result", "")))
        except Exception as e:  # noqa: BLE001
            last_err = e
            print(f"[script_gen] deneme {attempt + 1} başarısız: {e}")
    raise RuntimeError(f"Senaryo üretilemedi: {last_err}")


def _validate(v: dict) -> dict:
    words = sum(len(s["narration"].split()) for s in v["scenes"])
    if words < 70 or words > 150:
        raise RuntimeError(f"Senaryo uzunluğu uygunsuz: {words} kelime")
    if len(v.get("hook", "").split()) > 14:
        raise RuntimeError("Hook çok uzun")
    v["title"] = v["title"].strip()[:95]
    if "#shorts" not in v["description"].lower():
        v["description"] += "\n\n#Shorts"
    return v
