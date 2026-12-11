"""Edge TTS (ücretsiz) ile TEK PARÇA seslendirme (daha akıcı tonlama) + kelime zamanlamaları.

Tüm senaryo tek seferde okutulur; sahne sınırları kelime zamanlarından hesaplanır, böylece
görsel kesmeler konuşmayla senkron olur ve altyazı kelime kelime vurgulanabilir."""
from __future__ import annotations

import asyncio
import base64
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import edge_tts
import requests

from . import config

CUT_LEAD = 0.08  # görsel kesme, yeni sahnenin ilk kelimesinden bu kadar önce olur
TAIL = 0.35      # video sondaki sessiz pay


@dataclass
class Narration:
    path: Path
    duration: float                                   # ses süresi (sn)
    words: list[tuple[str, float, float]] = field(default_factory=list)   # (kelime, başlangıç, bitiş) genel zaman
    scenes: list[tuple[float, float]] = field(default_factory=list)       # sahne (başlangıç, bitiş)


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


async def _synth(text: str, out: Path) -> list[tuple[str, float, float]]:
    kwargs = dict(rate=config.TTS_RATE, pitch=config.TTS_PITCH)
    try:
        comm = edge_tts.Communicate(text, config.TTS_VOICE, boundary="WordBoundary", **kwargs)
    except TypeError:  # eski edge-tts sürümleri boundary parametresini bilmez
        comm = edge_tts.Communicate(text, config.TTS_VOICE, **kwargs)
    bounds: list[tuple[str, float, float]] = []
    with open(out, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 10_000_000
                bounds.append((chunk["text"], start, start + chunk["duration"] / 10_000_000))
    return bounds


def words_from_chars(chars: list[str], starts: list[float], ends: list[float]) -> list[tuple[str, float, float]]:
    """ElevenLabs karakter zamanlarını boşluklara göre kelime zamanlarına çevirir."""
    words: list[tuple[str, float, float]] = []
    cur, s0, e0 = "", 0.0, 0.0
    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append((cur, s0, e0))
                cur = ""
            continue
        if not cur:
            s0 = s
        cur += ch
        e0 = e
    if cur:
        words.append((cur, s0, e0))
    return words


def _synth_eleven(text: str, out: Path) -> list[tuple[str, float, float]]:
    if not (config.ELEVEN_API_KEY and config.ELEVEN_VOICE_ID):
        raise RuntimeError("ELEVEN_API_KEY / ELEVEN_VOICE_ID ayarlı değil")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{config.ELEVEN_VOICE_ID}/with-timestamps"
    body: dict = {
        "text": text,
        "model_id": config.ELEVEN_MODEL,
        "voice_settings": {
            "stability": config.ELEVEN_STABILITY,
            "similarity_boost": 0.8,
            "style": config.ELEVEN_STYLE,
            "use_speaker_boost": True,
            "speed": max(0.7, min(1.2, config.ELEVEN_SPEED)),
        },
    }
    if "flash" in config.ELEVEN_MODEL or "turbo" in config.ELEVEN_MODEL:
        body["language_code"] = "tr"  # sadece flash/turbo modelleri kabul eder
    last: Exception | None = None
    for attempt in range(3):
        r = requests.post(
            url, params={"output_format": "mp3_44100_128"}, json=body, timeout=180,
            headers={"xi-api-key": config.ELEVEN_API_KEY, "Content-Type": "application/json"},
        )
        if r.status_code == 200:
            data = r.json()
            out.write_bytes(base64.b64decode(data["audio_base64"]))
            al = data.get("alignment") or data.get("normalized_alignment")
            if not al:
                raise RuntimeError("ElevenLabs zaman bilgisi döndürmedi")
            return words_from_chars(al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"])
        last = RuntimeError(f"ElevenLabs HTTP {r.status_code}: {r.text[:300]}")
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(3 * (attempt + 1))
            continue
        break  # 401/402/422 gibi hatalar tekrarla düzelmez
    raise last  # type: ignore[misc]


# ---------------------------------------------------------------- metin hazırlığı (Türkçe)
_ONES = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
_TENS = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
_ABBR = {"vb": "ve benzeri", "vs": "vesaire", "km": "kilometre", "kg": "kilogram", "dk": "dakika", "sn": "saniye",
         "°c": "derece", "tl": "lira", "m²": "metrekare", "gb": "gigabayt", "mb": "megabayt", "yy": "yüzyıl"}
_NO_SPLIT = {"vb", "vs", "dr", "prof", "örn", "yy", "bkz", "sn", "dk"}


def tr_num(n: int) -> str:
    if n == 0:
        return "sıfır"

    def below_1000(x: int) -> str:
        h, r = divmod(x, 100)
        t, o = divmod(r, 10)
        parts = []
        if h:
            parts.append("yüz" if h == 1 else _ONES[h] + " yüz")
        if t:
            parts.append(_TENS[t])
        if o:
            parts.append(_ONES[o])
        return " ".join(parts)

    out = []
    for size, name in ((10**9, "milyar"), (10**6, "milyon"), (10**3, "bin")):
        q, n = divmod(n, size)
        if q:
            out.append("bin" if (name == "bin" and q == 1) else below_1000(q) + " " + name)
    if n:
        out.append(below_1000(n))
    return " ".join(out)


def _num_word(m: "re.Match[str]") -> str:
    txt = m.group(0)
    if len(txt) > 12 and "," not in txt:
        return txt
    if "," in txt:
        a, b = txt.split(",", 1)
        return f"{tr_num(int(a))} virgül {' '.join(tr_num(int(c)) for c in b)}"
    return tr_num(int(txt))


def speak(tok: str) -> str:
    """Altyazıda görünen kelimeyi TTS'in düzgün okuyacağı biçime çevirir (sayı, yüzde, kısaltma)."""
    m = re.fullmatch(r"([\"'“‘(\[]*)(.*?)([\"'”’)\].,;:!?…]*)", tok)
    pre, core, suf = (m.group(1), m.group(2), m.group(3)) if m else ("", tok, "")
    low = core.lower()
    if low in _ABBR:
        return pre + _ABBR[low] + suf.replace(".", "")
    s = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", core)                      # 1.000 -> 1000
    s = re.sub(r"%\s*(\d+(?:,\d+)?)", lambda x: "yüzde " + _num_word(re.match(r".+", x.group(1))), s)
    s = re.sub(r"(\d+(?:,\d+)?)\s*%", lambda x: "yüzde " + _num_word(re.match(r".+", x.group(1))), s)
    s = re.sub(r"(\d+)\s*[-–]\s*(\d+)", r"\1 ile \2", s)
    s = re.sub(r"\d+(?:,\d+)?", _num_word, s)
    return pre + s + suf


def sentence_groups(tokens: list[str]) -> list[list[int]]:
    """Token indekslerini cümlelere böler (. ! ? ile biten kelimelerden sonra)."""
    groups: list[list[int]] = [[]]
    for i, t in enumerate(tokens):
        groups[-1].append(i)
        base = t.rstrip(".!?…\"'”)").lower()
        if t.rstrip("\"'”)")[-1:] in ".!?…" and base not in _NO_SPLIT and i != len(tokens) - 1:
            groups.append([])
    return [g for g in groups if g]


_RATE_VARY = [0, 3, -2, 2, -3, 1]    # % hız farkı (cümle sırasına göre döner)
_PITCH_VARY = [0, 4, -2, 3, -3, 2]   # Hz ton farkı


def _signed(base: str, delta: int, unit: str) -> str:
    m = re.fullmatch(r"([+-]?\d+)\s*" + re.escape(unit), base.strip())
    v = (int(m.group(1)) if m else 0) + delta
    return f"{v:+d}{unit}"


async def _synth_sentence(text: str, out: Path, rate: str, pitch: str) -> list[tuple[str, float, float]]:
    last: Exception | None = None
    for attempt in range(3):
        try:
            kw = dict(rate=rate, pitch=pitch)
            try:
                comm = edge_tts.Communicate(text, config.TTS_VOICE, boundary="WordBoundary", **kw)
            except TypeError:
                comm = edge_tts.Communicate(text, config.TTS_VOICE, **kw)
            bounds: list[tuple[str, float, float]] = []
            with open(out, "wb") as f:
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        f.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        st = chunk["offset"] / 10_000_000
                        bounds.append((chunk["text"], st, st + chunk["duration"] / 10_000_000))
            if out.exists() and out.stat().st_size > 500:
                return bounds
            raise RuntimeError("boş ses döndü")
        except Exception as e:  # noqa: BLE001
            last = e
            await asyncio.sleep(1.5 * (attempt + 1))
    raise last  # type: ignore[misc]


def _pause_after(last_tok: str, idx: int) -> float:
    ch = last_tok.rstrip("\"'”)")[-1:]
    p = {"?": 0.14, "!": 0.12, ".": 0.10, "…": 0.16}.get(ch, 0.07)
    return (p + (0.05 if idx == 0 else 0.0)) * config.TTS_PAUSE   # açılış cümlesinden sonra azıcık daha uzun


def _synth_edge_sentences(tokens: list[str], out: Path) -> list[tuple[str, float, float]]:
    """Her cümleyi ayrı üretir, aralara nefes boşluğu koyup birleştirir. Token başına (kelime, başlangıç, bitiş) döner."""
    spoken = [speak(t) for t in tokens]
    groups = sentence_groups(tokens)
    workdir = out.parent

    async def run_all():
        sem = asyncio.Semaphore(6)   # uzun videoda yüzlerce cümle: Edge'i aynı anda boğma

        async def one(text, path, rate, pitch):
            async with sem:
                return await _synth_sentence(text, path, rate, pitch)

        tasks = []
        for gi, g in enumerate(groups):
            text = " ".join(spoken[i] for i in g)
            rate, pitch = config.TTS_RATE, config.TTS_PITCH
            if config.TTS_VARY:
                rate = _signed(rate, _RATE_VARY[gi % len(_RATE_VARY)], "%")
                pitch = _signed(pitch, _PITCH_VARY[gi % len(_PITCH_VARY)], "Hz")
                if tokens[g[-1]].rstrip("\"'”)")[-1:] == "?":
                    pitch = _signed(pitch, 3, "Hz")
            tasks.append(one(text, workdir / f"seg_{gi:03d}.mp3", rate, pitch))
        return await asyncio.gather(*tasks)

    all_bounds = asyncio.run(run_all())
    segs = [workdir / f"seg_{gi:03d}.mp3" for gi in range(len(groups))]
    durs = [probe_duration(s) for s in segs]
    pads = [_pause_after(tokens[g[-1]], gi) if gi < len(groups) - 1 else 0.0 for gi, g in enumerate(groups)]

    # Edge her cümlenin başına/sonuna sessizlik ekler: kelime zamanlarına göre kırp, boşluğu biz belirleyelim
    trims = []
    for gi, b in enumerate(all_bounds):
        if b:
            t_s = max(0.0, b[0][1] - 0.04)
            t_e = min(durs[gi], b[-1][2] + 0.10)
            trims.append((t_s, max(t_e, t_s + 0.2)))
        else:
            trims.append((0.0, durs[gi]))
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for sg in segs:
        cmd += ["-i", sg.name]
    parts = [f"[{i}:a]atrim=start={trims[i][0]:.3f}:end={trims[i][1]:.3f},asetpts=PTS-STARTPTS,apad=pad_dur={pads[i]:.3f}[a{i}]"
             for i in range(len(segs))]
    fc = ";".join(parts) + ";" + "".join(f"[a{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=0:a=1,aresample=44100[a]"
    cmd += ["-filter_complex", fc, "-map", "[a]", "-c:a", "libmp3lame", "-b:a", "192k", out.name]
    subprocess.run(cmd, cwd=workdir, check=True, capture_output=True)

    words: list[tuple[str, float, float]] = [("", 0.0, 0.0)] * len(tokens)
    offset = 0.0
    for gi, g in enumerate(groups):
        bounds = all_bounds[gi]
        counts = [max(1, len(spoken[i].split())) for i in g]
        if bounds and sum(counts) == len(bounds):
            k = 0
            for i, c in zip(g, counts):
                words[i] = (tokens[i], offset - trims[gi][0] + bounds[k][1], offset - trims[gi][0] + bounds[k + c - 1][2])
                k += c
        else:  # kelime sayısı tutmadı: bu cümlenin aralığını harf sayısına göre dağıt
            t0 = bounds[0][1] if bounds else 0.0
            t1 = bounds[-1][2] if bounds else durs[gi]
            weights = [len(tokens[i]) + 1 for i in g]
            cur, tot = t0, sum(weights)
            for i, w in zip(g, weights):
                d = max(t1 - t0, 0.3) * w / tot
                words[i] = (tokens[i], offset - trims[gi][0] + cur, offset - trims[gi][0] + cur + d)
                cur += d
        offset += (trims[gi][1] - trims[gi][0]) + pads[gi]
    return words


def align_words(tokens: list[str], bounds: list[tuple[str, float, float]], duration: float) -> list[tuple[str, float, float]]:
    """Senaryo kelimelerini (noktalama dahil) ses zamanlarıyla eşleştirir.
    Kelime sayısı tutuyorsa TTS zamanlarını aynen kullanır; tutmuyorsa harf sayısına göre dağıtır."""
    if bounds and len(bounds) == len(tokens):
        return [(tok, s, e) for tok, (_, s, e) in zip(tokens, bounds)]
    t0 = bounds[0][1] if bounds else 0.0
    t1 = bounds[-1][2] if bounds else duration
    span = max(t1 - t0, 0.5)
    weights = [len(t) + 1 for t in tokens]
    total = sum(weights)
    out, cur = [], t0
    for tok, w in zip(tokens, weights):
        d = span * w / total
        out.append((tok, cur, cur + d))
        cur += d
    return out


def scene_ranges(words: list[tuple[str, float, float]], counts: list[int], duration: float) -> list[tuple[float, float]]:
    starts, idx = [0.0], 0
    for c in counts[:-1]:
        idx += c
        starts.append(max(starts[-1] + 0.4, words[idx][1] - CUT_LEAD))
    ends = starts[1:] + [duration + TAIL]
    return list(zip(starts, ends))


def synthesize(scenes: list[dict], workdir: Path) -> Narration:
    tokens_per_scene = [sc["narration"].split() for sc in scenes]
    all_tokens = [t for ts in tokens_per_scene for t in ts]
    text = " ".join(all_tokens)
    out = workdir / "voice.mp3"
    bounds = None
    if config.TTS_PROVIDER == "elevenlabs":
        try:
            bounds = _synth_eleven(text, out)
            print(f"   Ses: ElevenLabs ({config.ELEVEN_MODEL})")
        except Exception as e:  # noqa: BLE001
            print(f"[voice] ElevenLabs başarısız, Edge TTS'e düşülüyor: {e}")
    if bounds is None and config.TTS_SENTENCES:
        try:
            words = _synth_edge_sentences(all_tokens, out)
            print(f"   Ses: Edge TTS, cümle cümle ({config.TTS_VOICE})")
            dur = probe_duration(out)
            ranges = scene_ranges(words, [len(ts) for ts in tokens_per_scene], dur)
            return Narration(out, dur, words, ranges)
        except Exception as e:  # noqa: BLE001
            print(f"[voice] cümle cümle üretim başarısız, tek parçaya düşülüyor: {e}")
    if bounds is None:
        bounds = asyncio.run(_synth(text, out))
    dur = probe_duration(out)
    words = align_words(all_tokens, bounds, dur)
    ranges = scene_ranges(words, [len(ts) for ts in tokens_per_scene], dur)
    return Narration(out, dur, words, ranges)
