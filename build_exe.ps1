$ErrorActionPreference = "Stop"

Write-Host "1/3 - PyInstaller kontrol ediliyor..." -ForegroundColor Cyan
python -m pip install --upgrade pyinstaller

Write-Host "2/3 - Uygulama ikonu (app_icon.ico) olusturuluyor..." -ForegroundColor Cyan
python -c "from portal_client import ConnectionState; from tray_app import create_status_icon; img = create_status_icon(ConnectionState.ONLINE, size=256); img.save('app_icon.ico', format='ICO', sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])"

Write-Host "3/3 - Temiz tek dosya .exe derleniyor..." -ForegroundColor Cyan
python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name "GSB-WiFi-OtoGiris" `
    --icon "app_icon.ico" `
    --hidden-import "pystray._win32" `
    --hidden-import "keyring.backends.Windows" `
    --collect-submodules "keyring" `
    --collect-submodules "win32ctypes" `
    --collect-data "keyring" `
    main.py

Write-Host ""
Write-Host "Tamamlandi! EXE dosyasi burada:" -ForegroundColor Green
Write-Host "  $(Join-Path (Get-Location) 'dist\GSB-WiFi-OtoGiris.exe')" -ForegroundColor Yellow
