"""Tüm ayarlar burada. Değerler ortam değişkenlerinden (.env veya GitHub Secrets) okunur."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
HISTORY_FILE = ROOT / "history.json"
MUSIC_DIR = ROOT / "assets" / "music"  # opsiyonel: buraya telifsiz .mp3 koy

# --- API anahtarları ---
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "")  # sadece trend okumak için
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")      # opsiyonel (Pexels şu an yeni anahtar vermiyor)
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "")    # Pexels yerine/ile kullanılabilir

# --- YouTube yükleme (OAuth) ---
YT_CLIENT_ID = os.getenv("YT_CLIENT_ID", "")
YT_CLIENT_SECRET = os.getenv("YT_CLIENT_SECRET", "")
YT_REFRESH_TOKEN = os.getenv("YT_REFRESH_TOKEN", "")

# --- Senaryo yazan model ---
# "claude_cli": bilgisayarda giriş yapılmış Claude Code'u (abonelik) kullanır, API kredisi gerekmez.
# "api": Anthropic API (ANTHROPIC_API_KEY gerekir, kullandıkça öder).
LLM_BACKEND = os.getenv("LLM_BACKEND", "claude_cli")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "")  # boşsa: cli'de varsayılan model, api'de claude-sonnet-5-5
CLAUDE_CLI = os.getenv("CLAUDE_CLI", "claude")

# Kota tasarrufu: true ise pahalı YouTube search çağrısı atlanır (2 kanal x 3 video/gün için gerekli)
SAVE_QUOTA = os.getenv("SAVE_QUOTA", "false").lower() == "true"

# --- Kanal stili ---
# "stock": stok görüntülü Shorts.  "neon": neon çöp adam.  "mascot": penguen maskotlu psikoloji/günlük hayat anlatımı.
CHANNEL_STYLE = os.getenv("CHANNEL_STYLE", "stock")
# neon stili için konu türü: "what_if" (bilim/hayal), "true_story" (gerçek olay), "mix" (karışık)
NEON_MODE = os.getenv("NEON_MODE", "mix")

# --- İçerik ayarları ---
REGION = os.getenv("REGION", "TR")
LANGUAGE = os.getenv("LANGUAGE", "tr")
# Kanalın nişi. Boş bırakırsan genel "ilginç/popüler" konular seçilir.
# Niş belirlemek büyümek için çok daha iyidir (örn: "teknoloji ve yapay zeka", "bilim ve uzay").
CHANNEL_NICHE = os.getenv("CHANNEL_NICHE") or "ilginç bilgiler, teknoloji, bilim ve gündem (güvenli konular)"
TARGET_WORDS = int(os.getenv("TARGET_WORDS", "105"))  # ~35-40 sn (hızlı tempo)
NO_REPEAT_DAYS = int(os.getenv("NO_REPEAT_DAYS", "45"))

# --- Ses ---
TTS_VOICE = os.getenv("TTS_VOICE", "tr-TR-AhmetNeural")  # alternatif: tr-TR-EmelNeural
TTS_RATE = os.getenv("TTS_RATE", "+12%")    # biraz hızlı = daha enerjik
TTS_PITCH = os.getenv("TTS_PITCH", "+0Hz")
TTS_SENTENCES = os.getenv("TTS_SENTENCES", "true").lower() != "false"  # cümle cümle seslendir + aralara nefes boşluğu
TTS_VARY = os.getenv("TTS_VARY", "true").lower() != "false"            # her cümlede küçük ton/hız farkı (monotonluğu kırar)
TTS_PAUSE = float(os.getenv("TTS_PAUSE", "1.0"))                  # cümle arası boşluk çarpanı (0.5 = yarısı)
VOICE_FX = os.getenv("VOICE_FX", "true").lower() != "false"            # ffmpeg ses işleme (EQ, kompresör, ses dengeleme)
MUSIC_VOLUME = float(os.getenv("MUSIC_VOLUME", "0.14"))                # müzik seviyesi (konuşma sırasında otomatik kısılır)

# Ses sağlayıcısı: "edge" (ücretsiz) | "elevenlabs" (daha doğal, ücretli). ElevenLabs hata verirse otomatik Edge'e düşer.
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "edge").lower()
ELEVEN_API_KEY = os.getenv("ELEVEN_API_KEY", "")
ELEVEN_VOICE_ID = os.getenv("ELEVEN_VOICE_ID", "")           # Voice Library'den seçtiğin Türkçe sesin ID'si
ELEVEN_MODEL = os.getenv("ELEVEN_MODEL", "eleven_multilingual_v2")  # ucuz/hızlı: eleven_flash_v2_5
ELEVEN_STABILITY = float(os.getenv("ELEVEN_STABILITY", "0.4"))     # düşük = daha duygulu/canlı
ELEVEN_STYLE = float(os.getenv("ELEVEN_STYLE", "0.25"))
ELEVEN_SPEED = float(os.getenv("ELEVEN_SPEED", "1.08"))            # 0.7 - 1.2

# --- Uzun video modu (python main.py --long) ---
LONG_TARGET_WORDS = int(os.getenv("LONG_TARGET_WORDS", "1250"))   # ~7-8 dk (8 dk üstü videolarda ara reklam açılabilir)
LONG_TTS_RATE = os.getenv("LONG_TTS_RATE", "+8%")                  # uzun anlatımda biraz daha sakin
LONG_TTS_PROVIDER = os.getenv("LONG_TTS_PROVIDER", "edge").lower() # ElevenLabs kredisi uzun videoda çok hızlı biter

# --- Video ---
WIDTH, HEIGHT, FPS = 1080, 1920, 30
SUBTITLE_MARGIN_V = int(os.getenv("SUBTITLE_MARGIN_V", "640"))  # alttan boşluk; maskot stilinde 420
SUBTITLE_FONT = os.getenv("SUBTITLE_FONT") or ("Arial" if os.name == "nt" else "DejaVu Sans")

# --- Yayın ---
PRIVACY = os.getenv("PRIVACY", "public")  # public | unlisted | private
CATEGORY_ID = os.getenv("CATEGORY_ID", "27")  # 27 = Eğitim, 28 = Bilim/Teknoloji, 24 = Eğlence
# Gerçekçi görünen yapay içerik kullanıyorsan "true" yap (YouTube'un AI etiketi).
SYNTHETIC_MEDIA = os.getenv("SYNTHETIC_MEDIA", "false").lower() == "true"
