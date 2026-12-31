from difflib import SequenceMatcher
import re

ENTER_PATTERN = re.compile(
    r"\b(?:only\s+\S+(?:\s+mode)?|standby\s+mode|media\s+standby|ඔන්ලි\s+\S+)\b"
)
EXIT_PATTERN = re.compile(
    r"\b(?:(?:turn\s+)?off\s+(?:the\s+)?only\s+\S+(?:\s+mode)?|only\s+\S+(?:\s+mode)?\s+off|normal\s+mode|stop\s+standby|disable\s+standby|සාමාන්‍ය\s+මෝඩ්|නෝමල්\s+මෝඩ්)\b"
)
SINGLE_EXIT_WORDS = {"off", "stop", "exit", "normal", "quit", "cancel"}
SINHALA_WAKE_STEMS = ("අරයිස්", "එරයිස්", "ඇරයිස්", "අරයස්")

def _clean_text(text: str) -> str:
    lowered = (text or "").strip().lower()
    lowered = lowered.replace("a.r.i.s.e.", "arise").replace("a.r.i.s.e", "arise")
    lowered = re.sub(r"[^\w\s\u0D80-\u0DFF]", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()

def _phonetic_skeleton(token: str) -> str:
    reduced = re.sub(r"[aeiouyh]", "", token)
    reduced = reduced.replace("c", "s").replace("z", "s").replace("x", "s")
    return re.sub(r"(.)\1+", r"\1", reduced)

def _is_wake_token(token: str) -> bool:
    if not token:
        return False
    if any(stem in token for stem in SINHALA_WAKE_STEMS):
        return True
    if not token.isascii() or len(token) < 2 or len(token) > 8:
        return False
    if _phonetic_skeleton(token) == "rs":
        return True
    if len(token) >= 4 and SequenceMatcher(None, token, "arise").ratio() >= 0.78:
        return True
    return False

def _is_exit(cleaned: str, tokens: list[str]) -> bool:
    if cleaned in SINGLE_EXIT_WORDS:
        return True
    if EXIT_PATTERN.search(cleaned):
        return True
    if len(tokens) == 2 and _is_wake_token(tokens[0]) and tokens[1] in SINGLE_EXIT_WORDS:
        return True
    return False

def _result(action: str, media_standby: bool, command_text: str, raw: str) -> dict:
    print(f"[STANDBY] '{raw}' -> action={action} standby={media_standby}")
    return {
        "action": action,
        "media_standby": media_standby,
        "command_text": command_text,
    }

def evaluate_standby_turn(transcript: str, current_standby: bool) -> dict:
    raw = (transcript or "").strip()
    cleaned = _clean_text(raw)
    if not cleaned:
        return {
            "action": "ignore",
            "media_standby": bool(current_standby),
            "command_text": "",
        }

    tokens = cleaned.split(" ")

    if current_standby and _is_exit(cleaned, tokens):
        return _result("exit_standby", False, "", raw)

    if not current_standby:
        if ENTER_PATTERN.search(cleaned) and not EXIT_PATTERN.search(cleaned):
            return _result("enter_standby", True, "", raw)
        return _result("pass_command", False, raw, raw)

    if not _is_wake_token(tokens[0]):
        return _result("ignore", True, "", raw)

    remaining = " ".join(tokens[1:]).strip()
    if len(remaining) >= 2:
        return _result("wake_with_command", True, remaining, raw)

    return _result("wake_only", True, "", raw)
