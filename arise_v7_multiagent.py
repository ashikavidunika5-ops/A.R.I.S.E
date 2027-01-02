import io
import os
import sys
import math
import json
import time
import wave
import asyncio
import threading
import subprocess
import psutil
import numpy as np
import sounddevice as sd
from scipy.io.wavfile import write as wav_write
import edge_tts
import pygame
import keyboard
import tkinter as tk
import customtkinter as ctk
from groq import Groq
from agents.wake_bridge import (
    keep_conversation_alive,
    listen_wake_window,
    mark_command_outcome,
    reset_conversation_window,
)
from agents.standby_guard import evaluate_standby_turn



from agents.supervisor import AriseSupervisor
from ui_graphics import VolumetricCoreRenderer, generate_genuine_app_icon, build_fullscreen_hud_bg

# ==========================================================
# API KEYS & PERSISTENT USER SETTINGS
# ==========================================================
GEMINI_API_KEY = "ENTER_GEMINI_API_KEY"
GROQ_API_KEY = "ENTER_GROQ_API_KEY"
NTFY_SECURITY_TOPIC = "arise_security_sir_7744"
CONFIG_FILE = "arise_settings.json"

DEFAULT_CONFIG = {
    "startup_mode": "normal",        # "normal" | "auto_startup"
    "autostart_style": "side_orb",   # "fullscreen" | "side_orb"
    "mic_threshold": 550
}

def load_config() -> dict:
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return {**DEFAULT_CONFIG, **json.load(f)}
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()

def save_config(cfg: dict):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    update_windows_startup(cfg["startup_mode"] == "auto_startup")

def update_windows_startup(enable: bool):
    startup_dir = os.path.join(
        os.environ.get("APPDATA", ""),
        r"Microsoft\Windows\Start Menu\Programs\Startup"
    )
    bat_path = os.path.join(startup_dir, "ARISE_v7_AutoLaunch.bat")
    if enable:
        script_path = os.path.abspath(__file__)
        work_dir = os.path.dirname(script_path)
        bat_content = f'@echo off\ncd /d "{work_dir}"\nstart "" pythonw "{script_path}" --autostart\n'
        try:
            with open(bat_path, "w", encoding="utf-8") as f:
                f.write(bat_content)
        except Exception:
            pass
    else:
        if os.path.exists(bat_path):
            try:
                os.remove(bat_path)
            except Exception:
                pass

USER_CFG = load_config()
groq_client = Groq(api_key=GROQ_API_KEY)
pygame.mixer.init()
supervisor = AriseSupervisor(gemini_api_key=GEMINI_API_KEY, ntfy_topic=NTFY_SECURITY_TOPIC)

IO_STATE = "idle"
IS_SPEAKING = False
ACTIVE_LOOP_ID = 0
APP_INSTANCE = None

# ==========================================================
# NEURAL VOICE ENGINE (SINHALA & ENGLISH)
# ==========================================================
import re
from piper import PiperVoice, SynthesisConfig

_PIPER_SI = PiperVoice.load("models/si_LK-sinhala-medium.onnx")
_PIPER_EN = PiperVoice.load("models/en_US-ryan-medium.onnx")
_PIPER_CFG = SynthesisConfig(length_scale=0.88)

_MIXED_WORDS_SI = {
    "arise": "අරයිස්",
    "email": "ඊමේල්",
    "download": "ඩවුන්ලෝඩ්",
    "browser": "බ්‍රවුසර්",
    "tab": "ටැබ්",
    "file": "ෆයිල්",
    "screen": "ස්ක්‍රීන්",
    "system": "සිස්ටම්",
    "error": "එරර්",
    "youtube": "යූටියුබ්",
    "sir": "සර්",
}

def _clean_for_piper(text: str, lang: str) -> str:
    t = re.sub(r"A\.R\.I\.S\.E\.?", "Arise", text.strip(), flags=re.IGNORECASE)
    t = t.replace("...", ", ")
    if lang == "si":
        for eng, sin in _MIXED_WORDS_SI.items():
            t = re.sub(rf"\b{eng}\b", sin, t, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", t).strip()
import numpy as np

import asyncio
import io
import edge_tts
from pydub import AudioSegment

_SINGLISH_RE = re.compile(
    r"(?<!\w)(?:mokakda|mokkda|kohomada|karanna|kerenne|meke|eka|oyage|mage|hari|nadda|thiyenawa|kiyanna|balanna|dan|api|mata|eka)(?!\w)",
    re.IGNORECASE,
)


def _needs_sinhala_voice(text: str, lang: str) -> bool:
    if lang == "si":
        return True
    if any("\u0D80" <= ch <= "\u0DFF" for ch in text):
        return True
    return len(_SINGLISH_RE.findall(text)) >= 2


def _naturalize_si_speech(text: str) -> str:
    t = re.sub(r"\s*[—–]\s*", ", ", text)
    t = re.sub(r"\s*;\s*", ", ", t)
    t = re.sub(r"\.{2,}", ", ", t)
    return re.sub(r"\s{2,}", " ", t).strip()


def _play_sameera_si_ram(text: str, rate: str = "+2%", pitch: str = "-1Hz") -> bool:
    """Save si-LK-SameeraNeural MP3 to a temp file, play via pygame, and remove it."""
    import os
    import tempfile
    import time
    import pygame

    async def _save_mp3(path: str) -> None:
        comm = edge_tts.Communicate(text, voice="si-LK-SameeraNeural", rate=rate, pitch=pitch)
        await comm.save(path)

    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(prefix="arise_si_", suffix=".mp3")
        os.close(fd)
        asyncio.run(_save_mp3(tmp_path))
        if not os.path.exists(tmp_path) or os.path.getsize(tmp_path) == 0:
            return False

        if not pygame.mixer.get_init():
            pygame.mixer.init()
        pygame.mixer.music.load(tmp_path)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            time.sleep(0.05)
        pygame.mixer.music.unload()
        return True
    except Exception as err:
        print(f"[SAMEERA MP3 ERR] {err}")
        return False
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

def speak_text(text: str, lang: str = "si"):
    global IS_SPEAKING, IO_STATE
    if not text:
        return

    tts_text = _clean_for_piper(text, lang)
    use_si = _needs_sinhala_voice(text, lang)
    if use_si:
        spoken_si = _naturalize_si_speech(tts_text)
        if _play_sameera_si_ram(spoken_si):
            IS_SPEAKING = False
            return

    voice = _PIPER_SI if use_si else _PIPER_EN


    IS_SPEAKING = True
    IO_STATE = "speaking"
    if APP_INSTANCE:
        APP_INSTANCE.after(0, lambda: APP_INSTANCE.set_status("VOICE SYNTHESIS ACTIVE // SPEAKING...", "#00FFE0"))

    try:
        audio_chunks = [chunk.audio_int16_array for chunk in voice.synthesize(tts_text, syn_config=_PIPER_CFG)]
        if audio_chunks:
            audio = np.concatenate(audio_chunks)
            if lang == "si":
                try:
                    if _play_sameera_si_ram(tts_text):
                        return
                except Exception as si_err:
                    print(f"[SAMEERA TTS FALLBACK] {si_err}")
                sd.play(audio, samplerate=voice.config.sample_rate)
            else:
                sd.play(audio, samplerate=voice.config.sample_rate)
            sd.wait()

    except Exception as e:
        print(f"[PIPER TTS ERROR] {e}")
    finally:
        IS_SPEAKING = False
        IO_STATE = "idle"


# ==========================================================
# HANDS-FREE SMART VOICE ACTIVITY DETECTOR (NO BUTTONS!)
# ==========================================================
def listen_hands_free_vad(loop_token: int) -> str:
    global IO_STATE
    RATE = 16000
    BLOCK = 1024
    THRESHOLD = USER_CFG.get("mic_threshold", 550)
    WAVE_OUT = "temp_vad_input.wav"

    while IS_SPEAKING:
        if loop_token != ACTIVE_LOOP_ID:
            return ""
        time.sleep(0.1)

    IO_STATE = "listening"
    if APP_INSTANCE:
        APP_INSTANCE.after(0, lambda: APP_INSTANCE.set_status("ACOUSTIC SENSORS OPEN // SPEAK FREELY, SIR", "#FF4682"))

    recorded_chunks = []
    speech_started = False
    silent_blocks = 0
    max_silent_blocks = int((RATE / BLOCK) * 1.4)
    max_total_blocks = int((RATE / BLOCK) * 15)

    try:
        with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK) as stream:
            while loop_token == ACTIVE_LOOP_ID:
                if IS_SPEAKING:
                    time.sleep(0.1)
                    continue

                data, _ = stream.read(BLOCK)
                volume = np.abs(data).mean()

                if volume > THRESHOLD:
                    if not speech_started:
                        speech_started = True
                        if APP_INSTANCE:
                            APP_INSTANCE.after(0, lambda: APP_INSTANCE.set_status("RECEIVING VOICE STREAM...", "#00FFE0"))
                    silent_blocks = 0
                    recorded_chunks.append(data.copy())
                elif speech_started:
                    silent_blocks += 1
                    recorded_chunks.append(data.copy())
                    if silent_blocks >= max_silent_blocks or len(recorded_chunks) >= max_total_blocks:
                        break
                else:
                    recorded_chunks.append(data.copy())
                    if len(recorded_chunks) > 5:
                        recorded_chunks.pop(0)

        if loop_token != ACTIVE_LOOP_ID or not speech_started:
            return ""

        IO_STATE = "processing"
        if APP_INSTANCE:
            APP_INSTANCE.after(0, lambda: APP_INSTANCE.set_status("6-AGENT NEURAL CORE PROCESSING...", "#FFD700"))

        import difflib

        audio_np = np.concatenate(recorded_chunks, axis=0)
        if np.issubdtype(audio_np.dtype, np.integer):
            _max_val = float(np.iinfo(audio_np.dtype).max)
            _peak = float(np.max(np.abs(audio_np))) if audio_np.size else 0.0
            if 0.01 * _max_val < _peak < 0.85 * _max_val:
                audio_np = np.clip(
                    audio_np.astype(np.float32) * ((0.85 * _max_val) / _peak),
                    -_max_val,
                    _max_val,
                ).astype(audio_np.dtype)
        elif audio_np.size:
            _peak = float(np.max(np.abs(audio_np)))
            if 0.01 < _peak < 0.85:
                audio_np = np.clip(audio_np * (0.85 / _peak), -1.0, 1.0)

        wav_write(WAVE_OUT, RATE, audio_np)

        stt_prompt = (
            "Arise, YouTube, Chrome, stop, pause, close tab, cancel download, open folder. "
            "මොකද වෙන්නේ, කොහොමද, මේක open කරන්න, ඒක open කරන්න, print කරන්න, USB එකට copy කරන්න. "
            "mokada wenne, kohomada, meka open karanna."
        )

        with open(WAVE_OUT, "rb") as f:
            audio_bytes = f.read()

        resp = groq_client.audio.transcriptions.create(
            file=(WAVE_OUT, audio_bytes),
            model="whisper-large-v3",
            temperature=0.0,
            prompt=stt_prompt,
            response_format="verbose_json",
        )
        text = (getattr(resp, "text", "") or "").strip()
        detected_lang = (getattr(resp, "language", "") or "").strip().lower()

        _FUZZY_SI_PHRASES = {
            "මොකද වෙන්නේ": ("මොකද වෙන්නේ", "මොකද වෙනේ", "mokada wenne", "mokda wenne", "mokada vene"),
            "කොහොමද": ("කොහොමද", "කොහොමද ඉතින්", "kohomada", "khomada"),
            "ඒක open කරන්න": ("ඒක open කරන්න", "ඒක ඕපන් කරන්න", "eka open karanna"),
            "මේක open කරන්න": ("මේක open කරන්න", "මේක ඕපන් කරන්න", "meka open karanna"),
        }
        if detected_lang not in ("", "english"):
            try:
                import speech_recognition as _sr

                _rec = _sr.Recognizer()
                with _sr.AudioFile(WAVE_OUT) as _src:
                    _audio_data = _rec.record(_src)
                _si_text = (_rec.recognize_google(_audio_data, language="si-LK") or "").strip()
                if _si_text:
                    text = _si_text
                    detected_lang = "si"
            except Exception:
                pass

        _FUZZY_SI_PHRASES = {
            "මොකද වෙන්නේ": ("මොකද වෙන්නේ", "මොකද වෙනේ", "mokada wenne", "mokda wenne", "mokada vene"),
            "කොහොමද": ("කොහොමද", "කොහොමද ඉතින්", "kohomada", "khomada"),
            "ඒක open කරන්න": ("ඒක open කරන්න", "ඒක ඕපන් කරන්න", "eka open karanna"),
            "මේක open කරන්න": ("මේක open කරන්න", "මේක ඕපන් කරන්න", "meka open karanna"),
        }
        _low_text = text.lower().strip(".,!? ")
        if _low_text and len(_low_text) <= 28:
            _best_phrase = None
            _best_score = 0.0
            for _canonical, _variants in _FUZZY_SI_PHRASES.items():
                for _v in _variants:
                    _score = difflib.SequenceMatcher(None, _low_text, _v.lower()).ratio()
                    if _score > _best_score:
                        _best_score = _score
                        _best_phrase = _canonical
            if _best_phrase and _best_score >= 0.68:
                text = _best_phrase
                detected_lang = "si"

        return text

    except Exception as e:
        print(f"⚠️ Hands-Free VAD Error: {e}")
        time.sleep(0.5)
        return ""

# ==========================================================
# FLOATING SIDE HOLOGRAM MINI-WIDGET (iPhone Dynamic Island Style)
# ==========================================================
class FloatingSideIoWidget(tk.Toplevel):
    def __init__(self, master_app):
        super().__init__(master_app)
        self.master_app = master_app
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg="#010101")
        self.attributes("-transparentcolor", "#010101")

        self.size = 115
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{self.size}x{self.size}+{sw - self.size - 16}+{(sh - self.size) // 2}")

        self.canvas = tk.Canvas(self, width=self.size, height=self.size, bg="#010101", highlightthickness=0, cursor="hand2")
        self.canvas.pack()
        self.renderer = VolumetricIoRenderer(width=self.size, height=self.size)
        self.photo_ref = None
        self.running = True

        self.canvas.bind("<Button-1>", self._on_orb_click)
        self._animate()

    def _animate(self):
        if not self.running or not self.winfo_exists():
            return
        self.photo_ref = self.renderer.render_frame(state=IO_STATE, scale=0.31)
        self.canvas.delete("all")
        self.canvas.create_image(self.size // 2, self.size // 2, image=self.photo_ref)
        self.after(35, self._animate)

    def _on_orb_click(self, event=None):
        self.running = False
        self.destroy()
        self.master_app.expand_from_side_orb()

# ==========================================================
# MAIN STARK OS HOLOGRAPHIC APPLICATION
# ==========================================================
class AriseUltraApp(ctk.CTk):
    def __init__(self, autostart_flag: bool = False):
        super().__init__()
        global APP_INSTANCE
        APP_INSTANCE = self

        self.title("J.A.R.V.I.S. // A.R.I.S.E. OS v7.0")
        self.configure(fg_color="#02090D")
        ctk.set_appearance_mode("dark")

        try:
            ico = generate_genuine_app_icon("arise_core.ico")
            self.iconbitmap(ico)
        except Exception:
            pass

        self.is_fullscreen = True
        self.attributes("-fullscreen", True)
        self.bind("<F11>", self._toggle_fullscreen)
        keyboard.add_hotkey("esc", supervisor.emergency_stop)

        self.sw = self.winfo_screenwidth()
        self.sh = self.winfo_screenheight()
        self.setting_drawer = None

        if autostart_flag and USER_CFG.get("startup_mode") == "auto_startup":
            if USER_CFG.get("autostart_style") == "side_orb":
                self.withdraw()
                FloatingSideIoWidget(self)
            else:
                self.enter_interface_mode("voice")
        else:
            self.start_cinematic_boot()

    def _toggle_fullscreen(self, event=None):
        self.is_fullscreen = not self.is_fullscreen
        self.attributes("-fullscreen", self.is_fullscreen)

    def expand_from_side_orb(self):
        self.deiconify()
        self.attributes("-fullscreen", True)
        self.enter_interface_mode("voice", custom_greeting=("ඔව් Sir, මොකක්ද වෙන්න ඕනේ?", "si"))

    # ----------------------------------------------------------
    # STARK OS HEXAGONAL GRID & TELEMETRY BACKGROUND
    # ----------------------------------------------------------
    def _draw_stark_os_environment(self, canvas: tk.Canvas):
        # Subtle deep-teal hexagonal honeycomb clusters (matching Jarvis hologram aesthetic)
        hex_centers = []
        r_hex = 22
        self._hud_bg_img = build_fullscreen_hud_bg(self.sw, self.sh)
        bg_id = canvas.create_image(0, 0, anchor="nw", image=self._hud_bg_img)
        canvas.tag_lower(bg_id)

        # Fine Stark OS HUD Hairline Frame
        m = 24
        c_dim = "#0A3A40"
        c_bright = "#00D7C8"
        canvas.create_rectangle(m, m, self.sw - m, self.sh - m, outline=c_dim, width=1)

        # Corner Precision Reticles
        L = 36
        for x, y, sx, sy in [
            (m, m, 1, 1), (self.sw - m, m, -1, 1),
            (m, self.sh - m, 1, -1), (self.sw - m, self.sh - m, -1, -1)
        ]:
            canvas.create_line(x, y, x + sx * L, y, fill=c_bright, width=2)
            canvas.create_line(x, y, x, y + sy * L, fill=c_bright, width=2)

        # Top Center Stark OS Header
        canvas.create_text(
            self.sw // 2, 42,
            text="A . R . I . S . E .   //   N E U R A L   O P E R A T I N G   S Y S T E M",
            fill="#00B8A9", font=("Consolas", 11, "bold")
        )

        # Bottom Live Hardware Telemetry Strip (CPU | RAM | BATTERY | AGENTS)
        self._update_os_telemetry(canvas)

    def _update_os_telemetry(self, canvas: tk.Canvas):
        if not canvas.winfo_exists():
            return
        try:
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
            bat = psutil.sensors_battery()
            bat_str = f"{bat.percent}%" if bat else "AC-PWR"
        except Exception:
            cpu, ram, bat_str = 14.2, 42.0, "100%"

        canvas.delete("os_telemetry")
        canvas.create_text(
            42, self.sh - 40, anchor="w",
            text=f"CORE.AGENTS: 06 ONLINE  |  CPU: {cpu:.1f}%  |  MEM: {ram:.1f}%  |  POWER: {bat_str}",
            fill="#00897B", font=("Consolas", 10, "bold"), tags="os_telemetry"
        )
        canvas.create_text(
            self.sw - 42, self.sh - 40, anchor="e",
            text="[F11] DISPLAY MODE   |   [ESC] EMERGENCY OVERRIDE",
            fill="#00897B", font=("Consolas", 10, "bold"), tags="os_telemetry"
        )
        self.after(2000, lambda: self._update_os_telemetry(canvas))

    # ----------------------------------------------------------
    # CINEMATIC 3-STAGE HOLOGRAM BOOT & STARK OS COMMAND NODES
    # ----------------------------------------------------------
    def start_cinematic_boot(self):
        global ACTIVE_LOOP_ID
        ACTIVE_LOOP_ID += 1
        self._close_setting_drawer()

        for w in self.winfo_children():
            w.destroy()

        self.boot_canvas = tk.Canvas(self, width=self.sw, height=self.sh, bg="#02090D", highlightthickness=0)
        self.boot_canvas.pack(fill="both", expand=True)
        self._draw_stark_os_environment(self.boot_canvas)

        self.io_size = 520
        self.io_renderer = VolumetricCoreRenderer(width=self.io_size, height=self.io_size)
        self.io_photo = None

        self.boot_step = 0
        self.io_y = self.sh // 2
        self.io_scale = 0.25
        self.boot_stage = 1

        self._animate_boot()

    def _animate_boot(self):
        if not hasattr(self, "boot_canvas") or not self.boot_canvas.winfo_exists():
            return

        self.boot_step += 1

        # Stage 1: Materialize Hologram Core at Center
        if self.boot_stage == 1:
            self.io_scale = min(1.06, self.io_scale + 0.024)
            if self.boot_step >= 38:
                self.boot_stage = 2
                threading.Thread(
                    target=speak_text,
                    args=("What's on your plan, Sir?", "en"),
                    daemon=True
                ).start()

        # Stage 2: Smoothly Recede Upwards & Reveal OS Prompt
        elif self.boot_stage == 2:
            target_y = int(self.sh * 0.37)
            target_scale = 0.80
            self.io_y += (target_y - self.io_y) * 0.14
            self.io_scale += (target_scale - self.io_scale) * 0.14
            if self.boot_step >= 65:
                self.boot_stage = 3
                self._reveal_stark_os_nodes()

        self.io_photo = self.io_renderer.render_frame(state=IO_STATE, scale=self.io_scale)
        self.boot_canvas.delete("io_orb")
        self.boot_canvas.create_image(self.sw // 2, int(self.io_y), image=self.io_photo, tags="io_orb")

        if self.boot_stage >= 2:
            self.boot_canvas.delete("plan_text")
            self.boot_canvas.create_text(
                self.sw // 2, int(self.sh * 0.65),
                text="WHAT'S ON YOUR PLAN, SIR..!",
                fill="#E0F7FA", font=("Consolas", 22, "bold"), tags="plan_text"
            )
            self.boot_canvas.create_line(
                self.sw // 2 - 210, int(self.sh * 0.682),
                self.sw // 2 + 210, int(self.sh * 0.682),
                fill="#00897B", width=1, tags="plan_text"
            )

        self.after(30, self._animate_boot)

    def _reveal_stark_os_nodes(self):
        """
        Renders pure Stark OS Holographic Command Nodes directly on the canvas
        (NO artificial rectangular button boxes!).
        """
        c = self.boot_canvas

        # 1. Top-Left Holographic Setting Gear Node (Pure Canvas Vector + Click Zone)
        gx, gy = 56, 56
        c.create_oval(gx - 18, gy - 18, gx + 18, gy + 18, outline="#00B8A9", width=1, tags="gear_node")
        c.create_text(gx, gy, text="⚙", fill="#00FFE0", font=("Segoe UI Symbol", 18), tags="gear_node")
        c.create_text(gx + 28, gy, anchor="w", text="SYS.CONFIG", fill="#00897B", font=("Consolas", 10, "bold"), tags="gear_node")
        c.tag_bind("gear_node", "<Button-1>", lambda e: self._toggle_setting_drawer())
        c.tag_bind("gear_node", "<Enter>", lambda e: c.config(cursor="hand2"))
        c.tag_bind("gear_node", "<Leave>", lambda e: c.config(cursor=""))

        # 2. Bottom 3 Stark OS Protocol Nodes (Clean Floating Typography + Laser Brackets)
        nodes = [
            ("01 // VOICE ACTIVATION", "HANDS-FREE ACOUSTIC LINK", "voice", int(self.sw * 0.25)),
            ("02 // CHATBOT TERMINAL", "DIRECT TEXT COMMAND SHELL", "chatbot", int(self.sw * 0.50)),
            ("03 // HYBRID PROTOCOL", "VOICE INPUT -> SILENT TEXT", "hybrid", int(self.sw * 0.75)),
        ]
        ny = int(self.sh * 0.77)

        for title, sub, mode_key, nx in nodes:
            tag = f"node_{mode_key}"
            w_half = 145

            # Minimal Stark OS Top/Bottom Hairline Brackets (No heavy boxes!)
            c.create_line(nx - w_half, ny - 24, nx - w_half + 18, ny - 24, fill="#00B8A9", width=1.5, tags=tag)
            c.create_line(nx - w_half, ny - 24, nx - w_half, ny - 12, fill="#00B8A9", width=1.5, tags=tag)
            c.create_line(nx + w_half, ny + 24, nx + w_half - 18, ny + 24, fill="#00B8A9", width=1.5, tags=tag)
            c.create_line(nx + w_half, ny + 24, nx + w_half, ny + 12, fill="#00B8A9", width=1.5, tags=tag)

            # Subtle baseline underline
            line_id = c.create_line(nx - 115, ny + 22, nx + 115, ny + 22, fill="#083B40", width=1, tags=tag)

            # Crisp Holographic Text
            title_id = c.create_text(
                nx, ny - 5, text=title, fill="#B2DFDB",
                font=("Consolas", 13, "bold"), tags=tag
            )
            sub_id = c.create_text(
                nx, ny + 12, text=sub, fill="#00897B",
                font=("Consolas", 10), tags=tag
            )

            # Invisible hit area for effortless clicking
            hit = c.create_rectangle(nx - w_half, ny - 28, nx + w_half, ny + 28, outline="", fill="", tags=tag)

            def on_enter(e, t_id=title_id, s_id=sub_id, l_id=line_id):
                c.config(cursor="hand2")
                c.itemconfig(t_id, fill="#00FFE0")
                c.itemconfig(s_id, fill="#80CBC4")
                c.itemconfig(l_id, fill="#00FFE0", width=2)

            def on_leave(e, t_id=title_id, s_id=sub_id, l_id=line_id):
                c.config(cursor="")
                c.itemconfig(t_id, fill="#B2DFDB")
                c.itemconfig(s_id, fill="#00897B")
                c.itemconfig(l_id, fill="#083B40", width=1)

            c.tag_bind(tag, "<Enter>", on_enter)
            c.tag_bind(tag, "<Leave>", on_leave)
            c.tag_bind(tag, "<Button-1>", lambda e, m=mode_key: self.enter_interface_mode(m))

    # ----------------------------------------------------------
    # 3-SLOT SETTING DRAWER (HELP | CHOICES | PERMISSION)
    # ----------------------------------------------------------
    def _close_setting_drawer(self):
        if self.setting_drawer and self.setting_drawer.winfo_exists():
            self.setting_drawer.destroy()
            self.setting_drawer = None

    def _toggle_setting_drawer(self):
        if self.setting_drawer and self.setting_drawer.winfo_exists():
            self._close_setting_drawer()
            return

        drawer = ctk.CTkFrame(
            self, width=260, height=215, corner_radius=8,
            fg_color="#041318", border_color="#00B8A9", border_width=1
        )
        drawer.place(x=38, y=88)
        self.setting_drawer = drawer

        slots = [
            ("01 // HELP  (User Guide)", self._open_help_modal),
            ("02 // CHOICES  (Switch Mode)", self._open_choices_modal),
            ("03 // PERMISSION  (Startup)", self._open_permission_modal),
        ]

        for idx, (label, cmd) in enumerate(slots):
            btn = ctk.CTkButton(
                drawer, text=label, width=236, height=54, corner_radius=4,
                fg_color="#061D24", hover_color="#0B333E",
                border_color="#08424A", border_width=1,
                anchor="w", font=("Consolas", 12, "bold"), text_color="#00FFE0",
                command=lambda c=cmd: (self._close_setting_drawer(), c())
            )
            btn.pack(padx=12, pady=(12 if idx == 0 else 6, 6))
        ctk.CTkButton(
            drawer,
            text="04 // ADD DEVICE",
            width=236,
            height=54,
            corner_radius=4,
            fg_color="#061D24",
            hover_color="#08333E",
            border_color="#00FFE0",
            border_width=1,
            anchor="w",
            font=("Consolas", 12, "bold"),
            text_color="#00FFE0",
            command=lambda: (self._close_setting_drawer(), self._open_add_device_modal()),
        ).pack(padx=12, pady=(6, 12))

    def _open_add_device_modal(self):
        from agents.device_bridge_agent import DeviceBridgeAgent

        bridge = getattr(getattr(self, "supervisor", None), "device_bridge", None) or DeviceBridgeAgent()
        bridge.scan_connected_devices()

        win = ctk.CTkToplevel(self)
        win.title("Add Device Permissions")
        win.geometry("470x360")
        win.configure(fg_color="#041318")
        win.attributes("-topmost", True)

        list_box = ctk.CTkScrollableFrame(win, fg_color="#041318")
        list_box.pack(fill="both", expand=True, padx=12, pady=(12, 6))

        def _render():
            for child in list_box.winfo_children():
                child.destroy()

            state = bridge.permissions
            devices = state.get("devices", {})
            active_id = state.get("active_device_id")

            if not devices:
                ctk.CTkLabel(
                    list_box,
                    text="No printer, USB storage, or serial device detected.",
                    text_color="#94A3B8",
                    font=("Consolas", 11),
                ).pack(pady=16)
                return

            for dev_id, info in devices.items():
                is_active = dev_id == active_id
                is_allowed = info.get("permission", "Don't Allow") == "Allow"

                row = ctk.CTkFrame(
                    list_box,
                    fg_color="#0A2B36" if is_active else "#061D24",
                    border_color="#00FFE0" if is_active else "#0B424A",
                    border_width=2 if is_active else 1,
                    corner_radius=6,
                )
                row.pack(fill="x", pady=4)

                ctk.CTkButton(
                    row,
                    text=f"{info.get('name', dev_id)} [{info.get('type', '')}]",
                    fg_color="transparent",
                    hover_color="#08333E",
                    anchor="w",
                    text_color="#00FFE0" if is_active else "#CBD5E1",
                    font=("Consolas", 11, "bold" if is_active else "normal"),
                    command=lambda d=dev_id: (bridge.set_active_device(d), _render()),
                ).pack(side="left", fill="x", expand=True, padx=6, pady=6)

                ctk.CTkButton(
                    row,
                    text="Allow",
                    width=58,
                    height=28,
                    fg_color="#16A34A" if is_allowed else "#0B242C",
                    hover_color="#22C55E",
                    text_color="#FFFFFF" if is_allowed else "#94A3B8",
                    command=lambda d=dev_id: (bridge.set_permission(d, True), _render()),
                ).pack(side="right", padx=(2, 6), pady=6)

                ctk.CTkButton(
                    row,
                    text="Don't Allow",
                    width=88,
                    height=28,
                    fg_color="#DC2626" if not is_allowed else "#0B242C",
                    hover_color="#EF4444",
                    text_color="#FFFFFF" if not is_allowed else "#94A3B8",
                    command=lambda d=dev_id: (bridge.set_permission(d, False), _render()),
                ).pack(side="right", padx=2, pady=6)

        ctk.CTkButton(
            win,
            text="Scan Connected Devices",
            fg_color="#061D24",
            hover_color="#08333E",
            border_color="#00FFE0",
            border_width=1,
            text_color="#00FFE0",
            command=lambda: (bridge.scan_connected_devices(), _render()),
        ).pack(fill="x", padx=12, pady=(4, 12))

        _render()
    def _open_floating_command_bar(self):
        if getattr(self, "_floating_bar", None) and self._floating_bar.winfo_exists():
            self._floating_bar.lift()
            return

        bar = ctk.CTkToplevel(self)
        self._floating_bar = bar
        bar.overrideredirect(True)
        bar.attributes("-topmost", True)
        bar.configure(fg_color="#041318")

        w, h = 520, 44
        sw = bar.winfo_screenwidth()
        sh = bar.winfo_screenheight()
        bar.geometry(f"{w}x{h}+{(sw - w) // 2}+{sh - 96}")

        entry = ctk.CTkEntry(
            bar,
            placeholder_text="A.R.I.S.E. quick command (e.g. Print selected)...",
            fg_color="#061D24",
            border_color="#00FFE0",
            border_width=1,
            text_color="#E2F8FF",
            font=("Consolas", 11),
        )
        entry.pack(side="left", fill="both", expand=True, padx=(8, 4), pady=6)

        def _send(_event=None):
            cmd = entry.get().strip()
            if not cmd:
                return
            entry.delete(0, "end")
            if hasattr(self, "supervisor") and self.supervisor:
                res = self.supervisor.process_command(cmd)
                reply = res.get("reply", "") if isinstance(res, dict) else str(res)
                entry.configure(placeholder_text=reply[:72] if reply else "Done")

        entry.bind("<Return>", _send)

        ctk.CTkButton(
            bar,
            text="SEND",
            width=64,
            height=30,
            fg_color="#00FFE0",
            hover_color="#38BDF8",
            text_color="#041318",
            font=("Consolas", 11, "bold"),
            command=_send,
        ).pack(side="left", padx=(2, 4), pady=6)

        ctk.CTkButton(
            bar,
            text="X",
            width=30,
            height=30,
            fg_color="#0B242C",
            hover_color="#DC2626",
            text_color="#E2F8FF",
            command=bar.destroy,
    ).pack(side="left", padx=(0, 8), pady=6)
    def _enable_chatbot_floating_bar(self):
        if getattr(self, "_floating_bar_bound", False):
            return
        self._floating_bar_bound = True

        def _on_leave(_event=None):
            self.after(
                150,
                lambda: (
                    self._open_floating_command_bar()
                    if self.focus_displayof() is None
                    else None
                ),
            )

        def _on_return(_event=None):
            bar = getattr(self, "_floating_bar", None)
            if bar and bar.winfo_exists() and self.focus_displayof() not in (None, bar):
                bar.destroy()

        self.bind("<FocusOut>", _on_leave, add="+")
        self.bind("<Unmap>", _on_leave, add="+")
        self.bind("<FocusIn>", _on_return, add="+")
        self.bind("<Map>", _on_return, add="+")


    def _open_help_modal(self):
        modal = ctk.CTkToplevel(self)
        modal.title("A.R.I.S.E. OS // USER GUIDE")
        modal.geometry("680x500")
        modal.attributes("-topmost", True)
        modal.configure(fg_color="#030E13")

        ctk.CTkLabel(
            modal, text="◈ A.R.I.S.E. SYSTEM GUIDE (SIMPLE & CLEAR)",
            font=("Consolas", 16, "bold"), text_color="#00FFE0"
        ).pack(pady=(18, 8))

        guide_text = (
            "1. 🎙️ VOICE ACTIVATION (Hands-Free):\n"
            "   • No buttons to press! Just speak normally from anywhere in the room.\n"
            "   • Example: 'A.R.I.S.E., YouTube eke sinduwak danna' or 'Boss ta email ekk danna'.\n"
            "   • A.R.I.S.E. replies in voice and automatically listens for your next order.\n\n"
            "2. 💬 CHATBOT TERMINAL:\n"
            "   • Type your questions or computer commands in Sinhala, Singlish, or English.\n\n"
            "3. ⚡ HYBRID PROTOCOL:\n"
            "   • Speak your question out loud -> A.R.I.S.E. replies ONLY in silent text on screen.\n\n"
            "4. 🛡️ PHONE & SCREEN SECURITY PROTECTION:\n"
            "   • For sensitive tasks (sending emails, deleting files), A.R.I.S.E. pauses and\n"
            "     sends an APPROVE / REJECT alert to your Phone & Laptop screen first.\n\n"
            "5. 🛑 QUICK CONTROLS:\n"
            "   • Press [ESC] anytime for Emergency Stop  |  Press [F11] to toggle Full-Screen."
        )

        box = ctk.CTkTextbox(
            modal, width=630, height=340, fg_color="#05171F",
            text_color="#E0F7FA", font=("Consolas", 12.5),
            border_color="#00B8A9", border_width=1
        )
        box.insert("1.0", guide_text)
        box.configure(state="disabled")
        box.pack(padx=20, pady=8)

        ctk.CTkButton(
            modal, text="CLOSE GUIDE", width=160, height=38,
            fg_color="#00FFE0", text_color="#000000", font=("Consolas", 12.5, "bold"),
            command=modal.destroy
        ).pack(pady=10)

    def _open_choices_modal(self):
        modal = ctk.CTkToplevel(self)
        modal.title("A.R.I.S.E. OS // PROTOCOL SWITCHER")
        modal.geometry("460x310")
        modal.attributes("-topmost", True)
        modal.configure(fg_color="#030E13")

        ctk.CTkLabel(
            modal, text="🔀 SWITCH OPERATIONAL PROTOCOL",
            font=("Consolas", 15, "bold"), text_color="#00FFE0"
        ).pack(pady=(20, 14))

        for txt, m in [
            ("01 // VOICE ACTIVATION (Hands-Free)", "voice"),
            ("02 // CHATBOT TERMINAL (Text Input)", "chatbot"),
            ("03 // HYBRID PROTOCOL (Voice -> Text)", "hybrid"),
        ]:
            ctk.CTkButton(
                modal, text=txt, width=350, height=48,
                fg_color="#061D24", hover_color="#0B333E", border_color="#00B8A9", border_width=1,
                font=("Consolas", 12.5, "bold"), text_color="#E0F7FA",
                command=lambda mode=m: (modal.destroy(), self.enter_interface_mode(mode))
            ).pack(pady=7)

    def _open_permission_modal(self):
        modal = ctk.CTkToplevel(self)
        modal.title("A.R.I.S.E. OS // STARTUP PERMISSIONS")
        modal.geometry("550x420")
        modal.attributes("-topmost", True)
        modal.configure(fg_color="#030E13")

        ctk.CTkLabel(
            modal, text="🔐 LAPTOP STARTUP & LAUNCH PERMISSIONS",
            font=("Consolas", 15, "bold"), text_color="#00FFE0"
        ).pack(pady=(20, 12))

        startup_var = tk.StringVar(value=USER_CFG.get("startup_mode", "normal"))
        style_var = tk.StringVar(value=USER_CFG.get("autostart_style", "side_orb"))

        frame1 = ctk.CTkFrame(modal, fg_color="#05171F", corner_radius=8)
        frame1.pack(fill="x", padx=25, pady=8)

        ctk.CTkRadioButton(
            frame1, text="Normal App Launch (Default - Open manually from Boot Screen)",
            variable=startup_var, value="normal", font=("Consolas", 12, "bold"),
            fg_color="#00FFE0", text_color="#FFFFFF"
        ).pack(anchor="w", padx=15, pady=(12, 6))

        ctk.CTkRadioButton(
            frame1, text="Auto-Start on Laptop Boot (Launch automatically when PC turns on)",
            variable=startup_var, value="auto_startup", font=("Consolas", 12, "bold"),
            fg_color="#00FFE0", text_color="#00FFE0"
        ).pack(anchor="w", padx=15, pady=(6, 12))

        frame2 = ctk.CTkFrame(modal, fg_color="#05171F", corner_radius=8)
        frame2.pack(fill="x", padx=25, pady=8)

        ctk.CTkLabel(
            frame2, text="If Auto-Start is enabled, choose how A.R.I.S.E. appears:",
            font=("Consolas", 11.5, "bold"), text_color="#80CBC4"
        ).pack(anchor="w", padx=15, pady=(10, 6))

        ctk.CTkRadioButton(
            frame2, text="Floating Side Hologram Orb (Mini orb on edge — click once to talk)",
            variable=style_var, value="side_orb", font=("Consolas", 11.5),
            fg_color="#00B8A9", text_color="#E0F7FA"
        ).pack(anchor="w", padx=25, pady=5)

        ctk.CTkRadioButton(
            frame2, text="Full-Screen Hologram Voice Mode immediately on boot",
            variable=style_var, value="fullscreen", font=("Consolas", 11.5),
            fg_color="#00B8A9", text_color="#E0F7FA"
        ).pack(anchor="w", padx=25, pady=(5, 12))

        def save_and_close():
            USER_CFG["startup_mode"] = startup_var.get()
            USER_CFG["autostart_style"] = style_var.get()
            save_config(USER_CFG)
            modal.destroy()

        ctk.CTkButton(
            modal, text="SAVE PERMISSIONS", width=200, height=40,
            fg_color="#00FFE0", text_color="#000000", font=("Consolas", 12.5, "bold"),
            command=save_and_close
        ).pack(pady=16)

    # ----------------------------------------------------------
    # STARK OS OPERATIONAL INTERFACES (VOICE | CHATBOT | HYBRID)
    # ----------------------------------------------------------
    def set_status(self, text: str, color: str = "#00FFE0"):
        if hasattr(self, "mode_canvas") and self.mode_canvas.winfo_exists():
            self.mode_canvas.itemconfig("mode_status", text=text, fill=color)

    def append_log(self, msg: str):
        if hasattr(self, "chat_box") and self.chat_box.winfo_exists():
            self.chat_box.configure(state="normal")
            self.chat_box.insert("end", msg + "\n\n")
            self.chat_box.see("end")
            self.chat_box.configure(state="disabled")

    def enter_interface_mode(self, mode: str, custom_greeting: tuple = None):
        global ACTIVE_LOOP_ID
        ACTIVE_LOOP_ID += 1
        current_loop = ACTIVE_LOOP_ID
        self._close_setting_drawer()

        for w in self.winfo_children():
            w.destroy()

        # Full-Screen Unified Stark OS Canvas
        self.mode_canvas = tk.Canvas(self, width=self.sw, height=self.sh, bg="#02090D", highlightthickness=0)
        self.mode_canvas.pack(fill="both", expand=True)
        self._draw_stark_os_environment(self.mode_canvas)

        c = self.mode_canvas

        # Top-Left Gear & Mode Title on Stark HUD
        gx, gy = 56, 56
        c.create_oval(gx - 18, gy - 18, gx + 18, gy + 18, outline="#00B8A9", width=1, tags="m_gear")
        c.create_text(gx, gy, text="⚙", fill="#00FFE0", font=("Segoe UI Symbol", 18), tags="m_gear")
        c.tag_bind("m_gear", "<Button-1>", lambda e: self._toggle_setting_drawer())
        c.tag_bind("m_gear", "<Enter>", lambda e: c.config(cursor="hand2"))
        c.tag_bind("m_gear", "<Leave>", lambda e: c.config(cursor=""))

        mode_labels = {
            "voice": "PROTOCOL 01 // HANDS-FREE ACOUSTIC LINK",
            "chatbot": "PROTOCOL 02 // DIRECT TEXT TERMINAL",
            "hybrid": "PROTOCOL 03 // HYBRID VOICE-TO-TEXT LINK"
        }
        c.create_text(
            92, 56, anchor="w", text=mode_labels.get(mode, mode.upper()),
            fill="#00FFE0", font=("Consolas", 12, "bold")
        )

        # Top-Right Return to Core Boot Link (No blocky button!)
        hx = self.sw - 56
        c.create_text(
            hx, 56, anchor="e", text="[ ⌂ CORE BOOT ]",
            fill="#80CBC4", font=("Consolas", 11, "bold"), tags="home_link"
        )
        c.tag_bind("home_link", "<Button-1>", lambda e: self.start_cinematic_boot())
        c.tag_bind("home_link", "<Enter>", lambda e: (c.config(cursor="hand2"), c.itemconfig("home_link", fill="#00FFE0")))
        c.tag_bind("home_link", "<Leave>", lambda e: (c.config(cursor=""), c.itemconfig("home_link", fill="#80CBC4")))

        # Center Particle-Cloud Hologram Core
        orb_size = 380
        self.mode_renderer = VolumetricCoreRenderer(width=orb_size, height=orb_size)
        self.mode_photo = None
        orb_y = int(self.sh * 0.30)

        def _animate_mode_orb():
            if not hasattr(self, "mode_canvas") or not self.mode_canvas.winfo_exists():
                return
            self.mode_photo = self.mode_renderer.render_frame(state=IO_STATE, scale=0.76)
            self.mode_canvas.delete("mode_orb")
            self.mode_canvas.create_image(self.sw // 2, orb_y, image=self.mode_photo, tags="mode_orb")
            self.after(30, _animate_mode_orb)

        _animate_mode_orb()

        # Live Holographic Status Readout
        c.create_text(
            self.sw // 2, int(self.sh * 0.51),
            text="INITIALIZING NEURAL LINK...",
            fill="#00FFE0", font=("Consolas", 13, "bold"), tags="mode_status"
        )

        # Translucent Stark OS Console Stream
        console_w = int(self.sw * 0.68)
        console_h = int(self.sh * 0.26)
        self.chat_box = ctk.CTkTextbox(
            self, width=console_w, height=console_h,
            fg_color="#031117", text_color="#E0F7FA", font=("Consolas", 13.5),
            border_color="#08424A", border_width=1, corner_radius=6
        )
        self.chat_box.place(relx=0.5, rely=0.68, anchor="center")
        self.chat_box.configure(state="disabled")

        if mode == "chatbot":
            self.set_status("TERMINAL READY // ENTER DIRECTIVE BELOW", "#00FFE0")
            entry_w = int(self.sw * 0.56)
            self.txt_entry = ctk.CTkEntry(
                self, width=entry_w, height=44, font=("Consolas", 13.5),
                placeholder_text="> Enter command for A.R.I.S.E. (Sinhala / Singlish / English)...",
                fg_color="#04161E", border_color="#00B8A9", border_width=1, corner_radius=4
            )
            self.txt_entry.place(relx=0.45, rely=0.86, anchor="center")
            self.txt_entry.bind("<Return>", lambda e: self._submit_chatbot())

            ctk.CTkButton(
                self, text="TRANSMIT >", width=140, height=44, corner_radius=4,
                fg_color="#06262E", hover_color="#0B3D4A", border_color="#00FFE0", border_width=1,
                text_color="#00FFE0", font=("Consolas", 12.5, "bold"),
                command=self._submit_chatbot
            ).place(relx=0.79, rely=0.86, anchor="center")

            self.append_log("[A.R.I.S.E. OS]: Direct text terminal online, Sir. Awaiting your command.")

        elif mode == "voice":
            self.append_log("[A.R.I.S.E. OS]: Hands-free acoustic link active. Speak freely from anywhere in the room, Sir.")
            threading.Thread(
                target=self._continuous_hands_free_loop,
                args=(current_loop, True, custom_greeting),
                daemon=True
            ).start()

        elif mode == "hybrid":
            self.append_log("[A.R.I.S.E. OS]: Hybrid protocol active. Speak your query — silent text output engaged.")
            threading.Thread(
                target=self._continuous_hands_free_loop,
                args=(current_loop, False, None),
                daemon=True
            ).start()

    def _submit_chatbot(self):
        cmd = self.txt_entry.get().strip()
        if not cmd:
            return
        self.txt_entry.delete(0, "end")
        self.append_log(f"SIR > {cmd}")
        threading.Thread(target=self._execute_for_text_only, args=(cmd,), daemon=True).start()

    def _execute_for_text_only(self, cmd: str):
        global IO_STATE
        IO_STATE = "processing"
        self.after(0, lambda: self.set_status("6 NEURAL AGENTS COORDINATING...", "#FFD700"))
        res = supervisor.process_command(cmd, speak_callback=None)
        reply = res.get("reply", "")
        IO_STATE = "idle"
        self.after(0, lambda: self.append_log(f"A.R.I.S.E. > {reply}"))
        self.after(0, lambda: self.set_status("READY FOR NEXT DIRECTIVE", "#00FFE0"))
    _STREAM_TTS_RE = __import__("re").compile(r"(?<=[.!?])\s+")
    _STREAM_RAM_MEMORY = __import__("collections").deque(maxlen=6)


    def speak_streamed_and_remember(text, lang, speak_fn, ttl_sec=120.0):
        _re = __import__("re")
        _time = __import__("time")
        clean_text = (text or "").strip()
        if not clean_text:
            return ""
        clean_text = _re.sub(
            r"^(හරි\s+සර්|සර්!|සර්|Okay\s+sir|Sir!|Sir)(?![,.!?…])\s*",
            r"\1... ",
            clean_text,
            flags=_re.IGNORECASE,
        )
        if clean_text[-1] not in ".!?…":
            clean_text = clean_text + "."
        parts = [p.strip() for p in _re.split(r"(?<=[.!?…])\s+", clean_text) if p.strip()]
        spoken_chunks = []
        _time.sleep(0.08)
        for idx, chunk in enumerate(parts):
            if idx > 0:
                _time.sleep(0.24)
            speak_fn(chunk, lang)
            spoken_chunks.append(chunk)
        _time.sleep(0.10)
        full_reply = " ".join(spoken_chunks)
        globals().setdefault("_STREAM_RAM_MEMORY", __import__("collections").deque(maxlen=6)).append({
            "text": full_reply,
            "lang": lang,
            "ts": _time.monotonic(),
            "ttl": float(ttl_sec),
        })
        return full_reply


    def get_recent_streamed_text(max_age_sec=120.0):
        now = __import__("time").monotonic()
        for item in reversed(globals().get("_STREAM_RAM_MEMORY", ())):
            limit = min(float(max_age_sec), float(item.get("ttl", max_age_sec)))
            if now - float(item.get("ts", 0.0)) <= limit:
                return item.get("text", "")
        return ""

    def polish_natural_reply(text, lang="en", max_sentences=2):
        raw = " ".join(str(text or "").strip().split())
        if not raw:
            return ""
        parts = __import__("re").split(r"(?<=[.!?])\s+", raw)
        short = " ".join(p.strip() for p in parts[:max_sentences] if p.strip()) or raw
        if lang == "en":
            ascii_short = " ".join(short.encode("ascii", "ignore").decode("ascii").split())
            return ascii_short or short
        if "සර්" not in short:
            short = short.rstrip(".!") + ", සර්."
        return short


    def _continuous_hands_free_loop(self, loop_token: int, speak_reply: bool, custom_greeting: tuple = None):
        if custom_greeting:
            speak_text(custom_greeting[0], custom_greeting[1])
        elif speak_reply:
            speak_text("Voice activation online, Sir. I am listening.", "en")

        media_standby = False
        wake_words = ["arise", "a.r.i.s.e", "අරයිස්", "එරයිස්", "ඇරයිස්", "rise"]
        while loop_token == ACTIVE_LOOP_ID:
            wake_state = listen_wake_window()
            if not wake_state.get("awake"):
                continue
            if media_standby:
                self.after(0, lambda: self.set_status("MEDIA STANDBY // SAY 'A.R.I.S.E.' TO WAKE", "#FFAA00"))

            transcript = listen_hands_free_vad(loop_token)
            if loop_token != ACTIVE_LOOP_ID:
                break

            if not transcript or len(transcript) < 2:
                continue


                standby_decision = evaluate_standby_turn(transcript, media_standby)
                standby_action = standby_decision["action"]
                media_standby = standby_decision["media_standby"]

                if media_standby and standby_action == "ignore" and wake_res.get("reason") == "wake_audio_model" and float(wake_res.get("score", 0.0)) >= 0.92:
                    _parts = transcript.split(None, 1)
                    if len(_parts) == 2:
                        standby_action = "wake_with_command"
                        standby_decision["command_text"] = _parts[1].lstrip(" ,.:;!?-")
                    else:
                        standby_action = "wake_only"

            standby_action = locals().get("standby_action", "")
            if standby_action == "ignore":
                continue

            if standby_action == "enter_standby":
                supervisor.agent4_action.duck_audio()
                reset_conversation_window()
                self.after(0, lambda: self.set_status("MEDIA STANDBY // SAY 'A.R.I.S.E.' TO WAKE", "#FFAA00"))
                if speak_reply:
                    speak_text("Only ARISE mode enabled, Sir.", "en")
                supervisor.agent4_action.restore_audio()
                continue

            if standby_action == "exit_standby":
                supervisor.agent4_action.restore_audio()
                reset_conversation_window()
                self.after(0, lambda: self.set_status("READY FOR NEXT DIRECTIVE", "#00FFE0"))
                if speak_reply:
                    speak_text("Normal mode active, Sir.", "en")
                continue

            if standby_action == "wake_only":
                supervisor.agent4_action.duck_audio()
                keep_conversation_alive()
                self.after(0, lambda: self.append_log("SIR (WAKE) > A.R.I.S.E."))
                if speak_reply:
                    speak_text("Yes, Sir?", "en")
                follow_up = listen_hands_free_vad(loop_token)
                if loop_token != ACTIVE_LOOP_ID or not follow_up or len(follow_up.strip()) < 2:
                    supervisor.agent4_action.restore_audio()
                    continue
                transcript = follow_up.strip()
            elif standby_action == "wake_with_command":
                supervisor.agent4_action.duck_audio()
                keep_conversation_alive()
                transcript = standby_decision["command_text"]

            self.after(0, lambda t=transcript: self.append_log(f"SIR (VOICE) > {t}"))

            if transcript.strip().lower().rstrip(".!?") in ("open it", "open that", "ඒක අරින්න", "ඒක open කරන්න"):
                _recent_txt = type(self).get_recent_streamed_text()
                _path_match = __import__("re").search(r"[A-Za-z]:\\[^\n\"'<>]+", _recent_txt)
                if _path_match:
                    transcript = f"open {_path_match.group(0).strip().rstrip('.,;:')}"

            cb = speak_text if speak_reply else None
            res = supervisor.process_command(transcript, speak_callback=cb)
            reply = res.get("reply", "")
            lang = res.get("language", "si")
            media_standby = bool(media_standby or res.get("media_standby", False))
            

            # Restore volume if audio was ducked
            supervisor.agent4_action.restore_audio()

            self.after(0, lambda r=reply: self.append_log(f"A.R.I.S.E. > {r}"))

            if speak_reply:
                        reply = type(self).polish_natural_reply(reply, lang)
                        type(self).speak_streamed_and_remember(reply, lang, speak_text)

            else:
                self.after(0, lambda: self.set_status("TEXT RESPONSE DELIVERED // LISTENING...", "#00FFE0"))
                time.sleep(0.4)
            mark_command_outcome(succeeded=True)
            keep_conversation_alive()

if __name__ == "__main__":
    is_auto = "--autostart" in sys.argv
    app = AriseUltraApp(autostart_flag=is_auto)
    app.mainloop()
