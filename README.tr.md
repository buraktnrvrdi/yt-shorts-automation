# Günlük YouTube Shorts Otomasyonu (Windows + Claude Code aboneliği)

Evdeki Windows PC'de, günün belirlediğin saatlerinde otomatik:
trend topla → konu seç + web'de doğrula → senaryo → Türkçe seslendirme → stok görüntü → altyazılı dikey video → YouTube'a yükle.

```
trends.py      YouTube mostPopular + son 48 saatte hızlı izlenenler + Google Trends (TR)
script_gen.py  Claude Code (claude -p, abonelik): konu seçer, web'de doğrular, başlık/açıklama/etiket/sahneleri yazar
voice.py       Edge TTS (ücretsiz, tr-TR-AhmetNeural) + kelime zamanlaması
visuals.py     Pexels/Pixabay stok video (ücretsiz API); Pixabay yatay klipleri ortadan dikey kırpılır
render.py      ffmpeg: 1080x1920, kelime vurgulu altyazı (konuşulan kelime sarı), hafif kamera kayması, opsiyonel fon müziği (assets/music/*.mp3)
upload.py      YouTube Data API v3
main.py        hepsini sırayla çalıştırır
run.bat + install_tasks.ps1   Görev Zamanlayıcı kurulumu
```

## Kurulum (Windows PC, bir kere)

PowerShell'de:

```powershell
winget install Python.Python.3.12
winget install Gyan.FFmpeg
irm https://claude.ai/install.ps1 | iex      # Claude Code (resmi kurulum)
```
Terminali kapatıp aç, sonra:

1. `claude` yaz, **abonelik hesabınla** giriş yap, kapat. (API anahtarı ortam değişkeni tanımlı olmasın; kod zaten bunu devre dışı bırakır.)
2. Proje klasöründe:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   copy .env.example .env
   ```
3. Anahtarlar (`.env` içine):
   - `PIXABAY_API_KEY` — pixabay.com'da ücretsiz hesap aç, giriş yap, pixabay.com/api/docs sayfasında anahtarın görünür (anında). Pexels anahtarı verirse onu da `PEXELS_API_KEY`'e yazabilirsin (opsiyonel).
   - Google Cloud'da yeni proje → **YouTube Data API v3**'ü etkinleştir →
     - `YOUTUBE_API_KEY`: Credentials > API key
     - OAuth client ID (**Desktop app**) oluştur, `client_secret.json` olarak proje klasörüne koy
   - **OAuth consent screen → Publishing status: In production** (Testing'de kalırsa token 7 günde ölür ve otomasyon durur)
4. `.\.venv\Scripts\python auth_youtube.py` → tarayıcıda kanalını seç → çıkan `YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN` değerlerini `.env`'ye yaz.

## Test

```powershell
.\.venv\Scripts\python main.py --no-upload
```
`output\<tarih_saat>\video.mp4` ve `plan.json` oluşur. İzle, beğen. Sonra `PRIVACY=private` ile gerçek yükleme dene: `.\.venv\Scripts\python main.py`

## Zamanlama

```powershell
.\install_tasks.ps1                          # 09:30, 14:30, 20:00
.\install_tasks.ps1 -Times "10:00","19:00"   # kendi saatlerin
```
Log: `logs\run.log`. PC'de oturumun açık kalması gerek (Claude Code girişi kullanıcı hesabına bağlı). Kaçırılan çalışma PC uyanınca telafi edilir.

## Ses ve altyazı ayarları (.env)

- `TTS_RATE=+12%` (konuşma hızı; `+18%` daha hızlı), `TTS_PITCH=+0Hz`, `TTS_VOICE=tr-TR-EmelNeural` (kadın sesi)
- `SUBTITLE_FONT=Arial` (Mac/Windows)
- Senaryo kanca kuralları `yt_auto/script_gen.py` içindeki `SYSTEM` metninde; oradan değiştirebilirsin.

## Bilmen gerekenler

- **Abonelik limiti:** Her çalışma Claude aboneliğinden küçük bir kullanım harcar. Günde 2-3 video rahat olur; çok artırırsan limitler dolabilir. Otomatik kullanımla ilgili Anthropic'in güncel şartlarını kontrol et.
- **Denetim şartı:** 28 Temmuz 2020'den sonra oluşturulmuş doğrulanmamış API projelerinden yüklenen videolar **kilitli (private)** kalır. Public için YouTube API compliance audit formu gerekir; o zamana kadar Studio'dan public yaparsın.
- **Kota:** Her yükleme ~1600 birim, günlük 10.000 limit → günde en fazla ~5 video.
- **Monetizasyon riski:** Tekrarlı/toplu üretilmiş içerik YouTube'da gelir getirmeyebilir. Nişi dar tut (`CHANNEL_NICHE`).
- **Tam otomatik riski:** Yanlış bilgi doğrudan yayına çıkar. İlk günler `PRIVACY=private` ile çıktıları kontrol et.
- Trend videoların içeriği kopyalanmaz, sadece konu ilhamı alınır. Görüntüler Pexels/Pixabay lisanslı stoktur.
- Sorun çıkarsa önce `logs\run.log`'a bak.

## Neon çöp adam stili ("Ne olurdu?")
`.env` içine `CHANNEL_STYLE=neon` (ve istersen `NEON_MODE=mix|what_if|true_story`) ekle, sonra:
```
pip install -r requirements.txt
python main.py --no-upload
```
Görseller kodla çizilir (stok video / Pexels / Pixabay gerekmez). Not: Intel Mac'te skia-python eski sürüme düşer; Windows ve Apple Silicon sorunsuz.

## ElevenLabs ses (daha doğal)
1. elevenlabs.io'da ücretli plan al (Starter/Creator), Settings → API Keys'ten anahtar oluştur.
2. Voices → Voice Library → Language: Turkish filtrele, dinle, beğendiğini "Add to My Voices" yap, Voice ID'yi kopyala.
3. `.env`: `TTS_PROVIDER=elevenlabs`, `ELEVEN_API_KEY=...`, `ELEVEN_VOICE_ID=...`
Kota bitince / hata olunca sistem otomatik Edge TTS'e döner (video yine çıkar).

## Penguen maskot stili (psikoloji ve günlük hayat)
`.env`: `CHANNEL_STYLE=mascot` ve `CHANNEL_NICHE=psikoloji ve gunluk hayat: herkesin yasadigi aliskanliklarin bilimsel aciklamasi`
Penguen, objeler (telefon, beyin, saat, pil...), başlık ve rakam kartı kodla çizilir; stok video gerekmez.


## Uzun video modu (haftada 2-3 kez)
`python main.py --long` 6-9 dakikalık yatay (1920x1080), bölümlü bir anlatım videosu üretir: Claude web aramasıyla araştırıp
senaryo yazar, Edge TTS seslendirir, yatay stok görüntü + altyazı + müzik eklenir, küçük resim oluşturulur ve YouTube'a
yüklenir (açıklamaya bölüm zaman damgaları eklenir). Test için: `python main.py --long --no-upload`.
Haftalık zamanlama: `.\install_tasks.ps1 -LongDays "Monday","Wednesday","Saturday" -LongTime "18:00"`
(Shorts görevlerine dokunmaz). Üretim yaklaşık 15-30 dk sürer.
