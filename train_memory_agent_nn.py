import json
import pickle
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline


BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "datasets" / "memory_agent_dataset.json"
MODEL_PATH = BASE_DIR / "models" / "memory_agent_nn_model.pkl"


def load_dataset(path: Path) -> tuple[list[str], list[str]]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        rows = json.load(fh)
    texts = [str(item["text"]).strip() for item in rows if str(item.get("text", "")).strip()]
    intents = [str(item["intent"]).strip() for item in rows if str(item.get("text", "")).strip()]
    if len(texts) < 4:
        raise ValueError("Dataset needs at least 4 valid samples.")
    return texts, intents


def train_model() -> None:
    texts, intents = load_dataset(DATASET_PATH)
    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5))),
            (
                "nn",
                MLPClassifier(
                    hidden_layer_sizes=(64, 32),
                    activation="relu",
                    solver="adam",
                    max_iter=800,
                    random_state=42,
                ),
            ),
        ]
    )
    pipeline.fit(texts, intents)

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with MODEL_PATH.open("wb") as fh:
        pickle.dump(pipeline, fh)

    print(f"Saved model: {MODEL_PATH} (samples: {len(texts)})")
    samples = [
        "මතක තියාගන්න හෙට Arduino sensor එක test කරන්න ඕන",
        "ඔය උත්තරේ මතක තියාගන්න",
        "what do you remember",
        "clear long term memory",
    ]
    probs = pipeline.predict_proba(samples)
    classes = list(pipeline.classes_)
    for sample, row_prob in zip(samples, probs):
        best_idx = max(range(len(row_prob)), key=lambda i: row_prob[i])
        print(f"  {sample} -> {classes[best_idx]} ({row_prob[best_idx]:.2f})")


if __name__ == "__main__":
    train_model()
