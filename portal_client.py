"""GSB Wi-Fi captive portal istemcisi (wifi.gsb.gov.tr)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import logging
import time
from typing import Callable, Dict, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
import requests
import urllib3

from credentials import Credentials

logger = logging.getLogger(__name__)

# --- GSB Portal Konfigürasyonu ---
PORTAL_HOST = "wifi.gsb.gov.tr"
PORTAL_BASE_URL = f"https://{PORTAL_HOST}"
LOGIN_PAGE_URL = f"{PORTAL_BASE_URL}/login.html"
LOGIN_POST_URL = f"{PORTAL_BASE_URL}/j_spring_security_check"
# GSB Wi-Fi gerçek çıkış adresi (/logout -> 302 -> /cikisSon.html?logout=1 -> 3 sn -> /login.html?logout=1)
DEFAULT_LOGOUT_URL = f"{PORTAL_BASE_URL}/logout"

# Captive portal kontrol adresleri
CAPTIVE_CHECK_URL = "http://detectportal.firefox.com/success.txt"
CAPTIVE_FALLBACK_URL = "http://neverssl.com"
CAPTIVE_EXPECTED_TEXT = "success"

DEFAULT_TIMEOUT = 10.0

# GSB portal sertifika uyarısını bastırırken yalnızca portal alan adı için verify=False kullanılır.
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class ConnectionState(Enum):
    """Ağ ve portal oturum durumu."""

    ONLINE = "İnternet Aktif"
    PORTAL_LOGIN_REQUIRED = "Giriş Gerekli"
    MAX_DEVICES_REACHED = "Başka Cihazda Açık"
    LOGIN_FAILED = "Giriş Başarısız"
    NO_NETWORK = "Ağ Yok / Ulaşılamıyor"
    LOGGED_OUT = "Çıkış Yapıldı"
    NO_CREDENTIALS = "Kimlik Bilgisi Eksik"


@dataclass(frozen=True)
class ActiveDeviceSession:
    """maksimumCihazHakkiDolu.html sayfasında listelenen diğer cihaz oturumu."""

    start_time: str
    mac_address: str
    action_url: str
    form_id: str
    button_id: str
    hidden_fields: Dict[str, str]


@dataclass(frozen=True)
class PortalResult:
    """Portal işlem sonucu."""

    state: ConnectionState
    message: str
    active_device: Optional[ActiveDeviceSession] = None


class GsbPortalClient:
    """wifi.gsb.gov.tr için oturum açma, kontrol etme ve çıkış yapma istemcisi."""

    def __init__(self, timeout: float = DEFAULT_TIMEOUT) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
                "Accept": (
                    "text/html,application/xhtml+xml,application/xml;q=0.9,"
                    "image/avif,image/webp,*/*;q=0.8"
                ),
                "Accept-Language": "tr,en-US;q=0.9,en;q=0.8",
            }
        )

    def _is_portal_url(self, url: str) -> bool:
        parsed = urlparse(url)
        return (parsed.hostname or "").lower() == PORTAL_HOST

    def _verify_for_url(self, url: str) -> bool:
        # Yalnızca portal domain'i için SSL doğrulaması devre dışı bırakılır.
        return not self._is_portal_url(url)

    def check_internet(self) -> ConnectionState:
        """Captive portal kontrolü yaparak internet erişiminin açık olup olmadığını belirler."""
        probe_headers = {
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Connection": "close",
        }
        try:
            response = requests.get(
                CAPTIVE_CHECK_URL,
                headers=probe_headers,
                timeout=self.timeout,
                allow_redirects=False,
            )
            if (
                response.status_code == 200
                and response.text.strip().lower() == CAPTIVE_EXPECTED_TEXT
            ):
                return ConnectionState.ONLINE

            if response.is_redirect or response.status_code in (301, 302, 303, 307, 308):
                return ConnectionState.PORTAL_LOGIN_REQUIRED

            # Beklenmedik bir içerik döndüyse captive portal araya girmiş olabilir.
            if PORTAL_HOST in response.text or "j_spring_security_check" in response.text:
                return ConnectionState.PORTAL_LOGIN_REQUIRED

        except requests.exceptions.RequestException as exc:
            logger.debug("Birincil captive portal kontrolü başarısız: %s", exc)

        # Yedek kontrol: neverssl.com
        try:
            fallback = requests.get(
                CAPTIVE_FALLBACK_URL,
                headers=probe_headers,
                timeout=self.timeout,
                allow_redirects=True,
                verify=True,
            )
            if self._is_portal_url(fallback.url) or "j_spring_security_check" in fallback.text:
                return ConnectionState.PORTAL_LOGIN_REQUIRED
            if fallback.status_code == 200:
                return ConnectionState.ONLINE
            return ConnectionState.NO_NETWORK
        except requests.exceptions.SSLError:
            return ConnectionState.PORTAL_LOGIN_REQUIRED
        except requests.exceptions.RequestException as exc:
            logger.warning("Ağ bağlantısı kontrol edilemedi: %s", exc)
            return ConnectionState.NO_NETWORK

    def _extract_login_form(self, html: str, base_url: str) -> tuple[str, Dict[str, str]]:
        """Giriş sayfası HTML'inden action URL ve varsa gizli form alanlarını çıkarır."""
        soup = BeautifulSoup(html, "html.parser")
        form = soup.find("form", attrs={"name": "f"})
        if form is None:
            form = soup.find(
                "form",
                action=lambda value: isinstance(value, str)
                and "j_spring_security_check" in value,
            )

        action_url = LOGIN_POST_URL
        hidden_fields: Dict[str, str] = {}

        if form is not None:
            raw_action = form.get("action")
            if isinstance(raw_action, str) and raw_action.strip():
                action_url = urljoin(base_url, raw_action.strip())

            for hidden in form.find_all("input", attrs={"type": "hidden"}):
                name = hidden.get("name")
                if isinstance(name, str) and name:
                    value = hidden.get("value")
                    hidden_fields[name] = value if isinstance(value, str) else ""

        return action_url, hidden_fields

    def _extract_end_session_form(
        self, html: str, base_url: str
    ) -> Optional[tuple[str, Dict[str, str]]]:
        """Ana sayfadaki 'Oturumu Sonlandır' PrimeFaces AJAX formunu ve ViewState'i ayrıştırır."""
        soup = BeautifulSoup(html, "html.parser")
        form = soup.find("form", attrs={"id": "servisUpdateForm"})
        if form is None:
            for candidate in soup.find_all("form"):
                if "oturumu sonlandır" in candidate.get_text(" ", strip=True).lower():
                    form = candidate
                    break
        if form is None:
            return None

        raw_action = form.get("action")
        action_url = (
            urljoin(base_url, raw_action.strip())
            if isinstance(raw_action, str) and raw_action.strip()
            else f"{PORTAL_BASE_URL}/index.html"
        )

        button_id = "servisUpdateForm:j_idt127"
        for btn in form.find_all("button"):
            btn_text = btn.get_text(" ", strip=True).lower()
            if "oturumu sonlandır" in btn_text or "end session" in btn_text or "çıkış" in btn_text:
                name_or_id = btn.get("name") or btn.get("id")
                if isinstance(name_or_id, str) and name_or_id.strip():
                    button_id = name_or_id.strip()
                    break

        payload: Dict[str, str] = {
            "javax.faces.partial.ajax": "true",
            "javax.faces.source": button_id,
            "javax.faces.partial.execute": "@all",
            button_id: button_id,
        }

        for hidden in form.find_all("input", attrs={"type": "hidden"}):
            name = hidden.get("name")
            if isinstance(name, str) and name:
                value = hidden.get("value")
                payload[name] = value if isinstance(value, str) else ""

        return action_url, payload

    def _extract_max_device_session(
        self, html: str, base_url: str
    ) -> Optional[ActiveDeviceSession]:
        """maksimumCihazHakkiDolu.html sayfasındaki aktif cihaz bilgisini ve sonlandırma formunu okur."""
        soup = BeautifulSoup(html, "html.parser")
        tbody = soup.find("tbody", class_="ui-datatable-data")
        if tbody is None:
            tbody = soup.find("tbody", id=lambda v: isinstance(v, str) and v.endswith("_data"))

        start_time = "Bilinmiyor"
        mac_address = "Bilinmiyor"
        form = None

        if tbody is not None:
            row = tbody.find("tr", attrs={"role": "row"}) or tbody.find("tr")
            if row is not None:
                cells = row.find_all("td")
                if len(cells) >= 2:
                    start_time = cells[0].get_text(" ", strip=True) or start_time
                    mac_address = cells[1].get_text(" ", strip=True) or mac_address
                form = row.find("form")

        if form is None:
            for candidate in soup.find_all("form"):
                if "sonlandır" in candidate.get_text(" ", strip=True).lower():
                    form = candidate
                    break

        if form is None:
            return None

        raw_action = form.get("action")
        action_url = (
            urljoin(base_url, raw_action.strip())
            if isinstance(raw_action, str) and raw_action.strip()
            else f"{PORTAL_BASE_URL}/maksimumCihazHakkiDolu.html"
        )
        form_id = str(form.get("id") or form.get("name") or "").strip()

        button_id = ""
        for btn in form.find_all("button"):
            btn_type = str(btn.get("type", "")).lower()
            btn_text = btn.get_text(" ", strip=True).lower()
            if btn_type == "submit" or "sonlandır" in btn_text or "terminate" in btn_text:
                button_id = str(btn.get("name") or btn.get("id") or "").strip()
                if button_id:
                    break

        if not form_id or not button_id:
            return None

        hidden_fields: Dict[str, str] = {}
        for hidden in form.find_all("input", attrs={"type": "hidden"}):
            name = hidden.get("name")
            if isinstance(name, str) and name:
                value = hidden.get("value")
                hidden_fields[name] = value if isinstance(value, str) else ""

        return ActiveDeviceSession(
            start_time=start_time,
            mac_address=mac_address,
            action_url=action_url,
            form_id=form_id,
            button_id=button_id,
            hidden_fields=hidden_fields,
        )

    def _is_max_devices_page(self, response: requests.Response) -> bool:
        url_lower = response.url.lower()
        body_lower = response.text.lower()
        return (
            "maksimumcihazhakkidolu" in url_lower
            or "maksimum giriş sayısına ulaştınız" in body_lower
            or "maksimum cihaz hakkı dolu" in body_lower
        )

    def _detect_login_error(self, response: requests.Response) -> Optional[str]:
        """Giriş sonrası yanıtın hata içerip içermediğini kontrol eder."""
        final_url = response.url.lower()
        body_lower = response.text.lower()

        if "login.html" in final_url and "error" in final_url:
            return "Kullanıcı adı veya şifre hatalı."

        soup = BeautifulSoup(response.text, "html.parser")
        if soup.find("input", attrs={"name": "j_password"}) is not None:
            for cls in ("myinfo", "ui-messages-error-summary", "error"):
                elem = soup.find(class_=cls)
                if elem:
                    msg = elem.get_text(" ", strip=True)
                    if msg:
                        return msg
            if "hatalı" in body_lower or "geçersiz" in body_lower or "yanlış" in body_lower:
                return "Kullanıcı adı veya şifre hatalı."
            return "Giriş sayfasına geri yönlendirildi; bilgiler reddedilmiş olabilir."

        return None

    def login(
        self,
        credentials: Credentials,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> PortalResult:
        """Portal sayfasını çekip oturum açma POST isteğini gönderir."""

        def emit(msg: str) -> None:
            if on_status is not None:
                on_status(msg)

        logger.info("GSB Wi-Fi portalına giriş deneniyor...")
        emit("Portal sayfası açılıyor...")

        try:
            page_response = self.session.get(
                LOGIN_PAGE_URL,
                timeout=self.timeout,
                verify=self._verify_for_url(LOGIN_PAGE_URL),
                allow_redirects=True,
            )
            page_response.raise_for_status()
        except requests.exceptions.SSLError as exc:
            logger.error("Portal SSL hatası: %s", exc)
            return PortalResult(ConnectionState.NO_NETWORK, "Portal SSL bağlantısı kurulamadı.")
        except requests.exceptions.Timeout:
            logger.error("Portal giriş sayfası zaman aşımına uğradı.")
            return PortalResult(
                ConnectionState.NO_NETWORK,
                "Portal yanıt vermedi (zaman aşımı). Açık olan VPN veya DNS varsa kapatıp tekrar deneyin.",
            )
        except requests.exceptions.RequestException as exc:
            logger.error("Portal giriş sayfasına ulaşılamadı: %s", exc)
            return PortalResult(
                ConnectionState.NO_NETWORK,
                "Portal sayfasına ulaşılamadı. Açık olan VPN veya DNS varsa kapatıp tekrar deneyin.",
            )

        action_url, form_data = self._extract_login_form(page_response.text, page_response.url)
        form_data.update(
            {
                "j_username": credentials.username,
                "j_password": credentials.password,
                "submit": "Giriş",
            }
        )

        post_headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": PORTAL_BASE_URL,
            "Referer": page_response.url,
        }

        emit("Bağlantı deneniyor, giriş isteği gönderiliyor...")
        try:
            login_response = self.session.post(
                action_url,
                data=form_data,
                headers=post_headers,
                timeout=self.timeout,
                verify=self._verify_for_url(action_url),
                allow_redirects=True,
            )
        except requests.exceptions.SSLError as exc:
            logger.error("Giriş isteğinde SSL hatası: %s", exc)
            return PortalResult(ConnectionState.NO_NETWORK, "Giriş sırasında SSL hatası oluştu.")
        except requests.exceptions.Timeout:
            logger.error("Giriş isteği zaman aşımına uğradı.")
            return PortalResult(ConnectionState.NO_NETWORK, "Giriş isteği zaman aşımına uğradı.")
        except requests.exceptions.RequestException as exc:
            logger.error("Giriş isteği başarısız: %s", exc)
            return PortalResult(ConnectionState.NO_NETWORK, "Giriş isteği gönderilemedi.")

        if self._is_max_devices_page(login_response):
            active_device = self._extract_max_device_session(
                login_response.text, login_response.url
            )
            logger.warning("Maksimum cihaz hakkı dolu (başka cihazda aktif oturum var).")
            detail = "Başka bir cihazda aktif oturum var."
            if active_device is not None:
                detail = (
                    f"Başka cihazda aktif oturum var "
                    f"(MAC: {active_device.mac_address}, {active_device.start_time})."
                )
            return PortalResult(
                ConnectionState.MAX_DEVICES_REACHED,
                detail,
                active_device=active_device,
            )

        error_message = self._detect_login_error(login_response)
        if error_message:
            logger.warning("Portal girişi reddedildi: %s", error_message)
            return PortalResult(ConnectionState.LOGIN_FAILED, error_message)

        emit("İnternet bağlantısı doğrulanıyor...")
        # Son kontrol: internet gerçekten açıldı mı?
        state = self.check_internet()
        if state == ConnectionState.ONLINE:
            logger.info("GSB Wi-Fi oturumu başarıyla açıldı.")
            return PortalResult(ConnectionState.ONLINE, "Oturum başarıyla açıldı.")

        if login_response.status_code == 200 and self._is_portal_url(login_response.url):
            logger.info("Portal yanıtı alındı; bağlantı kısa süre içinde aktifleşebilir.")
            return PortalResult(
                state,
                "Giriş yanıtı alındı ancak internet henüz doğrulanamadı.",
            )

        logger.warning("Giriş sonrası bağlantı durumu: %s", state.value)
        return PortalResult(ConnectionState.LOGIN_FAILED, f"Bağlantı durumu: {state.value}")

    def _send_logout_request(self, logout_url: str) -> requests.Response:
        return self.session.get(
            logout_url,
            headers={"Referer": f"{PORTAL_BASE_URL}/"},
            timeout=self.timeout,
            verify=self._verify_for_url(logout_url),
            allow_redirects=True,
        )

    def _authenticate_portal_session(self, credentials: Credentials) -> Optional[requests.Response]:
        """Portal üzerinde aktif web oturumu (JSESSIONID) açar ve ana sayfa yanıtını döndürür."""
        page_resp = self.session.get(
            LOGIN_PAGE_URL,
            timeout=self.timeout,
            verify=self._verify_for_url(LOGIN_PAGE_URL),
            allow_redirects=True,
        )
        page_resp.raise_for_status()

        action_url, form_data = self._extract_login_form(page_resp.text, page_resp.url)
        form_data.update(
            {
                "j_username": credentials.username,
                "j_password": credentials.password,
                "submit": "Giriş",
            }
        )
        return self.session.post(
            action_url,
            data=form_data,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": PORTAL_BASE_URL,
                "Referer": page_resp.url,
            },
            timeout=self.timeout,
            verify=self._verify_for_url(action_url),
            allow_redirects=True,
        )

    def _wait_for_disconnect(self, max_wait_seconds: float = 10.0) -> ConnectionState:
        """Çıkış sonrası GSB güvenlik duvarının oturumu düşürmesini kısa süre bekler."""
        deadline = time.monotonic() + max_wait_seconds
        state = ConnectionState.ONLINE
        while time.monotonic() < deadline:
            time.sleep(2.0)
            state = self.check_internet()
            if state != ConnectionState.ONLINE:
                return state
        return state

    def _run_end_session_sequence(
        self,
        credentials: Optional[Credentials],
        force_reauth: bool,
        emit: Callable[[str], None],
    ) -> None:
        """Portalda 'Oturumu Sonlandır' AJAX POST + /logout adımlarını çalıştırır."""
        end_form: Optional[tuple[str, Dict[str, str]]] = None

        if force_reauth and credentials is not None:
            self.session.cookies.clear()
            emit("Oturum yenilenip tekrar çıkış deneniyor...")
            logger.info("Çıkış için yeni portal oturumu açılıyor (retry).")
            auth_resp = self._authenticate_portal_session(credentials)
            if auth_resp is not None:
                end_form = self._extract_end_session_form(auth_resp.text, auth_resp.url)
        else:
            home_resp = self.session.get(
                f"{PORTAL_BASE_URL}/",
                timeout=self.timeout,
                verify=self._verify_for_url(PORTAL_BASE_URL),
                allow_redirects=True,
            )
            end_form = self._extract_end_session_form(home_resp.text, home_resp.url)

        if end_form is None and credentials is not None:
            emit("Portal oturumu senkronize ediliyor...")
            logger.info("Oturumu Sonlandır formu bulunamadı; portal oturumu yenileniyor.")
            auth_resp = self._authenticate_portal_session(credentials)
            if auth_resp is not None:
                end_form = self._extract_end_session_form(auth_resp.text, auth_resp.url)
                if end_form is None:
                    home_resp = self.session.get(
                        f"{PORTAL_BASE_URL}/",
                        timeout=self.timeout,
                        verify=self._verify_for_url(PORTAL_BASE_URL),
                        allow_redirects=True,
                    )
                    end_form = self._extract_end_session_form(home_resp.text, home_resp.url)

        if end_form is not None:
            action_url, ajax_payload = end_form
            emit("Oturumu Sonlandır isteği gönderiliyor...")
            logger.info(
                "Oturumu Sonlandır AJAX POST gönderiliyor: %s (source=%s)",
                action_url,
                ajax_payload.get("javax.faces.source"),
            )
            ajax_resp = self.session.post(
                action_url,
                data=ajax_payload,
                headers={
                    "Accept": "application/xml, text/xml, */*; q=0.01",
                    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                    "Faces-Request": "partial/ajax",
                    "X-Requested-With": "XMLHttpRequest",
                    "Origin": PORTAL_BASE_URL,
                    "Referer": f"{PORTAL_BASE_URL}/",
                },
                timeout=self.timeout,
                verify=self._verify_for_url(action_url),
                allow_redirects=True,
            )
            logger.info("Oturumu Sonlandır yanıtı: HTTP %s", ajax_resp.status_code)

            # PrimeFaces partial-response içinde redirect varsa onu takip et.
            if "<redirect" in ajax_resp.text:
                ajax_soup = BeautifulSoup(ajax_resp.text, "html.parser")
                redir = ajax_soup.find("redirect")
                if redir is not None and redir.get("url"):
                    redir_url = urljoin(action_url, str(redir.get("url")))
                    logger.info("PrimeFaces yönlendirmesi takip ediliyor: %s", redir_url)
                    self._send_logout_request(redir_url)
                    return

            # AJAX isteğinin sunucuda işlenmesi için kısa bir bekleme
            time.sleep(1.5)
        else:
            logger.warning("Oturumu Sonlandır formu sayfada bulunamadı; yalnızca /logout denenecek.")

        emit("Web oturumu kapatılıyor...")
        logout_resp = self._send_logout_request(DEFAULT_LOGOUT_URL)
        logger.info(
            "Web çıkış yanıtı: HTTP %s, son URL: %s",
            logout_resp.status_code,
            logout_resp.url,
        )

    def logout(
        self,
        credentials: Optional[Credentials] = None,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> PortalResult:
        """Aktif GSB Wi-Fi oturumunu 'Oturumu Sonlandır' (PrimeFaces AJAX) + /logout ile kapatır."""

        def emit(msg: str) -> None:
            if on_status is not None:
                on_status(msg)

        emit("Portal oturumu kontrol ediliyor...")
        try:
            self._run_end_session_sequence(credentials, force_reauth=False, emit=emit)
            emit("Çıkış işleniyor, bağlantı kontrol ediliyor...")
            after_state = self._wait_for_disconnect(max_wait_seconds=6.0)

            # İlk denemede eski/bayat oturum yüzünden kesilmediyse temiz oturum alıp tekrar dene.
            if after_state == ConnectionState.ONLINE and credentials is not None:
                self._run_end_session_sequence(credentials, force_reauth=True, emit=emit)
                emit("Çıkış tekrar kontrol ediliyor...")
                after_state = self._wait_for_disconnect(max_wait_seconds=10.0)

            self.session.cookies.clear()

            if after_state == ConnectionState.PORTAL_LOGIN_REQUIRED:
                logger.info("GSB Wi-Fi oturumundan başarıyla çıkış yapıldı.")
                return PortalResult(ConnectionState.LOGGED_OUT, "Oturumdan çıkış yapıldı.")

            if after_state == ConnectionState.ONLINE:
                logger.warning("Oturumu Sonlandır sonrası internet hâlâ açık görünüyor.")
                return PortalResult(
                    ConnectionState.ONLINE,
                    "Çıkış isteği gönderildi ancak internet hâlâ açık görünüyor.",
                )

            return PortalResult(
                ConnectionState.LOGGED_OUT,
                f"Çıkış isteği tamamlandı (durum: {after_state.value}).",
            )
        except requests.exceptions.RequestException as exc:
            logger.error("Çıkış isteği başarısız: %s", exc)
            return PortalResult(ConnectionState.NO_NETWORK, "Çıkış yapılırken ağ hatası oluştu.")

    def terminate_other_session_and_login(
        self,
        credentials: Credentials,
        active_device: ActiveDeviceSession,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> PortalResult:
        """Diğer cihazdaki aktif oturumu (maksimumCihazHakkiDolu.html) sonlandırıp bu cihazda giriş yapar."""

        def emit(msg: str) -> None:
            if on_status is not None:
                on_status(msg)

        payload: Dict[str, str] = {
            "javax.faces.partial.ajax": "true",
            "javax.faces.source": active_device.button_id,
            "javax.faces.partial.execute": "@all",
            "javax.faces.partial.render": active_device.form_id,
            active_device.button_id: active_device.button_id,
        }
        payload.update(active_device.hidden_fields)
        payload.setdefault(active_device.form_id, active_device.form_id)

        emit(f"Diğer cihazdaki oturum sonlandırılıyor ({active_device.mac_address})...")
        logger.info(
            "Diğer cihaz oturumu sonlandırılıyor: %s (source=%s)",
            active_device.action_url,
            active_device.button_id,
        )
        try:
            resp = self.session.post(
                active_device.action_url,
                data=payload,
                headers={
                    "Accept": "application/xml, text/xml, */*; q=0.01",
                    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                    "Faces-Request": "partial/ajax",
                    "X-Requested-With": "XMLHttpRequest",
                    "Origin": PORTAL_BASE_URL,
                    "Referer": active_device.action_url,
                },
                timeout=self.timeout,
                verify=self._verify_for_url(active_device.action_url),
                allow_redirects=True,
            )
            logger.info("Diğer cihaz sonlandırma yanıtı: HTTP %s", resp.status_code)

            # Portal akışıyla uyumlu olarak /logout ile mevcut ara oturumu temizle
            try:
                self._send_logout_request(DEFAULT_LOGOUT_URL)
            except requests.exceptions.RequestException:
                pass

            self.session.cookies.clear()
            emit("Diğer oturumun düşmesi bekleniyor (4 sn)...")
            time.sleep(4.0)
        except requests.exceptions.RequestException as exc:
            logger.error("Diğer cihaz oturumu sonlandırılamadı: %s", exc)
            return PortalResult(
                ConnectionState.NO_NETWORK,
                "Diğer cihazdaki oturum sonlandırılırken ağ hatası oluştu.",
            )

        emit("Bu cihaz için yeniden giriş yapılıyor...")
        return self.login(credentials, on_status=on_status)
