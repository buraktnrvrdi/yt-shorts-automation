"""ffmpeg ile 1080x1920 dikey video: sahne klipleri (hafif kamera kayması) + ses + kelime vurgulu altyazı."""
from __future__ import annotations

import random
import subprocess
from pathlib import Path

from . import config
from .voice import Narration

# Altyazı ayarları
BASE_FONT = 86
MIN_FONT = 54
MAX_LINE_PX = 930          # ekran 1080, kenar boşlukları düşüldü
CHAR_W = 0.74              # kalın BÜYÜK harf için ortalama genişlik/punto (geniş fontlarda bile taşmasın diye cömert)
MAX_CHARS = 16             # bir altyazı grubundaki en fazla karakter
MAX_WORDS = 3
HIGHLIGHT = "&H0000E5FF&"  # sarı (BGR)
WHITE = "&H00FFFFFF&"


def _run(cmd: list[str], cwd: Path | None = None) -> None:
    subprocess.run(cmd, check=True, cwd=cwd, capture_output=True)


def _ass_time(t: float) -> str:
    cs = int(round(max(t, 0) * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()  # Türkçe büyük harf kuralı


def _clean(tok: str) -> str:
    return _tr_upper(tok).replace("{", "(").replace("}", ")").replace("\\", "")


def group_words(words: list[tuple[str, float, float]]) -> list[list[tuple[str, float, float]]]:
    """Kelimeleri ekrana sığacak gruplara böler (en çok 3 kelime / ~16 karakter, noktalamada keser)."""
    groups: list[list] = []
    cur: list = []
    for w in words:
        tok = w[0]
        chars_now = sum(len(x[0]) for x in cur) + max(len(cur) - 1, 0)
        if cur and (len(cur) >= MAX_WORDS or chars_now + 1 + len(tok) > MAX_CHARS):
            groups.append(cur)
            cur = []
        cur.append(w)
        if tok[-1:] in ".?!…;:,":
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def font_size_for(text: str) -> int:
    """Satır genişliğine sığacak punto (tek bir uzun kelime bile taşmasın)."""
    n = max(len(text), 1)
    return max(MIN_FONT, min(BASE_FONT, int(MAX_LINE_PX / (n * CHAR_W))))


def build_ass(words: list[tuple[str, float, float]], total: float, path: Path) -> None:
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {config.WIDTH}
PlayResY: {config.HEIGHT}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{config.SUBTITLE_FONT},{BASE_FONT},{WHITE},&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,9,3,2,50,50,{config.SUBTITLE_MARGIN_V},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    groups = group_words(words)
    lines: list[str] = []
    for gi, grp in enumerate(groups):
        toks = [_clean(w[0]) for w in grp]
        fs = font_size_for(" ".join(toks))
        next_group_start = groups[gi + 1][0][1] if gi + 1 < len(groups) else total
        for wi, (_, start, end) in enumerate(grp):
            if wi + 1 < len(grp):
                stop = grp[wi + 1][1]                       # bir sonraki kelime başlayana kadar göster (titreme olmasın)
            else:
                stop = min(end + 0.18, next_group_start)    # grubun sonunda kısa bir bekleme
            stop = max(stop, start + 0.08)
            parts = []
            for j, tok in enumerate(toks):
                if j == wi:  # konuşulan kelime: sarı + küçük "pop" animasyonu
                    parts.append("{\\fscx115\\fscy115\\c%s\\t(0,110,\\fscx100\\fscy100)}%s{\\c%s\\fscx100\\fscy100}" % (HIGHLIGHT, tok, WHITE))
                else:
                    parts.append(tok)
            text = "{\\fs%d}" % fs + " ".join(parts)
            lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(stop)},Default,,0,0,0,,{text}")
    path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")


def render(narr: Narration, clips: list[Path], workdir: Path, out_path: Path) -> Path:
    total = narr.scenes[-1][1]

    # 1) Her sahne klibini 1080x1920'ye kırp, hafif yan kayma ekle, sahne süresine göre döngüle/kes
    scene_files: list[Path] = []
    for i, ((start, end), clip) in enumerate(zip(narr.scenes, clips)):
        dur = max(end - start, 0.5)
        sf = workdir / f"scene_{i:02d}.mp4"
        sign = 1 if i % 2 == 0 else -1
        vf = (
            f"scale=w=1210:h=2150:force_original_aspect_ratio=increase,"
            f"crop=1080:1920:x='(iw-ow)/2+({sign}*60)*(2*t/{dur:.3f}-1)':y='(ih-oh)/2',"
            f"fps={config.FPS},format=yuv420p"
        )
        _run([
            "ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(clip), "-t", f"{dur:.3f}",
            "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", str(sf),
        ])
        scene_files.append(sf)

    # 2) Sahneleri birleştir
    concat_v = workdir / "concat_v.txt"
    concat_v.write_text("".join(f"file '{p.name}'\n" for p in scene_files), encoding="utf-8")
    video_raw = workdir / "video_raw.mp4"
    _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", concat_v.name,
          "-c", "copy", video_raw.name], cwd=workdir)

    return finalize(narr, video_raw, workdir, out_path)


def finalize(narr: Narration, video_raw: Path, workdir: Path, out_path: Path, build_subs=None) -> Path:
    """Sessiz videoya kelime vurgulu altyazı + ses (+ müzik) ekler."""
    total = narr.scenes[-1][1]
    video_raw = Path(video_raw)
    if video_raw.parent.resolve() != workdir.resolve():
        raise ValueError("video_raw workdir içinde olmalı")
    # 3) Altyazı (kelime vurgulu)
    (build_subs or build_ass)(narr.words, total, workdir / "subs.ass")

    # 4) Final: video + ses (+ müzik) + altyazı
    music = sorted(config.MUSIC_DIR.glob("*.mp3")) if config.MUSIC_DIR.exists() else []
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", video_raw.name, "-i", str(narr.path.resolve())]
    # Ses zinciri: konuşma EQ + hafif kompresör -> (müzik varsa konuşmada kısılır) -> son ses dengeleme
    fx = ("highpass=f=70,equalizer=f=180:t=q:w=1:g=1.5,equalizer=f=3200:t=q:w=1:g=2.5,"
          "acompressor=threshold=-20dB:ratio=3:attack=8:release=120:makeup=3,") if config.VOICE_FX else ""
    pad = f"apad=whole_dur={total + 0.5:.3f}"
    final = ",loudnorm=I=-15:TP=-1.5:LRA=9" if config.VOICE_FX else ""
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(random.choice(music))]
        fc = (f"[1:a]{fx}{pad},asplit=2[vo][sc];[2:a]volume={config.MUSIC_VOLUME}[m0];"
              f"[m0][sc]sidechaincompress=threshold=0.03:ratio=10:attack=15:release=500[md];"
              f"[vo][md]amix=inputs=2:duration=first:dropout_transition=0,volume=2{final}[a]")
        cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-filter_complex", f"[1:a]{fx}{pad}{final}[a]", "-map", "0:v", "-map", "[a]"]
    cmd += ["-vf", "ass=subs.ass", "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_path.resolve())]
    _run(cmd, cwd=workdir)
    return out_path
