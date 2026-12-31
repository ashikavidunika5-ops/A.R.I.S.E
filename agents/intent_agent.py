import json
import joblib
from google import genai

class IntentLocationAgent:
    """
    AGENT 1: Intent & Location Specialist
    Uses a Local Neural Network (MLP) + Gemini Hybrid Brain to determine:
    1. Exact Action Type (Intent)
    2. Target Location / App / Website / Recipient
    3. Extracted Parameters (Search query, Email body, File name, etc.)
    """
    def __init__(self, gemini_client: genai.Client):
        self.client = gemini_client
        self.nn_model = joblib.load("models/intent_nn_model.pkl")

    def analyze_command(self, user_command: str, long_term_memory: str = "") -> dict:
        # Step 1: Local Neural Network Fast Prediction
        clean_cmd = user_command.lower().strip()
        nn_intent = self.nn_model.predict([clean_cmd])[0]
        nn_probs = self.nn_model.predict_proba([clean_cmd])[0]
        confidence = float(max(nn_probs))

        # Step 2: Hybrid Gemini Context & Location Extraction
        prompt = f"""
You are AGENT 1 (Intent & Location Navigation Specialist) inside A.R.I.S.E. Multi-Agent System.
Your ONLY job is to understand WHERE the user wants to go and WHAT exact action/data is needed.

Local Neural Network Suggestion: "{nn_intent}" (Confidence: {confidence:.2f})
User Long-Term Memory: {long_term_memory}

Analyze the user command (Sinhala, Singlish, or English) and classify into ONE of these action_types:
1. "play_media": Play song/video on YouTube. (location: "youtube", target: exact song/video name)
2. "open_url": Open a website or Google search. (location: "browser", target: exact URL or Google search query)
3. "send_email": Send an email. (location: "gmail", target: recipient name/email, details: {{"subject": "...", "body": "..."}})
4. "send_message": Send WhatsApp/SMS message. (location: "whatsapp", target: recipient name, details: {{"message": "..."}})
5. "delete_file": Delete a file/folder. (location: "local_os", target: file name)
6. "system_shutdown": Shutdown or restart PC. (location: "local_os", target: "shutdown" or "restart")
7. "system_cmd": Open Windows app. (location: "local_os", target: "calc.exe" | "notepad.exe" | "osk.exe" | app name)
8. "vision_click": Click a button/element on current screen. (location: "screen", target: exact button/text to click)
9. "type_text": Type text on active window. (location: "screen", target: text to type)
10. "close_tab": Close current browser tab. (location: "browser", target: "current_tab")
11. "close_all_tabs": Close all browser tabs. (location: "browser", target: "all_tabs")
12. "list_files": List files in a folder. (location: "local_os", target: "desktop" | "downloads" | "documents" | "pictures" | "music" | "videos")
13. "find_file": Find a file on PC. (location: "local_os", target: partial file name)
14. "open_file": Open a file. (location: "local_os", target: partial file name)
15. "explain_file": Scan and explain a file. (location: "local_os", target: partial file name)
16. "chat": General conversation or question. (location: "none", target: "")
17. "sleep": Put assistant in standby/sleep mode. (location: "none", target: "")

Detect the spoken language: "si" if Sinhala/Singlish, "en" if pure English.

Return ONLY valid JSON:
{{
  "action_type": "...",
  "location": "...",
  "target": "...",
  "details": {{}},
  "language": "si",
  "new_memory": "Any permanent user info to save (e.g., emails, names, preferences), else empty string"
}}

User Command: "{user_command}"
"""
        try:
            res = self.client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt
            )
            raw = res.text.strip().lstrip("```json").rstrip("```").strip()
            result = json.loads(raw)
            result["nn_prediction"] = nn_intent
            result["nn_confidence"] = round(confidence, 2)
            return result
        except Exception as e:
            # Offline / API Error Fallback to Local Neural Network
            return {
                "action_type": nn_intent,
                "location": "fallback_local",
                "target": user_command,
                "details": {},
                "language": "si",
                "new_memory": "",
                "nn_prediction": nn_intent,
                "nn_confidence": round(confidence, 2),
                "fallback_error": str(e)
            }
