import os
import sys
import time
import shutil
import threading
import subprocess
import tkinter as tk
from tkinter import filedialog
import serial.tools.list_ports

try:
    import customtkinter as ctk
except ImportError:
    raise ImportError("يرجى تثبيت المكتبات المطلوبة أولاً عبر الأمر: pip install customtkinter pyserial")

# استيراد المحرك الرئيسي من الملف الأول
from spd_core_engine import (
    UNISOC_SOC_PROFILES,
    GitHubResourceManager,
    USBDriverManager,
    PACExtractor,
    NativeSPDEngine,
    ExternalCLIBridge
)


class UniversalSPDApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Universal Unisoc / SPD Suite (Auto-Downloader + Bypass + Drivers)")
        self.geometry("920x740")
        self.resizable(False, False)

        self.stop_flag = False
        self.is_running = False
        self.res_manager = GitHubResourceManager(base_dir="spd_resources", log_fn=self.log)
        self.drv_manager = USBDriverManager(drivers_dir="spd_resources/drivers", log_fn=self.log)

        self._build_ui()

    def _build_ui(self):
        # --- الشريط العلوي (العنوان + زر التحميل التلقائي) ---
        top_bar = ctk.CTkFrame(self, fg_color="transparent")
        top_bar.pack(fill="x", padx=20, pady=(15, 5))

        ctk.CTkLabel(
            top_bar,
            text="أداة إدارة وتفليش معالجات Unisoc / SPD الشاملة",
            font=ctk.CTkFont(size=20, weight="bold")
        ).pack(side="right")

        self.download_btn = ctk.CTkButton(
            top_bar,
            text="⬇ تحميل وتحديث كل الملفات والأدوات تلقائياً",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#2980B9",
            hover_color="#1F618D",
            height=34,
            command=self._start_resource_download
        )
        self.download_btn.pack(side="left", padx=(0, 10))

        self.port_status_label = ctk.CTkLabel(
            top_bar,
            text="الحالة: في انتظار التوصيل",
            text_color="#F39C12",
            font=ctk.CTkFont(size=13, weight="bold")
        )
        self.port_status_label.pack(side="left", padx=10)

        # --- بطاقة اختيار المعالج ---
        soc_card = ctk.CTkFrame(self)
        soc_card.pack(fill="x", padx=20, pady=6)

        ctk.CTkLabel(soc_card, text=":اختر المعالج (SoC)", font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=0, column=2, padx=15, pady=10, sticky="e"
        )
        self.soc_var = ctk.StringVar(value="UMS512 (T618 / T610 / T700)")
        self.soc_menu = ctk.CTkOptionMenu(
            soc_card,
            values=list(UNISOC_SOC_PROFILES.keys()),
            variable=self.soc_var,
            width=260,
            command=self._on_soc_change
        )
        self.soc_menu.grid(row=0, column=1, padx=10, pady=10, sticky="e")

        self.bypass_var = ctk.BooleanVar(value=True)
        self.bypass_switch = ctk.CTkSwitch(
            soc_card,
            text="تفعيل تجاوز الحماية (UnisocBypass / CVE-2022-38694)",
            variable=self.bypass_var,
            font=ctk.CTkFont(size=13, weight="bold")
        )
        self.bypass_switch.grid(row=0, column=0, padx=15, pady=10, sticky="w")

        self.addr_info_label = ctk.CTkLabel(
            soc_card,
            text="FDL1: 0x5500  |  FDL2: 0x9EFFFE00  |  Bypass Exec: 0x3EE8",
            text_color="#5DADE2",
            font=ctk.CTkFont(size=12)
        )
        self.addr_info_label.grid(row=1, column=0, columnspan=3, padx=15, pady=(0, 8))

        # --- بطاقة تحديد الملفات (PAC أو FDL) ---
        files_card = ctk.CTkFrame(self)
        files_card.pack(fill="x", padx=20, pady=6)

        self.source_mode = ctk.StringVar(value="manual")
        ctk.CTkRadioButton(
            files_card, text="استخراج تلقائي من فلاشة (.pac)", variable=self.source_mode,
            value="pac", command=self._toggle_file_inputs
        ).grid(row=0, column=2, padx=15, pady=8, sticky="e")

        ctk.CTkRadioButton(
            files_card, text="استخدام ملفات FDL1 / FDL2 جاهزة", variable=self.source_mode,
            value="manual", command=self._toggle_file_inputs
        ).grid(row=0, column=1, padx=15, pady=8, sticky="e")

        self.pac_entry = ctk.CTkEntry(files_card, placeholder_text="مسار ملف الفلاشة .pac ...", width=560, state="disabled")
        self.pac_entry.grid(row=1, column=1, columnspan=2, padx=(15, 5), pady=4, sticky="e")
        self.pac_btn = ctk.CTkButton(files_card, text="استعراض PAC", width=110, state="disabled", command=self._browse_pac)
        self.pac_btn.grid(row=1, column=0, padx=15, pady=4)

        self.fdl1_entry = ctk.CTkEntry(files_card, width=560)
        self.fdl1_entry.insert(0, os.path.join("spd_resources", "fdl", "fdl1-dl.bin"))
        self.fdl1_entry.grid(row=2, column=1, columnspan=2, padx=(15, 5), pady=4, sticky="e")
        self.fdl1_btn = ctk.CTkButton(files_card, text="اختيار FDL1", width=110, command=self._browse_fdl1)
        self.fdl1_btn.grid(row=2, column=0, padx=15, pady=4)

        self.fdl2_entry = ctk.CTkEntry(files_card, width=560)
        self.fdl2_entry.insert(0, os.path.join("spd_resources", "fdl", "fdl2-dl.bin"))
        self.fdl2_entry.grid(row=3, column=1, columnspan=2, padx=(15, 5), pady=(4, 10), sticky="e")
        self.fdl2_btn = ctk.CTkButton(files_card, text="اختيار FDL2", width=110, command=self._browse_fdl2)
        self.fdl2_btn.grid(row=3, column=0, padx=15, pady=(4, 10))

        # --- التبويبات (مسح البارتشنات + سحب/تفليش + تعريفات USB) ---
        self.tabview = ctk.CTkTabview(self, height=175)
        self.tabview.pack(fill="x", padx=20, pady=6)

        tab_erase = self.tabview.add("مسح البارتشنات وإعادة الإقلاع (Erase & FRP)")
        tab_rw = self.tabview.add("سحب وتفليش بارتشن محدد (Read / Write)")
        tab_drivers = self.tabview.add("تعريفات USB (Drivers)")

        # === محتوى التبويب 1: مسح البارتشنات ===
        chk_frame = ctk.CTkFrame(tab_erase, fg_color="transparent")
        chk_frame.pack(fill="x", pady=8)

        self.chk_frp = ctk.CTkCheckBox(chk_frame, text="FRP (persist / frp)")
        self.chk_frp.select()
        self.chk_frp.pack(side="right", padx=12)

        self.chk_userdata = ctk.CTkCheckBox(chk_frame, text="فورمات (userdata)")
        self.chk_userdata.select()
        self.chk_userdata.pack(side="right", padx=12)

        self.chk_cache = ctk.CTkCheckBox(chk_frame, text="الكاش (cache)")
        self.chk_cache.select()
        self.chk_cache.pack(side="right", padx=12)

        self.chk_reboot = ctk.CTkCheckBox(chk_frame, text="إعادة تشغيل تلقائي (Reboot)")
        self.chk_reboot.select()
        self.chk_reboot.pack(side="left", padx=12)

        btn_row1 = ctk.CTkFrame(tab_erase, fg_color="transparent")
        btn_row1.pack(fill="x", pady=8)

        self.start_btn = ctk.CTkButton(
            btn_row1,
            text="بدء المسح وإعادة الإقلاع",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=38,
            fg_color="#28B463",
            hover_color="#1D8348",
            command=self._start_erase_task
        )
        self.start_btn.pack(side="right", fill="x", expand=True, padx=(10, 0))

        self.stop_btn = ctk.CTkButton(
            btn_row1,
            text="إيقاف",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=38,
            width=100,
            fg_color="#C0392B",
            hover_color="#922B21",
            state="disabled",
            command=self._stop_task
        )
        self.stop_btn.pack(side="left")

        # === محتوى التبويب 2: سحب وتفليش بارتشن محدد ===
        rw_row1 = ctk.CTkFrame(tab_rw, fg_color="transparent")
        rw_row1.pack(fill="x", pady=8)

        ctk.CTkLabel(rw_row1, text=":اسم البارتشن", font=ctk.CTkFont(size=13, weight="bold")).pack(side="right", padx=8)
        self.part_name_combo = ctk.CTkComboBox(
            rw_row1,
            values=["boot", "uboot", "splloader", "vbmeta", "recovery", "dtbo", "persist", "miscdata", "super"],
            width=160
        )
        self.part_name_combo.pack(side="right", padx=8)

        self.img_path_entry = ctk.CTkEntry(rw_row1, placeholder_text="مسار حفظ/اختيار ملف .img ...", width=360)
        self.img_path_entry.pack(side="right", padx=8)

        ctk.CTkButton(rw_row1, text="استعراض", width=90, command=self._browse_img).pack(side="left", padx=8)

        rw_row2 = ctk.CTkFrame(tab_rw, fg_color="transparent")
        rw_row2.pack(fill="x", pady=8)

        ctk.CTkButton(
            rw_row2, text="سحب البارتشن (Read Partition)", fg_color="#2980B9", height=36,
            command=lambda: self._start_rw_task("read")
        ).pack(side="right", fill="x", expand=True, padx=5)

        ctk.CTkButton(
            rw_row2, text="تفليش البارتشن (Write Partition)", fg_color="#D35400", height=36,
            command=lambda: self._start_rw_task("write")
        ).pack(side="right", fill="x", expand=True, padx=5)

        ctk.CTkButton(
            rw_row2, text="قراءة جدول التقسيمات (GPT)", fg_color="#8E44AD", height=36,
            command=lambda: self._start_rw_task("gpt")
        ).pack(side="left", fill="x", expand=True, padx=5)

        # === محتوى التبويب 3: قسم تعريفات USB (Drivers) ===
        drv_info = ctk.CTkLabel(
            tab_drivers,
            text="تحتاج معالجات SPD/Unisoc إلى تعريف (SPRD U2S Diag) للاتصال المباشر، أو تعريف (LibUSB / WinUSB) لتشغيل أدوات Bypass.",
            font=ctk.CTkFont(size=12),
            text_color="#BDC3C7"
        )
        drv_info.pack(pady=(6, 10))

        drv_btn_row = ctk.CTkFrame(tab_drivers, fg_color="transparent")
        drv_btn_row.pack(fill="x", pady=6)

        ctk.CTkButton(
            drv_btn_row,
            text="1. تحميل وتشغيل أداة Zadig (لتثبيت LibUSB/WinUSB)",
            fg_color="#16A085",
            hover_color="#117864",
            height=38,
            command=self._run_zadig_installer
        ).pack(side="right", fill="x", expand=True, padx=5)

        ctk.CTkButton(
            drv_btn_row,
            text="2. تثبيت تعريفات INF من مجلد",
            fg_color="#2980B9",
            hover_color="#1F618D",
            height=38,
            command=self._install_inf_from_folder
        ).pack(side="right", fill="x", expand=True, padx=5)

        ctk.CTkButton(
            drv_btn_row,
            text="فحص اتصال الهاتف الآن",
            fg_color="#E67E22",
            hover_color="#BA4A00",
            height=38,
            command=self._check_usb_now
        ).pack(side="right", padx=5)

        ctk.CTkButton(
            drv_btn_row,
            text="إدارة الأجهزة",
            fg_color="#566573",
            hover_color="#2C3E50",
            height=38,
            width=110,
            command=self.drv_manager.open_device_manager
        ).pack(side="left", padx=5)

        # --- شريط التقدم وسجل العمليات ---
        self.progress_bar = ctk.CTkProgressBar(self)
        self.progress_bar.pack(fill="x", padx=20, pady=(4, 6))
        self.progress_bar.set(0)

        self.log_box = ctk.CTkTextbox(self, height=180, font=ctk.CTkFont(family="Consolas", size=12))
        self.log_box.pack(fill="both", expand=True, padx=20, pady=(0, 15))
        self.log("[*] مرحباً بك. الخطوة الأولى: اضغط 'تحميل وتحديث كل الملفات والأدوات تلقائياً' لتجهيز الملفات.")

    # --- دوال التفاعل ---
    def log(self, message: str):
        self.after(0, self._append_log, message)

    def _append_log(self, message: str):
        self.log_box.insert("end", message + "\n")
        self.log_box.see("end")

    def _start_resource_download(self):
        self.download_btn.configure(state="disabled", text="جاري التحميل من GitHub...")
        threading.Thread(target=self._download_worker, daemon=True).start()

    def _download_worker(self):
        try:
            self.res_manager.sync_all_resources()
        finally:
            self.after(0, lambda: self.download_btn.configure(
                state="normal", text="⬇ تحميل وتحديث كل الملفات والأدوات تلقائياً"
            ))

    def _on_soc_change(self, choice: str):
        prof = UNISOC_SOC_PROFILES[choice]
        exec_str = hex(prof["exec_addr"]) if prof["exec_addr"] else "غير مدعوم"
        self.addr_info_label.configure(
            text=f"FDL1: {hex(prof['fdl1_addr'])}  |  FDL2: {hex(prof['fdl2_addr'])}  |  Bypass Exec: {exec_str}"
        )
        if prof["supports_bypass"]:
            self.bypass_switch.configure(state="normal")
        else:
            self.bypass_var.set(False)
            self.bypass_switch.configure(state="disabled")

        self.fdl1_entry.delete(0, "end")
        self.fdl1_entry.insert(0, os.path.join("spd_resources", "fdl", prof["default_fdl1"]))
        self.fdl2_entry.delete(0, "end")
        self.fdl2_entry.insert(0, os.path.join("spd_resources", "fdl", prof["default_fdl2"]))

    def _toggle_file_inputs(self):
        is_pac = self.source_mode.get() == "pac"
        self.pac_entry.configure(state="normal" if is_pac else "disabled")
        self.pac_btn.configure(state="normal" if is_pac else "disabled")

        state_manual = "disabled" if is_pac else "normal"
        self.fdl1_entry.configure(state=state_manual)
        self.fdl1_btn.configure(state=state_manual)
        self.fdl2_entry.configure(state=state_manual)
        self.fdl2_btn.configure(state=state_manual)

    def _browse_pac(self):
        path = filedialog.askopenfilename(filetypes=[("SPD PAC Firmware", "*.pac")])
        if path:
            self.pac_entry.delete(0, "end")
            self.pac_entry.insert(0, path)

    def _browse_fdl1(self):
        path = filedialog.askopenfilename(filetypes=[("Binary Files", "*.bin"), ("All Files", "*.*")])
        if path:
            self.fdl1_entry.delete(0, "end")
            self.fdl1_entry.insert(0, path)

    def _browse_fdl2(self):
        path = filedialog.askopenfilename(filetypes=[("Binary Files", "*.bin"), ("All Files", "*.*")])
        if path:
            self.fdl2_entry.delete(0, "end")
            self.fdl2_entry.insert(0, path)

    def _browse_img(self):
        path = filedialog.asksaveasfilename(defaultextension=".img", filetypes=[("Image Files", "*.img *.bin"), ("All Files", "*.*")])
        if path:
            self.img_path_entry.delete(0, "end")
            self.img_path_entry.insert(0, path)

    # --- دوال قسم التعريفات USB Drivers ---
    def _run_zadig_installer(self):
        def worker():
            try:
                exe_path = self.drv_manager.download_zadig_tool()
                self.log("[*] جاري فتح أداة Zadig... اختر 'SPRD U2S Diag' من القائمة واضغط Install Driver.")
                subprocess.Popen([exe_path])
            except Exception as e:
                self.log(f"[✘] خطأ في تشغيل Zadig: {e}")
        threading.Thread(target=worker, daemon=True).start()

    def _install_inf_from_folder(self):
        folder = filedialog.askdirectory(title="اختر المجلد الذي يحتوي على تعريفات SPRD / Unisoc (.inf)")
        if folder:
            threading.Thread(target=lambda: self._safe_run(lambda: self.drv_manager.install_inf_drivers(folder)), daemon=True).start()

    def _check_usb_now(self):
        devices = self.drv_manager.check_connected_spd_devices()
        if devices:
            for d in devices:
                self.log(f"[+] جهاز SPD متصل حالياً: {d}")
            self.port_status_label.configure(text="الحالة: جهاز SPD متصل", text_color="#2ECC71")
        else:
            self.log("[-] لم يتم العثور على أي منفذ SPD حالياً. تأكد من إغلاق الهاتف والضغط على خفض الصوت أثناء التوصيل.")
            self.port_status_label.configure(text="الحالة: غير متصل", text_color="#E74C3C")

    def _safe_run(self, fn):
        try:
            fn()
        except Exception as e:
            self.log(f"[✘] خطأ: {e}")

    def _stop_task(self):
        self.stop_flag = True
        self.log("[!] جاري إيقاف الانتظار...")

    def _get_fdl_config(self):
        prof = UNISOC_SOC_PROFILES[self.soc_var.get()]
        if self.source_mode.get() == "pac":
            info = PACExtractor(self.pac_entry.get().strip()).extract_fdls(log_fn=self.log)
            return info["fdl1_path"], info["fdl1_addr"], info["fdl2_path"], info["fdl2_addr"], prof
        else:
            f1 = self.fdl1_entry.get().strip()
            f2 = self.fdl2_entry.get().strip()
            if not os.path.exists(f1) or not os.path.exists(f2):
                raise FileNotFoundError("ملفات FDL غير موجودة. يرجى تحميل الموارد من الزر العلوي أو تحديدها يدوياً.")
            return f1, prof["fdl1_addr"], f2, prof["fdl2_addr"], prof

    def _wait_for_port(self, timeout=45) -> str:
        self.log("[*] في انتظار توصيل الهاتف بوضع SPD (اضغط خفض الصوت ووصل كابل USB)...")
        self.after(0, lambda: self.port_status_label.configure(text="الحالة: في انتظار توصيل الهاتف...", text_color="#F39C12"))
        start = time.time()
        while time.time() - start < timeout:
            if self.stop_flag:
                raise InterruptedError("تم إلغاء العملية.")
            for port in serial.tools.list_ports.comports():
                if port.vid == 0x1782:
                    self.log(f"[+] تم اكتشاف المنفذ: {port.device}")
                    self.after(0, lambda p=port.device: self.port_status_label.configure(text=f"متصل: {p}", text_color="#2ECC71"))
                    return port.device
            time.sleep(0.4)
        raise TimeoutError("انتهى وقت الانتظار ولم يتم توصيل الهاتف.")

    # --- مهام المسح ---
    def _start_erase_task(self):
        if self.is_running:
            return
        self.is_running = True
        self.stop_flag = False
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.progress_bar.set(0)
        threading.Thread(target=self._erase_worker, daemon=True).start()

    def _erase_worker(self):
        try:
            partitions = []
            if self.chk_frp.get():
                partitions.extend(["persist", "frp"])
            if self.chk_userdata.get():
                partitions.append("userdata")
            if self.chk_cache.get():
                partitions.append("cache")
            if not partitions:
                raise ValueError("يرجى اختيار بارتشن واحد على الأقل للمسح.")

            f1_path, f1_addr, f2_path, f2_addr, prof = self._get_fdl_config()

            if self.bypass_var.get():
                self.log("[*] بدء التنفيذ بوضع تجاوز الحماية (Bypass)...")
                cmds = []
                for p in partitions:
                    cmds.extend(["erase_part", p])
                if self.chk_reboot.get():
                    cmds.append("reset")

                bridge = ExternalCLIBridge()
                bridge.execute_sequence(f1_path, f1_addr, f2_path, f2_addr, cmds, prof["exec_addr"], log_fn=self.log)
                self.after(0, lambda: self.progress_bar.set(1.0))
            else:
                port = self._wait_for_port()
                engine = NativeSPDEngine(port, f1_addr, f2_addr)
                if not engine.connect():
                    raise RuntimeError("فشلت المصافحة الأولية مع المعالج.")
                engine.load_fdl(f1_path, 1, lambda v: self.after(0, lambda: self.progress_bar.set(v * 0.3)))
                engine.load_fdl(f2_path, 2, lambda v: self.after(0, lambda: self.progress_bar.set(0.3 + v * 0.5)))
                time.sleep(0.5)
                for p in partitions:
                    ok = engine.erase_partition(p)
                    self.log(f"[{'+'if ok else '-'}] مسح ({p}): {'تم بنجاح' if ok else 'فشل أو غير موجود'}")
                if self.chk_reboot.get():
                    engine.reboot()
                self.after(0, lambda: self.progress_bar.set(1.0))

            self.log("[✔] اكتملت عملية المسح وإعادة الإقلاع بنجاح!")
        except Exception as e:
            self.log(f"[✘] خطأ: {e}")
        finally:
            self.is_running = False
            self.after(0, lambda: self.start_btn.configure(state="normal"))
            self.after(0, lambda: self.stop_btn.configure(state="disabled"))

    # --- مهام سحب وتفليش البارتشنات ---
    def _start_rw_task(self, mode: str):
        if self.is_running:
            return
        self.is_running = True
        self.progress_bar.set(0.2)
        threading.Thread(target=self._rw_worker, args=(mode,), daemon=True).start()

    def _rw_worker(self, mode: str):
        try:
            f1_path, f1_addr, f2_path, f2_addr, prof = self._get_fdl_config()
            part_name = self.part_name_combo.get().strip()
            img_path = self.img_path_entry.get().strip()
            exec_addr = prof["exec_addr"] if self.bypass_var.get() else None

            if mode == "gpt":
                cmds = ["partition_list", "device_partitions.xml"]
            elif mode == "read":
                out_file = img_path or f"{part_name}_backup.img"
                cmds = ["read_part", part_name, "0", "0", out_file]
            elif mode == "write":
                if not img_path or not os.path.exists(img_path):
                    raise FileNotFoundError("يرجى تحديد ملف .img صالح لتفليشه.")
                cmds = ["write_part", part_name, img_path]
            else:
                return

            bridge = ExternalCLIBridge()
            bridge.execute_sequence(f1_path, f1_addr, f2_path, f2_addr, cmds, exec_addr, log_fn=self.log)
            self.after(0, lambda: self.progress_bar.set(1.0))
            self.log("[✔] اكتملت عملية البارتشن بنجاح!")
        except Exception as e:
            self.log(f"[✘] خطأ: {e}")
        finally:
            self.is_running = False


def _prepare_runtime_dir():
    """عند التشغيل كبرنامج تنفيذي: تفكيك مجلد spd_resources بجانب الملف التنفيذي والعمل منه."""
    if not getattr(sys, "frozen", False):
        return
    exe_dir = os.path.dirname(sys.executable)
    os.chdir(exe_dir)
    target = os.path.join(exe_dir, "spd_resources")
    bundled = os.path.join(getattr(sys, "_MEIPASS", exe_dir), "spd_resources")
    if os.path.isdir(bundled) and os.path.abspath(bundled) != os.path.abspath(target):
        for root, _, files in os.walk(bundled):
            rel = os.path.relpath(root, bundled)
            dst_dir = os.path.join(target, rel)
            os.makedirs(dst_dir, exist_ok=True)
            for fn in files:
                dst = os.path.join(dst_dir, fn)
                if not os.path.exists(dst):
                    shutil.copy2(os.path.join(root, fn), dst)


if __name__ == "__main__":
    _prepare_runtime_dir()
    app = UniversalSPDApp()
    app.mainloop()
