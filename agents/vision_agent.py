import json
import pickle
import re
import pyautogui
from PIL import ImageGrab
from google import genai

class VisionInterfaceAgent:
    """
    AGENT 7: Neural Screen & Interface Understanding Specialist
    1. Dedicated TF-IDF + MLP Neural Network (vision_nn_model.pkl) for UI Intent Routing
    2. Real-time Screen Capture & Multimodal Vision Analysis
    3. Autonomous UI Element Clicking
    """
    def __init__(self, gemini_client: genai.Client):
        self.client = gemini_client
        with open("models/vision_nn_model.pkl", "rb") as f:
            self.vision_nn = pickle.load(f)

    def _detect_lang(self, text: str) -> str:
        if re.search(r'[\u0D80-\u0DFF]', text):
            return "si"
        singlish = ["mokakda", "screen", "eka", "obanna", "balanna", "thiyenne", "sinduwa", "wela"]
        if any(w in text.lower() for w in singlish):
            return "si"
        return "en"

    def process_visual_request(self, user_command: str, lang: str = None) -> str:
        if not lang:
            lang = self._detect_lang(user_command)

        # Classify UI intent using dedicated Neural Network
        probs = self.vision_nn.predict_proba([user_command.lower()])[0]
        pred_label = self.vision_nn.classes_[probs.argmax()]
        ui_intent, _ = pred_label.split("|")
        confidence = max(probs)

        print(f"👁️ [Agent 7 - Neural Vision] Intent: '{ui_intent}' (Confidence: {confidence:.2f})")

        if ui_intent == "ui_click" and confidence >= 0.65:
            return self.interact_with_ui(user_command)

        return self.analyze_screen(user_command, ui_intent, lang)

    def analyze_screen(self, user_question: str, ui_intent: str = "describe_screen", lang: str = "si") -> str:
        screenshot = ImageGrab.grab()
        lang_rule = "Reply in natural spoken Sinhala script (keep English UI terms natural). Address user as 'සර්'." if lang == "si" else "Reply in concise J.A.R.V.I.S. English. Address user as 'Sir'."

        focus_map = {
            "check_download": "Focus specifically on any download bars, browser download managers, percentages, or remaining time.",
            "check_media": "Focus specifically on the currently playing song, video title, channel, or media player.",
            "describe_screen": "Focus on the active window, buttons, text, or any error messages on screen."
        }
        focus_instruction = focus_map.get(ui_intent, focus_map["describe_screen"])

        prompt = f"""
You are A.R.I.S.E.'s Visual Interface Agent.
User's Request: "{user_question}"
Focus Area: {focus_instruction}

Answer directly and accurately in 1-2 short sentences.
{lang_rule}
Output ONLY the spoken response:
"""
        try:
            res = self.client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=[screenshot, prompt]
            )
            return res.text.strip()
        except Exception as e:
            print(f"❌ [Agent 7 Error]: {e}")
            return "සර්, screen එක scan කරද්දී පොඩි ගැටලුවක් ආවා." if lang == "si" else "Sir, I encountered an issue scanning the screen."

    def interact_with_ui(self, target_desc: str) -> str:
        screen_w, screen_h = pyautogui.size()
        screenshot = ImageGrab.grab()
        print(f"🎯 [Agent 7 - Vision Click] Locating UI target for: '{target_desc}'...")

        prompt = f"""
The user wants to click a UI element on this screen based on: "{target_desc}" (Screen Resolution: {screen_w}x{screen_h}).
Find the exact center (x, y) coordinates of that button/element.
Return ONLY valid JSON: {{"found": true, "x": 500, "y": 300, "element": "name"}} or {{"found": false}}
"""
        try:
            res = self.client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=[screenshot, prompt]
            )
            raw = res.text.strip().lstrip("```json").rstrip("```").strip()
            data = json.loads(raw)
            if data.get("found"):
                pyautogui.moveTo(data["x"], data["y"], duration=0.3)
                pyautogui.click()
                return f"සර්, මම {data.get('element', 'button')} එක click කළා."
            return "සර්, screen එකේ එහෙම button එකක් හොයාගන්න බැරි වුණා."
        except Exception as e:
            return f"UI click failed: {e}"
