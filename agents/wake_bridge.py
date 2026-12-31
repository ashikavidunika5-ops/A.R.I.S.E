import numpy as np
import sounddevice as sd

from agents.wake_engine import WakeConversationEngine
from train_wake_audio_nn import DURATION_SEC, SAMPLE_RATE

_WAKE_ENGINE = WakeConversationEngine()

def listen_wake_window(duration_sec: float = DURATION_SEC, sample_rate: int = SAMPLE_RATE) -> dict:
    if _WAKE_ENGINE._pipeline is None:
        return {
            "awake": True,
            "reason": "base_model_pending_fallback",
            "score": 1.0,
        }

    if _WAKE_ENGINE.in_conversation_window():
        return {
            "awake": True,
            "reason": "conversation_continuation",
            "score": 1.0,
        }

    num_samples = int(round(duration_sec * sample_rate))
    audio = sd.rec(
        num_samples,
        samplerate=sample_rate,
        channels=1,
        dtype="float32",
    )
    sd.wait()
    clip = np.clip(audio.reshape(-1), -1.0, 1.0)
    result = _WAKE_ENGINE.check_audio(clip)
    peak = float(np.max(np.abs(clip))) if clip.size else 0.0
    if peak < 0.08:
        result["awake"] = False
        result["reason"] = "below_peak_gate"

    if peak >= 0.02 or result.get("awake"):
        print(
            f"[WAKE CHECK] awake={result.get('awake')} "
            f"score={result.get('score')} reason={result.get('reason')} peak={peak:.3f}"
        )
    return result


def mark_command_outcome(succeeded: bool = True) -> bool:
    return _WAKE_ENGINE.confirm_wake_command(succeeded=succeeded)

def keep_conversation_alive() -> None:
    _WAKE_ENGINE.touch_conversation()

def reset_conversation_window() -> None:
    _WAKE_ENGINE.end_conversation()

if __name__ == "__main__":
    print("Bridge check:", listen_wake_window())
