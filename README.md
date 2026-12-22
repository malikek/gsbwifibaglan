# GSB Wi-Fi Oto-Giriş (Windows 11)

Windows 11 için geliştirilmiş, tarayıcı açmadan **GSB Wi-Fi (`wifi.gsb.gov.tr`)** captive portalına otomatik oturum açan ve tek tıkla oturumu sonlandırabilen sade masaüstü + sistem tepsisi (system tray) uygulaması.

## Özellikler

- **Tarayıcı açmadan otomatik giriş:** İnternet bağlantısını periyodik olarak (`30 sn`) kontrol eder, captive portal algılandığında kayıtlı bilgilerle otomatik oturum açar.
- **Tek tıkla oturum sonlandırma:** Portal üzerindeki PrimeFaces **`Oturumu Sonlandır`** isteğini ve web çıkışını (`/logout`) doğrudan göndererek bağlantıyı güvenli şekilde keser ve otomatik girişi duraklatır.
- **Konsolsuz sade arayüz (`tkinter`):**
  - Canlı bağlantı durumu rozeti (`İnternet Aktif`, `Giriş Gerekli`, `Giriş Başarısız`, `Çıkış Yapıldı`, `Ağ Yok`)
  - Anlık bilgi şeridi ve zaman damgalı **Bilgi Mesajları** akışı
  - Şifre göster/gizle destekli hesap bilgileri yönetimi
- **Sistem tepsisi (`pystray`):** Pencere kapatıldığında (`X`) uygulama kapanmaz, saatin yanına gizlenerek arka planda çalışmaya devam eder.
- **Güvenli kimlik saklama:** Kullanıcı adı ve şifre hiçbir zaman düz metin dosyalarına yazılmaz veya loglanmaz; **Windows Credential Manager** (`keyring`) üzerinde saklanır.
- **Hata koruması:** Art arda 3 başarısız girişten sonra hesap kilitlemeyi önlemek için otomatik denemeyi duraklatır.

## Gereksinimler

- Windows 10 / 11
- Python 3.11+

## Kurulum ve Çalıştırma

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Konsol penceresi olmadan başlatmak için:

```powershell
pythonw main.py
```

Geliştirme / hata ayıklama sırasında terminal loglarını görmek için:

```powershell
python main.py
```

## Tek Dosya `.exe` Derleme

Sanal ortam aktifken:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

Derleme tamamlandığında konsolsuz, ikonlu tek dosya uygulama `dist\GSB-WiFi-OtoGiris.exe` konumunda oluşturulur.

> **İpucu:** Windows açılışında otomatik başlaması için `.exe` dosyasının kısayolunu `Win + R` → `shell:startup` klasörüne ekleyebilirsiniz.

## Proje Yapısı

```text
.
├── main.py              # Uygulama giriş noktası ve arka plan kontrol döngüsü
├── gui_app.py           # Sade tkinter masaüstü arayüzü
├── tray_app.py          # Windows sistem tepsisi (pystray + Pillow)
├── portal_client.py     # wifi.gsb.gov.tr giriş, çıkış ve captive portal kontrolü
├── credentials.py       # Windows Credential Manager (keyring) yönetimi
├── build_exe.ps1        # PyInstaller tek dosya .exe derleme scripti
├── requirements.txt     # Python bağımlılıkları
├── .gitignore           # Git hariç tutma kuralları
├── LICENSE              # MIT Lisansı
└── README.md            # Proje dokümantasyonu
```

## Güvenlik Notu

- Kimlik bilgileri yalnızca yerel cihazdaki **Windows Credential Manager** kasasında tutulur.
- Oturum çerezleri (`JSESSIONID` vb.) bellekte geçici olarak yönetilir, diske kaydedilmez.
- SSL doğrulama istisnası (`verify=False`) yalnızca `wifi.gsb.gov.tr` portal alan adı için uygulanır.

## Lisans

Bu proje [MIT Lisansı](LICENSE) ile lisanslanmıştır.
