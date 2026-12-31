import os
import re
import string
import tkinter as tk
from pathlib import Path
from tkinter import ttk
import joblib

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "models" / "file_locator_nn_model.pkl"

SENSITIVE_PATH_KEYWORDS = (
    "\\windows",
    "\\system32",
    "\\syswow64",
    "\\program files",
    "\\programdata",
    "\\appdata",
    "\\recovery",
    "\\boot",
    "$recycle.bin",
    "system volume information",
)

AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg"}
VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm"}
DOC_EXTS = {".pdf", ".doc", ".docx", ".txt", ".xlsx", ".xls", ".pptx", ".csv"}
CODE_EXTS = {".py", ".js", ".ts", ".json", ".html", ".css", ".cpp", ".c", ".java"}
ARCHIVE_EXTS = {".zip", ".rar", ".7z", ".tar", ".gz"}

TRIGGER_PHRASES = (
    "තියෙනවද",
    "තියනවද",
    "කොහෙද තියෙන්නේ",
    "කොහෙද තියෙන්නෙ",
    "පෙන්නන්න",
    "කෝ මෙතන තිබ්බ",
    "කලින් තිබුණ",
    "is there",
    "do i have",
    "where is",
    "where did",
    "show me the files",
    "display all files",
    "file ටික",
)

CONFIRM_YES = (
    "ඔව්",
    "open කරන්න",
    "play කරන්න",
    "දාන්න",
    "yes",
    "open it",
    "play it",
    "go ahead",
)

CONFIRM_NO = ("එපා", "නෑ", "no", "cancel", "never mind")


def get_all_drives() -> list[Path]:
    return [Path(f"{d}:\\") for d in string.ascii_uppercase if Path(f"{d}:\\").exists()]


def is_sensitive_path(path: Path | str) -> bool:
    low = str(path).lower()
    return any(k in low for k in SENSITIVE_PATH_KEYWORDS)


def classify_item_kind(path: Path, lang: str = "si") -> tuple[str, str]:
    """Return (spoken_label, verb) without confusing audio (.mp3) and video (.mp4)."""
    if path.is_dir():
        return ("folder එකක්", "open") if lang == "si" else ("a folder", "open")
    ext = path.suffix.lower()
    if ext in AUDIO_EXTS:
        return ("audio සින්දුවක්", "play") if lang == "si" else ("an audio file", "play")
    if ext in VIDEO_EXTS:
        return ("video file එකක්", "play") if lang == "si" else ("a video file", "play")
    if ext in DOC_EXTS:
        return ("document file එකක්", "open") if lang == "si" else ("a document file", "open")
    if ext in CODE_EXTS:
        return ("code file එකක්", "open") if lang == "si" else ("a code file", "open")
    if ext in ARCHIVE_EXTS:
        return ("archive file එකක්", "open") if lang == "si" else ("an archive file", "open")
    return ("file එකක්", "open") if lang == "si" else ("a file", "open")


class FileLocatorAgent:
    """Agent 8: System-wide file/folder locator, viewer UI, and Agent 3 risk gate."""

    def __init__(self, agent3_verify=None):
        self.agent3_verify = agent3_verify
        self.model = joblib.load(MODEL_PATH) if MODEL_PATH.exists() else None
        self.pending_path: Path | None = None
        self.pending_verb: str = "open"
        self.last_query_target: str = ""
        self.last_checked_roots: list[str] = []

    def can_handle(self, text: str) -> bool:
        low = (text or "").strip().lower()
        if self.pending_path and (any(w in low for w in CONFIRM_YES) or any(w in low for w in CONFIRM_NO)):
            return True
        return any(p in low for p in TRIGGER_PHRASES)

    def _predict_intent(self, text: str) -> str:
        low = (text or "").strip().lower()
        if any(k in low for k in ("කෝ ", "එතන නෑ", "where did", "not there", "missing")):
            return "relocate_missing"
        if any(k in low for k in ("පෙන්නන්න", "show me", "display all", "file viewer")):
            return "browse_folder"
        if any(k in low for k in ("කොහෙද", "where is", "locate")):
            return "find_location"
        if self.model is not None:
            return str(self.model.predict([text])[0])
        return "check_existence"

    def _resolve_scopes(self, text: str) -> tuple[list[Path], str]:
        low = (text or "").lower()
        home = Path.home()
        if "system32" in low:
            return [Path(r"C:\Windows\System32")], r"C:\Windows\System32"
        if "windows" in low:
            return [Path(r"C:\Windows")], r"C:\Windows"
        if "program files" in low:
            return [Path(r"C:\Program Files"), Path(r"C:\Program Files (x86)")], "Program Files"
        if "appdata" in low:
            return [home / "AppData"], "AppData"
        if "desktop" in low:
            return [home / "Desktop"], "Desktop"
        if "downloads" in low:
            return [home / "Downloads"], "Downloads"
        if "documents" in low:
            return [home / "Documents"], "Documents"
        drive_match = re.search(r"\b([a-zA-Z])\s*(?::\\|drive)", low)
        if drive_match:
            drv = Path(f"{drive_match.group(1).upper()}:\\")
            if drv.exists():
                return [drv], str(drv)
        return get_all_drives(), "This PC"

    def _extract_target_name(self, text: str) -> str:
        cleaned = (text or "").strip()
        for phrase in TRIGGER_PHRASES:
            cleaned = re.sub(re.escape(phrase), " ", cleaned, flags=re.IGNORECASE)
        noise = (
            "arise", "desktop", "downloads", "documents", "this pc", "windows",
            "system32", "program files", "appdata", "can", "you", "open", "find",
            "search", "check", "locate", "your", "that", "this", "it", "for", "me",
            "please", "located", "stored", "where", "there", "is", "are", "have",
            "එකේ", "වල", "මේ", "මෙන්න", "වගේ", "නම", "තියෙන", "file", "files",
            "folder", "එක", "කියලා", "මගේ", "හොයන්න", "බලන්න",
            "on", "in", "my", "the", "a", "an", "named", "called", "?", ".", ",",
        )
        for token in noise:
            pattern = rf"\b{re.escape(token)}\b" if token.isascii() else re.escape(token)
            cleaned = re.sub(pattern, " ", cleaned, flags=re.IGNORECASE)
        return " ".join(cleaned.split()).strip().lower()

    def _authorize_sensitive(self, action: str, target_path: Path, lang: str) -> tuple[bool, str]:
        if not is_sensitive_path(target_path) or self.agent3_verify is None:
            return True, ""
        plan = {
            "action": action,
            "agent": "Agent8_FileLocator",
            "target": str(target_path),
            "reason": f"Accessing protected system location: {target_path}",
        }
        security = {
            "is_high_risk": True,
            "risk_level": "HIGH",
            "risk_message": (
                f"Protected system directory access requested ({target_path}). "
                "Modifying or executing files here can affect Windows stability."
            ),
        }
        approved = bool(self.agent3_verify.request_authorization(plan, security))
        if approved:
            return True, ""
        msg = (
            "සර්, ආරක්ෂක අංශයෙන් ඒ පද්ධති තැනට යන්න අවසර ලැබුණේ නෑ."
            if lang == "si"
            else "Sir, Security denied access to that protected system location."
        )
        return False, msg

    def _search_roots(self, roots: list[Path], target: str, allow_sensitive: bool, max_depth: int = 5) -> Path | None:
        for root in roots:
            if not root.exists():
                continue
            base_depth = len(root.parts)
            for cur_root, dirs, files in os.walk(root, topdown=True):
                if not allow_sensitive:
                    dirs[:] = [d for d in dirs if not is_sensitive_path(Path(cur_root) / d)]
                if len(Path(cur_root).parts) - base_depth >= max_depth:
                    dirs[:] = []
                for name in dirs + files:
                    if target in name.lower():
                        return Path(cur_root) / name
        return None

    def _open_folder_viewer_ui(self, folder: Path) -> None:
        win = tk.Toplevel()
        win.title(f"A.R.I.S.E. Explorer — {folder}")
        win.geometry("760x460")
        win.configure(bg="#09111a")

        header = tk.Label(
            win,
            text=f"LOCATION // {folder}",
            fg="#00ffe0",
            bg="#09111a",
            font=("Consolas", 11, "bold"),
            anchor="w",
            padx=12,
            pady=8,
        )
        header.pack(fill="x")

        tree = ttk.Treeview(win, columns=("type", "size"), show="headings")
        tree.heading("type", text="Category")
        tree.heading("size", text="Size")
        tree.column("type", width=150)
        tree.column("size", width=110)
        tree.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        entries: dict[str, Path] = {}
        try:
            for item in sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                kind, _ = classify_item_kind(item, lang="en")
                size_str = "<DIR>" if item.is_dir() else f"{item.stat().st_size / 1024:.1f} KB"
                iid = tree.insert("", "end", values=(f"{kind}  |  {item.name}", size_str))
                entries[iid] = item
        except PermissionError:
            pass

        def _on_double_click(_event):
            sel = tree.selection()
            if sel and sel[0] in entries:
                os.startfile(str(entries[sel[0]]))

        tree.bind("<Double-1>", _on_double_click)

    def handle(self, text: str, lang: str = "si") -> dict:
        low = (text or "").strip().lower()

        if self.pending_path is not None:
            target_path = self.pending_path
            verb = self.pending_verb
            if any(w in low for w in CONFIRM_YES):
                self.pending_path = None
                ok, deny_msg = self._authorize_sensitive("open_file", target_path, lang)
                if not ok:
                    return {"handled": True, "reply": deny_msg}
                os.startfile(str(target_path))
                reply = (
                    f"හරි සර්, මම {target_path.name} {verb} කළා."
                    if lang == "si"
                    else f"Done, Sir. I have opened {target_path.name}."
                )
                return {"handled": True, "reply": reply}
            if any(w in low for w in CONFIRM_NO):
                self.pending_path = None
                reply = "හරි සර්, මම ඒක එහෙමම තිබ්බා." if lang == "si" else "Understood, Sir. Leaving it closed."
                return {"handled": True, "reply": reply}

        intent = self._predict_intent(text)
        roots, scope_label = self._resolve_scopes(text)

        if intent == "browse_folder":
            folder = roots[0]
            ok, deny_msg = self._authorize_sensitive("browse_folder", folder, lang)
            if not ok:
                return {"handled": True, "reply": deny_msg}
            self._open_folder_viewer_ui(folder)
            reply = (
                f"ඔව් සර්, {scope_label} එකේ තියෙන files ටික තිරයේ පෙන්නලා තියෙනවා."
                if lang == "si"
                else f"Yes, Sir, I have displayed the files in {scope_label} on screen."
            )
            return {"handled": True, "reply": reply}

        if intent == "relocate_missing":
            target = self.last_query_target or self._extract_target_name(text)
            if not target:
                reply = (
                    "නෑ සර්, කලින් බලපු file එකේ නම මගේ ළඟ සටහන් වෙලා නෑ."
                    if lang == "si"
                    else "No, Sir, I do not have a previous file name on record."
                )
                return {"handled": True, "reply": reply}
            found = self._search_roots(get_all_drives(), target, allow_sensitive=True, max_depth=6)
            if found is not None:
                ok, deny_msg = self._authorize_sensitive("locate_sensitive_file", found, lang)
                if not ok:
                    return {"handled": True, "reply": deny_msg}
                kind, verb = classify_item_kind(found, lang)
                self.pending_path = found
                self.pending_verb = verb
                reply = (
                    f"ඔව් සර්, ඒක ඔතන නෙවෙයි තියෙන්නේ — {found.parent} තැන {kind} විදිහට තියෙනවා. මම ඒක {verb} කරලා දෙන්නද?"
                    if lang == "si"
                    else f"Yes, Sir, it is not there — I found {kind} in {found.parent}. Would you like me to {verb} it?"
                )
                return {"handled": True, "reply": reply}
            reply = (
                "නෑ සර්, මම මුළු පරිගණකයේම බැලුවා, එහෙම file එකක් හොයාගන්න නෑ."
                if lang == "si"
                else "No, Sir, I searched across your system and could not find that file."
            )
            return {"handled": True, "reply": reply}

        target = self._extract_target_name(text)
        self.last_query_target = target
        self.last_checked_roots = [str(r) for r in roots]

        allow_sensitive = any(is_sensitive_path(r) for r in roots)
        if allow_sensitive:
            ok, deny_msg = self._authorize_sensitive("search_sensitive_directory", roots[0], lang)
            if not ok:
                return {"handled": True, "reply": deny_msg}

        if not target:
            reply = (
                "නෑ සර්, හොයන්න ඕනේ file එකේ නම පැහැදිලිව කියන්න."
                if lang == "si"
                else "No, Sir, please specify the file name you want me to locate."
            )
            return {"handled": True, "reply": reply}

        found = self._search_roots(roots, target, allow_sensitive=allow_sensitive, max_depth=5)
        if found is not None:
            kind, verb = classify_item_kind(found, lang)
            self.pending_path = found
            self.pending_verb = verb
            reply = (
                f"ඔව් සර්, ඒක {kind} — {found.parent} තැන තියෙන්නේ. මම ඒක {verb} කරලා දෙන්නද?"
                if lang == "si"
                else f"Yes, Sir, that is {kind} located in {found.parent}. Would you like me to {verb} it?"
            )
            return {"handled": True, "reply": reply}

        reply = (
            f"නෑ සර්, {scope_label} ඇතුළේ {target} හොයාගන්න නෑ."
            if lang == "si"
            else f"No, Sir, I could not find {target} inside {scope_label}."
        )
        return {"handled": True, "reply": reply}
