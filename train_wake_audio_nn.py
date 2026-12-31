from pathlib import Path
import pickle
import wave

import numpy as np
from scipy.fftpack import dct
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

BASE_DIR = Path(__file__).resolve().parent
POS_DIR = BASE_DIR / "datasets" / "wake_audio" / "positive"
NEG_DIR = BASE_DIR / "datasets" / "wake_audio" / "negative"
MODEL_PATH = BASE_DIR / "models" / "wake_audio_mlp.pkl"

SAMPLE_RATE = 16000
DURATION_SEC = 1.2
TARGET_SAMPLES = int(round(SAMPLE_RATE * DURATION_SEC))
FRAME_LEN = 400
FRAME_STEP = 160
N_FFT = 512
N_MELS = 26
N_MFCC = 13


def load_wav_mono(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sampwidth = wav_file.getsampwidth()
        rate = wav_file.getframerate()
        raw = wav_file.readframes(wav_file.getnframes())

    if sampwidth == 2:
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        audio = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0

    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)

    if rate != SAMPLE_RATE and audio.size > 1:
        old_idx = np.linspace(0.0, 1.0, num=audio.size, endpoint=False)
        new_len = max(1, int(round(audio.size * (SAMPLE_RATE / float(rate)))))
        new_idx = np.linspace(0.0, 1.0, num=new_len, endpoint=False)
        audio = np.interp(new_idx, old_idx, audio).astype(np.float32)

    if audio.size < TARGET_SAMPLES:
        audio = np.pad(audio, (0, TARGET_SAMPLES - audio.size), mode="constant")
    elif audio.size > TARGET_SAMPLES:
        audio = audio[:TARGET_SAMPLES]

    return np.clip(audio, -1.0, 1.0)


def build_mel_filterbank(sample_rate: int = SAMPLE_RATE, n_fft: int = N_FFT, n_mels: int = N_MELS) -> np.ndarray:
    low_mel = 0.0
    high_mel = 2595.0 * np.log10(1.0 + (sample_rate / 2.0) / 700.0)
    mel_points = np.linspace(low_mel, high_mel, n_mels + 2)
    hz_points = 700.0 * (10.0 ** (mel_points / 2595.0) - 1.0)
    bins = np.floor((n_fft + 1) * hz_points / sample_rate).astype(int)

    fbank = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for m in range(1, n_mels + 1):
        left = int(bins[m - 1])
        center = int(bins[m])
        right = int(bins[m + 1])
        if center > left:
            for k in range(left, center):
                if 0 <= k < fbank.shape[1]:
                    fbank[m - 1, k] = (k - left) / float(center - left)
        if right > center:
            for k in range(center, right):
                if 0 <= k < fbank.shape[1]:
                    fbank[m - 1, k] = (right - k) / float(right - center)
    return fbank


MEL_FBANK = build_mel_filterbank()


def extract_mfcc_features(samples: np.ndarray) -> np.ndarray:
    if samples.size < TARGET_SAMPLES:
        samples = np.pad(samples, (0, TARGET_SAMPLES - samples.size), mode="constant")
    elif samples.size > TARGET_SAMPLES:
        samples = samples[:TARGET_SAMPLES]

    emphasized = np.append(samples[0], samples[1:] - 0.97 * samples[:-1]).astype(np.float32)
    num_frames = 1 + (emphasized.size - FRAME_LEN) // FRAME_STEP
    indices = (
        np.tile(np.arange(0, FRAME_LEN), (num_frames, 1))
        + np.tile(np.arange(0, num_frames * FRAME_STEP, FRAME_STEP), (FRAME_LEN, 1)).T
    )
    frames = emphasized[indices] * np.hamming(FRAME_LEN).astype(np.float32)

    mag_spec = np.abs(np.fft.rfft(frames, n=N_FFT))
    pow_spec = (1.0 / float(N_FFT)) * (mag_spec ** 2)
    mel_energy = np.dot(pow_spec, MEL_FBANK.T)
    mel_energy = np.where(mel_energy <= 1e-10, 1e-10, mel_energy)
    log_mel = np.log(mel_energy)

    mfcc = dct(log_mel, type=2, axis=1, norm="ortho")[:, :N_MFCC]
    thirds = np.array_split(mfcc, 3, axis=0)
    pooled = [np.concatenate([part.mean(axis=0), part.std(axis=0)]) for part in thirds]
    return np.concatenate(pooled).astype(np.float32)


def collect_dataset() -> tuple[np.ndarray, np.ndarray]:
    features = []
    labels = []

    for wav_path in sorted(POS_DIR.glob("*.wav")):
        features.append(extract_mfcc_features(load_wav_mono(wav_path)))
        labels.append(1)

    for wav_path in sorted(NEG_DIR.glob("*.wav")):
        features.append(extract_mfcc_features(load_wav_mono(wav_path)))
        labels.append(0)

    if not features:
        return np.empty((0, N_MFCC * 6), dtype=np.float32), np.empty((0,), dtype=np.int64)

    return np.vstack(features), np.array(labels, dtype=np.int64)


def main() -> None:
    X, y = collect_dataset()
    pos_count = int(np.sum(y == 1))
    neg_count = int(np.sum(y == 0))
    print(f"Loaded clips -> positive: {pos_count}, negative: {neg_count}")

    if pos_count < 3 or neg_count < 3:
        print("Need at least 3 positive and 3 negative .wav clips first.")
        return

    pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            (
                "mlp",
                MLPClassifier(
                    hidden_layer_sizes=(64, 32),
                    activation="relu",
                    max_iter=500,
                    early_stopping=False,
                    random_state=42,
                ),
            ),
        ]
    )

    if len(y) >= 12:
        X_train, X_test, y_train, y_test = train_test_split(
            X,
            y,
            test_size=0.2,
            random_state=42,
            stratify=y,
        )
        pipeline.fit(X_train, y_train)
        preds = pipeline.predict(X_test)
        acc = accuracy_score(y_test, preds)
        print(f"Validation accuracy: {acc * 100.0:.1f}%")

    pipeline.fit(X, y)

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "pipeline": pipeline,
        "sample_rate": SAMPLE_RATE,
        "duration_sec": DURATION_SEC,
        "n_mfcc": N_MFCC,
        "n_mels": N_MELS,
        "n_fft": N_FFT,
        "frame_len": FRAME_LEN,
        "frame_step": FRAME_STEP,
        "feature_dim": int(X.shape[1]),
        "pos_count": pos_count,
        "neg_count": neg_count,
    }
    with open(MODEL_PATH, "wb") as model_file:
        pickle.dump(bundle, model_file)

    print(f"Saved bundled wake model to: {MODEL_PATH}")


if __name__ == "__main__":
    main()
