from collections import deque
from datetime import datetime
import json
import pickle
from pathlib import Path
import re


BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "models" / "memory_agent_nn_model.pkl"
MEMORY_PATH = BASE_DIR / "datasets" / "long_term_memory.json"

MAX_WINDOW_TURNS = 6
MAX_NOTE_CHARS = 400
MAX_SAVED_NOTES = 150
CONFIDENCE_THRESHOLD = 0.75

_SECRET_RE = re.compile(
    r"(?<!\w)(password|passwd|pin|otp|api[\s_-]?key|secret[\s_-]?key|cvv|card\s+number)(?!\w)",
    flags=re.IGNORECASE,
)

_TRIGGER_PREFIXES = (
    "මේක මතක තියාගන්න",
    "ඕක මතක තියාගන්න",
    "ඔය උත්තරේ මතක තියාගන්න",
    "මතක තියාගන්න",
    "save this note",
    "keep in mind",
    "note that",
    "remember that",
    "remember to",
    "remember",
)

_TRIGGER_SUFFIXES = (
    "මතක තියාගන්න",
    "මතකයේ තියාගන්න",
    "save කරගන්න",
    "in memory",
)


class MemoryAgent:
    def __init__(self, model_path: Path = MODEL_PATH, memory_path: Path = MEMORY_PATH) -> None:
        self.model_path = Path(model_path)
        self.memory_path = Path(memory_path)
        self.recent_turns: deque[dict[str, str]] = deque(maxlen=MAX_WINDOW_TURNS)
        self._pipeline = self._load_model()

    def _load_model(self):
        if not self.model_path.exists():
            return None
        try:
            with self.model_path.open("rb") as fh:
                return pickle.load(fh)
        except Exception:
            return None

    def _load_notes(self) -> list[dict[str, str]]:
        if not self.memory_path.exists():
            return []
        try:
            with self.memory_path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save_notes(self, notes: list[dict[str, str]]) -> None:
        self.memory_path.parent.mkdir(parents=True, exist_ok=True)
        trimmed = notes[-MAX_SAVED_NOTES:]
        with self.memory_path.open("w", encoding="utf-8") as fh:
            json.dump(trimmed, fh, ensure_ascii=False, indent=2)

    def record_turn(self, user_text: str, assistant_reply: str) -> None:
        u_text = str(user_text or "").strip()
        a_text = str(assistant_reply or "").strip()
        if u_text or a_text:
            self.recent_turns.append({"user": u_text, "assistant": a_text})

    def classify_intent(self, text: str) -> tuple[str, float]:
        cleaned = str(text or "").strip()
        if not cleaned or self._pipeline is None:
            return "none", 0.0
        low = cleaned.lower()
        memory_hints = (
            "මතක",
            "අමතක",
            "මකන්න",
            "remember",
            "save",
            "note",
            "keep in mind",
            "recall",
            "memory",
            "forget",
        )
        if not any(hint in low for hint in memory_hints):
            return "none", 0.0
        probs = self._pipeline.predict_proba([cleaned])[0]
        classes = list(self._pipeline.classes_)
        best_idx = max(range(len(probs)), key=lambda i: probs[i])
        return str(classes[best_idx]), float(probs[best_idx])


    def _strip_triggers(self, text: str) -> str:
        out = str(text or "").strip(" ,.:;-")
        changed = True
        while changed and out:
            changed = False
            low = out.lower()
            for prefix in _TRIGGER_PREFIXES:
                if low.startswith(prefix.lower()):
                    out = out[len(prefix):].strip(" ,.:;-")
                    changed = True
                    break
            low = out.lower()
            for suffix in _TRIGGER_SUFFIXES:
                if low.endswith(suffix.lower()):
                    out = out[: len(out) - len(suffix)].strip(" ,.:;-")
                    changed = True
                    break
        return out

    def _is_sensitive(self, text: str) -> bool:
        return bool(_SECRET_RE.search(str(text or "")))

    def _to_ascii_safe(self, text: str) -> str:
        return str(text or "").encode("ascii", errors="ignore").decode("ascii").strip()

    def _append_note(self, content: str, lang: str, source: str) -> dict[str, str]:
        clipped = str(content or "").strip()[:MAX_NOTE_CHARS]
        notes = self._load_notes()
        for existing in notes:
            if existing.get("text", "").strip().lower() == clipped.lower():
                existing["saved_at"] = datetime.now().isoformat(timespec="seconds")
                self._save_notes(notes)
                return existing
        entry = {
            "text": clipped,
            "language": "si" if lang == "si" else "en",
            "source": source,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        }
        notes.append(entry)
        self._save_notes(notes)
        return entry

    def _find_matching_notes(self, query: str) -> list[dict[str, str]]:
        notes = self._load_notes()
        if not notes:
            return []
        stop_words = {
            "what", "do", "you", "remember", "show", "my", "saved", "long", "term",
            "notes", "tell", "me", "did", "i", "ask", "to", "from", "memory",
            "මොනවද", "ඔයාට", "මතක", "මතකද", "කියන්න", "සටහන්", "පෙන්නන්න",
        }
        q_tokens = [
            tok for tok in re.findall(r"[\w\u0D80-\u0DFF]+", query.lower())
            if len(tok) >= 2 and tok not in stop_words
        ]
        if not q_tokens:
            return list(reversed(notes[-3:]))
        scored: list[tuple[int, int, dict[str, str]]] = []
        for idx, item in enumerate(notes):
            hay = str(item.get("text", "")).lower()
            hits = sum(1 for tok in q_tokens if tok in hay)
            if hits > 0:
                scored.append((hits, idx, item))
        if not scored:
            return list(reversed(notes[-3:]))
        scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
        return [row[2] for row in scored[:3]]

    def handle(self, user_command: str, lang: str = "en") -> dict[str, object]:
        use_si = lang == "si"
        intent, conf = self.classify_intent(user_command)
        if conf < CONFIDENCE_THRESHOLD or intent == "none":
            return {"handled": False, "intent": intent, "confidence": conf}

        if intent == "save_note":
            note_text = self._strip_triggers(user_command)
            if not note_text and self.recent_turns:
                note_text = self.recent_turns[-1].get("user", "")
            if not note_text:
                reply = (
                    "සමාවෙන්න සර්, මතක තියාගන්න ඕන විස්තරේ පැහැදිලිව කියන්න."
                    if use_si
                    else "Sorry, Sir. Please tell me the detail you want me to remember."
                )
                return {"handled": True, "intent": intent, "reply": reply, "language": "si" if use_si else "en"}
            if self._is_sensitive(note_text):
                reply = (
                    "සමාවෙන්න සර්, password හෝ OTP වගේ රහස්‍ය දත්ත මම save කරන්නේ නෑ."
                    if use_si
                    else "Sorry, Sir. I do not save passwords, PINs, or API keys."
                )
                return {"handled": True, "intent": intent, "reply": reply, "language": "si" if use_si else "en"}
            self._append_note(note_text, "si" if use_si else "en", "user_note")
            reply = (
                "හරි සර්, මම ඒක මතක තියාගත්තා."
                if use_si
                else "Noted, Sir. I have saved that to long-term memory."
            )
            return {"handled": True, "intent": intent, "reply": reply, "language": "si" if use_si else "en"}

        if intent == "save_last_reply":
            low = str(user_command or "").lower()
            wants_reply = any(k in low for k in ("උත්තර", "answer", "reply", "response", "said"))
            target = ""
            source = "last_turn"
            if self.recent_turns:
                last = self.recent_turns[-1]
                if wants_reply and last.get("assistant"):
                    target = last["assistant"]
                    source = "assistant_reply"
                else:
                    target = last.get("user") or last.get("assistant") or ""
                    source = "user_turn" if last.get("user") else "assistant_reply"
            if not target:
                reply = (
                    "සමාවෙන්න සර්, save කරන්න කලින් කතාවක් තාම නෑ."
                    if use_si
                    else "Sorry, Sir. There is no previous message to save yet."
                )
                return {"handled": True, "intent": intent, "reply": reply, "language": "si" if use_si else "en"}
            if self._is_sensitive(target):
                reply = (
                    "සමාවෙන්න සර්, password හෝ OTP වගේ රහස්‍ය දත්ත මම save කරන්නේ නෑ."
                    if use_si
                    else "Sorry, Sir. I do not save passwords, PINs, or API keys."
                )
                return {"handled": True, "intent": intent, "reply": reply, "language": "si" if use_si else "en"}
            self._append_note(target, "si" if use_si else "en", source)
            reply = (
                "හරි සර්, ඒ උත්තරේ මම මතක තියාගත්තා."
                if use_si and source == "assistant_reply"
                else "හරි සර්, මම ඒක මතක තියාගත්තා."
                if use_si
                else "Noted, Sir. I have saved that reply."
                if source == "assistant_reply"
                else "Noted, Sir. I have saved that to long-term memory."
            )
            return {"handled": True, "intent": intent, "reply": reply, "language": "si" if use_si else "en"}

        if intent == "recall_memory":
            matches = self._find_matching_notes(user_command)
            if not matches:
                reply = (
                    "සමාවෙන්න සර්, ඒ ගැන තාම මතකයේ සටහනක් නෑ."
                    if use_si
                    else "Sorry, Sir. I do not have any saved note on that yet."
                )
                return {"handled": True, "intent": intent, "reply": reply, "language": "si" if use_si else "en"}
            if use_si:
                joined = "; ".join(item.get("text", "") for item in matches)
                reply = f"ඔව් සර්, මට මතක විදිහට: {joined}"
                return {"handled": True, "intent": intent, "reply": reply, "language": "si"}
            ascii_items = [self._to_ascii_safe(item.get("text", "")) for item in matches]
            ascii_items = [x for x in ascii_items if x]
            if not ascii_items:
                reply = "Yes, Sir. I have saved notes, stored in Sinhala text."
            else:
                reply = "Yes, Sir. Here is what I remember: " + "; ".join(ascii_items)
            return {"handled": True, "intent": intent, "reply": reply, "language": "en"}

        if intent == "clear_memory":
            self._save_notes([])
            reply = (
                "හරි සර්, දිගුකාලීන මතකයේ සටහන් සේරම මැකුවා."
                if use_si
                else "Done, Sir. I have cleared all saved long-term notes."
            )
            return {"handled": True, "intent": intent, "reply": reply, "language": "si" if use_si else "en"}

        return {"handled": False, "intent": intent, "confidence": conf}
