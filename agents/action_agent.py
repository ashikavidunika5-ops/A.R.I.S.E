import os
import time
import json
import webbrowser
import threading
import subprocess
import pyautogui
import pywhatkit
import customtkinter as ctk
from PIL import ImageGrab
from google import genai

pyautogui.FAILSAFE = True

class ActionExecutionAgent:
    """
    AGENT 4: Hands & Eyes Execution Specialist (Upgraded with Universal Stop/Close & Media Ducking)
    Handles all physical OS, Browser, File HUD, Universal Tab/App/Download Control, and Autonomous Screen Vision actions.
    """
    def __init__(self, gemini_client: genai.Client):
        self.client = gemini_client
        self.stop_flag = False
        self.last_found_files = []
        self.is_ducked = False

    def emergency_stop(self):
        self.stop_flag = True
        print("🛑 [Agent 4] EMERGENCY STOP TRIGGERED!")

    def reset_stop_flag(self):
        self.stop_flag = False

    # --- AUDIO DUCKING FOR MEDIA STANDBY MODE ---
    def duck_audio(self):
        """Lowers system volume temporarily when user says 'A.R.I.S.E.' during music playback."""
        if not self.is_ducked:
            for _ in range(12):
                pyautogui.press("volumedown")
            self.is_ducked = True
            print("🔉 [Agent 4] Audio ducked for user command.")

    def restore_audio(self):
        """Restores system volume back to normal after handling user command."""
        if self.is_ducked:
            for _ in range(12):
                pyautogui.press("volumeup")
            self.is_ducked = False
            print("🔊 [Agent 4] Audio volume restored.")

    # --- UNIVERSAL STOP / CLOSE / CANCEL ENGINE ---
    def _universal_close(self, target: str = "") -> str:
        t = target.lower().strip()
        
        # Map common names to Windows process executables
        app_map = {
            "chrome": "chrome.exe",
            "google": "chrome.exe",
            "youtube": "chrome.exe",
            "edge": "msedge.exe",
            "brave": "brave.exe",
            "firefox": "firefox.exe",
            "opera": "opera.exe",
            "notepad": "notepad.exe",
            "vlc": "vlc.exe",
            "spotify": "Spotify.exe",
            "code": "Code.exe",
            "vs code": "Code.exe",
            "calculator": "CalculatorApp.exe",
            "explorer": "explorer.exe"
        }

        if any(k in t for k in ["tab", "ටැබ්", "මේක", "this", "current"]):
            pyautogui.hotkey("ctrl", "w")
            return "Closed current active tab."

        for key, exe in app_map.items():
            if key in t:
                # If user specifically says youtube or video, close the current tab first if browser is active, or kill if requested
                if key in ["youtube", "video", "song", "සින්දුව"] and "browser" not in t and "chrome" not in t:
                    pyautogui.press("playpause")
                    time.sleep(0.2)
                    pyautogui.hotkey("ctrl", "w")
                    return "Stopped media and closed the YouTube tab."
                subprocess.run(["taskkill", "/F", "/IM", exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return f"Closed {key} completely."

        # Default fallback: close active tab or active window
        pyautogui.hotkey("ctrl", "w")
        return "Closed active tab/window."

    def _cancel_download(self) -> str:
        """Opens browser downloads manager and cancels the latest active download."""
        pyautogui.hotkey("ctrl", "j")
        time.sleep(1.0)
        # Navigate to Cancel button in Chrome/Edge downloads page using Tab + Enter
        pyautogui.press("tab", presses=3, interval=0.15)
        pyautogui.press("enter")
        time.sleep(0.3)
        pyautogui.hotkey("ctrl", "w")
        return "Cancelled the active download in browser."

    def execute_plan(self, plan: dict, user_command: str, speak_callback=None) -> str:
        self.reset_stop_flag()
        action = plan.get("action_type", "chat")
        location = plan.get("location", "")
        target = plan.get("target", "")
        details = plan.get("details", {})
        lang = plan.get("language", "si")

        print(f"⚙️ [Agent 4 - Action] Executing '{action}' at '{location}' -> Target: '{target}'")

        try:
            if action == "play_media":
                import json as _yt_json
                import re as _yt_re
                import urllib.parse as _yt_parse
                import urllib.request as _yt_req
                import webbrowser as _yt_web
                _q_raw = str(target or "").strip()
                _q_words = [
                    w for w in _yt_re.findall(r"[a-z0-9]+", _q_raw.lower())
                    if w not in ("song", "music", "video", "youtube", "play", "the")
                ]
                _best_url = ""
                try:
                    _search_q = f"{_q_raw} official" if "official" not in _q_raw.lower() else _q_raw
                    _url = "https://youtube.com" + _yt_parse.quote_plus(_search_q)
                    _req = _yt_req.Request(_url, headers={"User-Agent": "Mozilla/5.0"})
                    with _yt_req.urlopen(_req, timeout=6) as _resp:
                        _html = _resp.read().decode("utf-8", errors="ignore")
                    _m = _yt_re.search(r"var ytInitialData = (\{.*?\});</script>", _html)
                    if _m:
                        _raw_json = _m.group(1)
                        _items = _yt_re.findall(
                            r'"videoId":"([A-Za-z0-9_-]{11})".{0,400}?"title":\{"runs":\[\{"text":"([^"]+)"',
                            _raw_json,
                        )
                        _best_score = -1
                        for _vid, _title in _items[:12]:
                            _t_low = _title.lower()
                            _score = sum(2 for w in _q_words if w in _t_low)
                            if "official" in _t_low:
                                _score += 1
                            if "cover" in _t_low or "remix" in _t_low or "#shorts" in _t_low:
                                _score -= 2
                            if _score > _best_score:
                                _best_score = _score
                                _best_url = f"https://youtube.com{_vid}"
                except Exception:
                    _best_url = ""
                if _best_url:
                    _yt_web.open(_best_url)
                else:
                    pywhatkit.playonyt(target)
                return f"Playing {target} on YouTube."


            elif action == "stop_media" or action == "pause_media":
                pyautogui.press("playpause")
                return "Paused/Stopped media playback."

            elif action == "close_app" or action == "stop_action":
                return self._universal_close(target)

            elif action == "cancel_download":
                return self._cancel_download()

            elif action == "open_url":
                import re as _app_re
                import shutil as _app_shutil
                import subprocess as _app_sub
                import urllib.parse as _app_parse
                _t_raw = str(target or "").strip()
                _t_low = _t_raw.lower()
                if any(k in _t_low for k in ("download", "install")):
                    _app_name = _app_re.sub(
                        r"\b(download|install|app|software|setup|for|windows|pc|please|the)\b",
                        " ",
                        _t_low,
                    )
                    _app_name = " ".join(_app_name.split()).strip(" .,-")
                    if _app_name and _app_shutil.which("winget"):
                        try:
                            _res = _app_sub.run(
                                [
                                    "winget",
                                    "search",
                                    "--query",
                                    _app_name,
                                    "--accept-source-agreements",
                                ],
                                capture_output=True,
                                text=True,
                                timeout=10,
                            )
                            _pkg_id = ""
                            for _line in (_res.stdout or "").splitlines():
                                _cols = _app_re.split(r"\s{2,}", _line.strip())
                                if len(_cols) >= 2 and "." in _cols[1] and " " not in _cols[1]:
                                    if _cols[1].lower() != "id":
                                        _pkg_id = _cols[1]
                                        break
                            if _pkg_id:
                                _app_sub.Popen(
                                    f'start "" cmd /k winget install --id "{_pkg_id}" -e --accept-source-agreements --accept-package-agreements',
                                    shell=True,
                                )
                                return f"Downloading and installing {_app_name} via WinGet."
                        except Exception:
                            pass
                    _search_term = f"{_app_name or _t_raw} official download"
                    webbrowser.open(
                        f"https://google.com{_app_parse.quote_plus(_search_term)}"
                    )
                    return f"Opened download search for {_app_name or _t_raw}."
                if _t_raw.startswith("http") or ("." in _t_raw and " " not in _t_raw):
                    url = _t_raw if _t_raw.startswith("http") else f"https://{_t_raw}"
                    webbrowser.open(url)
                else:
                    webbrowser.open(
                        f"https://google.com{_app_parse.quote_plus(_t_raw)}"
                    )
                return f"Opened {_t_raw} in browser."


            elif action == "system_cmd":
                os.system(f"start {target}")
                return f"Launched {target}."

            elif action == "close_tab":
                pyautogui.hotkey("ctrl", "w")
                return "Closed current browser tab."

            safe_close_reply = self.handle_safe_close(f"{action} {target or ''} {details or ''}", lang)
            if safe_close_reply is not None:
                return safe_close_reply

            elif action == "close_all_tabs":
                pyautogui.hotkey("ctrl", "shift", "w")
                return "Closed all browser tabs."

            elif action == "type_text":
                pyautogui.write(target, interval=0.03)
                return f"Typed text: {target}"

            elif action == "vision_click":
                return self._vision_click(target)

            elif action == "send_email":
                webbrowser.open("https://google.com")
                time.sleep(3.5)
                goal = f"Draft and send an email to '{target}' with details: {details}"
                return self._run_autonomous_vision(goal, speak_callback, lang)

            elif action == "send_message":
                goal = f"Send a message to '{target}' saying: {details}"
                return self._run_autonomous_vision(goal, speak_callback, lang)

            elif action == "delete_file":
                matches = self._search_user_files(target)
                if matches:
                    os.remove(matches[0])
                    return f"Deleted file: {os.path.basename(matches[0])}"
                return f"Could not find file '{target}' to delete."

            elif action == "system_shutdown":
                if "restart" in target.lower():
                    os.system("shutdown /r /t 5")
                    return "System restarting in 5 seconds."
                os.system("shutdown /s /t 5")
                return "System shutting down in 5 seconds."

            elif action == "list_files":
                return self._handle_list_files(target, lang)

            elif action == "find_file":
                return self._handle_find_file(target, lang)

            elif action == "open_file":
                return self._handle_open_file(target, lang)

            elif action == "explain_file":
                return self._handle_explain_file(target, lang)

            return "No physical OS action required."

        except Exception as e:
            print(f"❌ [Agent 4 Error]: {e}")
            return f"Execution encountered an issue: {e}"

    def _vision_click(self, element_desc: str) -> str:
        screen_w, screen_h = pyautogui.size()
        screenshot = ImageGrab.grab()
        prompt = f"""
Find the exact center coordinates of '{element_desc}' on this screen (Resolution: {screen_w}x{screen_h}).
Return ONLY JSON: {{"found": true, "x": 500, "y": 300}} or {{"found": false}}
"""
        res = self.client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[screenshot, prompt]
        )
        raw = res.text.strip().lstrip("```json").rstrip("```").strip()
        data = json.loads(raw)
        if data.get("found"):
            pyautogui.moveTo(data["x"], data["y"], duration=0.3)
            pyautogui.click()
            return f"Clicked '{element_desc}' at ({data['x']}, {data['y']})."
        return f"Could not locate '{element_desc}' on screen."

    def _run_autonomous_vision(self, goal: str, speak_callback=None, lang="si") -> str:
        screen_w, screen_h = pyautogui.size()
        history = []

        for step in range(1, 10):
            if self.stop_flag:
                return "Autonomous execution aborted by user."

            screenshot = ImageGrab.grab()
            prompt = f"""
You are A.R.I.S.E. Autonomous Screen Vision Controller (Screen: {screen_w}x{screen_h}).
Goal: "{goal}"
Previous steps: {history}

Look at the screenshot and decide the NEXT single step.
Return ONLY valid JSON:
{{
  "status": "continue" | "done" | "stuck",
  "action": "click" | "type" | "press" | "wait",
  "x": 0,
  "y": 0,
  "text": "",
  "key": "",
  "thought": "short description of what you are doing"
}}
"""
            res = self.client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=[screenshot, prompt]
            )
            raw = res.text.strip().lstrip("```json").rstrip("```").strip()
            step_data = json.loads(raw)

            status = step_data.get("status")
            thought = step_data.get("thought", "")
            history.append(thought)
            print(f"👁️ [Vision Step {step}]: {thought}")

            if status == "done":
                return f"Completed: {goal}"
            elif status == "stuck":
                return f"Paused at step {step}: {thought}"

            act = step_data.get("action")
            if act == "click":
                pyautogui.moveTo(step_data["x"], step_data["y"], duration=0.3)
                pyautogui.click()
            elif act == "type":
                pyautogui.write(step_data["text"], interval=0.03)
            elif act == "press":
                pyautogui.press(step_data["key"])
            elif act == "wait":
                time.sleep(2.0)

            time.sleep(1.2)

        return "Completed autonomous sequence."

    def _search_user_files(self, query: str) -> list:
        user_home = os.path.expanduser("~")
        folders = ["Desktop", "Downloads", "Documents", "Pictures", "Music", "Videos"]
        results = []
        q = query.lower().strip()
        for folder in folders:
            path = os.path.join(user_home, folder)
            if os.path.exists(path):
                for root, _, files in os.walk(path):
                    for file in files:
                        if q in file.lower():
                            results.append(os.path.join(root, file))
                            if len(results) >= 15:
                                return results
        self.last_found_files = results
        return results

    def _show_scifi_hud(self, title: str, content: str):
        def popup():
            hud = ctk.CTk()
            hud.title(f"A.R.I.S.E. // {title}")
            hud.geometry("620x420")
            hud.attributes("-topmost", True)
            hud.configure(fg_color="#050A14")

            lbl = ctk.CTkLabel(
                hud, text=f"◈ {title.upper()}",
                font=("Consolas", 16, "bold"), text_color="#00FFCC"
            )
            lbl.pack(pady=(15, 10))

            textbox = ctk.CTkTextbox(
                hud, width=580, height=300, fg_color="#0A1424",
                text_color="#E0F7FA", font=("Consolas", 12),
                border_color="#00FFCC", border_width=1
            )
            textbox.insert("1.0", content)
            textbox.configure(state="disabled")
            textbox.pack(padx=15, pady=5)

            btn = ctk.CTkButton(
                hud, text="CLOSE HUD", command=hud.destroy,
                fg_color="#00FFCC", text_color="#000000", font=("Consolas", 12, "bold")
            )
            btn.pack(pady=10)
            hud.mainloop()

        threading.Thread(target=popup, daemon=True).start()

    def _handle_list_files(self, folder_name: str, lang: str) -> str:
        user_home = os.path.expanduser("~")
        target_dir = os.path.join(user_home, folder_name.capitalize()) if folder_name else os.path.join(user_home, "Desktop")
        if not os.path.exists(target_dir):
            target_dir = os.path.join(user_home, "Desktop")
        files = os.listdir(target_dir)[:20]
        display = "\n".join([f"[{i+1}] {f}" for i, f in enumerate(files)])
        self._show_scifi_hud(f"DIRECTORY SCAN: {os.path.basename(target_dir)}", display)
        return f"Found {len(files)} items in {os.path.basename(target_dir)}."

    def _format_found_folder_reply(self, found_path: str, lang: str = "en") -> str:
        from pathlib import Path as _FoundPath
        p = _FoundPath(str(found_path))
        folder_name = p.parent.name or "your computer"
        if lang == "si":
            return f"හරි සර්, ඒක {folder_name} folder එකේ තියෙනවා. ඕන නම් open කරන්න කියන්න."
        safe_folder = folder_name.encode("ascii", errors="ignore").decode("ascii").strip() or "your computer"
        return f"Found it in your {safe_folder} folder, Sir. Say open it whenever you want."
   
    def _handle_find_file(self, query: str, lang: str) -> str:
        matches = self._search_user_files(query)
        if not matches:
            return f"No files matching '{query}' were found."
        display = "\n".join([f"[{i+1}] {m}" for i, m in enumerate(matches)])
        self._show_scifi_hud(f"SEARCH RESULTS: '{query}'", display)
        return f"Found {len(matches)} matching files for '{query}'."

    def _handle_open_file(self, query: str, lang: str) -> str:
        matches = self._search_user_files(query)
        if matches:
            os.startfile(matches[0])
            return f"Opened {os.path.basename(matches[0])}."
        return f"Could not find file '{query}'."

    def _handle_explain_file(self, query: str, lang: str) -> str:
        matches = self._search_user_files(query)
        if not matches:
            return f"Could not locate file '{query}' to scan."
        filepath = matches[0]
        try:
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                snippet = f.read(3000)
            res = self.client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=f"Briefly explain what this file ({os.path.basename(filepath)}) does in simple terms:\n\n{snippet}"
            )
            explanation = res.text.strip()
            self._show_scifi_hud(f"NEURAL FILE ANALYSIS: {os.path.basename(filepath)}", explanation)
            return f"Analyzed {os.path.basename(filepath)} and displayed summary on HUD."
        except Exception as e:
            return f"Unable to read file content: {e}"
    def _fuzzy_locate_items(self, target: str, max_results: int = 5):
        import difflib
        from pathlib import Path

        query = (target or "").strip().lower()
        for suffix in (" file", " folder", " fill"):
            if query.endswith(suffix):
                query = query[: -len(suffix)].strip()
        if not query:
            return []

        home = Path.home()
        roots = [home / "Desktop", home / "Downloads", home / "Documents"]
        scored = []
        seen = set()

        for root in roots:
            if not root.exists():
                continue
            try:
                for entry in root.rglob("*"):
                    if entry in seen:
                        continue
                    seen.add(entry)
                    name_low = entry.name.lower()
                    stem_low = entry.stem.lower()
                    if query in name_low or query in stem_low:
                        ratio = 0.95
                    else:
                        ratio = max(
                            difflib.SequenceMatcher(None, query, stem_low).ratio(),
                            difflib.SequenceMatcher(None, query, name_low).ratio(),
                        )
                    if ratio >= 0.50:
                        scored.append((ratio, entry))
            except Exception:
                continue

        scored.sort(key=lambda item: item[0], reverse=True)
        return scored[:max_results]

    def _handle_find_file(self, target: str, lang: str = "en") -> str:
        matches = self._fuzzy_locate_items(target)
        if not matches:
            if lang == "si":
                return f"සර්, '{target}' හෝ ඊට ආසන්න නමක් ඇති file/folder එකක් Desktop, Downloads, හෝ Documents වල හමුවුණේ නැහැ."
            return f"Sir, no file or folder matching or close to '{target}' was found in Desktop, Downloads, or Documents."

        top_ratio, top_path = matches[0]
        if lang == "si":
            return f"සර්, ආසන්නතම එක '{top_path.name}' ({int(top_ratio * 100)}%) — තියෙන තැන: {top_path}"
        return f"Sir, closest match is '{top_path.name}' ({int(top_ratio * 100)}%) at: {top_path}"

    def _handle_open_file(self, target: str, lang: str = "en") -> str:
        import os

        matches = self._fuzzy_locate_items(target)
        if not matches:
            if lang == "si":
                return f"සර්, open කරන්න '{target}' හෝ ඊට ආසන්න file/folder එකක් හමුවුණේ නැහැ."
            return f"Sir, could not find '{target}' or a close match to open."

        _, top_path = matches[0]
        try:
            if os.name == "nt":
                os.startfile(str(top_path))
            if lang == "si":
                return f"සර්, '{top_path.name}' open කළා ({top_path})."
            return f"Sir, opened '{top_path.name}' from {top_path}."
        except Exception as exc:
            if lang == "si":
                return f"සර්, '{top_path.name}' open කරද්දී දෝෂයක් ආවා: {exc}"
            return f"Sir, failed to open '{top_path.name}': {exc}"
    def handle_safe_close(self, command_text: str, lang: str = "en"):
        import ctypes
        import subprocess
        import time

        text = (command_text or "").lower().strip()
        is_si = lang == "si"

        browser_procs = {
            "chrome.exe",
            "msedge.exe",
            "firefox.exe",
            "brave.exe",
            "opera.exe",
            "vivaldi.exe",
        }
        doc_procs = {
            "notepad.exe",
            "notepad++.exe",
            "winword.exe",
            "excel.exe",
            "powerpnt.exe",
            "acrord32.exe",
            "acrobat.exe",
        }

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        wm_close = 0x0010
        wm_keydown = 0x0100
        wm_keyup = 0x0101
        vk_control = 0x11
        vk_w = 0x57
        keyeventf_keyup = 0x0002
        process_query_limited = 0x1000

        def _get_exe_name(hwnd) -> str:
            pid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return ""
            handle = kernel32.OpenProcess(process_query_limited, False, pid.value)
            if not handle:
                return ""
            try:
                buf = ctypes.create_unicode_buffer(260)
                size = ctypes.c_ulong(260)
                if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    return buf.value.rsplit("\\", 1)[-1].lower()
                return ""
            finally:
                kernel32.CloseHandle(handle)

        def _get_class_name(hwnd) -> str:
            buf = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(hwnd, buf, 128)
            return buf.value

        def _send_ctrl_w() -> None:
            user32.keybd_event(vk_control, 0, 0, 0)
            user32.keybd_event(vk_w, 0, 0, 0)
            time.sleep(0.03)
            user32.keybd_event(vk_w, 0, keyeventf_keyup, 0)
            user32.keybd_event(vk_control, 0, keyeventf_keyup, 0)

        has_all = any(k in text for k in ("all", "oll", "ඔක්කොම", "සියලු"))
        has_tab = any(k in text for k in ("tab", "ටැබ්"))
        has_browser = any(k in text for k in ("browser", "chrome", "edge", "brave", "firefox", "opera", "බ්‍රව්සර්"))
        has_file = any(k in text for k in ("file", "fille", "folder", "ගොනු", "ෆයිල්"))
        has_close = any(k in text for k in ("off", "close", "වහන්න", "වසන්න"))

        if not has_close:
            return None

        if has_all and has_tab:
            closed = 0
            for _ in range(25):
                hwnd = user32.GetForegroundWindow()
                if not hwnd or _get_exe_name(hwnd) not in browser_procs:
                    break
                _send_ctrl_w()
                closed += 1
                time.sleep(0.12)
            if closed == 0:
                return "සර්, ඉස්සරහ browser window එකක් විවෘතව නැහැ." if is_si else "No active browser window is open."
            return "සර්, active browser එකේ tabs ඔක්කොම වැහුවා." if is_si else "Closed all tabs in the active browser window."

        if has_all and has_browser:
            for proc in browser_procs:
                subprocess.run(
                    ["taskkill", "/IM", proc],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=0x08000000,
                )
            return "සර්, විවෘතව තිබුණු browser windows ඔක්කොම වැහුවා." if is_si else "Closed all open browser windows."

        if has_all and has_file:
            targets = []
            enum_proc_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def _collect(hwnd, _lparam):
                if not user32.IsWindowVisible(hwnd):
                    return True
                cls_name = _get_class_name(hwnd)
                exe_name = _get_exe_name(hwnd)
                if cls_name == "CabinetWClass" or exe_name in doc_procs:
                    targets.append(hwnd)
                return True

            user32.EnumWindows(enum_proc_type(_collect), 0)
            for hwnd in targets:
                user32.PostMessageW(hwnd, wm_close, 0, 0)
            return "සර්, විවෘතව තිබුණු folder සහ file windows වැහුවා." if is_si else "Closed all open folder and file windows."

        if has_tab:
            hwnd = user32.GetForegroundWindow()
            if hwnd and _get_exe_name(hwnd) in browser_procs:
                _send_ctrl_w()
                return "සර්, දැනට තිබුණු tab එක වැහුවා." if is_si else "Closed the current tab."
            return "සර්, ඉස්සරහ browser tab එකක් නැහැ." if is_si else "No active browser tab is open."

        if has_browser:
            hwnd = user32.GetForegroundWindow()
            if hwnd and _get_exe_name(hwnd) in browser_procs:
                user32.PostMessageW(hwnd, wm_close, 0, 0)
                return "සර්, දැනට තිබුණු browser window එක වැහුවා." if is_si else "Closed the active browser window."
            return "සර්, ඉස්සරහ browser window එකක් නැහැ." if is_si else "No active browser window is open."

        return None
