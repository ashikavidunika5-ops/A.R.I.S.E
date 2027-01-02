import json
import os
import pickle
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "models" / "device_bridge_nn_model.pkl"
PERMISSIONS_PATH = BASE_DIR / "datasets" / "device_permissions.json"

ALLOWED_DEVICE_TYPES = {"printer", "usb_storage", "serial_device"}
IGNORED_AUDIO_KEYWORDS = (
    "speaker",
    "headphone",
    "headset",
    "earphone",
    "earbud",
    "microphone",
    "mic",
    "audio",
)
TYPE_HINT_KEYWORDS = {
    "printer": ("printer", "print", "ප්‍රින්ටර්", "ප්‍රින්ට්"),
    "usb_storage": ("usb", "pen", "flash", "drive", "පෙන්", "ඩ්‍රයිව්"),
    "serial_device": ("serial", "com", "arduino", "uart", "සීරියල්"),
}


class DeviceBridgeAgent:
    def __init__(self, agent3_verify=None) -> None:
        self.agent3_verify = agent3_verify
        self.pipeline = None
        self.confidence_threshold = 0.45
        self._load_model()
        self.permissions = self._load_permissions()

    def _load_model(self) -> None:
        if not MODEL_PATH.exists():
            return
        with MODEL_PATH.open("rb") as f:
            bundle = pickle.load(f)
        self.pipeline = bundle.get("pipeline")
        self.confidence_threshold = float(bundle.get("confidence_threshold", 0.45))

    def _load_permissions(self) -> dict:
        if not PERMISSIONS_PATH.exists():
            return {"devices": {}, "active_device_id": None}
        with PERMISSIONS_PATH.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _save_permissions(self) -> None:
        PERMISSIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with PERMISSIONS_PATH.open("w", encoding="utf-8") as f:
            json.dump(self.permissions, f, indent=2, ensure_ascii=False)

    def _reply(self, lang: str, si_text: str, en_text: str, action_type: str = "device_bridge") -> dict:
        return {
            "reply": si_text if lang == "si" else en_text,
            "language": lang,
            "action_type": action_type,
            "media_standby": False,
        }

    def classify_intent(self, text: str) -> tuple[str | None, float]:
        cleaned = (text or "").strip()
        if not cleaned:
            return None, 0.0

        lower = cleaned.lower()
        import re

        device_action_words = (
            "print", "printer", "ප්‍රින්ට්", "ප්‍රින්ටර්",
            "usb", "pen", "flash", "පෙන්",
            "serial", "arduino", "uart", "com port", "සීරියල්",
            "add device", "don't allow", "device permission", "device settings",
        )
        if not any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", lower) for word in device_action_words):
            return None, 0.0

        if self.pipeline:
            probs = self.pipeline.predict_proba([cleaned])[0]
            best_idx = int(probs.argmax())
            confidence = float(probs[best_idx])
            if confidence >= max(self.confidence_threshold, 0.65):
                return str(self.pipeline.classes_[best_idx]), confidence

        if any(w in lower for w in TYPE_HINT_KEYWORDS["printer"]):
            return "print_selected", 0.7
        if any(w in lower for w in TYPE_HINT_KEYWORDS["usb_storage"]):
            return "copy_to_usb", 0.7
        if any(w in lower for w in TYPE_HINT_KEYWORDS["serial_device"]):
            return "send_serial_data", 0.7
        return "manage_device_permission", 0.7

    def register_device(
        self,
        device_id: str,
        name: str,
        device_type: str,
        mount_or_port: str = "",
    ) -> bool:
        if any(word in name.lower() for word in IGNORED_AUDIO_KEYWORDS):
            return False
        if device_type not in ALLOWED_DEVICE_TYPES:
            return False

        devices = self.permissions.setdefault("devices", {})
        if device_id not in devices:
            devices[device_id] = {
                "name": name,
                "type": device_type,
                "target": mount_or_port,
                "permission": "Don't Allow",
            }
        else:
            devices[device_id]["name"] = name
            devices[device_id]["type"] = device_type
            if mount_or_port:
                devices[device_id]["target"] = mount_or_port
        self._save_permissions()
        return True

    def set_permission(self, device_id: str, allow: bool) -> bool:
        devices = self.permissions.get("devices", {})
        if device_id not in devices:
            return False
        devices[device_id]["permission"] = "Allow" if allow else "Don't Allow"
        self._save_permissions()
        return True

    def set_active_device(self, device_id: str) -> bool:
        if device_id not in self.permissions.get("devices", {}):
            return False
        self.permissions["active_device_id"] = device_id
        self._save_permissions()
        return True

    def resolve_target_device(self, text: str, expected_type: str) -> tuple[str | None, dict | None]:
        devices = self.permissions.get("devices", {})
        lower = (text or "").lower()
        candidates = {
            dev_id: info
            for dev_id, info in devices.items()
            if info.get("type") == expected_type
        }
        if not candidates:
            return None, None

        for dev_id, info in candidates.items():
            dev_name = str(info.get("name", "")).lower()
            if dev_name and (dev_name in lower or any(tok in lower for tok in dev_name.split() if len(tok) >= 3)):
                return dev_id, info

        active_id = self.permissions.get("active_device_id")
        if active_id in candidates:
            return active_id, candidates[active_id]

        for dev_id, info in candidates.items():
            if info.get("permission") == "Allow":
                return dev_id, info

        first_id = next(iter(candidates))
        return first_id, candidates[first_id]

    def _ensure_authorized(self, dev_id: str, info: dict, intent: str, item_count: int) -> bool:
        if info.get("permission") == "Allow":
            return True
        if not self.agent3_verify:
            return False
        plan = {
            "agent": "DeviceBridgeAgent",
            "intent": intent,
            "device_id": dev_id,
            "device_name": info.get("name", dev_id),
            "device_type": info.get("type"),
            "item_count": item_count,
        }
        security = {
            "risk_level": "high",
            "reason": "Target device permission is set to Don't Allow",
        }
        result = self.agent3_verify.request_authorization(plan, security)
        if isinstance(result, dict):
            return bool(result.get("approved") or result.get("allowed"))
        return bool(result)

    def handle_command(
        self,
        text: str,
        lang: str = "si",
        selected_items: list[str] | None = None,
    ) -> dict:
        intent, _ = self.classify_intent(text)
        if not intent:
            return self._reply(
                lang,
                "සර්, device විධානය හරියටම අඳුරගන්න බැරි වුණා. කරුණාකරලා නැවත කියන්න.",
                "Sir, I could not recognize the device command. Please try again.",
            )

        if intent == "manage_device_permission":
            count = len(self.permissions.get("devices", {}))
            return self._reply(
                lang,
                f"සර්, Add Device Settings වල දැනට අඳුරගත්ත devices {count} ක් තියෙනවා.",
                f"Sir, there are {count} recognized devices in Add Device Settings.",
                action_type="open_device_settings",
            )

        items = [item for item in (selected_items or []) if str(item).strip()]
        if not items:
            return self._reply(
                lang,
                "සර්, කිසිම දෙයක් select කරලා නැහැ. ඒ නිසා හිස් job එකක් යැව්වේ නැහැ.",
                "Sir, nothing is selected, so no empty job was sent.",
            )

        type_map = {
            "print_selected": "printer",
            "copy_to_usb": "usb_storage",
            "send_serial_data": "serial_device",
        }
        dev_id, info = self.resolve_target_device(text, type_map[intent])
        if not dev_id or not info:
            return self._reply(
                lang,
                "සර්, ඒ වර්ගයේ සම්බන්ධ කරපු device එකක් තවම අඳුරගෙන නැහැ.",
                "Sir, no connected device of that type is registered yet.",
            )

        if not self._ensure_authorized(dev_id, info, intent, len(items)):
            return self._reply(
                lang,
                f"සර්, {info['name']} එකට Don't Allow දාලා තියෙන නිසා අවසර නැතුව යැව්වේ නැහැ.",
                f"Sir, {info['name']} is set to Don't Allow, so nothing was sent without approval.",
            )

        if intent == "print_selected":
            return self._run_print_jobs(info, items, lang)
        if intent == "copy_to_usb":
            return self._run_usb_copy(info, items, lang)
        return self._reply(
            lang,
            f"සර්, {info['name']} වෙත data කොටස් {len(items)} ක් යවන්න සූදානම් කළා.",
            f"Sir, prepared {len(items)} data item(s) for {info['name']}.",
            action_type="send_serial_data",
        )

    def _run_print_jobs(self, info: dict, items: list[str], lang: str) -> dict:
        allowed_photo_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
        blocked_exts = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".py", ".json", ".env", ".txt"}

        valid_files = [Path(item).resolve() for item in items if item and Path(item).is_file()]
        if len(valid_files) != 1:
            print(f"[Print Guard] BLOCKED: expected 1 file, got {len(valid_files)} -> {items}")
            return self._reply(
                lang,
                f"ආරක්ෂාව සඳහා print එක නැවැත්තුවා. තෝරාගත් ෆයිල් ගණන {len(valid_files)} යි — එක ෆොටෝ එකක් විතරක් තෝරන්න.",
                f"Print blocked for safety. Expected 1 file, got {len(valid_files)}.",
                action_type="print_selected",
            )

        path = valid_files[0]
        ext = path.suffix.lower()
        if ext in blocked_exts or ext not in allowed_photo_exts:
            print(f"[Print Guard] BLOCKED non-photo file: {path}")
            return self._reply(
                lang,
                f"ආරක්ෂාව සඳහා නැවැත්තුවා: '{path.name}' ෆොටෝ ෆයිල් එකක් නෙවෙයි.",
                f"Print blocked for safety: '{path.name}' is not an allowed image file.",
                action_type="print_selected",
            )

        print(f"[Print Guard] Ready to print:\n  File: {path.name}\n  Path: {path}")
        import time as _p_time
        self._pending_print_path = str(path)
        self._pending_print_ts = _p_time.monotonic()
        print(f"[Print Guard] Waiting for voice confirmation: {path.name}")
        return self._reply(
            lang,
            f"සර්... {path.name} ගොනුව print කරන්නද?",
            f"Sir... should I print {path.name}?",
            action_type="print_selected",
        )


        if os.name == "nt":
            os.startfile(str(path), "print")

        return self._reply(
            lang,
            f"'{info['name']}' වෙත '{path.name}' print job 1 ක් යැව්වා.",
            f"Queued 1 print job ('{path.name}') to {info['name']}.",
            action_type="print_selected",
        )


    def _run_usb_copy(self, info: dict, items: list[str], lang: str) -> dict:
        target_root = Path(info.get("target", ""))
        if not target_root.exists():
            return self._reply(
                lang,
                "සර්, USB drive path එක හොයාගන්න බැරි වුණා.",
                "Sir, the USB drive path could not be found.",
            )

        files = [Path(p) for p in items if Path(p).is_file()]
        if not files:
            return self._reply(
                lang,
                "සර්, USB එකට copy කරන්න වලංගු files select වෙලා නැහැ.",
                "Sir, no valid files are selected to copy to the USB drive.",
            )

        total_bytes = sum(f.stat().st_size for f in files)
        free_bytes = shutil.disk_usage(target_root).free
        if total_bytes > free_bytes:
            return self._reply(
                lang,
                "සර්, USB drive එකේ ඉඩ මදි නිසා copy කිරීම කලින්ම නැවැත්තුවා.",
                "Sir, stopped before copying because the USB drive does not have enough free space.",
            )

        dest_dir = target_root / "ARISE_Transfers"
        dest_dir.mkdir(parents=True, exist_ok=True)
        for src in files:
            dst = dest_dir / src.name
            shutil.copy2(src, dst)
            if not dst.exists() or dst.stat().st_size != src.stat().st_size:
                return self._reply(
                    lang,
                    f"සර්, {src.name} copy කළාට size verify එක අසාර්ථක වුණා.",
                    f"Sir, size verification failed after copying {src.name}.",
                )

        return self._reply(
            lang,
            f"සර්, files {len(files)} ක් ARISE_Transfers ෆෝල්ඩරයට copy කරලා size verify කළා.",
            f"Sir, copied {len(files)} file(s) to ARISE_Transfers and verified their sizes.",
            action_type="copy_to_usb",
        )
    def scan_connected_devices(self) -> dict:
        if os.name == "nt":
            try:
                ps_cmd = (
                    "Get-Printer | Select-Object -ExpandProperty Name"
                )
                out = subprocess.check_output(
                    ["powershell", "-NoProfile", "-Command", ps_cmd],
                    text=True,
                    timeout=5,
                )
                for line in out.splitlines():
                    name = line.strip()
                    if name:
                        self.register_device(f"printer:{name}", name, "printer", name)
            except Exception:
                pass

            try:
                ps_usb = (
                    "Get-Volume | Where-Object { $_.DriveType -eq 'Removable' -and $_.DriveLetter } "
                    "| ForEach-Object { \"$($_.DriveLetter)|$($_.FileSystemLabel)\" }"
                )
                out = subprocess.check_output(
                    ["powershell", "-NoProfile", "-Command", ps_usb],
                    text=True,
                    timeout=5,
                )
                for line in out.splitlines():
                    parts = line.strip().split("|", 1)
                    if parts and parts[0]:
                        letter = parts[0].strip()
                        label = parts[1].strip() if len(parts) > 1 and parts[1].strip() else f"USB Drive ({letter}:)"
                        root = f"{letter}:\\"
                        self.register_device(f"usb:{letter}", label, "usb_storage", root)
            except Exception:
                pass

            if sys.platform == "win32":
                try:
                    import winreg

                    with winreg.OpenKey(
                        winreg.HKEY_LOCAL_MACHINE,
                        r"HARDWARE\DEVICEMAP\SERIALCOMM",
                    ) as key:
                        idx = 0
                        while True:
                            try:
                                _, port, _ = winreg.EnumValue(key, idx)
                                port_name = str(port).strip()
                                if port_name:
                                    self.register_device(
                                        f"serial:{port_name}",
                                        f"Serial Device ({port_name})",
                                        "serial_device",
                                        port_name,
                                    )
                                idx += 1
                            except OSError:
                                break
                except Exception:
                    pass

        return self.permissions
    def get_explorer_selected_items(self) -> list[str]:
        if os.name != "nt":
            return []
        ps_cmd = (
            "Add-Type @'\n"
            "using System;\n"
            "using System.Runtime.InteropServices;\n"
            "public class WinZ {\n"
            "  [DllImport(\"user32.dll\")] public static extern IntPtr GetTopWindow(IntPtr h);\n"
            "  [DllImport(\"user32.dll\")] public static extern IntPtr GetWindow(IntPtr h, uint cmd);\n"
            "}\n"
            "'@ -ErrorAction SilentlyContinue; "
            "$shell = New-Object -ComObject Shell.Application; "
            "$wins = @($shell.Windows() | Where-Object { $_.FullName -like '*explorer.exe' }); "
            "$best = $null; $bestRank = [int]::MaxValue; "
            "foreach ($w in $wins) { "
            "  $rank = 0; $h = [WinZ]::GetTopWindow([IntPtr]::Zero); "
            "  while ($h -ne [IntPtr]::Zero -and $h.ToInt64() -ne [int64]$w.HWND) { "
            "    $h = [WinZ]::GetWindow($h, 2); $rank++; "
            "  } "
            "  if ($h -ne [IntPtr]::Zero -and $rank -lt $bestRank) { "
            "    $bestRank = $rank; $best = $w; "
            "  } "
            "} "
            "if ($best -ne $null) { "
            "  try { "
            "    foreach ($item in $best.Document.SelectedItems()) { "
            "      if ($item.Path) { $item.Path } "
            "    } "
            "  } catch {} "
            "}"
        )
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                text=True,
                timeout=5,
            )
            return [line.strip() for line in out.splitlines() if line.strip()]
        except Exception:
            return []

