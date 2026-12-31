import json
import random
import pickle
import re
from google import genai

class PersonalityAgent:
    """
    AGENT 5: Human-Level J.A.R.V.I.S. & Tony Stark Personality Specialist (Neural Upgraded)
    1. Dedicated TF-IDF + MLP Neural Network (personality_nn_model.pkl)
    2. Rich Bilingual Dataset (jarvis_personality_dataset.json)
    3. Auto Language Detection (Sinhala / Singlish -> 'si', English -> 'en')
    4. Short-Term Memory Buffer (Prevents repetitive replies)
    5. Dynamic Gemini 3.5 Flash-Lite Fallback
    """
    def __init__(self, gemini_client: genai.Client):
        self.client = gemini_client
        with open("datasets/jarvis_personality_dataset.json", "r", encoding="utf-8") as f:
            self.dataset = json.load(f)
            
        with open("models/personality_nn_model.pkl", "rb") as f:
            self.nn_model = pickle.load(f)
            
        self.recent_replies = []

    def detect_language(self, text: str) -> str:
        if re.search(r'[\u0D80-\u0DFF]', text):
            return "si"
        singlish_words = ["ado", "machan", "kohomada", "mokada", "kerenne", "karanna", "oya", "oyaa", "mama", "mata", "sinduwak", "danna", "kiwwa", "wada", "hari", "neda", "gana", "kiyanna"]
        words = re.findall(r'\b\w+\b', text.lower())
        if any(w in singlish_words for w in words):
            return "si"
        return "en"

    def _pick_unique_reply(self, matches: list) -> str:
        if not matches:
            return ""
        available = [r for r in matches if r not in self.recent_replies]
        if not available:
            self.recent_replies.clear()
            available = matches
        chosen = random.choice(available)
        self.recent_replies.append(chosen)
        if len(self.recent_replies) > 5:
            self.recent_replies.pop(0)
        return chosen

    def craft_response(self, situation: str = "", user_command: str = "", lang: str = None, execution_summary: str = "") -> str:
        if not lang:
            lang = self.detect_language(user_command)

        if user_command and situation in ["", "general", "chat"]:
            probs = self.nn_model.predict_proba([user_command.lower()])[0]
            max_prob = max(probs)
            if max_prob >= 0.65:
                pred_label = self.nn_model.classes_[probs.argmax()]
                pred_sit, _ = pred_label.split("|")
                situation = pred_sit

        matches = [item["reply"] for item in self.dataset if item["situation"] == situation and item["lang"] == lang]
        
        if matches and situation in ["introduce_yourself", "security_hold", "security_denied", "security_approved", "task_done", "greeting", "compliment"]:
            return self._pick_unique_reply(matches)

        lang_instruction = "Natural spoken Sinhala script (keep English technical words like email, system, file natural). Always address the user as 'සර්' (Sir)." if lang == "si" else "Natural cinematic English like J.A.R.V.I.S. Always address the user as 'Sir'."
        
        if lang == "en":
            prompt = f"""You are A.R.I.S.E., a refined J.A.R.V.I.S.-style AI assistant.
Respond strictly in natural ASCII English ONLY. Do not use any Sinhala words or non-ASCII characters.
Keep the reply short (1 to 2 sentences), calm, helpful, and natural to speak aloud.

Situation: {situation}
User's Command: "{user_command}"
System Action Result: "{execution_summary}"

Output ONLY the exact spoken response (no quotes, no emojis, no markdown):
"""
        else:
            prompt = f"""You are A.R.I.S.E., a refined J.A.R.V.I.S.-style AI assistant.
Respond in natural spoken Sinhala using Sinhala script ONLY (address the user respectfully as "සර්"). Keep necessary technical or app names as they are, and do not write full sentences in English or Singlish.
Keep the reply short (1 to 2 sentences) and smooth for text-to-speech.

Situation: {situation}
User's Command: "{user_command}"
System Action Result: "{execution_summary}"

Output ONLY the exact spoken response (no quotes, no emojis, no markdown):
"""

        try:
            res = self.client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt
            )
            return res.text.strip()
        except Exception:
            if matches:
                return self._pick_unique_reply(matches)
            return "සර්, මම මේක කළා." if lang == "si" else "Sir, I have completed that for you."
