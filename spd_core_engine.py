import os
import re
import time
import json
import struct
import shutil
import zipfile
import subprocess
import urllib.request
import serial
import serial.tools.list_ports

# ==============================================================================
# 1. قاعدة بيانات معالجات Unisoc / Spreadtrum
# ==============================================================================
UNISOC_SOC_PROFILES = {
    "UMS512 (T618 / T610 / T700)": {
        "soc_name": "UMS512",
        "fdl1_addr": 0x5500,
        "fdl2_addr": 0x9EFFFE00,
        "exec_addr": 0x3EE8,
        "supports_bypass": True,
        "default_fdl1": "fdl1-dl.bin",
        "default_fdl2": "fdl2-dl.bin"
    },
    "UMS9230 (T606 / T612 / T616)": {
        "soc_name": "UMS9230",
        "fdl1_addr": 0x65000800,
        "fdl2_addr": 0x9EFFFE00,
        "exec_addr": None,
        "supports_bypass": True,
        "default_fdl1": "fdl1-dl.bin",
        "default_fdl2": "fdl2-dl.bin"
    },
    "UMS312 (Tiger T310)": {
        "soc_name": "UMS312",
        "fdl1_addr": 0x5500,
        "fdl2_addr": 0x9EFFFE00,
        "exec_addr": None,
        "supports_bypass": True,
        "default_fdl1": "fdl1-dl.bin",
        "default_fdl2": "fdl2-dl.bin"
    },
    "UMS9620 (T820 / T760 / T770)": {
        "soc_name": "UMS9620",
        "fdl1_addr": 0x65000800,
        "fdl2_addr": 0xB4FFFE00,
        "exec_addr": None,
        "supports_bypass": False,
        "default_fdl1": "fdl1-dl.bin",
        "default_fdl2": "fdl2-dl.bin"
    },
    "SC9863A / SC9832E / SC9820E": {
        "soc_name": "SC9863A",
        "fdl1_addr": 0x5000,
        "fdl2_addr": 0x9EFFFE00,
        "exec_addr": None,
        "supports_bypass": True,
        "default_fdl1": "fdl1-dl.bin",
        "default_fdl2": "fdl2-dl.bin"
    },
    "SC7731E": {
        "soc_name": "SC7731E",
        "fdl1_addr": 0x5000,
        "fdl2_addr": 0x9EFFFE00,
        "exec_addr": None,
        "supports_bypass": False,
        "default_fdl1": "fdl1-dl.bin",
        "default_fdl2": "fdl2-dl.bin"
    },
    "UMS9117 (T117 / T107 / T127)": {
        "soc_name": "UMS9117",
        "fdl1_addr": 0x6200,
        "fdl2_addr": 0x80100000,
        "exec_addr": None,
        "supports_bypass": False,
        "default_fdl1": "t117_fdl1.bin",
        "default_fdl2": "fdl2-dl.bin"
    }
}

# ==============================================================================
# 2. مدير التحميل التلقائي للموارد من مستودعات GitHub الأربعة
# ==============================================================================
class GitHubResourceManager:
    def __init__(self, base_dir="spd_resources", log_fn=print):
        self.base_dir = os.path.abspath(base_dir)
        self.fdl_dir = os.path.join(self.base_dir, "fdl")
        self.bin_dir = os.path.join(self.base_dir, "bin")
        self.bypass_dir = os.path.join(self.base_dir, "bypass_packs")
        self.drivers_dir = os.path.join(self.base_dir, "drivers")
        self.log = log_fn

        for d in [self.fdl_dir, self.bin_dir, self.bypass_dir, self.drivers_dir]:
            os.makedirs(d, exist_ok=True)

    def _download_file(self, url: str, dest_path: str):
        req = urllib.request.Request(url, headers={"User-Agent": "UniversalSPDTool/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp, open(dest_path, "wb") as out:
            shutil.copyfileobj(resp, out)

    def _get_latest_release_assets(self, repo: str) -> list:
        api_url = f"https://api.github.com/repos/{repo}/releases/latest"
        req = urllib.request.Request(api_url, headers={"User-Agent": "UniversalSPDTool/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("assets", [])

    def sync_all_resources(self):
        self.log("[*] بدء مزامنة وتحميل الملفات من مشاريع GitHub...")

        # 1. تحميل ملفات FDL غير الموقعة من TheGammaSqueeze/UnisocBypass
        try:
            self.log("[*] 1/4: جلب ملفات FDL من TheGammaSqueeze/UnisocBypass...")
            api_fdl = "https://api.github.com/repos/TheGammaSqueeze/UnisocBypass/contents/fdl"
            req = urllib.request.Request(api_fdl, headers={"User-Agent": "UniversalSPDTool/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                files = json.loads(resp.read().decode("utf-8"))
                for item in files:
                    if item.get("type") == "file" and item.get("download_url"):
                        target = os.path.join(self.fdl_dir, item["name"])
                        self._download_file(item["download_url"], target)
                        self.log(f"    [+] تم تحميل: {item['name']}")
        except Exception as e:
            self.log(f"    [!] تعذر جلب ملفات UnisocBypass: {e}")

        # 2. تحميل أداة spd_dump وملفات FDL الإضافية من ilyakurdyukov/spreadtrum_flash
        try:
            self.log("[*] 2/4: جلب أداة spd_dump من ilyakurdyukov/spreadtrum_flash...")
            assets = self._get_latest_release_assets("ilyakurdyukov/spreadtrum_flash")
            for asset in assets:
                name = asset["name"].lower()
                if "win" in name or "spd_dump" in name or name.endswith(".bin"):
                    dest = os.path.join(self.bin_dir, asset["name"])
                    self._download_file(asset["browser_download_url"], dest)
                    self.log(f"    [+] تم تحميل: {asset['name']}")
                    if dest.endswith(".zip"):
                        with zipfile.ZipFile(dest, "r") as zf:
                            zf.extractall(self.bin_dir)
                        for root, _, fnames in os.walk(self.bin_dir):
                            for fn in fnames:
                                if fn.endswith(".bin"):
                                    shutil.copy2(os.path.join(root, fn), os.path.join(self.fdl_dir, fn))
        except Exception as e:
            self.log(f"    [!] تعذر جلب أداة spreadtrum_flash: {e}")

        # 3. تحميل أداة sfd_tool المحدثة من C-Hidery/sfd_tool
        try:
            self.log("[*] 3/4: جلب أداة sfd_tool من C-Hidery/sfd_tool...")
            assets = self._get_latest_release_assets("C-Hidery/sfd_tool")
            for asset in assets:
                name = asset["name"].lower()
                if "windows" in name or "win" in name:
                    dest = os.path.join(self.bin_dir, asset["name"])
                    self._download_file(asset["browser_download_url"], dest)
                    self.log(f"    [+] تم تحميل: {asset['name']}")
                    if dest.endswith(".zip"):
                        with zipfile.ZipFile(dest, "r") as zf:
                            zf.extractall(self.bin_dir)
        except Exception as e:
            self.log(f"    [!] تعذر جلب أداة sfd_tool: {e}")

        # 4. تحميل حزمة ثغرات CVE-2022-38694 من TomKing062
        try:
            self.log("[*] 4/4: جلب حزمة CVE-2022-38694_unlock_bootloader...")
            assets = self._get_latest_release_assets("TomKing062/CVE-2022-38694_unlock_bootloader")
            for asset in assets:
                dest = os.path.join(self.bypass_dir, asset["name"])
                self._download_file(asset["browser_download_url"], dest)
                self.log(f"    [+] تم تحميل: {asset['name']}")
                if dest.endswith(".zip"):
                    with zipfile.ZipFile(dest, "r") as zf:
                        zf.extractall(self.bypass_dir)
        except Exception as e:
            self.log(f"    [!] تعذر جلب حزمة CVE-2022-38694: {e}")

        self.log("[✔] اكتملت عملية تحميل وتجهيز الموارد في مجلد spd_resources!")


# ==============================================================================
# 3. مدير تعريفات USB لنظام ويندوز (SPRD / Unisoc & LibUSB Drivers)
# ==============================================================================
class USBDriverManager:
    def __init__(self, drivers_dir="spd_resources/drivers", log_fn=print):
        self.drivers_dir = os.path.abspath(drivers_dir)
        os.makedirs(self.drivers_dir, exist_ok=True)
        self.log = log_fn

    def check_connected_spd_devices(self) -> list:
        """فحص الأجهزة المتصلة ذات معرف Unisoc/Spreadtrum (VID_1782) وحالة تعريفها"""
        found = []
        for port in serial.tools.list_ports.comports():
            if port.vid == 0x1782:
                found.append(f"{port.device} - {port.description} (VID:{port.vid:04X} PID:{port.pid:04X})")
        return found

    def download_zadig_tool(self) -> str:
        """تحميل أداة Zadig الرسمية لتثبيت تعريف LibUSB/WinUSB لمعالجات SPD"""
        self.log("[*] جاري جلب أحدث إصدار من أداة Zadig من GitHub...")
        api_url = "https://api.github.com/repos/pbatard/libwdi/releases/latest"
        req = urllib.request.Request(api_url, headers={"User-Agent": "UniversalSPDTool/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for asset in data.get("assets", []):
                if asset["name"].lower().startswith("zadig") and asset["name"].lower().endswith(".exe"):
                    dest = os.path.join(self.drivers_dir, asset["name"])
                    req_dl = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": "UniversalSPDTool/1.0"})
                    with urllib.request.urlopen(req_dl, timeout=30) as r_dl, open(dest, "wb") as out_f:
                        shutil.copyfileobj(r_dl, out_f)
                    self.log(f"[+] تم تحميل أداة التعريفات بنجاح: {dest}")
                    return dest
        raise RuntimeError("لم يتم العثور على رابط تحميل أداة Zadig.")

    def install_inf_drivers(self, folder_path: str = None):
        """تثبيت كافة تعريفات .inf الموجودة في مجلد التعريفات عبر أداة pnputil في ويندوز"""
        target_dir = folder_path or self.drivers_dir
        inf_files = []
        for root, _, files in os.walk(target_dir):
            for f in files:
                if f.lower().endswith(".inf"):
                    inf_files.append(os.path.join(root, f))

        if not inf_files:
            raise FileNotFoundError(f"لا توجد ملفات تعريف (.inf) داخل المجلد: {target_dir}")

        self.log(f"[*] تم العثور على {len(inf_files)} ملف تعريف (.inf). جاري التثبيت عبر pnputil...")
        for inf in inf_files:
            self.log(f"    [*] تثبيت: {os.path.basename(inf)}...")
            res = subprocess.run(["pnputil", "/add-driver", inf, "/install"], capture_output=True, text=True)
            if res.returncode == 0:
                self.log(f"    [+] تم تثبيت {os.path.basename(inf)} بنجاح.")
            else:
                self.log(f"    [!] ملاحظة حول {os.path.basename(inf)}: {res.stdout.strip() or res.stderr.strip()}")

    def open_device_manager(self):
        """فتح إدارة الأجهزة في ويندوز"""
        subprocess.Popen(["mmc.exe", "devmgmt.msc"])


# ==============================================================================
# 4. مستخرج حزم الفلاشات الرسمية (.pac)
# ==============================================================================
class PACExtractor:
    def __init__(self, pac_path: str):
        if not os.path.exists(pac_path):
            raise FileNotFoundError(f"ملف الفلاشة غير موجود: {pac_path}")
        self.pac_path = pac_path

    def extract_fdls(self, output_dir="spd_resources/extracted_fdl", log_fn=print) -> dict:
        os.makedirs(output_dir, exist_ok=True)
        extracted = {}

        with open(self.pac_path, "rb") as f:
            header = f.read(2124)
            magic = header[:16].decode("utf-16le", errors="ignore")
            if "BP_R" not in magic:
                raise ValueError("الملف المحدد ليس حزمة PAC صالحة لمعالجات Spreadtrum/Unisoc.")

            file_count, dir_offset = struct.unpack("<II", header[0x814:0x81C])
            log_fn(f"[*] جاري فحص حزمة PAC ({magic.strip()}) - عدد الملفات: {file_count}")
            f.seek(dir_offset)

            for _ in range(file_count):
                entry = f.read(2580)
                if len(entry) < 2580:
                    break

                file_id = entry[4:516].decode("utf-16le", errors="ignore").split("\x00")[0].strip()
                file_name = entry[516:1028].decode("utf-16le", errors="ignore").split("\x00")[0].strip()
                file_size, data_offset = struct.unpack("<II", entry[0x608:0x610])
                load_addr = struct.unpack("<I", entry[0x618:0x61C])[0]

                if file_id.upper() in ["FDL", "FDL1", "FDL2"] or file_name.lower().endswith(".xml"):
                    if file_size > 0 and data_offset > 0:
                        pos = f.tell()
                        f.seek(data_offset)
                        data = f.read(file_size)
                        out_path = os.path.join(output_dir, file_name)
                        with open(out_path, "wb") as out_f:
                            out_f.write(data)
                        f.seek(pos)

                        log_fn(f"[+] تم استخراج: {file_id} ({file_name}) | العنوان: {hex(load_addr)}")
                        if file_id.upper() in ["FDL", "FDL1"]:
                            extracted["fdl1"] = {"path": out_path, "addr": load_addr}
                        elif file_id.upper() == "FDL2":
                            extracted["fdl2"] = {"path": out_path, "addr": load_addr}
                        elif file_name.lower().endswith(".xml"):
                            extracted["xml_addrs"] = self._parse_xml(data.decode("utf-8", errors="ignore"))

        if "fdl1" not in extracted or "fdl2" not in extracted:
            raise RuntimeError("فشل العثور على ملفات FDL1 أو FDL2 داخل الفلاشة.")

        xml_addrs = extracted.get("xml_addrs", {})
        return {
            "fdl1_path": extracted["fdl1"]["path"],
            "fdl1_addr": xml_addrs.get("fdl1", extracted["fdl1"]["addr"]),
            "fdl2_path": extracted["fdl2"]["path"],
            "fdl2_addr": xml_addrs.get("fdl2", extracted["fdl2"]["addr"]),
        }

    def _parse_xml(self, xml_text: str) -> dict:
        addrs = {}
        m1 = re.search(r'<File id="FDL".*?<Base>(0x[0-9a-fA-F]+)</Base>', xml_text, re.DOTALL)
        m2 = re.search(r'<File id="FDL2".*?<Base>(0x[0-9a-fA-F]+)</Base>', xml_text, re.DOTALL)
        if m1:
            addrs["fdl1"] = int(m1.group(1), 16)
        if m2:
            addrs["fdl2"] = int(m2.group(1), 16)
        return addrs


# ==============================================================================
# 5. المحرك المباشر بلغة Python (HDLC + Checksum/CRC16 + Erase + Reboot)
# ==============================================================================
class NativeSPDEngine:
    BSL_CMD_CONNECT      = 0x00
    BSL_CMD_START_DATA   = 0x01
    BSL_CMD_MIDST_DATA   = 0x02
    BSL_CMD_END_DATA     = 0x03
    BSL_CMD_EXEC_DATA    = 0x04
    BSL_CMD_NORMAL_RESET = 0x05
    BSL_CMD_ERASE_FLASH  = 0x0A
    BSL_REP_ACK          = 0x80

    def __init__(self, port_name: str, fdl1_addr: int, fdl2_addr: int, baudrate: int = 115200):
        self.fdl1_addr = fdl1_addr
        self.fdl2_addr = fdl2_addr
        self.ser = serial.Serial(port_name, baudrate=baudrate, timeout=3)
        self.use_crc16 = False

    def _checksum(self, data: bytes) -> int:
        total = 0
        for i in range(0, len(data), 2):
            val = (data[i] << 8) | data[i + 1] if i + 1 < len(data) else (data[i] << 8)
            total += val
        while total > 0xFFFF:
            total = (total & 0xFFFF) + (total >> 16)
        return (~total) & 0xFFFF

    def _crc16(self, data: bytes) -> int:
        crc = 0x0000
        for byte in data:
            crc ^= (byte << 8)
            for _ in range(8):
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
        return crc

    def _build_packet(self, cmd: int, payload: bytes = b"") -> bytes:
        header = struct.pack(">HH", cmd, len(payload))
        raw = header + payload
        chk = self._crc16(raw) if self.use_crc16 else self._checksum(raw)
        raw += struct.pack(">H", chk)

        escaped = bytearray([0x7E])
        for b in raw:
            if b == 0x7E:
                escaped.extend([0x7D, 0x5E])
            elif b == 0x7D:
                escaped.extend([0x7D, 0x5D])
            else:
                escaped.append(b)
        escaped.append(0x7E)
        return bytes(escaped)

    def _read_ack(self) -> int:
        raw = bytearray()
        started = False
        while True:
            b = self.ser.read(1)
            if not b:
                break
            byte = b[0]
            if byte == 0x7E:
                if started and len(raw) > 0:
                    break
                started = True
                continue
            if started:
                raw.append(byte)

        unescaped = bytearray()
        i = 0
        while i < len(raw):
            if raw[i] == 0x7D and i + 1 < len(raw):
                unescaped.append(0x7E if raw[i + 1] == 0x5E else 0x7D)
                i += 2
            else:
                unescaped.append(raw[i])
                i += 1

        if len(unescaped) >= 2:
            return struct.unpack(">H", unescaped[:2])[0]
        return 0

    def connect(self) -> bool:
        self.ser.write(b"\x7E")
        time.sleep(0.1)
        _ = self.ser.read(64)
        self.ser.write(self._build_packet(self.BSL_CMD_CONNECT))
        return self._read_ack() == self.BSL_REP_ACK

    def load_fdl(self, file_path: str, stage: int, progress_cb=None):
        addr = self.fdl1_addr if stage == 1 else self.fdl2_addr
        chunk_size = 528 if stage == 1 else 2048
        with open(file_path, "rb") as f:
            data = f.read()

        total_size = len(data)
        start_payload = struct.pack(">II", addr, total_size)
        self.ser.write(self._build_packet(self.BSL_CMD_START_DATA, start_payload))
        if self._read_ack() != self.BSL_REP_ACK:
            raise RuntimeError(f"فشل START_DATA في مرحلة FDL{stage}")

        for i in range(0, total_size, chunk_size):
            self.ser.write(self._build_packet(self.BSL_CMD_MIDST_DATA, data[i:i + chunk_size]))
            if self._read_ack() != self.BSL_REP_ACK:
                raise RuntimeError(f"فشل إرسال البيانات في FDL{stage} عند الإزاحة {i}")
            if progress_cb:
                progress_cb(min((i + chunk_size) / total_size, 1.0))

        self.ser.write(self._build_packet(self.BSL_CMD_END_DATA))
        if self._read_ack() != self.BSL_REP_ACK:
            raise RuntimeError(f"فشل END_DATA في مرحلة FDL{stage}")

        self.ser.write(self._build_packet(self.BSL_CMD_EXEC_DATA))
        if stage == 1:
            self.use_crc16 = True
            time.sleep(0.5)
            self.ser.write(self._build_packet(self.BSL_CMD_CONNECT))
            self._read_ack()

    def erase_partition(self, part_name: str) -> bool:
        padded = part_name.encode("utf-16le").ljust(72, b"\x00")
        payload = padded + struct.pack("<I", 0)
        self.ser.write(self._build_packet(self.BSL_CMD_ERASE_FLASH, payload))
        return self._read_ack() == self.BSL_REP_ACK

    def reboot(self):
        self.ser.write(self._build_packet(self.BSL_CMD_NORMAL_RESET))
        self._read_ack()
        self.ser.close()


# ==============================================================================
# 6. جسر أدوات sfd_tool / spd_dump وتجاوز الحماية (UnisocBypass / CVE-2022-38694)
# ==============================================================================
class ExternalCLIBridge:
    def __init__(self, search_dir="spd_resources/bin"):
        self.binary = self._find_binary(search_dir)
        if not self.binary:
            raise FileNotFoundError(
                "لم يتم العثور على sfd_tool.exe أو spd_dump.exe.\n"
                "اضغط على زر 'تحميل وتحديث كل الملفات تلقائياً' في أعلى الواجهة لتنزيلها."
            )
        self.is_sfd_tool = "sfd_tool" in os.path.basename(self.binary).lower()

    def _find_binary(self, search_dir: str):
        targets = ["sfd_tool.exe", "sfd_tool", "spd_dump.exe", "spd_dump"]
        for root_dir in [search_dir, "."]:
            if os.path.exists(root_dir):
                for root, _, files in os.walk(root_dir):
                    for t in targets:
                        if t in files:
                            return os.path.abspath(os.path.join(root, t))
        for t in targets:
            found = shutil.which(t)
            if found:
                return found
        return None

    def execute_sequence(
        self,
        fdl1_path: str,
        fdl1_addr: int,
        fdl2_path: str,
        fdl2_addr: int,
        commands: list,
        exec_bypass_addr: int = None,
        log_fn=print
    ):
        cmd = [self.binary]
        if self.is_sfd_tool:
            cmd.append("--no-gui")

        cmd.extend(["--wait", "300"])

        if exec_bypass_addr:
            if self.is_sfd_tool:
                cmd.extend(["exec_addr", fdl1_path, hex(exec_bypass_addr)])
            else:
                cmd.extend(["exec_addr", hex(exec_bypass_addr)])

        cmd.extend(["fdl", fdl1_path, hex(fdl1_addr)])
        cmd.extend(["fdl", fdl2_path, hex(fdl2_addr)])

        if self.is_sfd_tool and exec_bypass_addr:
            cmd.append("exec")

        cmd.extend(commands)
        log_fn(f"[*] تشغيل المحرك: {os.path.basename(self.binary)}")
        log_fn(f"[*] الأوامر: {' '.join(cmd[1:])}")

        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in process.stdout:
            if line.strip():
                log_fn(f"    {line.strip()}")
        process.wait()
        if process.returncode != 0:
            raise RuntimeError(f"فشل تنفيذ الأداة الخارجية بكود خطأ: {process.returncode}")
