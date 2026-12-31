import json
import pickle
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline

BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "datasets" / "device_bridge_dataset.json"
MODEL_PATH = BASE_DIR / "models" / "device_bridge_nn_model.pkl"
CONFIDENCE_THRESHOLD = 0.45


def load_dataset(path: Path) -> tuple[list[str], list[str]]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    texts: list[str] = []
    labels: list[str] = []
    for intent, samples in data.get("intents", {}).items():
        for sample in samples:
            cleaned = sample.strip()
            if cleaned:
                texts.append(cleaned)
                labels.append(intent)

    if not texts:
        raise ValueError("Dataset has no training samples.")
    return texts, labels


def main() -> None:
    texts, labels = load_dataset(DATASET_PATH)

    pipeline = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5)),
            ),
            (
                "clf",
                MLPClassifier(
                    hidden_layer_sizes=(64, 32),
                    max_iter=500,
                    random_state=42,
                ),
            ),
        ]
    )
    pipeline.fit(texts, labels)

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "pipeline": pipeline,
        "confidence_threshold": CONFIDENCE_THRESHOLD,
        "intents": sorted(set(labels)),
    }
    with MODEL_PATH.open("wb") as f:
        pickle.dump(bundle, f)

    print(f"Trained on {len(texts)} samples -> {MODEL_PATH}")


if __name__ == "__main__":
    main()
