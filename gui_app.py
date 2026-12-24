"""GSB Wi-Fi Otonom Giriş Uygulaması — Modern, DPI-uyumlu Tkinter arayüzü."""

from __future__ import annotations

import ctypes
from datetime import datetime
import sys
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Optional

from PIL import ImageTk

from credentials import Credentials
from portal_client import ActiveDeviceSession, ConnectionState
from tray_app import create_status_icon

# Durum rozeti renkleri: (yazı/nokta rengi, arka plan rengi, kenarlık rengi)
_STATE_BADGE_COLORS: dict[ConnectionState, tuple[str, str, str]] = {
    ConnectionState.ONLINE: ("#15803d", "#dcfce7", "#86efac"),
    ConnectionState.PORTAL_LOGIN_REQUIRED: ("#a16207", "#fef9c3", "#fde047"),
    ConnectionState.MAX_DEVICES_REACHED: ("#b45309", "#fef3c7", "#fcd34d"),
    ConnectionState.LOGIN_FAILED: ("#b91c1c", "#fee2e2", "#fca5a5"),
    ConnectionState.NO_NETWORK: ("#475569", "#f1f5f9", "#cbd5e1"),
    ConnectionState.LOGGED_OUT: ("#c2410c", "#ffedd5", "#fdba74"),
    ConnectionState.NO_CREDENTIALS: ("#6d28d9", "#ede9fe", "#c4b5fd"),
}

_BG = "#f3f6fb"
_CARD_BG = "#ffffff"
_BORDER = "#dce3ec"
_TEXT_PRIMARY = "#0f172a"
_TEXT_SECONDARY = "#475569"
_TEXT_MUTED = "#64748b"
_PRIMARY = "#2563eb"
_PRIMARY_HOVER = "#1d4ed8"
_PRIMARY_ACTIVE = "#1e40af"
_DANGER_BG = "#fff1f2"
_DANGER_FG = "#be123c"
_DANGER_HOVER = "#ffe4e6"
_DANGER_BORDER = "#fecdd3"
_NEUTRAL_BG = "#f8fafc"
_NEUTRAL_HOVER = "#e2e8f0"


def _enable_dpi_awareness() -> None:
    """Windows üzerinde bulanık yazı sorununu önlemek için DPI farkındalığını açar."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class _ModernButton(tk.Label):
    """Düz, keskin ve modern görünümlü hover destekli buton bileşeni."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        bg: str,
        fg: str,
        hover_bg: str,
        active_bg: Optional[str] = None,
        border_color: Optional[str] = None,
        font: tuple[str, int] | tuple[str, int, str] = ("Segoe UI", 9, "bold"),
        pady: int = 8,
    ) -> None:
        self._command = command
        self._bg = bg
        self._hover_bg = hover_bg
        self._active_bg = active_bg or hover_bg
        super().__init__(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=font,
            cursor="hand2",
            pady=pady,
            highlightthickness=1 if border_color else 0,
            highlightbackground=border_color or bg,
            highlightcolor=border_color or bg,
        )
        self.bind("<Enter>", lambda _e: self.configure(bg=self._hover_bg))
        self.bind("<Leave>", lambda _e: self.configure(bg=self._bg))
        self.bind("<ButtonPress-1>", lambda _e: self.configure(bg=self._active_bg))
        self.bind("<ButtonRelease-1>", self._on_release)

    def _on_release(self, event: tk.Event) -> None:  # type: ignore[type-arg]
        inside = 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height()
        self.configure(bg=self._hover_bg if inside else self._bg)
        if inside:
            self._command()


class GsbGuiApp:
    """Kullanıcı dostu, keskin (DPI-uyumlu) ve sade GSB Wi-Fi masaüstü arayüzü."""

    def __init__(
        self,
        initial_credentials: Optional[Credentials],
        on_save_credentials: Callable[[str, str], None],
        on_login: Callable[[Optional[str], Optional[str]], None],
        on_logout: Callable[[], None],
        on_toggle_auto_login: Callable[[bool], None],
        on_quit: Callable[[], None],
        initial_auto_login: bool = False,
    ) -> None:
        _enable_dpi_awareness()

        self._on_save_credentials = on_save_credentials
        self._on_login = on_login
        self._on_logout = on_logout
        self._on_toggle_auto_login = on_toggle_auto_login
        self._on_quit = on_quit
        self._has_saved_credentials = initial_credentials is not None
        self._window_icon_ref: Optional[ImageTk.PhotoImage] = None

        self.root = tk.Tk()
        self.root.title("GSB Wi-Fi Oto-Giriş")
        self.root.configure(bg=_BG)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)

        self._scale = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.root.geometry(f"{self._px(460)}x{self._px(640)}")

        self._set_window_icon(
            ConnectionState.NO_NETWORK
            if initial_credentials is not None
            else ConnectionState.NO_CREDENTIALS
        )

        self._status_var = tk.StringVar(value="● Başlatılıyor")
        self._info_var = tk.StringVar(value="Uygulama hazırlanıyor...")
        self._username_var = tk.StringVar(
            value=initial_credentials.username if initial_credentials else ""
        )
        self._password_var = tk.StringVar(value="")
        self._show_password_var = tk.BooleanVar(value=False)
        self._auto_login_var = tk.BooleanVar(value=initial_auto_login)

        self._build_ui()
        self._center_window()

        if initial_credentials is not None:
            self.set_state(
                ConnectionState.NO_NETWORK,
                "Kayıtlı bilgiler yüklendi. Bağlantı kontrol ediliyor...",
            )
            self.append_log("Kayıtlı kimlik bilgileri Windows Credential Manager'dan alındı.")
        else:
            self.set_state(
                ConnectionState.NO_CREDENTIALS,
                "Başlamak için kullanıcı adı ve şifrenizi girin.",
            )
            self.append_log("Kayıtlı bilgi bulunamadı. Lütfen bilgilerinizi girin.")

    def _px(self, value: int) -> int:
        """DPI ölçeğine göre piksel boyutu hesaplar."""
        return max(1, round(value * self._scale))

    def _set_window_icon(self, state: ConnectionState) -> None:
        """Varsayılan Tk ikonu yerine Wi-Fi durum ikonunu pencereye uygular."""
        try:
            pil_icon = create_status_icon(state, size=64)
            photo = ImageTk.PhotoImage(pil_icon)
            self.root.iconphoto(True, photo)
            self._window_icon_ref = photo
        except Exception:
            pass

    def _make_entry(
        self,
        parent: tk.Widget,
        variable: tk.StringVar,
        show: str = "",
    ) -> tk.Frame:
        """Modern kenarlıklı ve odak (focus) vurgulu giriş kutusu."""
        wrapper = tk.Frame(
            parent,
            bg=_CARD_BG,
            highlightbackground=_BORDER,
            highlightcolor=_PRIMARY,
            highlightthickness=1,
        )
        entry = tk.Entry(
            wrapper,
            textvariable=variable,
            show=show,
            font=("Segoe UI", 10),
            bg=_CARD_BG,
            fg=_TEXT_PRIMARY,
            insertbackground=_PRIMARY,
            relief="flat",
            bd=0,
        )
        entry.pack(fill="x", padx=self._px(10), pady=self._px(7))
        entry.bind("<FocusIn>", lambda _e: wrapper.configure(highlightbackground=_PRIMARY))
        entry.bind("<FocusOut>", lambda _e: wrapper.configure(highlightbackground=_BORDER))
        wrapper._entry = entry  # type: ignore[attr-defined]
        return wrapper

    def _build_ui(self) -> None:
        pad = self._px(20)
        container = tk.Frame(self.root, bg=_BG)
        container.pack(fill="both", expand=True, padx=pad, pady=(self._px(18), self._px(14)))

        # Üst başlık ve durum rozeti
        header = tk.Frame(container, bg=_BG)
        header.pack(fill="x", pady=(0, self._px(14)))

        title_box = tk.Frame(header, bg=_BG)
        title_box.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_box,
            text="GSB Wi-Fi Oto-Giriş",
            font=("Segoe UI", 16, "bold"),
            bg=_BG,
            fg=_TEXT_PRIMARY,
        ).pack(anchor="w")
        tk.Label(
            title_box,
            text="wifi.gsb.gov.tr otomatik oturum yöneticisi",
            font=("Segoe UI", 9),
            bg=_BG,
            fg=_TEXT_MUTED,
        ).pack(anchor="w", pady=(self._px(2), 0))

        self._status_badge = tk.Label(
            header,
            textvariable=self._status_var,
            font=("Segoe UI", 9, "bold"),
            bg="#f1f5f9",
            fg="#475569",
            padx=self._px(12),
            pady=self._px(5),
            highlightthickness=1,
            highlightbackground="#cbd5e1",
        )
        self._status_badge.pack(side="right", anchor="n", pady=self._px(4))

        # Canlı bilgi şeridi
        self._info_frame = tk.Frame(
            container,
            bg="#eff6ff",
            highlightbackground="#bfdbfe",
            highlightthickness=1,
        )
        self._info_frame.pack(fill="x", pady=(0, self._px(14)))
        self._info_label = tk.Label(
            self._info_frame,
            textvariable=self._info_var,
            font=("Segoe UI", 9),
            bg="#eff6ff",
            fg="#1e3a8a",
            anchor="w",
            justify="left",
            wraplength=self._px(390),
            padx=self._px(12),
            pady=self._px(9),
        )
        self._info_label.pack(fill="x")

        # Hesap bilgileri kartı
        cred_card = tk.Frame(
            container,
            bg=_CARD_BG,
            highlightbackground=_BORDER,
            highlightthickness=1,
        )
        cred_card.pack(fill="x", pady=(0, self._px(14)))

        cred_inner = tk.Frame(cred_card, bg=_CARD_BG)
        cred_inner.pack(fill="x", padx=self._px(16), pady=self._px(14))

        tk.Label(
            cred_inner,
            text="Hesap Bilgileri",
            font=("Segoe UI", 10, "bold"),
            bg=_CARD_BG,
            fg=_TEXT_PRIMARY,
        ).pack(anchor="w", pady=(0, self._px(10)))

        tk.Label(
            cred_inner,
            text="Kullanıcı Adı (T.C. Kimlik No)",
            font=("Segoe UI", 9),
            bg=_CARD_BG,
            fg=_TEXT_SECONDARY,
        ).pack(anchor="w")
        username_box = self._make_entry(cred_inner, self._username_var)
        username_box.pack(fill="x", pady=(self._px(4), self._px(10)))

        tk.Label(
            cred_inner,
            text="Şifre",
            font=("Segoe UI", 9),
            bg=_CARD_BG,
            fg=_TEXT_SECONDARY,
        ).pack(anchor="w")
        password_box = self._make_entry(cred_inner, self._password_var, show="•")
        self._password_entry: tk.Entry = password_box._entry  # type: ignore[attr-defined]
        password_box.pack(fill="x", pady=(self._px(4), self._px(6)))

        options_row = tk.Frame(cred_inner, bg=_CARD_BG)
        options_row.pack(fill="x")

        tk.Checkbutton(
            options_row,
            text="Şifreyi göster",
            variable=self._show_password_var,
            command=self._toggle_password_visibility,
            bg=_CARD_BG,
            activebackground=_CARD_BG,
            fg=_TEXT_SECONDARY,
            selectcolor=_CARD_BG,
            font=("Segoe UI", 8),
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        ).pack(side="left")

        self._saved_hint_label = tk.Label(
            options_row,
            text="Şifre kayıtlı (değiştirmek için yazın)" if self._has_saved_credentials else "",
            font=("Segoe UI", 8),
            bg=_CARD_BG,
            fg=_TEXT_MUTED,
        )
        self._saved_hint_label.pack(side="right")

        auto_row = tk.Frame(cred_inner, bg=_CARD_BG)
        auto_row.pack(fill="x", pady=(self._px(6), 0))
        tk.Checkbutton(
            auto_row,
            text="Otomatik giriş (oturum düşünce yeniden bağlan)",
            variable=self._auto_login_var,
            command=self._handle_auto_login_toggle,
            bg=_CARD_BG,
            activebackground=_CARD_BG,
            fg=_TEXT_PRIMARY,
            selectcolor=_CARD_BG,
            font=("Segoe UI", 8, "bold"),
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        ).pack(side="left")

        # Birincil işlem butonları
        btn_row = tk.Frame(container, bg=_BG)
        btn_row.pack(fill="x", pady=(0, self._px(8)))
        btn_row.columnconfigure(0, weight=1, uniform="btns")
        btn_row.columnconfigure(1, weight=1, uniform="btns")

        _ModernButton(
            btn_row,
            text="Bağlan / Giriş Yap",
            command=self._handle_login_click,
            bg=_PRIMARY,
            fg="#ffffff",
            hover_bg=_PRIMARY_HOVER,
            active_bg=_PRIMARY_ACTIVE,
            font=("Segoe UI", 9, "bold"),
            pady=self._px(9),
        ).grid(row=0, column=0, sticky="ew", padx=(0, self._px(5)))

        _ModernButton(
            btn_row,
            text="Çıkış Yap",
            command=self._handle_logout_click,
            bg=_DANGER_BG,
            fg=_DANGER_FG,
            hover_bg=_DANGER_HOVER,
            border_color=_DANGER_BORDER,
            font=("Segoe UI", 9, "bold"),
            pady=self._px(8),
        ).grid(row=0, column=1, sticky="ew", padx=(self._px(5), 0))

        # İkincil butonlar
        sec_row = tk.Frame(container, bg=_BG)
        sec_row.pack(fill="x", pady=(0, self._px(14)))
        sec_row.columnconfigure(0, weight=1, uniform="btns")
        sec_row.columnconfigure(1, weight=1, uniform="btns")

        _ModernButton(
            sec_row,
            text="Bilgileri Kaydet",
            command=self._handle_save_click,
            bg=_CARD_BG,
            fg=_TEXT_PRIMARY,
            hover_bg=_NEUTRAL_HOVER,
            border_color=_BORDER,
            font=("Segoe UI", 9),
            pady=self._px(7),
        ).grid(row=0, column=0, sticky="ew", padx=(0, self._px(5)))

        _ModernButton(
            sec_row,
            text="Uygulamadan Çık",
            command=self._handle_quit_click,
            bg=_CARD_BG,
            fg=_TEXT_SECONDARY,
            hover_bg=_NEUTRAL_HOVER,
            border_color=_BORDER,
            font=("Segoe UI", 9),
            pady=self._px(7),
        ).grid(row=0, column=1, sticky="ew", padx=(self._px(5), 0))

        # Bilgi mesajları kartı
        log_card = tk.Frame(
            container,
            bg=_CARD_BG,
            highlightbackground=_BORDER,
            highlightthickness=1,
        )
        log_card.pack(fill="both", expand=True)

        log_inner = tk.Frame(log_card, bg=_CARD_BG)
        log_inner.pack(fill="both", expand=True, padx=self._px(14), pady=self._px(11))

        tk.Label(
            log_inner,
            text="Bilgi Mesajları",
            font=("Segoe UI", 9, "bold"),
            bg=_CARD_BG,
            fg=_TEXT_PRIMARY,
        ).pack(anchor="w", pady=(0, self._px(6)))

        log_wrap = tk.Frame(
            log_inner,
            bg=_NEUTRAL_BG,
            highlightbackground="#e2e8f0",
            highlightthickness=1,
        )
        log_wrap.pack(fill="both", expand=True)

        self._log_text = tk.Text(
            log_wrap,
            wrap="word",
            state="disabled",
            bg=_NEUTRAL_BG,
            fg="#1e293b",
            relief="flat",
            bd=0,
            font=("Segoe UI", 8),
            padx=self._px(8),
            pady=self._px(6),
            spacing2=2,
        )
        self._log_text.tag_configure(
            "warning",
            foreground="#dc2626",
            font=("Segoe UI", 8, "bold"),
        )
        scrollbar = ttk.Scrollbar(log_wrap, command=self._log_text.yview)
        self._log_text.configure(yscrollcommand=scrollbar.set)
        self._log_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Alt bilgilendirme
        tk.Label(
            container,
            text="Pencereyi kapattığınızda uygulama sistem tepsisinde çalışmaya devam eder.",
            font=("Segoe UI", 8),
            bg=_BG,
            fg=_TEXT_MUTED,
        ).pack(anchor="center", pady=(self._px(8), 0))

    def _center_window(self) -> None:
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def _toggle_password_visibility(self) -> None:
        self._password_entry.configure(show="" if self._show_password_var.get() else "•")

    def _handle_auto_login_toggle(self) -> None:
        self._on_toggle_auto_login(bool(self._auto_login_var.get()))

    def set_auto_login_state(self, enabled: bool) -> None:
        """Arayüzdeki otomatik giriş kutucuğunu günceller (thread-safe)."""
        self._run_on_ui(lambda: self._auto_login_var.set(enabled))

    def _read_inputs(self) -> tuple[str, str]:
        return self._username_var.get().strip(), self._password_var.get()

    def _handle_save_click(self) -> None:
        username, password = self._read_inputs()
        if not username or not password:
            messagebox.showwarning(
                "Eksik Bilgi",
                "Kaydetmek için kullanıcı adı ve şifrenizi girin.",
                parent=self.root,
            )
            return

        self._on_save_credentials(username, password)
        self._has_saved_credentials = True
        self._password_var.set("")
        self._saved_hint_label.configure(text="Şifre kayıtlı (değiştirmek için yazın)")
        self.set_info("Bilgiler alındı ve güvenli şekilde kaydedildi.")
        self.append_log("Bilgiler alındı ve Windows Credential Manager'a kaydedildi.")

    def _handle_login_click(self) -> None:
        username, password = self._read_inputs()
        if username and password:
            self._has_saved_credentials = True
            self._password_var.set("")
            self._saved_hint_label.configure(text="Şifre kayıtlı (değiştirmek için yazın)")
            self.set_info("Bilgiler alındı, bağlantı deneniyor...")
            self.append_log("Bilgiler alındı. Bağlantı deneniyor...")
            self._on_login(username, password)
            return

        if not self._has_saved_credentials:
            messagebox.showwarning(
                "Eksik Bilgi",
                "Lütfen kullanıcı adı ve şifrenizi girin.",
                parent=self.root,
            )
            return

        self.set_info("Kayıtlı bilgilerle bağlantı deneniyor...")
        self.append_log("Kayıtlı bilgilerle bağlantı deneniyor...")
        self._on_login(None, None)

    def _handle_logout_click(self) -> None:
        self.set_info("Çıkış yapılıyor...")
        self.append_log("Çıkış işlemi başlatıldı.")
        self._on_logout()

    def _handle_quit_click(self) -> None:
        self._on_quit()

    def _run_on_ui(self, func: Callable[[], None]) -> None:
        try:
            self.root.after(0, func)
        except tk.TclError:
            pass

    def set_state(
        self, state: ConnectionState, message: str = "", is_warning: bool = False
    ) -> None:
        """Bağlantı durumu rozetini, pencere ikonunu ve bilgi şeridini günceller (thread-safe)."""

        def _apply() -> None:
            fg, bg, border = _STATE_BADGE_COLORS.get(state, ("#475569", "#f1f5f9", "#cbd5e1"))
            self._status_var.set(f"● {state.value}")
            self._status_badge.configure(fg=fg, bg=bg, highlightbackground=border)
            self._set_window_icon(state)
            if message:
                self._info_var.set(message)
            if is_warning:
                self._info_frame.configure(bg="#fef2f2", highlightbackground="#fecaca")
                self._info_label.configure(bg="#fef2f2", fg="#dc2626")
            else:
                self._info_frame.configure(bg="#eff6ff", highlightbackground="#bfdbfe")
                self._info_label.configure(bg="#eff6ff", fg="#1e3a8a")

        self._run_on_ui(_apply)

    def set_info(self, message: str, is_warning: bool = False) -> None:
        """Sadece üst bilgi şeridini günceller (thread-safe)."""

        def _apply() -> None:
            self._info_var.set(message)
            if is_warning:
                self._info_frame.configure(bg="#fef2f2", highlightbackground="#fecaca")
                self._info_label.configure(bg="#fef2f2", fg="#dc2626")
            else:
                self._info_frame.configure(bg="#eff6ff", highlightbackground="#bfdbfe")
                self._info_label.configure(bg="#eff6ff", fg="#1e3a8a")

        self._run_on_ui(_apply)

    def append_log(self, message: str, is_warning: bool = False) -> None:
        """Zaman damgalı kullanıcı bilgi mesajı ekler (thread-safe)."""
        timestamp = datetime.now().strftime("%H:%M:%S")

        def _apply() -> None:
            self._log_text.configure(state="normal")
            if is_warning:
                self._log_text.insert("end", f"[{timestamp}] {message}\n", "warning")
            else:
                self._log_text.insert("end", f"[{timestamp}] {message}\n")
            self._log_text.see("end")
            self._log_text.configure(state="disabled")

        self._run_on_ui(_apply)

    def ask_terminate_other_session(
        self,
        active_device: ActiveDeviceSession,
        on_confirm: Callable[[], None],
        on_cancel: Callable[[], None],
    ) -> None:
        """Başka cihazda açık oturum varsa kapatıp devralmak için onay penceresi gösterir."""

        def _prompt() -> None:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
            confirmed = messagebox.askyesno(
                "Başka Cihazda Aktif Oturum",
                (
                    "Hesabınızla şu anda başka bir cihazda aktif GSB Wi-Fi oturumu var:\n\n"
                    f"• Başlangıç Zamanı: {active_device.start_time}\n"
                    f"• Cihaz MAC Adresi: {active_device.mac_address}\n\n"
                    "Diğer cihazdaki oturumu sonlandırıp bu bilgisayardan giriş yapmak ister misiniz?"
                ),
                parent=self.root,
            )
            if confirmed:
                on_confirm()
            else:
                on_cancel()

        self._run_on_ui(_prompt)

    def show_window(self) -> None:
        """Pencereyi görünür yapar ve öne getirir (thread-safe)."""

        def _apply() -> None:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()

        self._run_on_ui(_apply)

    def hide_window(self) -> None:
        """Pencereyi kapatmadan sistem tepsisine gizler."""
        self.root.withdraw()
        self.append_log("Pencere sistem tepsisine gizlendi; arka planda çalışmaya devam ediyor.")

    def destroy(self) -> None:
        """Uygulama penceresini tamamen kapatır (thread-safe)."""
        self._run_on_ui(self.root.destroy)

    def run(self) -> None:
        """Tkinter ana döngüsünü başlatır."""
        self.root.mainloop()
