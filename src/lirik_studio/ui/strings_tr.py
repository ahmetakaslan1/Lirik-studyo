"""Uygulamadaki tüm Türkçe arayüz metinlerini tek merkezde toplar.

Kural (00_AI_KURALLARI.md bölüm 4): Arayüz dosyalarında doğrudan Türkçe metin
sabiti yazılmaz; tüm başlıklar, düğmeler ve uyarılar buradan okunur.
"""
from __future__ import annotations

APP_TITLE = "Lirik Stüdyo"
APP_SUBTITLE = "Yerel, Filigransız Lirik Video ve Medya Araçları"

BTN_HOME = "🏠 Ana Ekran"
BTN_BACK = "← Geri Dön"
BTN_CANCEL = "İptal Et"
BTN_SEND_TO_STUDIO = "Stüdyoya Gönder"
BTN_PLAY = "▶ Oynat (Seçili Aralık)"
BTN_PAUSE = "⏸ Duraklat"
BTN_STOP = "⏹ Başlangıca Dön"
BTN_FULLSCREEN = "⛶ Tam Ekran (F)"
BTN_EXIT_FULLSCREEN = "⛶ Tam Ekrandan Çık (Esc)"
BTN_SET_START_FROM_PLAYER = "Şu Anki Anı Başlangıç Yap"
BTN_SET_END_FROM_PLAYER = "Şu Anki Anı Bitiş Yap"
BTN_SET_SPLIT_FROM_PLAYER = "Şu Anki Anı Bölme Noktası Yap"
BTN_RESET_TRIM = "↺ Sıfırla"
BTN_MOVE_UP = "↑ Yukarı Taşı"
BTN_MOVE_DOWN = "↓ Aşağı Taşı"
BTN_REMOVE_SELECTED = "Seçiliyi Çıkar"
BTN_CLEAR_LIST = "Listeyi Temizle"

TRIM_BADGE_TITLE = "✂ Görsel Kırpma Şeridi (İki Yandan Sürükleyin — Sadece Seçili Aralık Çalar)"
TRIM_SELECTION_INFO = "Seçili: {start_fmt} – {end_fmt}   |   Kesilecek Süre: {dur_fmt} ({dur_sec:.2f} sn)"
TIME_SUFFIX_SECONDS = " sn"
TIME_TOOLTIP_MMSS = "Dakika:Saniye.Salise (SS:DD:SN.s veya DD:SN.s olarak yazabilirsiniz)"
TIME_TOOLTIP_SEC = "Toplam Saniye (ondalıklı saniye olarak yazabilirsiniz)"

BADGE_ACTIVE = "Aktif"
BADGE_POPULAR = "⭐ En Popüler (Ana Stüdyo)"
BADGE_SOON = "Yakında"

# Ana ekran baloncukları (ANA-01)
BUBBLE_LYRICS_TITLE = "Söz Çıkarma & Saniyeye Oturtma"
BUBBLE_LYRICS_DESC = (
    "Hazır sözünü (.txt) sese hizala VEYA yalnızca şarkıdan yapay zekâya söz + dakika/saniye "
    "tahmin ettir (%100 doğruluk garanti etmez; düzenlenebilir taslak verir)"
)

BUBBLE_STUDIO_TITLE = "Çok Kanallı Stüdyo"
BUBBLE_STUDIO_DESC = "Görsel, video, hareketli arka plan, müzik ve altyazıyı geçişlerle birleştir"

BUBBLE_SUBTITLES_TITLE = "Hızlı Altyazı Gömme"
BUBBLE_SUBTITLES_DESC = "Videoya özelleştirilebilir yazı tipi, kutu ve efektlerle altyazı göm"

BUBBLE_AUDIO_CUTTER_TITLE = "MP3 / Ses Kırpıcı ve Birleştirici"
BUBBLE_AUDIO_CUTTER_DESC = "Ses dosyasını dinleyerek kırp/kes veya birden fazla müziği istediğin sırayla birleştir"

BUBBLE_VIDEO_CUTTER_TITLE = "Video Kırpıcı ve Birleştirici"
BUBBLE_VIDEO_CUTTER_DESC = "Videodan aralık kes, ikiye böl, aralık at veya birden fazla videoyu sırayla birleştir"

BUBBLE_PROJECTS_TITLE = "Mevcut / Kayıtlı Projeler"
BUBBLE_PROJECTS_DESC = "Kaydedilmiş stüdyo projelerini aç ve kaldığın yerden devam et"

# Durum ve hatalar
STATUS_READY = "Hazır"
STATUS_PROCESSING = "İşleniyor... Lütfen bekleyin."
STATUS_CANCELLED = "İşlem iptal edildi."
STATUS_COMPLETED = "İşlem tamamlandı: {path}"
STATUS_SENT_TO_STUDIO = "Stüdyo projesine eklendi: {name}"
STATUS_MODEL_BADGE = "Yapay Zeka: {provider} / {model}"

BTN_DOWNLOAD_OUTPUT = "⬇ Çıktıyı Bilgisayara İndir / Farklı Kaydet..."
DLG_DOWNLOAD_SAVE_TITLE = "Dosyayı Bilgisayara İndir / Kaydet"

DLG_ERROR_TITLE = "Hata"
DLG_INFO_TITLE = "Bilgi"
DLG_WARN_TITLE = "Uyarı"
MSG_FFMPEG_MISSING = (
    "Bilgisayarda FFmpeg veya ffprobe bulunamadı.\n"
    "Medya kesme ve dönüştürme işlemleri için FFmpeg kurulu olmalıdır."
)

# Ses Kırpıcı & Birleştirici Sayfası (SES-01)
AUDIO_PAGE_TITLE = "MP3 / Ses Kırpıcı ve Birleştirici"
AUDIO_TAB_CUTTER = "1. ✂ Ses Kırpıcı / Kesici (Varsayılan)"
AUDIO_TAB_MERGER = "2. ➕ Çoklu Ses / MP3 Birleştirici"
AUDIO_BTN_SELECT_FILE = "Ses Dosyası Seç..."
AUDIO_NO_FILE = "Henüz ses dosyası seçilmedi."
AUDIO_FILE_INFO = "Seçilen: {name}  |  Süre: {clock} ({duration:.2f} sn)  |  Kodek: {codec}"
AUDIO_FILE_FILTER = "Ses Dosyaları (*.mp3 *.wav *.m4a *.flac)"
AUDIO_SAVE_FILTER_MP3 = "MP3 Ses Dosyası (*.mp3)"
AUDIO_SAVE_FILTER_WAV = "WAV Ses Dosyası (*.wav)"
AUDIO_LBL_START = "Başlangıç:"
AUDIO_LBL_END = "Bitiş:"
AUDIO_LBL_FORMAT = "Çıktı Formatı:"
AUDIO_BTN_CUT_SAVE = "Sesi Kes ve Kaydet"
AUDIO_DLG_SAVE_TITLE = "Kesilen Sesi Kaydet"

AUDIO_BTN_ADD_MULTI = "Müzikleri Çoklu Seç ve Listeye Ekle..."
AUDIO_MERGE_HINT = "İstediğiniz müzikleri çoklu seçip ekleyin, sırasını Yukarı/Aşağı düğmeleriyle veya sürükleyerek belirleyin:"
AUDIO_MERGE_SUMMARY = "Listedeki Müzik: {count} adet   |   Toplam Birleşik Süre: {clock} ({seconds:.2f} sn)"
AUDIO_MERGE_ITEM_FMT = "{idx}. {name}   —   Süre: {clock} ({seconds:.2f} sn)"
AUDIO_BTN_MERGE_SAVE = "Listedeki Müzikleri Sırayla Birleştir ve Kaydet"
AUDIO_DLG_MERGE_SAVE_TITLE = "Birleştirilen Müziği Kaydet"

# Video Kırpıcı & Birleştirici Sayfası (VID-01, VID-02, VID-03)
VIDEO_PAGE_TITLE = "Video Kırpıcı ve Birleştirici"
VIDEO_BTN_SELECT_FILE = "Video Dosyası Seç..."
VIDEO_NO_FILE = "Henüz video dosyası seçilmedi."
VIDEO_FILE_INFO = "Seçilen: {name}  |  Süre: {clock} ({duration:.2f} sn)  |  Çözünürlük: {width}x{height}"
VIDEO_FILE_FILTER = "Video Dosyaları (*.mp4 *.mkv *.mov *.avi *.webm)"
VIDEO_SAVE_FILTER = "MP4 Video Dosyası (*.mp4)"
VIDEO_DLG_SAVE_TITLE = "Video Çıktısını Kaydet"

VIDEO_TAB_RANGE = "1. ✂ Aralık Kes (Varsayılan)"
VIDEO_TAB_SPLIT = "2. İkiye Böl"
VIDEO_TAB_REMOVE = "3. Aralıkları At ve Birleştir"
VIDEO_TAB_MERGER = "4. ➕ Çoklu Video Birleştirici"

VIDEO_CHK_FAST_COPY = "Hızlı kes (yeniden kodlamadan kopyala)"
VIDEO_WARN_FAST_COPY = (
    "Not: Hızlı kesimde görüntü yeniden kodlanmaz; kesim noktası en yakın anahtar kareye "
    "(keyframe) yuvarlanabilir. Saniyesi saniyesine tam kesim için kutuyu boş bırakın."
)
VIDEO_BTN_CUT_RANGE = "Aralığı Kes ve Kaydet"

VIDEO_LBL_SPLIT_SEC = "Bölme Noktası (Dk:Sn / Saniye):"
VIDEO_BTN_SPLIT_SAVE = "Videoyu İkiye Böl ve Kaydet"
VIDEO_SPLIT_DONE = "Video iki parçaya bölündü:\n1) {part1}\n2) {part2}"

VIDEO_LBL_REM_START = "Atılacak Başlangıç:"
VIDEO_LBL_REM_END = "Atılacak Bitiş:"
VIDEO_BTN_ADD_REMOVE_RANGE = "Atılacak Aralığa Ekle"
VIDEO_BTN_DELETE_REMOVE_RANGE = "Seçili Aralığı Listeden Çıkar"
VIDEO_BTN_CLEAR_REMOVE_RANGES = "Listeyi Temizle"
VIDEO_BTN_REMOVE_AND_MERGE = "Seçili Aralıkları At ve Kalanları Birleştir"
VIDEO_REMOVE_ITEM_FMT = "Atılacak: {start_clock} ({start:.2f} sn)  →  {end_clock} ({end:.2f} sn)"

VIDEO_BTN_ADD_MULTI = "Videoları Çoklu Seç ve Listeye Ekle..."
VIDEO_MERGE_HINT = "Birleştirilecek videoları çoklu seçip ekleyin, sırasını Yukarı/Aşağı taşıyarak belirleyin:"
VIDEO_MERGE_SUMMARY = "Listedeki Video: {count} adet   |   Toplam Birleşik Süre: {clock} ({seconds:.2f} sn)"
VIDEO_MERGE_ITEM_FMT = "{idx}. {name}   —   Süre: {clock} ({seconds:.2f} sn)  [{width}x{height}]"
VIDEO_BTN_MERGE_SAVE = "Listedeki Videoları Sırayla Birleştir ve Kaydet"
VIDEO_DLG_MERGE_SAVE_TITLE = "Birleştirilen Videoyu Kaydet"

# Hızlı Altyazı Gömme Sayfası (ALT-01..04)
SUB_PAGE_TITLE = "Hızlı Altyazı Gömme ve Biçim Dönüştürücü"
SUB_BTN_SELECT_VIDEO = "1. Video Dosyası Seç..."
SUB_NO_VIDEO = "Henüz video seçilmedi."
SUB_BTN_SELECT_SUB = "2. Altyazı Dosyası Seç (.srt / .lrc / .vtt)..."
SUB_NO_SUB = "Henüz altyazı seçilmedi."
SUB_FILE_FILTER = "Altyazı Dosyaları (*.srt *.lrc *.vtt)"
SUB_FILE_INFO = "Altyazı: {name}  |  Satır Sayısı: {count}"
SUB_BTN_CONVERT = "Altyazıyı Farklı Biçimde Kaydet (SRT / LRC / VTT)..."
SUB_DLG_CONVERT_TITLE = "Altyazıyı Dönüştür ve Kaydet"
SUB_CONVERT_FILTER = "SRT (*.srt);;LRC (*.lrc);;WebVTT (*.vtt)"

SUB_STYLE_GROUP_TITLE = "Dinamik Altyazı Görünümü ve Stil Ayarları"
SUB_LBL_FONT = "Yazı Tipi:"
SUB_BTN_ADD_FONT = "Font Ekle (.ttf/.otf)..."
SUB_FONT_FILTER = "Yazı Tipi Dosyaları (*.ttf *.otf)"
SUB_LBL_FONT_SIZE = "Boyut:"
SUB_BTN_PRIMARY_COLOR = "Yazı Rengi Seç"
SUB_BTN_OUTLINE_COLOR = "Çizgi Rengi Seç"
SUB_LBL_OUTLINE_WIDTH = "Dış Çizgi Kalınlığı:"
SUB_LBL_SHADOW = "Gölge:"
SUB_CHK_BOX = "Yazı Arkası Dikdörtgen Kutusu (Konteyner)"
SUB_BTN_BOX_COLOR = "Kutu Rengi Seç"
SUB_LBL_BOX_OPACITY = "Kutu Görünürlüğü (%):"
SUB_LBL_POSITION = "Konum:"
SUB_POS_BOTTOM = "Alt (bottom)"
SUB_POS_MIDDLE = "Orta (middle)"
SUB_POS_TOP = "Üst (top)"
SUB_LBL_MARGIN_V = "Kenar Boşluğu (px):"
SUB_LBL_FADE_IN = "Giriş Efekti (Fade-in ms):"
SUB_LBL_FADE_OUT = "Çıkış Efekti (Fade-out ms):"
SUB_BTN_RESET_DEFAULT = "↺ Varsayılana Dön"
SUB_CONFIRM_RESET_TITLE = "Altyazı Stilini Sıfırla"
SUB_CONFIRM_RESET_MSG = (
    "Altyazı görünüm ayarları klasik varsayılan değerlere "
    "(Noto Sans, 54 pt, Beyaz, Kalınlık 0, Alt, 60 px) döndürülsün mü?"
)

SUB_LBL_PREVIEW_START = "Önizleme Başlangıcı:"
SUB_BTN_PREVIEW = "▶ 5 sn Hızlı Önizleme Üret ve İzle"
SUB_BTN_BURN_SAVE = "Altyazıyı Videoya Kalıcı Göm ve Kaydet"
SUB_DLG_BURN_SAVE_TITLE = "Altyazılı Videoyu Kaydet"

# Sözleri Saniyeye Oturtma Sayfası (SOZ-01..08, AI-01..03)
BTN_AI_SETTINGS = "⚙ Yapay Zeka, API ve Kısayol Ayarları"
AI_DLG_TITLE = "Yapay Zeka, API Anahtarı ve Klavye Kısayolu Ayarları"
AI_TAB_MODEL = "1. 🤖 Yapay Zeka ve API Anahtarı"
AI_TAB_SHORTCUTS = "2. ⌨ Klavye Kısayolları"
AI_LBL_PROVIDER = "Sağlayıcı:"
AI_LBL_API_KEY = "Gemini API Anahtarı (.env):"
AI_PLACEHOLDER_API_KEY = "AIza... (Buraya Gemini API anahtarınızı yapıştırın)"
AI_BTN_SHOW_KEY = "👁 Göster"
AI_BTN_HIDE_KEY = "🙈 Gizle"
AI_SECURITY_NOTE = (
    "Güvenlik Notu: Girdiğiniz API anahtarı koda veya GitHub'a girmez; "
    "yalnızca bilgisayarınızdaki yerel .env dosyasına kaydedilir."
)
BTN_AI_QUOTA_INFO = "ℹ API Nerede Kullanılır?"
AI_QUOTA_INFO_TITLE = "Yapay Zeka (Gemini API) Kota ve Kullanım Bilgisi"
AI_QUOTA_INFO_FULL = (
    "• Google Gemini API kotası YALNIZCA iki noktada harcanır:\n"
    "  1) 'Sözleri Saniyeye Oturtma' ekranında şarkı + söz zamanlaması çıkarırken\n"
    "  2) Ayarlar penceresindeki 'Bağlantıyı Test Et / Modelleri Listele' düğmelerine basıldığında.\n\n"
    "• API anahtarı GİRMEDEN de 'Çok Kanallı Stüdyo', 'MP3 / Ses Kırpıcı & Birleştirici', "
    "'Video Kırpıcı & Birleştirici' ve 'Hızlı Altyazı Gömme' modüllerinin tamamı "
    "%100 yerel FFmpeg ile ücretsiz ve kotasız çalışır."
)
AI_LBL_MODEL = "Aktif Model Adı:"
AI_LBL_TIME_FMT = "Zamanlama Biçimi:"
AI_BTN_TEST_CONN = "Bağlantıyı Test Et"
AI_BTN_LIST_MODELS = "Kullanılabilir Modelleri Listele"
AI_BTN_SAVE_CONFIG = "💾 Ayarları ve Kısayolları Kaydet"
AI_MSG_SAVED = "API anahtarı (.env), model ayarları ve klavye kısayolları (app_config.json) kaydedildi."

SC_HINT = (
    "Aşağıdaki kutulara tıklayıp klavyeden yeni tuş kombinasyonuna basarak kendi "
    "kısayolunuzu belirleyebilirsiniz. Değişikliklerin geçerli olması için Kaydet'e basın."
)
SC_LBL_PLAY_PAUSE = "Oynat / Duraklat:"
SC_LBL_FULLSCREEN = "Videoyu Tam Ekran Yap / Çık:"
SC_LBL_DELETE_ITEM = "Seçili Klibi / Öğeyi Sil:"
SC_LBL_MOVE_UP = "Seçili Klibi Öne / Yukarı Taşı:"
SC_LBL_MOVE_DOWN = "Seçili Klibi Arkaya / Aşağı Taşı:"
SC_LBL_MUTE_CLIP = "Seçili Videonun Sesini Kapat / Aç (Mute):"
SC_LBL_SAVE_PROJECT = "Projeyi Kaydet:"
SC_LBL_PREVIEW_SCENE = "Tüm Sahneyi Önizle:"
SC_LBL_EXPORT_VIDEO = "Videoyu Bilgisayara İndir / Dışa Aktar:"
SC_LBL_SWITCH_VIEW = "Stüdyo Görünümünü Değiştir (Görünüm 1 ⇄ 2):"
SC_BTN_RESET_DEFAULTS = "↺ Varsayılana Sıfırla (Reset)"
SC_CONFIRM_RESET_TITLE = "Varsayılan Kısayollara Sıfırla"
SC_CONFIRM_RESET_MSG = "Tüm klavye kısayollarını varsayılan ayarlarına sıfırlamak istediğinize emin misiniz?"
SC_BTN_YES = "Evet"
SC_BTN_NO = "Hayır"
SC_MSG_RESET_DONE = "Tüm kısayollar varsayılan değerlerine döndürüldü. Kalıcı olması için Kaydet'e basın."

LYR_PAGE_TITLE = "Söz Çıkarma & Saniyeye Oturtma (Yapay Zeka ve Manuel Düzenleme)"
LYR_BTN_SELECT_TXT = "1. Söz Dosyası Seç (.txt — İsteğe Bağlı)..."
LYR_BTN_CLEAR_TXT = "Söz Dosyasını Kaldır (Yalnız Sesten Tahmin Et)"
LYR_NO_TXT = "İsteğe bağlı: .txt seçilmezse yapay zeka sözleri şarkıdan kendi tahmin eder (%100 doğruluk garantisi yoktur)."
LYR_TXT_FILTER = "Metin Dosyaları (*.txt)"
LYR_TXT_INFO = "Söz Dosyası: {name}  |  Söz Satırı: {lyrics}  |  Etiket Satırı: {tags}"
LYR_BTN_SELECT_AUDIO = "2. Şarkı Dosyası Seç..."
LYR_NO_AUDIO = "Henüz şarkı seçilmedi."
LYR_CHK_SHOW_TAGS = "Köşeli parantezli etiket satırlarını ([Verse], [Chorus] vb.) tabloda göster"
LYR_LBL_LANG_HINT = "Şarkı Dili İpucu:"
LYR_LANG_OPTIONS = (
    "Türkçe",
    "Kürtçe (Kurmancî)",
    "Kürtçe (Soranî)",
    "Japonca",
    "İngilizce",
    "Diğer",
)
LYR_BTN_ALIGN_AI = "🤖 Elindeki Sözleri Saniyeye Oturt (Yapay Zeka)"
LYR_BTN_TRANSCRIBE_AI = "✨ Şarkıdan Söz + Dakika/Saniye Tahmin Et (Yapay Zeka)"
LYR_CHK_TWO_PASS = "🎯 2 Aşamalı Hassas Zamanlama (Önce Söz → Sonra Hizala — 2 API Çağrısı)"
LYR_CHK_TWO_PASS_TIP = (
    "İşaretlenirse yapay zeka 1. adımda sözleri çıkarır, 2. adımda yalnızca başlangıç/bitiş "
    "saniyelerine odaklanarak tekrar hizalar (daha hassas zamanlama, ancak 2 API kotası kullanır)."
)
LYR_BTN_EXPAND_POPOUT = "⛶ Geniş Pencerede Gör / Düzenle"
LYR_POPOUT_TITLE = "Geniş Söz & Zamanlama Düzenleyici — Lirik Stüdyo"
LYR_POPOUT_HINT = (
    "Burada hem yapay zeka taslak metnini hem de tüm zamanlanmış söz satırlarını tam pencerede rahatça "
    "düzenleyebilirsiniz. Pencereyi büyütebilir, küçültebilir veya kapattığınızda değişiklikler anında ana ekrana geçer."
)
LYR_BTN_POPOUT_CLOSE = "✔ Düzenlemeyi Bitir ve Ana Ekrana Dön"
LYR_DRAFT_GROUP_TITLE = "Yapay Zekanın Bulduğu Taslak Sözler ve İnceleme Alanı"
LYR_DRAFT_WARNING = (
    "⚠ Dikkat: Yapay zekânın sesten tahmini %100 doğruluk garanti etmez; yanlış duyulan kelimeler veya "
    "zaman kaymaları olabilir. Gönderim öncesi aşağıdan veya tablodaki 'Söz Satırı' sütununa çift tıklayıp düzeltebilirsiniz."
)
LYR_BTN_APPLY_DRAFT_TEXT = "✔ Düzenlenen Taslak Metni Tabloya Aktar"
LYR_BTN_SAVE_TXT = "💾 Sözleri .txt İndir"
LYR_BTN_APPLY_MOOD = "🎨 Önerilen Tema Renklerini Stüdyoya Uygula"
LYR_MOOD_SUMMARY_FMT = "🎨 Müzik Havası / Tema Önerisi: {mood}  (Arka Plan: {bg} | Yazı: {fg})"

LYR_COL_NO = "#"
LYR_COL_START = "Başlangıç (Dk:Sn / Sn)"
LYR_COL_END = "Bitiş (Dk:Sn / Sn)"
LYR_COL_TEXT = "Söz Satırı"
LYR_COL_STATUS = "Durum / Uyarı"
LYR_STATUS_OK = "Tamam"
LYR_STATUS_TAG = "Etiket (Zamanlanmaz)"
LYR_STATUS_UNCERTAIN = "Zamanı belirsiz"

LYR_EDIT_GROUP_TITLE = "Seçili Söz Satırı Manuel Düzeltme Araçları (Satıra Tıklayınca O Saniyeden Çalar)"
LYR_BTN_SHIFT_M05 = "−0.5 sn"
LYR_BTN_SHIFT_M01 = "−0.1 sn"
LYR_BTN_SHIFT_P01 = "+0.1 sn"
LYR_BTN_SHIFT_P05 = "+0.5 sn"
LYR_LBL_BULK_SHIFT = "Seçili Satırdan İtibaren Toplu Kaydır (sn):"
LYR_BTN_BULK_APPLY = "Toplu Kaydır"
LYR_BTN_SHIFT_ALL_M10 = "⏪ Tümünü −1.0 sn"
LYR_BTN_SHIFT_ALL_P10 = "⏩ Tümünü +1.0 sn"
LYR_BTN_APPLY_MANUAL_TIMES = "Kutudaki Zamanları Satıra Uygula"

LYR_LBL_EXPORT_FMT = "İndirme Biçimi:"
LYR_BTN_EXPORT = "⬇ Zamanlı Sözleri Bilgisayara İndir (.srt / .lrc / .vtt)"
LYR_DLG_EXPORT_TITLE = "Zamanlanmış Sözleri Bilgisayara İndir / Kaydet"

# Çok Kanallı Stüdyo Sayfası (STU-01..08, PRJ-01..02)
STU_PAGE_TITLE = "Çok Kanallı Stüdyo (Görsel + Video + Müzik + Altyazı Birleştirici)"
STU_LBL_PROJECT_NAME = "Proje Adı:"
STU_DEFAULT_PROJECT_NAME = "Yeni Lirik Klip"
STU_LBL_RESOLUTION = "Çıktı Çözünürlüğü:"
STU_BTN_BG_COLOR = "Arka Plan Rengi Seç"
STU_BTN_SAVE_PROJ = "💾 Projeyi Kaydet..."
STU_BTN_OPEN_PROJ = "📂 Proje Aç..."
STU_BTN_RESET_PROJ = "🔄 Projeyi Sıfırla"
STU_CONFIRM_RESET_PROJ_TITLE = "Projeyi En Başa Sıfırla"
STU_CONFIRM_RESET_PROJ_MSG = (
    "Mevcut projedeki tüm medya havuzu, zaman çizelgesi, müzik ve altyazı "
    "temizlenip en başa sıfırlansın mı?"
)
STU_CONFIRM_LEAVE_EXPORT_MSG = (
    "Arka planda devam eden bir dışa aktarma işlemi var.\n"
    "Ana ekrana dönüp işlemi iptal etmek istiyor musunuz?"
)
STU_EXPORT_LOCKED_HINT = (
    "⏳ Şu anda dışa aktarma işlemi devam ediyor (%{pct} — {eta}). "
    "Lütfen bitmesini bekleyin veya İptal Et'e basın."
)
STU_BUSY_WAIT_WARN = (
    "Şu anda başka bir işlem ({job_name}) devam ediyor (%{pct}).\n"
    "Lütfen bitmesini bekleyin veya İptal Et düğmesine basın."
)
STU_PROJ_FILTER = "Lirik Stüdyo Projesi (*.json)"

STU_TAB_VISUAL = "1. 🖼 Görsel / Video Katmanı"
STU_TAB_AUDIO = "2. 🎵 Müzik Katmanı"
STU_TAB_SUBTITLE = "3. 💬 Altyazı ve Stil Katmanı"

STU_BTN_ADD_VISUALS = "Görsel veya Video Ekle (Çoklu Seçim)..."
STU_VISUAL_FILTER = "Görsel ve Videolar (*.jpg *.jpeg *.png *.bmp *.webp *.mp4 *.mkv *.mov *.avi *.webm)"
STU_BTN_FIT_TO_AUDIO = "⚖ Süreleri Şarkıya Oranla"
STU_COL_TYPE = "Tür"
STU_COL_NAME = "Dosya Adı"
STU_COL_DURATION = "Süre"
STU_COL_TRIM = "Kırpma Başlangıcı"
STU_COL_ZOOM = "Yavaş Zoom"
STU_COL_AUDIO = "Video Sesi"
STU_COL_TRANS = "Geçiş Efekti"

STU_LBL_CLIP_DUR = "Klip Süresi:"
STU_LBL_CLIP_TRIM = "Video Kırpma Başlangıcı:"
STU_CHK_CLIP_ZOOM = "Yavaş Yakınlaştırma (Zoom)"
STU_CHK_CLIP_MUTE = "🔇 Videonun Kendi Sesini Kapat (Arka Plan Videosu)"
STU_BTN_TOGGLE_MUTE = "🔇/🔊 Sesi Aç/Kapat"
STU_AUDIO_MUTED = "🔇 Kapalı"
STU_AUDIO_UNMUTED = "🔊 Açık"
STU_AUDIO_IMAGE_NA = "—"
STU_LBL_TRANS_TYPE = "Geçiş Türü:"
STU_LBL_TRANS_DUR = "Geçiş Süresi (sn):"
STU_BTN_APPLY_CLIP = "Seçili Klibe Uygula"
STU_BTN_APPLY_TRANS_ALL = "Geçişi Tüm Kliplere Uygula"
STU_LBL_TOTAL_VISUAL = (
    "Görsel Süresi: {v_clock} ({v_sec:.1f} sn)  |  Müzik Süresi: {a_clock} ({a_sec:.1f} sn)  |  "
    "Toplam Video Süresi (En Uzun Katman): {t_clock} ({t_sec:.1f} sn)  |  Klip: {count}"
)

STU_BTN_SWITCH_TO_TIMELINE = "🎬 Görünüm 2'ye Geç: Görsel Zaman Çizelgesi (Clipchamp Modu)"
STU_BTN_SWITCH_TO_CLASSIC = "📋 Görünüm 1'e Geç: Klasik Liste (Kolay Mod)"
STU_VIEW_BADGE_CLASSIC = "Aktif Görünüm: 1. Klasik Liste (Kolay Mod)"
STU_VIEW_BADGE_TIMELINE = "Aktif Görünüm: 2. Görsel Zaman Çizelgesi (Sürükle & Kırp Modu)"

STU_TL_TAB_MEDIA = "📁 Medyam"
STU_TL_TAB_TRANSITIONS = "✨ Geçişler"
STU_TL_TAB_SUBTITLES = "💬 Altyazı && Stil"
STU_TL_BTN_IMPORT_ALL = "➕ Medya Ekle..."
STU_TL_BTN_PRESET_BG = "✨ Hareketli Sahne ▾"
STU_TL_CHK_THUMBS = "🖼 Ön İzleme"
STU_TL_CHK_GRID = "⊞ Izgara / Grid"
STU_TL_BTN_ADD_TO_TL = "➕ Sahneye Ekle"
STU_TL_BTN_REMOVE_FROM_TL = "🗑 Çizelgeden Çıkar"
STU_TL_BTN_DELETE_FROM_POOL = "🗑 Havuzdan Sil"
STU_TL_FILTER_ALL = "Tümü"
STU_TL_FILTER_IMAGES = "🖼 Görseller"
STU_TL_FILTER_VIDEOS = "🎬 Videolar"
STU_TL_FILTER_PRESETS = "✨ Hareketli Sahneler"
STU_TL_FILTER_AUDIO_SUB = "🎵/💬 Müzik & Altyazı"
STU_TL_SORT_NEWEST = "Son Eklenen"
STU_TL_SORT_OLDEST = "Eski → Yeni"
STU_TL_SORT_AZ = "A → Z"
STU_TL_SORT_ZA = "Z → A"
STU_TL_ALL_MEDIA_FILTER = (
    "Tüm Stüdyo Medyaları (*.jpg *.jpeg *.png *.bmp *.webp *.mp4 *.mkv *.mov *.avi *.webm "
    "*.mp3 *.wav *.m4a *.flac *.srt *.lrc *.vtt)"
)
STU_TL_HINT_DRAG = (
    "İpucu: Sağ kenardan süre ayarlayın, ortasından sürükleyip sıralayın, 🔇/🔊 ile video sesini açıp kapatın; "
    "soldaki Geçişler'den klip arasına sürükleyip bırakın (silmek için Delete)."
)
STU_TL_ZOOM_IN = "🔍+ Yakınlaştır"
STU_TL_ZOOM_OUT = "🔍− Uzaklaştır"
STU_TL_ZOOM_FIT = "↔ Sığdır"
STU_TL_PAN_LEFT = "◀ Geri Kaydır"
STU_TL_PAN_RIGHT = "İleri Kaydır ▶"
STU_TL_TRACK_SUB = "💬 Altyazı"
STU_TL_TRACK_VIS = "🎬 Görsel/Video"
STU_TL_TRACK_AUD = "🎵 Müzik"
STU_TL_BLACK_GAP_TEXT = "⬛ Siyah / Arka Plan ({sec:.1f} sn — Müzik Devam Ediyor, Görsel Ekleyebilirsiniz)"

STU_BTN_SELECT_MUSIC = "Müzik Dosyası Seç..."
STU_BTN_CLEAR_MUSIC = "Müziği Kaldır"
STU_NO_MUSIC = "Henüz müzik eklenmedi."
STU_MUSIC_INFO = "Müzik: {name}   |   Toplam Süre: {clock} ({seconds:.2f} sn)"
STU_LBL_MUSIC_TRIM = "Müzik Başlangıç Kırpması:"
STU_LBL_MUSIC_VOL = "Ses Seviyesi (Çarpan):"

STU_BTN_SELECT_SUB = "Altyazı Dosyası Seç (.srt / .lrc / .vtt)..."
STU_BTN_CLEAR_SUB = "Altyazıyı Kaldır"
STU_NO_SUB = "Henüz altyazı eklenmedi."
STU_LBL_SUB_OFFSET = "Altyazı Zaman Kaydırma (±sn):"

STU_BTN_PREVIEW_FULL = "▶ Tüm Sahneyi Önizle"
STU_CHK_AUTO_PREVIEW = "⚡ Değişiklikte Otomatik Önizle"
STU_PREV_QUAL_360 = "Önizleme: 360p (Hızlı)"
STU_PREV_QUAL_480 = "Önizleme: 480p (Orta)"
STU_PREV_QUAL_720 = "Önizleme: 720p (Net)"
STU_PREV_QUALITY_HINT = (
    "ℹ Önizleme hız için düşük çözünürlükte gösterilir; "
    "bilgisayara indirirken seçtiğiniz tam çözünürlükte (ör. 1080p / 4K) üretilir."
)
STU_LBL_FILL_MODE = "Kare:"
STU_FILL_CONTAIN = "Tam Sığdır"
STU_FILL_COVER = "Kenarsız Doldur"
STU_BTN_EXPORT_VIDEO_FMT = "⬇ Videoyu Bilgisayara İndir / Dışa Aktar ({res} MP4)"
STU_BTN_EXPORT_VIDEO = STU_BTN_EXPORT_VIDEO_FMT.format(res="1080p")
STU_LBL_TRANS_DUR_SHORT = "Geçiş Süresi (sn):"
STU_TL_DROP_TRANS_HINT = (
    "İpucu: Kliplerin sağ kenarından süreyi ayarlayın, ortasından sürükleyip sıralayın, "
    "video üzerindeki 🔇/🔊 simgesiyle sesi açıp kapatın; soldaki Geçişler sekmesinden "
    "bir geçişi klibin üstüne veya mor [⇄] kutusuna sürükleyip bırakabilirsiniz (silmek için Delete)."
)
STU_DLG_EXPORT_TITLE = "Stüdyo Videosunu Bilgisayara İndir / Kaydet"

# Mevcut / Kayıtlı Projeler Sayfası (PRJ-01, PRJ-02)
PRJ_PAGE_TITLE = "Mevcut ve Son Kayıtlı Projeler"
PRJ_BTN_NEW = "✨ Yeni Boş Proje Başlat"
PRJ_BTN_OPEN_DISK = "📂 Bilgisayardan Aç (.json)..."
PRJ_BTN_OPEN_SELECTED = "▶ Stüdyoda Aç"
PRJ_BTN_OPEN_FOLDER = "📁 Klasörüne Git"
PRJ_BTN_DELETE_SELECTED = "🗑 Seçiliyi Sil"
PRJ_BTN_CLEAR_ALL = "🧹 Tüm Listeyi Temizle"
PRJ_BTN_REFRESH = "🔄 Yenile"
PRJ_CONFIRM_DELETE_TITLE = "Kayıtlı Projeyi Sil"
PRJ_CONFIRM_DELETE_MSG = "'{name}' projesi listeden kaldırılsın mı?"
PRJ_CONFIRM_CLEAR_TITLE = "Tüm Kayıtları Temizle"
PRJ_CONFIRM_CLEAR_MSG = "Kayıtlı son projeler listesindeki tüm öğeler temizlensin mi? (Emin misiniz?)"
PRJ_COL_NAME = "Proje Adı"
PRJ_COL_PATH = "Dosya Yolu"
PRJ_COL_DATE = "Son Güncelleme"
PRJ_MSG_MISSING_FILES = "Proje açıldı ancak şu dosyalar diskte bulunamadı:\n\n{files}"



