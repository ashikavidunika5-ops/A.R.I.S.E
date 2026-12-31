from datetime import datetime
from pathlib import Path
import time
import wave

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
DURATION_SEC = 1.2
CHANNELS = 1
BASE_DIR = Path(__file__).resolve().parent / "datasets" / "wake_audio"
POS_DIR = BASE_DIR / "positive"
NEG_DIR = BASE_DIR / "negative"


def ensure_dirs() -> None:
    POS_DIR.mkdir(parents=True, exist_ok=True)
    NEG_DIR.mkdir(parents=True, exist_ok=True)


def record_clip(duration_sec: float = DURATION_SEC, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    num_samples = int(round(duration_sec * sample_rate))
    audio = sd.rec(
        num_samples,
        samplerate=sample_rate,
        channels=CHANNELS,
        dtype="float32",
    )
    sd.wait()
    return np.clip(audio.reshape(-1), -1.0, 1.0)


def save_wav(path: Path, samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> None:
    pcm16 = (samples * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(CHANNELS)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm16.tobytes())


def record_batch(label: str, target_dir: Path, count: int) -> None:
    existing = len(list(target_dir.glob("*.wav")))
    print(f"\n[{label}] Target folder: {target_dir} (existing: {existing})")
    for idx in range(1, count + 1):
        input(f"  ({idx}/{count}) Press Enter and speak/capture 1.2s...")
        time.sleep(0.15)
        print("  Recording...")
        clip = record_clip()
        peak = float(np.max(np.abs(clip))) if clip.size else 0.0
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        out_path = target_dir / f"{label}_{stamp}.wav"
        save_wav(out_path, clip)
        print(f"  Saved: {out_path.name} (peak={peak:.3f})")


def main() -> None:
    ensure_dirs()
    print("=== A.R.I.S.E. v7.0 Wake Audio Collector (1.2s, 16kHz mono) ===")
    print("1 - Record positive samples (wake word)")
    print("2 - Record negative samples (normal speech / room noise)")
    choice = input("Select mode (1 or 2): ").strip()

    if choice == "1":
        label = "positive"
        target_dir = POS_DIR
        default_count = 20
    elif choice == "2":
        label = "negative"
        target_dir = NEG_DIR
        default_count = 20
    else:
        print("Invalid choice. Exiting.")
        return

    raw_count = input(f"How many clips to record? [default {default_count}]: ").strip()
    try:
        count = int(raw_count) if raw_count else default_count
    except ValueError:
        print("Invalid number. Exiting.")
        return

    if count <= 0:
        print("Count must be greater than 0.")
        return

    record_batch(label, target_dir, count)
    print("\nDone.")


if __name__ == "__main__":
    main()
