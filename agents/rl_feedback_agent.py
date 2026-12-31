from datetime import datetime
import json
import pickle
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "models" / "rl_feedback_nn_model.pkl"
FEEDBACK_PATH = BASE_DIR / "datasets" / "rl_feedback.json"

CONFIDENCE_THRESHOLD = 0.75
LEARNING_RATE = 0.35
PROTECTED_ACTIONS = {
    "request_authorization",
    "manage_device_permission",
    "print_selected",
    "copy_to_usb",
    "send_serial_data",
}

CORRECTION_PHRASES = (
    "no no",
    "no, no",
    "no not",
    "no, not",
    "not google",
    "i say",
    "i said",
    "instead",
    "wrong action",
    "don't open",
    "do not open",
)


class RLFeedbackAgent:
    def __init__(
        self,
        model_path: Path = MODEL_PATH,
        feedback_path: Path = FEEDBACK_PATH,
    ) -> None:
        self.model_path = Path(model_path)
        self.feedback_path = Path(feedback_path)
        self._pipeline = self._load_model()
        self._last_context = "general"
        self._last_action = "chat"
        print(
            f"[RL Feedback] Online | nn_model={'loaded' if self._pipeline else 'fallback'} "
            f"| file={self.feedback_path.name}"
        )

    def _load_model(self):
        if not self.model_path.exists():
            return None
        try:
            with self.model_path.open("rb") as fh:
                return pickle.load(fh)
        except Exception:
            return None

    def load_scores(self) -> dict[str, dict[str, object]]:
        if not self.feedback_path.exists():
            return {}
        try:
            with self.feedback_path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_scores(self, scores: dict[str, dict[str, object]]) -> None:
        self.feedback_path.parent.mkdir(parents=True, exist_ok=True)
        with self.feedback_path.open("w", encoding="utf-8") as fh:
            json.dump(scores, fh, ensure_ascii=False, indent=2)

    @staticmethod
    def _normalize_context(context: str) -> str:
        ctx = " ".join(str(context or "general").lower().split())[:80]
        ctx = re.sub(r"[^a-z0-9\s_.-]", " ", ctx)
        ctx = " ".join(ctx.split())
        if ctx.startswith("open ") and "http" not in ctx and ".com" not in ctx:
            return "open <item>"
        return ctx or "general"

    def _make_key(self, context: str, action: str) -> str:
        ctx = self._normalize_context(context)
        act = str(action or "chat").strip().lower()
        return f"{ctx}::{act}"

    def _make_exact_key(self, context: str, action: str) -> str:
        ctx = " ".join(str(context or "general").lower().split())[:80]
        act = str(action or "chat").strip().lower()
        return f"{ctx}::{act}"

    def record_outcome(self, context: str, action: str) -> None:
        act = str(action or "").strip().lower()
        if not act or act in PROTECTED_ACTIONS or act in {"standby", "wake", "rl_feedback"}:
            return
        self._last_context = str(context or "general").strip()
        self._last_action = act
        print(
            f"[RL Feedback] Tracked | pattern='{self._normalize_context(self._last_context)}' "
            f"| action='{act}'"
        )

    def _is_correction(self, text: str) -> bool:
        low = " ".join(str(text or "").lower().split())
        return any(phrase in low for phrase in CORRECTION_PHRASES)

    def classify_intent(self, text: str) -> tuple[str, float]:
        cleaned = str(text or "").strip()
        if not cleaned:
            return "none", 0.0

        low = cleaned.lower()

        # Correction වාක්‍යවල "open" තිබුණත් මඟහැරෙන්නේ නැතිව මුලින්ම අල්ලනවා
        if self._is_correction(low):
            return "negative_reward", 0.95

        command_words = ("open", "close", "play", "download", "install", "mode", "mod", "find")
        if any(w in low.split() for w in command_words):
            return "none", 0.0

        feedback_hints = (
            "good",
            "nice",
            "great",
            "wrong",
            "bad",
            "no",
            "reset",
            "feedback",
            "හොඳයි",
            "වැරදියි",
            "එපා",
        )
        if not any(h in low for h in feedback_hints):
            return "none", 0.0

        if self._pipeline is None:
            return "none", 0.0

        probs = self._pipeline.predict_proba([cleaned])[0]
        classes = list(self._pipeline.classes_)
        best_idx = max(range(len(probs)), key=lambda i: probs[i])
        return str(classes[best_idx]), float(probs[best_idx])

    def _update_entry(
        self,
        scores: dict[str, dict[str, object]],
        key: str,
        context_label: str,
        delta: float,
    ) -> float:
        entry = scores.get(
            key,
            {
                "context": context_label,
                "action": self._last_action,
                "score": 0.0,
                "positive": 0,
                "negative": 0,
                "updated_at": "",
            },
        )
        old_score = float(entry.get("score", 0.0))
        new_score = round(old_score + LEARNING_RATE * (delta - old_score), 3)
        entry["score"] = new_score
        if delta > 0:
            entry["positive"] = int(entry.get("positive", 0)) + 1
        else:
            entry["negative"] = int(entry.get("negative", 0)) + 1
        entry["updated_at"] = datetime.now().isoformat(timespec="seconds")
        scores[key] = entry
        return new_score

    def rank_actions(self, context: str, candidates: list[str]) -> list[str]:
        if not candidates:
            return []
        scores = self.load_scores()

        def score_of(action_name: str) -> float:
            if action_name in PROTECTED_ACTIONS:
                return 0.0
            exact = scores.get(self._make_exact_key(context, action_name), {})
            pattern = scores.get(self._make_key(context, action_name), {})
            return float(exact.get("score", 0.0)) + float(pattern.get("score", 0.0))

        ranked = sorted(candidates, key=score_of, reverse=True)
        if ranked[0] != candidates[0]:
            print(
                f"[RL Feedback] Re-ranked for '{self._normalize_context(context)}': "
                f"{candidates} -> {ranked}"
            )
        return ranked

    def handle(self, user_command: str, lang: str = "en") -> dict[str, object]:
        use_si = lang == "si"
        intent, conf = self.classify_intent(user_command)
        if conf < CONFIDENCE_THRESHOLD or intent == "none":
            return {"handled": False, "intent": intent, "confidence": conf}

        if intent == "reset_feedback":
            self._save_scores({})
            print("[RL Feedback] Reset all feedback scores.")
            reply = (
                "හරි, පරණ feedback ලකුණු ඔක්කොම reset කළා."
                if use_si
                else "Done. I have reset all feedback scores."
            )
            return {
                "handled": True,
                "intent": intent,
                "reply": reply,
                "language": "si" if use_si else "en",
            }

        if intent in ("positive_reward", "negative_reward"):
            delta = 1.0 if intent == "positive_reward" else -1.0
            scores = self.load_scores()

            pattern_key = self._make_key(self._last_context, self._last_action)
            exact_key = self._make_exact_key(self._last_context, self._last_action)

            pattern_q = self._update_entry(
                scores,
                pattern_key,
                self._normalize_context(self._last_context),
                delta,
            )
            if exact_key != pattern_key:
                self._update_entry(
                    scores,
                    exact_key,
                    self._last_context[:80],
                    delta,
                )

            self._save_scores(scores)
            print(
                f"[RL Feedback] Updated | intent={intent} | key='{pattern_key}' "
                f"| score={pattern_q:+.3f}"
            )

            # "no not i say open <file>" වගේ වාක්‍යවලදී Action Agent එකටත් කමාන්ඩ් එක යවන්න
            # handled=False තියනවා; නිකන් "no no" / "wrong" විතරක් නම් handled=True.
            is_compound_correction = self._is_correction(user_command) and any(
                w in user_command.lower().split()
                for w in ("open", "find", "close", "play")
            )
            reply = (
                "හරි, ඒ වැරැද්ද සටහන් කරගත්තා. ඊළඟ පාර හදලා කරන්නම්."
                if use_si
                else "Noted. I have updated my feedback score."
            )
            return {
                "handled": not is_compound_correction,
                "intent": intent,
                "reply": reply,
                "language": "si" if use_si else "en",
            }

        return {"handled": False, "intent": intent, "confidence": conf}
