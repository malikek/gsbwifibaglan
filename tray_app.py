"""Windows 11 sistem tepsisi (system tray) arayüzü."""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

from PIL import Image, ImageDraw
import pystray

from portal_client import ConnectionState

logger = logging.getLogger(__name__)

_STATE_COLORS: dict[ConnectionState, tuple[int, int, int, int]] = {
    ConnectionState.ONLINE: (34, 197, 94, 255),  # Yeşil
    ConnectionState.PORTAL_LOGIN_REQUIRED: (234, 179, 8, 255),  # Sarı
    ConnectionState.MAX_DEVICES_REACHED: (217, 119, 6, 255),  # Kehribar
    ConnectionState.LOGIN_FAILED: (239, 68, 68, 255),  # Kırmızı
    ConnectionState.NO_NETWORK: (148, 163, 184, 255),  # Gri
    ConnectionState.LOGGED_OUT: (249, 115, 22, 255),  # Turuncu
    ConnectionState.NO_CREDENTIALS: (168, 85, 247, 255),  # Mor
}


def create_status_icon(state: ConnectionState, size: int = 64) -> Image.Image:
    """Bağlantı durumuna göre renkli dairesel sistem tepsisi ikonu üretir."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = _STATE_COLORS.get(state, (148, 163, 184, 255))

    padding = 4
    draw.ellipse(
        (padding, padding, size - padding, size - padding),
        fill=color,
        outline=(255, 255, 255, 230),
        width=3,
    )

    # Ortada basit Wi-Fi noktası / simgesi
    center = size // 2
    dot_r = size // 12
    draw.ellipse(
        (center - dot_r, center + dot_r, center + dot_r, center + 3 * dot_r),
        fill=(255, 255, 255, 255),
    )
    for radius in (size // 4, size // 3):
        box = (center - radius, center - radius + dot_r, center + radius, center + radius + dot_r)
        draw.arc(box, start=210, end=330, fill=(255, 255, 255, 255), width=4)

    return image


class GsbTrayApp:
    """pystray tabanlı GSB Wi-Fi sistem tepsisi yöneticisi."""

    def __init__(
        self,
        on_show: Callable[[], None],
        on_login: Callable[[], None],
        on_logout: Callable[[], None],
        on_toggle_auto_login: Callable[[], None],
        get_auto_login: Callable[[], bool],
        on_quit: Callable[[], None],
        initial_state: ConnectionState = ConnectionState.NO_NETWORK,
    ) -> None:
        self._on_show = on_show
        self._on_login = on_login
        self._on_logout = on_logout
        self._on_toggle_auto_login = on_toggle_auto_login
        self._get_auto_login = get_auto_login
        self._on_quit = on_quit

        self._lock = threading.Lock()
        self._state: ConnectionState = initial_state
        self._detail: str = ""
        self._icon: Optional[pystray.Icon] = None

    def _status_text(self, _item: Optional[pystray.MenuItem] = None) -> str:
        with self._lock:
            base = self._state.value
            return f"Durum: {base}"

    def _build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(self._status_text, None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Arayüzü Göster", self._handle_show, default=True),
            pystray.MenuItem(
                "Otomatik Giriş",
                self._handle_toggle_auto_login,
                checked=lambda _item: self._get_auto_login(),
            ),
            pystray.MenuItem("Şimdi Giriş Yap", self._handle_login),
            pystray.MenuItem("Çıkış Yap", self._handle_logout),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Kapat", self._handle_quit),
        )

    def _run_async(self, target: Callable[[], None]) -> None:
        threading.Thread(target=target, daemon=True).start()

    def _handle_show(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self._on_show()

    def _handle_toggle_auto_login(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self._on_toggle_auto_login()

    def refresh_menu(self) -> None:
        """Sistem tepsisi menü işaretlerini yeniler."""
        if self._icon is not None:
            self._icon.update_menu()

    def _handle_login(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self._run_async(self._on_login)

    def _handle_logout(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self._run_async(self._on_logout)

    def _handle_quit(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        logger.info("Uygulama kapatılıyor...")
        self._on_quit()

    def update_state(self, state: ConnectionState, detail: str = "", notify: bool = False) -> None:
        """Sistem tepsisi ikonunu, durum metnini ve tooltip'ini günceller."""
        with self._lock:
            previous = self._state
            self._state = state
            self._detail = detail

        if self._icon is None:
            return

        tooltip = f"GSB Wi-Fi - {state.value}"
        if detail:
            tooltip = f"{tooltip}\n{detail}"

        self._icon.icon = create_status_icon(state)
        self._icon.title = tooltip[:120]
        self._icon.update_menu()

        if notify and previous != state and detail:
            try:
                self._icon.notify(detail, "GSB Wi-Fi Oto-Giriş")
            except NotImplementedError:
                pass

    def start_background(self) -> None:
        """Sistem tepsisini arka plan thread'inde başlatır (GUI ana thread'deyken)."""
        self._icon = pystray.Icon(
            name="gsb_wifi_autologin",
            icon=create_status_icon(self._state),
            title=f"GSB Wi-Fi - {self._state.value}",
            menu=self._build_menu(),
        )
        threading.Thread(target=self._icon.run, name="gsb-tray", daemon=True).start()

    def stop(self) -> None:
        """Sistem tepsisi ikonunu durdurur."""
        if self._icon is not None:
            self._icon.stop()
