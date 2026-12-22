<p align="center">
  <img src="assets/banner.svg" alt="GSB Wi-Fi Oto-Giriş" width="100%">
</p>

# GSB Wi-Fi Oto-Giriş (Windows 10 / 11)

Windows 10 / 11 (64-bit) için geliştirilmiş, tarayıcı açmadan **GSB Wi-Fi (`wifi.gsb.gov.tr`)** captive portalına otomatik oturum açan ve tek tıkla oturumu sonlandırabilen sade masaüstü + sistem tepsisi (system tray) uygulaması.

## Hızlı Kullanım (Kurulum Gerektirmez)

Python veya herhangi bir sanal ortam kurmanıza gerek yoktur:

1. [**Releases**](https://github.com/malikek/gsbwifibaglan/releases) sayfasından en güncel **`GSB-WiFi-OtoGiris.exe`** dosyasını indirin.
2. Dosyaya çift tıklayarak uygulamayı açın.
3. Kullanıcı adınızı (T.C. kimlik no) ve GSB Wi-Fi şifrenizi girip **`Bağlan / Giriş Yap`** butonuna basın.
4. Pencereyi `X` ile kapatsanız bile uygulama saatin yanındaki **sistem tepsisinde** çalışmaya devam eder ve oturum düştüğünde otomatik yeniden giriş yapar.

> **Windows açılışında otomatik başlatma:** İndirdiğiniz `GSB-WiFi-OtoGiris.exe` dosyasının kısayolunu `Win + R` → `shell:startup` klasörüne ekleyebilirsiniz.
>
> **SmartScreen uyarısı:** Uygulama açık kaynaklı ve şu an kod imzasız bir `.exe` olduğundan ilk çalıştırmada Windows SmartScreen *"Bilinmeyen yayımcı"* uyarısı gösterebilir. `Ek bilgi → Yine de çalıştır` diyerek açabilir veya kaynak koddan kendiniz derleyebilirsiniz. Ayrıntılar için [Code Signing & Privacy Policy](CODE_SIGNING_POLICY.md).

## Özellikler

- **Tarayıcı açmadan otomatik giriş:** İnternet bağlantısını periyodik olarak (`30 sn`) kontrol eder, captive portal algılandığında kayıtlı bilgilerle otomatik oturum açar.
- **Tek tıkla oturum sonlandırma:** Portal üzerindeki **`Oturumu Sonlandır`** ve `/logout` isteklerini doğrudan göndererek bağlantıyı güvenli şekilde keser ve otomatik girişi duraklatır.
- **Sade masaüstü arayüzü:**
  - Canlı bağlantı durumu rozeti (`İnternet Aktif`, `Giriş Gerekli`, `Giriş Başarısız`, `Çıkış Yapıldı`, `Ağ Yok`)
  - Anlık bilgi şeridi ve zaman damgalı **Bilgi Mesajları** akışı
  - Şifre göster/gizle destekli hesap bilgileri yönetimi
- **Sistem tepsisi desteği:** Arka planda sessizce çalışır; sağ tık menüsünden arayüze, giriş/çıkış işlemlerine ve kapatmaya erişilir.
- **Güvenli kimlik saklama:** Kullanıcı adı ve şifre hiçbir zaman düz metin dosyalarına yazılmaz veya loglanmaz; **Windows Credential Manager** üzerinde saklanır.
- **Hata koruması:** Art arda 3 başarısız girişten sonra hesap kilitlemeyi önlemek için otomatik denemeyi duraklatır.

## Güvenlik Notu

- Kimlik bilgileri yalnızca yerel cihazdaki **Windows Credential Manager** kasasında tutulur.
- Oturum çerezleri (`JSESSIONID` vb.) bellekte geçici olarak yönetilir, diske kaydedilmez.
- SSL doğrulama istisnası (`verify=False`) yalnızca `wifi.gsb.gov.tr` portal alan adı için uygulanır.

## Geliştiriciler İçin (Kaynak Koddan Çalıştırma / `.exe` Derleme)

Kaynak kod üzerinde değişiklik yapmak veya `.exe` dosyasını kendiniz derlemek isterseniz (Python 3.11+):

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

Tek dosya `.exe` üretmek için:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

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
├── assets/
│   └── banner.svg       # GitHub README kapak görseli
├── .gitignore           # Git hariç tutma kuralları
├── LICENSE              # MIT Lisansı
└── README.md            # Proje dokümantasyonu
```

## Code Signing

Free code signing provided by [SignPath.io](https://signpath.io/), certificate by [SignPath Foundation](https://signpath.org/) *(başvuru / onay sürecinde)*.

Ayrıntılar ve gizlilik politikası için [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md) dosyasını inceleyebilirsiniz.

## Lisans

Bu proje [MIT Lisansı](LICENSE) ile lisanslanmıştır.
