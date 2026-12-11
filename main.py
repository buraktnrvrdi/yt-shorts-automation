"""Günlük pipeline: trend -> konu+senaryo -> ses -> görsel -> render -> YouTube.

Kullanım:
  python main.py              # tam akış (yükler)
  python main.py --no-upload  # videoyu üretir, yüklemez (test için)
  python main.py --long       # 6-9 dk yatay uzun video (haftada 2-3 kez zamanla)
"""
import argparse
import datetime as dt
import json
import os
import sys

from yt_auto import config, history, render, script_gen, trends, upload, visuals, voice


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # Windows konsolunda Türkçe karakterler için
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upload", action="store_true", help="Videoyu üret ama yükleme")
    ap.add_argument("--no-search", action="store_true", help="Claude web aramasını kapat")
    ap.add_argument("--long", action="store_true", help="Uzun (yatay, 6-9 dk) video üret")
    args = ap.parse_args()

    if args.long:
        from yt_auto import longform

        return longform.run(no_upload=args.no_upload, no_search=args.no_search)

    workdir = config.OUTPUT_DIR / dt.datetime.now().strftime("%Y-%m-%d_%H%M")  # günde birden çok çalışma için
    workdir.mkdir(parents=True, exist_ok=True)

    print("1/6 Trendler toplanıyor...")
    data = trends.collect()

    print("2/6 Konu seçiliyor, senaryo yazılıyor...")
    plan = script_gen.generate(data, history.recent_topics(), use_search=not args.no_search)
    (workdir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"   Konu: {plan['topic']}\n   Başlık: {plan['title']}")

    print("3/6 Seslendirme...")
    narr = voice.synthesize(plan["scenes"], workdir)

    if config.CHANNEL_STYLE == "mascot":
        from yt_auto import mascot

        config.SUBTITLE_MARGIN_V = int(os.getenv("SUBTITLE_MARGIN_V", "420"))  # altyazı zemin şeridine insin
        print("4/6 + 5/6 Penguen animasyonu çiziliyor...")
        raw = mascot.render_mascot(narr, [s.get("visual", {}) for s in plan["scenes"]], workdir / "video_raw.mp4")
        video = render.finalize(narr, raw, workdir, workdir / "video.mp4")
    elif config.CHANNEL_STYLE == "neon":
        from yt_auto import neon

        print("4/6 + 5/6 Neon animasyon çiziliyor...")
        raw = neon.render_neon(narr, [s.get("visual", {}) for s in plan["scenes"]], workdir / "video_raw.mp4")
        video = render.finalize(narr, raw, workdir, workdir / "video.mp4")
    else:
        print("4/6 Görseller...")
        clips = visuals.fetch_clips(plan["scenes"], workdir)

        print("5/6 Video render...")
        video = render.render(narr, clips, workdir, workdir / "video.mp4")

    video_id = None
    if args.no_upload:
        print(f"6/6 Yükleme atlandı. Video: {video}")
    else:
        print("6/6 YouTube'a yükleniyor...")
        video_id = upload.upload(video, plan["title"], plan["description"], plan["tags"])
        print(f"   Yayında: https://youtube.com/shorts/{video_id}")

    history.add(plan["topic"], plan["title"], video_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
