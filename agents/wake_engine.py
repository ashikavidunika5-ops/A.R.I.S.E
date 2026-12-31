from collections import deque
from pathlib import Path
import pickle
import threading
import time

import numpy as np
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from train_wake_audio_nn import (
    DURATION_SEC,
    MODEL_PATH,
    SAMPLE_RATE,
    extract_mfcc_features,
)

ADAPT_CACHE_PATH = MODEL_PATH.parent / "wake_adapt_cache.pkl"
WAKE_THRESHOLD = 0.65
CONVERSATION_WINDOW_SEC = 10.0
MAX_ADAPT_SAMPLES = 80
RETRAIN_EVERY = 5


class WakeConversationEngine:
    def __init__(
        self,
        model_path: Path = MODEL_PATH,
        adapt_cache_path: Path = ADAPT_CACHE_PATH,
        wake_threshold: float = WAKE_THRESHOLD,
        conversation_window_sec: float = CONVERSATION_WINDOW_SEC,
    ) -> None:
        self.model_path = Path(model_path)
        self.adapt_cache_path = Path(adapt_cache_path)
        self.wake_threshold = float(wake_threshold)
        self.conversation_window_sec = float(conversation_window_sec)
        self.target_samples = int(round(SAMPLE_RATE * DURATION_SEC))

        self._lock = threading.Lock()
        self._pipeline = None
        self._last_active_ts = 0.0
        self._pending_clip = None
        self._pending_ts = 0.0
        self._new_samples_since_fit = 0
        self._pos_cache: deque[np.ndarray] = deque(maxlen=MAX_ADAPT_SAMPLES)
        self._neg_cache: deque[np.ndarray] = deque(maxlen=MAX_ADAPT_SAMPLES)

        self._load_model()
        self._load_adapt_cache()

    def _load_model(self) -> None:
        if not self.model_path.exists():
            return
        try:
            with open(self.model_path, "rb") as model_file:
                bundle = pickle.load(model_file)
            if isinstance(bundle, dict) and "pipeline" in bundle:
                self._pipeline = bundle["pipeline"]
        except Exception:
            self._pipeline = None

    def _load_adapt_cache(self) -> None:
        if not self.adapt_cache_path.exists():
            return
        try:
            with open(self.adapt_cache_path, "rb") as cache_file:
                data = pickle.load(cache_file)
            for feat in data.get("pos", []):
                self._pos_cache.append(np.asarray(feat, dtype=np.float32))
            for feat in data.get("neg", []):
                self._neg_cache.append(np.asarray(feat, dtype=np.float32))
        except Exception:
            return

    def _save_adapt_cache(self) -> None:
        self.adapt_cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "pos": list(self._pos_cache),
            "neg": list(self._neg_cache),
        }
        with open(self.adapt_cache_path, "wb") as cache_file:
            pickle.dump(payload, cache_file)

    def _normalize_clip(self, clip: np.ndarray) -> np.ndarray:
        arr = np.asarray(clip, dtype=np.float32).reshape(-1)
        if arr.size < self.target_samples:
            arr = np.pad(arr, (0, self.target_samples - arr.size), mode="constant")
        elif arr.size > self.target_samples:
            arr = arr[-self.target_samples:]
        return np.clip(arr, -1.0, 1.0)

    def in_conversation_window(self, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        if self._last_active_ts <= 0.0:
            return False
        return (ts - self._last_active_ts) <= self.conversation_window_sec

    def touch_conversation(self, now: float | None = None) -> None:
        self._last_active_ts = time.monotonic() if now is None else now

    def end_conversation(self) -> None:
        self._last_active_ts = 0.0

    def score_clip(self, clip: np.ndarray) -> float:
        norm = self._normalize_clip(clip)
        features = extract_mfcc_features(norm).reshape(1, -1)
        with self._lock:
            if self._pipeline is None:
                return 0.0
            try:
                probs = self._pipeline.predict_proba(features)[0]
                return float(probs[1]) if len(probs) > 1 else 0.0
            except Exception:
                return 0.0

    def check_audio(self, clip: np.ndarray) -> dict:
        now = time.monotonic()
        if self.in_conversation_window(now):
            return {
                "awake": True,
                "reason": "conversation_continuation",
                "score": 1.0,
            }

        score = self.score_clip(clip)
        if score >= self.wake_threshold:
            self._pending_clip = self._normalize_clip(clip)
            self._pending_ts = now
            self.touch_conversation(now)
            return {
                "awake": True,
                "reason": "wake_audio_model",
                "score": round(score, 4),
            }

        return {
            "awake": False,
            "reason": "below_threshold",
            "score": round(score, 4),
        }

    def confirm_wake_command(self, succeeded: bool = True) -> bool:
        if self._pending_clip is None:
            return False
        clip = self._pending_clip
        self._pending_clip = None
        if (time.monotonic() - self._pending_ts) > 15.0:
            return False

        feat = extract_mfcc_features(clip)
        if succeeded:
            self._pos_cache.append(feat)
            self.touch_conversation()
        else:
            self._neg_cache.append(feat)

        self._new_samples_since_fit += 1
        self._save_adapt_cache()

        if self._new_samples_since_fit >= RETRAIN_EVERY:
            self._new_samples_since_fit = 0
            worker = threading.Thread(target=self._silent_refit, daemon=True)
            worker.start()
            return True
        return False

    def _silent_refit(self) -> None:
        with self._lock:
            if len(self._pos_cache) < 3 or len(self._neg_cache) < 3:
                return
            X_pos = np.vstack(list(self._pos_cache))
            X_neg = np.vstack(list(self._neg_cache))
            X = np.vstack([X_pos, X_neg])
            y = np.concatenate(
                [
                    np.ones(len(X_pos), dtype=np.int64),
                    np.zeros(len(X_neg), dtype=np.int64),
                ]
            )
            updated = Pipeline(
                [
                    ("scaler", StandardScaler()),
                    (
                        "mlp",
                        MLPClassifier(
                            hidden_layer_sizes=(64, 32),
                            activation="relu",
                            max_iter=400,
                            early_stopping=False,
                            random_state=42,
                        ),
                    ),
                ]
            )
            try:
                updated.fit(X, y)
                self._pipeline = updated
                bundle = {
                    "pipeline": updated,
                    "sample_rate": SAMPLE_RATE,
                    "duration_sec": DURATION_SEC,
                    "feature_dim": int(X.shape[1]),
                    "pos_count": int(len(X_pos)),
                    "neg_count": int(len(X_neg)),
                }
                with open(self.model_path, "wb") as model_file:
                    pickle.dump(bundle, model_file)
            except Exception:
                return


if __name__ == "__main__":
    engine = WakeConversationEngine()
    silence = np.zeros(engine.target_samples, dtype=np.float32)
    print("Engine status:", engine.check_audio(silence))
