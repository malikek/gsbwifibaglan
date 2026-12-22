"""GSB Wi-Fi Otonom Giriş Uygulaması — Sade Tkinter arayüzü."""

from __future__ import annotations

from datetime import datetime
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Optional

from credentials import Credentials
from portal_client import ConnectionState

_STATE_BADGE_COLORS: dict[ConnectionState, tuple[str, str]] = {
    ConnectionState.ONLINE: ("#16a34a", "#dcfce7"),
    ConnectionState.PORTAL_LOGIN_REQUIRED: ("#ca8a04", "#fef9c3"),
    ConnectionState.LOGIN_FAILED: ("#dc2626", "#fee2e2"),
    ConnectionState.NO_NETWORK: ("#475569", "#e2e8f0"),
    ConnectionState.LOGGED_OUT: ("#ea580c", "#ffedd5"),
    ConnectionState.NO_CREDENTIALS: ("#7c3aed", "#ede9fe"),
}


class GsbGuiApp:
    """Kullanıcı dostu, konsol gerektirmeyen GSB Wi-Fi masaüstü arayüzü."""

    def __init__(
        self,
        initial_credentials: Optional[Credentials],
        on_save_credentials: Callable[[str, str], None],
        on_login: Callable[[Optional[str], Optional[str]], None],
        on_logout: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._on_save_credentials = on_save_credentials
        self._on_login = on_login
        self._on_logout = on_logout
        self._on_quit = on_quit
        self._has_saved_credentials = initial_credentials is not None

        self.root = tk.Tk()
        self.root.title("GSB Wi-Fi Oto-Giriş")
        self.root.geometry("440x560")
        self.root.resizable(False, False)
        self.root.configure(bg="#f8fafc")
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)

        self._status_var = tk.StringVar(value="Başlatılıyor...")
        self._info_var = tk.StringVar(value="Uygulama hazırlanıyor...")
        self._username_var = tk.StringVar(
            value=initial_credentials.username if initial_credentials else ""
        )
        self._password_var = tk.StringVar(value="")
        self._show_password_var = tk.BooleanVar(value=False)

        self._configure_styles()
        self._build_ui()
        self._center_window()

        if initial_credentials is not None:
            self.set_state(ConnectionState.NO_NETWORK, "Kayıtlı bilgiler yüklendi. Bağlantı kontrol ediliyor...")
            self.append_log("Kayıtlı kimlik bilgileri Windows Credential Manager'dan alındı.")
        else:
            self.set_state(
                ConnectionState.NO_CREDENTIALS,
                "Başlamak için kullanıcı adı ve şifrenizi girin.",
            )
            self.append_log("Kayıtlı bilgi bulunamadı. Lütfen bilgilerinizi girin.")

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass

        style.configure("Card.TFrame", background="#ffffff")
        style.configure("Bg.TFrame", background="#f8fafc")
        style.configure(
            "Title.TLabel",
            background="#f8fafc",
            foreground="#0f172a",
            font=("Segoe UI", 15, "bold"),
        )
        style.configure(
            "Subtitle.TLabel",
            background="#f8fafc",
            foreground="#64748b",
            font=("Segoe UI", 9),
        )
        style.configure(
            "CardTitle.TLabel",
            background="#ffffff",
            foreground="#0f172a",
            font=("Segoe UI", 10, "bold"),
        )
        style.configure(
            "Field.TLabel",
            background="#ffffff",
            foreground="#334155",
            font=("Segoe UI", 9),
        )
        style.configure(
            "Hint.TLabel",
            background="#ffffff",
            foreground="#64748b",
            font=("Segoe UI", 8),
        )
        style.configure(
            "Action.TButton",
            font=("Segoe UI", 9, "bold"),
            padding=(10, 7),
        )
        style.configure(
            "Secondary.TButton",
            font=("Segoe UI", 9),
            padding=(10, 7),
        )

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, style="Bg.TFrame", padding=18)
        container.pack(fill="both", expand=True)

        # Üst başlık ve durum rozeti
        header = ttk.Frame(container, style="Bg.TFrame")
        header.pack(fill="x", pady=(0, 12))

        title_box = ttk.Frame(header, style="Bg.TFrame")
        title_box.pack(side="left", fill="x", expand=True)
        ttk.Label(title_box, text="GSB Wi-Fi Oto-Giriş", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            title_box,
            text="wifi.gsb.gov.tr otomatik oturum yöneticisi",
            style="Subtitle.TLabel",
        ).pack(anchor="w")

        self._status_badge = tk.Label(
            header,
            textvariable=self._status_var,
            font=("Segoe UI", 9, "bold"),
            bg="#e2e8f0",
            fg="#475569",
            padx=10,
            pady=5,
        )
        self._status_badge.pack(side="right", anchor="n", pady=4)

        # Canlı bilgi şeridi
        self._info_frame = tk.Frame(
            container,
            bg="#eff6ff",
            highlightbackground="#bfdbfe",
            highlightthickness=1,
            padx=12,
            pady=9,
        )
        self._info_frame.pack(fill="x", pady=(0, 12))
        self._info_label = tk.Label(
            self._info_frame,
            textvariable=self._info_var,
            font=("Segoe UI", 9),
            bg="#eff6ff",
            fg="#1e3a8a",
            anchor="w",
            justify="left",
            wraplength=375,
        )
        self._info_label.pack(fill="x")

        # Kimlik bilgileri kartı
        cred_card = tk.Frame(
            container,
            bg="#ffffff",
            highlightbackground="#e2e8f0",
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        cred_card.pack(fill="x", pady=(0, 12))

        ttk.Label(cred_card, text="Hesap Bilgileri", style="CardTitle.TLabel").pack(
            anchor="w", pady=(0, 8)
        )

        ttk.Label(cred_card, text="Kullanıcı Adı (T.C. Kimlik No)", style="Field.TLabel").pack(
            anchor="w"
        )
        self._username_entry = ttk.Entry(
            cred_card,
            textvariable=self._username_var,
            font=("Segoe UI", 10),
        )
        self._username_entry.pack(fill="x", pady=(3, 8))

        ttk.Label(cred_card, text="Şifre", style="Field.TLabel").pack(anchor="w")
        self._password_entry = ttk.Entry(
            cred_card,
            textvariable=self._password_var,
            show="*",
            font=("Segoe UI", 10),
        )
        self._password_entry.pack(fill="x", pady=(3, 4))

        options_row = ttk.Frame(cred_card, style="Card.TFrame")
        options_row.pack(fill="x", pady=(0, 6))

        show_cb = tk.Checkbutton(
            options_row,
            text="Şifreyi göster",
            variable=self._show_password_var,
            command=self._toggle_password_visibility,
            bg="#ffffff",
            activebackground="#ffffff",
            fg="#334155",
            font=("Segoe UI", 8),
        )
        show_cb.pack(side="left")

        self._saved_hint_label = ttk.Label(
            options_row,
            text="Şifre kayıtlı (değiştirmek için yazın)" if self._has_saved_credentials else "",
            style="Hint.TLabel",
        )
        self._saved_hint_label.pack(side="right")

        # İşlem butonları
        buttons_frame = ttk.Frame(container, style="Bg.TFrame")
        buttons_frame.pack(fill="x", pady=(0, 12))

        self._login_button = ttk.Button(
            buttons_frame,
            text="Bağlan / Giriş Yap",
            style="Action.TButton",
            command=self._handle_login_click,
        )
        self._login_button.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self._logout_button = ttk.Button(
            buttons_frame,
            text="Çıkış Yap",
            style="Secondary.TButton",
            command=self._handle_logout_click,
        )
        self._logout_button.pack(side="left", fill="x", expand=True, padx=(6, 0))

        # Kaydet ve kapat satırı
        secondary_row = ttk.Frame(container, style="Bg.TFrame")
        secondary_row.pack(fill="x", pady=(0, 12))

        self._save_button = ttk.Button(
            secondary_row,
            text="Bilgileri Kaydet",
            style="Secondary.TButton",
            command=self._handle_save_click,
        )
        self._save_button.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self._quit_button = ttk.Button(
            secondary_row,
            text="Uygulamadan Çık",
            style="Secondary.TButton",
            command=self._handle_quit_click,
        )
        self._quit_button.pack(side="left", fill="x", expand=True, padx=(6, 0))

        # Bilgi / Olay akışı kutusu
        log_card = tk.Frame(
            container,
            bg="#ffffff",
            highlightbackground="#e2e8f0",
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        log_card.pack(fill="both", expand=True)

        ttk.Label(log_card, text="Bilgi Mesajları", style="CardTitle.TLabel").pack(
            anchor="w", pady=(0, 6)
        )

        log_inner = tk.Frame(log_card, bg="#ffffff")
        log_inner.pack(fill="both", expand=True)

        self._log_text = tk.Text(
            log_inner,
            height=7,
            wrap="word",
            state="disabled",
            bg="#f8fafc",
            fg="#1e293b",
            relief="flat",
            font=("Segoe UI", 8),
            padx=6,
            pady=6,
        )
        scrollbar = ttk.Scrollbar(log_inner, command=self._log_text.yview)
        self._log_text.configure(yscrollcommand=scrollbar.set)
        self._log_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _center_window(self) -> None:
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def _toggle_password_visibility(self) -> None:
        self._password_entry.configure(show="" if self._show_password_var.get() else "*")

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

    def set_state(self, state: ConnectionState, message: str = "") -> None:
        """Bağlantı durumu rozetini ve bilgi şeridini günceller (thread-safe)."""

        def _apply() -> None:
            fg, bg = _STATE_BADGE_COLORS.get(state, ("#475569", "#e2e8f0"))
            self._status_var.set(state.value)
            self._status_badge.configure(fg=fg, bg=bg)
            if message:
                self._info_var.set(message)

        self._run_on_ui(_apply)

    def set_info(self, message: str) -> None:
        """Sadece üst bilgi şeridini günceller (thread-safe)."""
        self._run_on_ui(lambda: self._info_var.set(message))

    def append_log(self, message: str) -> None:
        """Zaman damgalı kullanıcı bilgi mesajı ekler (thread-safe)."""
        timestamp = datetime.now().strftime("%H:%M:%S")

        def _apply() -> None:
            self._log_text.configure(state="normal")
            self._log_text.insert("end", f"[{timestamp}] {message}\n")
            self._log_text.see("end")
            self._log_text.configure(state="disabled")

        self._run_on_ui(_apply)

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
