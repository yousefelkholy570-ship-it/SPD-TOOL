import os
import sys
import base64
import shutil
import subprocess
import threading
import winreg

try:
    import customtkinter as ctk
    from tkinter import filedialog
except ImportError:
    ctk = None

APP_NAME = "UniversalSPDTool"
DISPLAY_NAME = "Universal SPD Tool"
VERSION = "1.0.0"
PUBLISHER = "Universal SPD Tool"
REG_UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\UniversalSPDTool"


def default_install_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Programs", APP_NAME)


def get_source_exe() -> str:
    if getattr(sys, "frozen", False):
        p = os.path.join(sys._MEIPASS, APP_NAME + ".exe")
        if os.path.exists(p):
            return p
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist", APP_NAME + ".exe")
    if os.path.exists(p):
        return p
    raise FileNotFoundError("ملف البرنامج UniversalSPDTool.exe غير موجود.")


def desktop_shortcut_path() -> str:
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    return os.path.join(desktop, DISPLAY_NAME + ".lnk")


def start_menu_dir() -> str:
    return os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")),
        "Microsoft", "Windows", "Start Menu", "Programs", DISPLAY_NAME,
    )


def start_menu_shortcut_path() -> str:
    return os.path.join(start_menu_dir(), DISPLAY_NAME + ".lnk")


def _ps_escape(s: str) -> str:
    return s.replace("'", "''")


def write_uninstaller(install_dir: str):
    cmd_path = os.path.join(install_dir, "uninstall.cmd")
    lines = [
        "@echo off",
        "ping -n 3 127.0.0.1 >nul",
        'del /f /q "%s" 2>nul' % desktop_shortcut_path(),
        'rmdir /s /q "%s" 2>nul' % start_menu_dir(),
        'reg delete "HKCU\\%s" /f >nul 2>&1' % REG_UNINSTALL,
        'cd /d "%TEMP%"',
        '(goto) 2>nul & rd /s /q "%~dp0."',
    ]
    with open(cmd_path, "w", encoding="mbcs", errors="replace") as f:
        f.write("\r\n".join(lines) + "\r\n")
    return cmd_path


def write_registry(install_dir: str, exe_path: str):
    size_kb = 0
    try:
        size_kb = max(1, os.path.getsize(exe_path) // 1024)
    except OSError:
        pass
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_UNINSTALL)
    try:
        vals = {
            "DisplayName": DISPLAY_NAME,
            "DisplayVersion": VERSION,
            "Publisher": PUBLISHER,
            "InstallLocation": install_dir,
            "DisplayIcon": exe_path,
            "UninstallString": '"%s"' % os.path.join(install_dir, "uninstall.cmd"),
            "NoModify": 1,
            "NoRepair": 1,
            "EstimatedSize": size_kb,
        }
        for name, val in vals.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ if isinstance(val, str) else winreg.REG_DWORD, val)
    finally:
        winreg.CloseKey(key)


def install(install_dir: str, desktop: bool, start_menu: bool, log=print) -> str:
    install_dir = os.path.normpath(os.path.abspath(install_dir))
    source = get_source_exe()
    os.makedirs(install_dir, exist_ok=True)
    target_exe = os.path.join(install_dir, APP_NAME + ".exe")
    log("[*] نسخ ملف البرنامج إلى: " + install_dir)
    if os.path.abspath(source) != os.path.abspath(target_exe):
        shutil.copy2(source, target_exe)

    # إنشاء الاختصارات المطلوبة فقط
    made = []
    lines = ["$ws = New-Object -ComObject WScript.Shell"]
    if desktop:
        lines.append("$s = $ws.CreateShortcut('%s')" % _ps_escape(desktop_shortcut_path()))
        lines.append("$s.TargetPath = '%s'" % _ps_escape(target_exe))
        lines.append("$s.WorkingDirectory = '%s'" % _ps_escape(install_dir))
        lines.append("$s.Description = '%s'" % _ps_escape(DISPLAY_NAME))
        lines.append("$s.Save()")
        made.append(desktop_shortcut_path())
    if start_menu:
        os.makedirs(start_menu_dir(), exist_ok=True)
        lines.append("$s = $ws.CreateShortcut('%s')" % _ps_escape(start_menu_shortcut_path()))
        lines.append("$s.TargetPath = '%s'" % _ps_escape(target_exe))
        lines.append("$s.WorkingDirectory = '%s'" % _ps_escape(install_dir))
        lines.append("$s.Description = '%s'" % _ps_escape(DISPLAY_NAME))
        lines.append("$s.Save()")
        made.append(start_menu_shortcut_path())
    if made:
        encoded = base64.b64encode("\n".join(lines).encode("utf-16le")).decode("ascii")
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
            capture_output=True, text=True,
        )
        if res.returncode != 0:
            raise RuntimeError("فشل إنشاء الاختصارات: " + (res.stderr or res.stdout).strip())
        for m in made:
            log("[+] تم إنشاء الاختصار: " + m)

    log("[*] إنشاء أداة الإزالة وتسجيل البرنامج...")
    write_uninstaller(install_dir)
    write_registry(install_dir, target_exe)
    log("[✔] اكتمل التثبيت بنجاح.")
    return target_exe


def uninstall_silent():
    install_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
    cmd_path = os.path.join(install_dir, "uninstall.cmd")
    if os.path.exists(cmd_path):
        subprocess.Popen(["cmd.exe", "/c", cmd_path])


class InstallerApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title("مثبت " + DISPLAY_NAME)
        self.geometry("560x430")
        self.resizable(False, False)
        self.installed = False
        self.target_exe = ""

        ctk.CTkLabel(
            self, text="تثبيت " + DISPLAY_NAME,
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(pady=(18, 4))
        ctk.CTkLabel(
            self,
            text="أداة إدارة وتفليش معالجات Unisoc / SPD مع جميع الملفات المطلوبة.",
            text_color="#BDC3C7",
        ).pack(pady=(0, 12))

        dir_card = ctk.CTkFrame(self)
        dir_card.pack(fill="x", padx=20, pady=(0, 10))
        ctk.CTkLabel(dir_card, text="مجلد التثبيت:", font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=0, column=2, padx=(12, 6), pady=10
        )
        self.dir_entry = ctk.CTkEntry(dir_card, width=340, justify="left")
        self.dir_entry.insert(0, default_install_dir())
        self.dir_entry.grid(row=0, column=1, padx=6, pady=10)
        self.browse_btn = ctk.CTkButton(dir_card, text="استعراض", width=80, command=self._browse)
        self.browse_btn.grid(row=0, column=0, padx=(6, 12), pady=10)

        opt_card = ctk.CTkFrame(self)
        opt_card.pack(fill="x", padx=20, pady=(0, 10))
        self.chk_desktop = ctk.CTkCheckBox(opt_card, text="إنشاء اختصار على سطح المكتب")
        self.chk_desktop.select()
        self.chk_desktop.grid(row=0, column=1, padx=12, pady=(10, 4), sticky="e")
        self.chk_start = ctk.CTkCheckBox(opt_card, text="إنشاء اختصار في قائمة ابدأ")
        self.chk_start.select()
        self.chk_start.grid(row=1, column=1, padx=12, pady=4, sticky="e")
        self.chk_run = ctk.CTkCheckBox(opt_card, text="تشغيل البرنامج بعد التثبيت")
        self.chk_run.select()
        self.chk_run.grid(row=2, column=1, padx=12, pady=(4, 10), sticky="e")

        self.install_btn = ctk.CTkButton(
            self, text="تثبيت", height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#28B463", hover_color="#1D8348",
            command=self._start_install,
        )
        self.install_btn.pack(fill="x", padx=20, pady=(4, 8))

        self.progress = ctk.CTkProgressBar(self)
        self.progress.pack(fill="x", padx=20, pady=(0, 6))
        self.progress.set(0)

        self.status_label = ctk.CTkLabel(self, text="اضغط 'تثبيت' لبدء العملية.", text_color="#F39C12")
        self.status_label.pack(pady=(0, 6))

    def _browse(self):
        folder = filedialog.askdirectory(initialdir=self.dir_entry.get().strip() or default_install_dir())
        if folder:
            self.dir_entry.delete(0, "end")
            self.dir_entry.insert(0, folder)

    def _log(self, msg):
        self.after(0, lambda: self.status_label.configure(text=msg))

    def _start_install(self):
        if self.installed:
            self.destroy()
            return
        self.install_btn.configure(state="disabled", text="جاري التثبيت...")
        self.browse_btn.configure(state="disabled")
        self.progress.set(0.2)
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        try:
            install_dir = self.dir_entry.get().strip() or default_install_dir()
            self._log("جاري نسخ الملفات...")
            exe = install(install_dir, self.chk_desktop.get(), self.chk_start.get(), log=self._log)
            self.after(0, lambda: self.progress.set(1.0))
            self.target_exe = exe
            self.installed = True
            run = self.chk_run.get()
            self.after(0, lambda: self._finish(run))
        except Exception as e:
            self.after(0, lambda: self._fail(str(e)))

    def _finish(self, run: bool):
        self.install_btn.configure(state="normal", text="إنهاء")
        self.status_label.configure(text="✔ تم تثبيت البرنامج بنجاح.", text_color="#2ECC71")
        if run:
            try:
                subprocess.Popen([self.target_exe], cwd=os.path.dirname(self.target_exe))
            except Exception:
                pass

    def _fail(self, err: str):
        self.install_btn.configure(state="normal", text="إعادة المحاولة")
        self.browse_btn.configure(state="normal")
        self.progress.set(0)
        self.status_label.configure(text="✘ خطأ: " + err, text_color="#E74C3C")


def parse_flag(name: str):
    for a in sys.argv[1:]:
        if a == name:
            return True
    return False


def parse_value(prefix: str, default=None):
    for a in sys.argv[1:]:
        if a.startswith(prefix + "="):
            return a.split("=", 1)[1]
    return default


if __name__ == "__main__":
    silent = parse_flag("--silent") or parse_flag("/S")
    if silent:
        d = parse_value("--dir", default_install_dir())
        log_path = os.path.join(os.environ.get("TEMP", "."), "UniversalSPDTool_setup.log")

        def file_log(m):
            try:
                with open(log_path, "a", encoding="utf-8") as f:
                    f.write(m + "\n")
            except OSError:
                pass

        try:
            install(
                d,
                desktop=not parse_flag("--no-desktop"),
                start_menu=not parse_flag("--no-startmenu"),
                log=file_log,
            )
            sys.exit(0)
        except Exception as e:
            file_log("[✘] " + str(e))
            sys.exit(1)

    if ctk is None:
        raise ImportError("المكتبة customtkinter غير مثبتة. نفذ: pip install customtkinter")
    app = InstallerApp()
    app.mainloop()
