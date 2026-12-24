"""GSB Wi-Fi Otonom Giriş Uygulaması — GUI + Sistem Tepsisi giriş noktası."""

from __future__ import annotations

import logging
import threading
from typing import Optional

from credentials import Credentials, load_credentials, save_credentials
from gui_app import GsbGuiApp
from portal_client import ActiveDeviceSession, ConnectionState, GsbPortalClient
from tray_app import GsbTrayApp

CHECK_INTERVAL_SECONDS = 30.0
MAX_CONSECUTIVE_FAILURES_BEFORE_PAUSE = 3


def configure_logging() -> None:
    """Hassas bilgi içermeyen temiz loglamayı ayarlar."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


class AutoLoginController:
    """GUI, sistem tepsisi ve arka plan bağlantı kontrol döngüsünü koordine eder."""

    def __init__(self, initial_credentials: Optional[Credentials]) -> None:
        self._logger = logging.getLogger(__name__)
        self._client = GsbPortalClient()
        self._stop_event = threading.Event()
        self._action_lock = threading.Lock()
        self._credentials: Optional[Credentials] = initial_credentials
        self._consecutive_failures = 0
        self._auto_login_enabled = False
        self._auto_login_paused = False

        initial_state = (
            ConnectionState.NO_NETWORK
            if initial_credentials is not None
            else ConnectionState.NO_CREDENTIALS
        )

        self.gui = GsbGuiApp(
            initial_credentials=initial_credentials,
            on_save_credentials=self.save_user_credentials,
            on_login=self.manual_login,
            on_logout=self.logout,
            on_toggle_auto_login=self.set_auto_login,
            on_quit=self.stop,
            initial_auto_login=self._auto_login_enabled,
        )
        self.tray = GsbTrayApp(
            on_show=self.gui.show_window,
            on_login=lambda: self.manual_login(None, None),
            on_logout=self.logout,
            on_toggle_auto_login=lambda: self.set_auto_login(not self._auto_login_enabled),
            get_auto_login=lambda: self._auto_login_enabled,
            on_quit=self.stop,
            initial_state=initial_state,
        )

    def _emit_status(self, message: str) -> None:
        self.gui.set_info(message)
        self.gui.append_log(message)

    def _update_both(
        self,
        state: ConnectionState,
        message: str,
        log: bool = False,
        notify: bool = False,
        is_warning: bool = False,
    ) -> None:
        self.gui.set_state(state, message, is_warning=is_warning)
        if log and message:
            self.gui.append_log(message, is_warning=is_warning)
        self.tray.update_state(state, message, notify=notify)

    def save_user_credentials(self, username: str, password: str) -> None:
        """Arayüzden girilen kimlik bilgilerini Windows Credential Manager'a kaydeder."""
        save_credentials(username, password)
        with self._action_lock:
            self._credentials = Credentials(username=username, password=password)
            self._consecutive_failures = 0

    def set_auto_login(self, enabled: bool) -> None:
        """Otomatik giriş özelliğini açıp kapatır."""
        with self._action_lock:
            self._auto_login_enabled = enabled
            if enabled:
                self._auto_login_paused = False
                self._consecutive_failures = 0
        self.gui.set_auto_login_state(enabled)
        status_msg = (
            "Otomatik giriş açıldı. Oturum düşünce yeniden bağlanılacak."
            if enabled
            else "Otomatik giriş kapatıldı. Yalnızca elle bağlanılacak."
        )
        self.gui.set_info(status_msg)
        self.gui.append_log(status_msg)
        self.tray.refresh_menu()

    def _attempt_login(self, notify: bool = False, is_auto: bool = False) -> None:
        with self._action_lock:
            if is_auto and (not self._auto_login_enabled or self._auto_login_paused):
                return

            creds = self._credentials
            if creds is None:
                self._update_both(
                    ConnectionState.NO_CREDENTIALS,
                    "Lütfen önce kullanıcı adı ve şifrenizi girin.",
                    log=True,
                )
                return

            result = self._client.login(creds, on_status=self._emit_status)
            if result.state == ConnectionState.ONLINE:
                self._consecutive_failures = 0
            elif result.state == ConnectionState.LOGIN_FAILED:
                self._consecutive_failures += 1
            elif result.state == ConnectionState.MAX_DEVICES_REACHED:
                self._consecutive_failures = MAX_CONSECUTIVE_FAILURES_BEFORE_PAUSE

            is_network_failure = result.state == ConnectionState.NO_NETWORK
            self._update_both(
                result.state,
                result.message,
                log=True,
                notify=notify,
                is_warning=is_network_failure,
            )
            if is_network_failure:
                self.gui.append_log(
                    "Açık olan VPN veya özel DNS varsa kapatınız; bağlandıktan sonra tekrar açabilirsiniz.",
                    is_warning=True,
                )

            if (
                not is_auto
                and result.state == ConnectionState.MAX_DEVICES_REACHED
                and result.active_device is not None
            ):
                active_device = result.active_device
                self.gui.ask_terminate_other_session(
                    active_device=active_device,
                    on_confirm=lambda: self.terminate_other_and_login(active_device),
                    on_cancel=lambda: self._update_both(
                        ConnectionState.MAX_DEVICES_REACHED,
                        "Diğer cihazdaki oturum korundu. Giriş yapılmadı.",
                        log=True,
                    ),
                )

    def terminate_other_and_login(self, active_device: ActiveDeviceSession) -> None:
        """Kullanıcı onaylarsa diğer cihazdaki oturumu kapatıp bu cihazda giriş yapar."""

        def _do_takeover() -> None:
            with self._action_lock:
                creds = self._credentials
                if creds is None:
                    return
                result = self._client.terminate_other_session_and_login(
                    credentials=creds,
                    active_device=active_device,
                    on_status=self._emit_status,
                )
                if result.state == ConnectionState.ONLINE:
                    self._consecutive_failures = 0
                self._update_both(result.state, result.message, log=True, notify=True)

        threading.Thread(target=_do_takeover, daemon=True).start()

    def manual_login(self, username: Optional[str], password: Optional[str]) -> None:
        """Arayüz veya tepsiden tetiklenen manuel giriş işlemi."""
        if username and password:
            save_credentials(username, password)
            with self._action_lock:
                self._credentials = Credentials(username=username, password=password)

        self._consecutive_failures = 0
        self._auto_login_paused = False
        threading.Thread(
            target=self._attempt_login,
            kwargs={"notify": True, "is_auto": False},
            daemon=True,
        ).start()

    def logout(self) -> None:
        """Aktif GSB Wi-Fi oturumunu sonlandırır ve otomatik girişi duraklatır."""

        def _do_logout() -> None:
            with self._action_lock:
                self._auto_login_paused = True
                result = self._client.logout(
                    credentials=self._credentials,
                    on_status=self._emit_status,
                )
                self._consecutive_failures = 0
                self._update_both(result.state, result.message, log=True, notify=True)

        threading.Thread(target=_do_logout, daemon=True).start()

    def _monitor_loop(self) -> None:
        """İnternet bağlantısını periyodik olarak denetleyen arka plan thread'i."""
        self._logger.info(
            "Arka plan kontrol döngüsü başlatıldı (aralık: %.0f sn).",
            CHECK_INTERVAL_SECONDS,
        )
        while not self._stop_event.is_set():
            state = self._client.check_internet()

            if state == ConnectionState.ONLINE:
                self._consecutive_failures = 0
                self._update_both(state, "İnternet bağlantısı aktif.")
            elif state == ConnectionState.PORTAL_LOGIN_REQUIRED:
                if self._auto_login_paused:
                    self._update_both(
                        ConnectionState.LOGGED_OUT,
                        "Çıkış yapıldı. Otomatik giriş duraklatıldı.",
                    )
                elif not self._auto_login_enabled:
                    self._update_both(
                        ConnectionState.PORTAL_LOGIN_REQUIRED,
                        "Portal algılandı. Bağlanmak için 'Bağlan / Giriş Yap' butonuna basın.",
                    )
                elif self._credentials is None:
                    self._update_both(
                        ConnectionState.NO_CREDENTIALS,
                        "Portal algılandı. Giriş için bilgilerinizi girin.",
                    )
                elif self._consecutive_failures < MAX_CONSECUTIVE_FAILURES_BEFORE_PAUSE:
                    self.gui.append_log("Captive portal algılandı. Otomatik giriş deneniyor...")
                    self._attempt_login(notify=True, is_auto=True)
                else:
                    self._update_both(
                        ConnectionState.LOGIN_FAILED,
                        "Art arda başarısız giriş nedeniyle otomatik deneme duraklatıldı.",
                    )
            else:
                self._update_both(state, "Ağ bağlantısı bekleniyor.")

            self._stop_event.wait(CHECK_INTERVAL_SECONDS)

    def start(self) -> None:
        """Sistem tepsisini, arka plan izleyicisini ve GUI penceresini başlatır."""
        self.tray.start_background()
        monitor_thread = threading.Thread(
            target=self._monitor_loop,
            name="gsb-monitor",
            daemon=True,
        )
        monitor_thread.start()
        self.gui.run()

    def stop(self) -> None:
        """Tüm arka plan görevlerini, tepsi ikonunu ve pencereyi kapatır."""
        self._stop_event.set()
        self.tray.stop()
        self.gui.destroy()


def main() -> None:
    configure_logging()
    credentials = load_credentials()
    controller = AutoLoginController(initial_credentials=credentials)
    controller.start()


if __name__ == "__main__":
    main()
