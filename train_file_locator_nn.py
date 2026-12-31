import json
from pathlib import Path
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline

BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "datasets" / "file_locator_dataset.json"
MODEL_PATH = BASE_DIR / "models" / "file_locator_nn_model.pkl"

SAMPLES = [
    # check_existence
    ("desktop එකේ මේ file එක තියෙනවද", "check_existence"),
    ("this pc එකේ මේ file එක තියෙනවද", "check_existence"),
    ("windows ෆෝල්ඩරයේ මේ file එක තියෙනවද", "check_existence"),
    ("downloads වල මේ සින්දුව තියනවද", "check_existence"),
    ("documents වල මේ pdf එක තියෙනවද", "check_existence"),
    ("is this file on my desktop", "check_existence"),
    ("do i have this file on this pc", "check_existence"),
    ("check if this file exists in windows", "check_existence"),
    ("is there a file named report in downloads", "check_existence"),
    # find_location
    ("මේ නම තියෙන file එක කොහෙද තියෙන්නේ", "find_location"),
    ("මගේ project ෆෝල්ඩරය කොහෙද තියෙන්නෙ", "find_location"),
    ("system32 කොහෙද තියෙන්නේ", "find_location"),
    ("where is this file located", "find_location"),
    ("find where my mp3 file is stored", "find_location"),
    ("locate folder in drive d", "find_location"),
    # browse_folder
    ("desktop එකේ file ටික මට පෙන්නන්න", "browse_folder"),
    ("downloads ෆෝල්ඩරයේ තියෙන ටික පෙන්නන්න", "browse_folder"),
    ("windows ෆෝල්ඩරයේ file ටික පෙන්නන්න", "browse_folder"),
    ("show me the files on my desktop", "browse_folder"),
    ("display all files inside documents", "browse_folder"),
    ("open file viewer for downloads", "browse_folder"),
    # relocate_missing
    ("කෝ මෙතන තිබ්බ file එක", "relocate_missing"),
    ("කලින් තිබුණ file එක කෝ හොයලා දෙන්න", "relocate_missing"),
    ("එතන නෑනේ කොහෙද ගියේ ඒ file එක", "relocate_missing"),
    ("where did that file go it was here", "relocate_missing"),
    ("it is not there find where that file moved", "relocate_missing"),
    ("relocate the missing file i asked about", "relocate_missing"),
]


def main() -> None:
    DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)

    payload = [{"text": text, "intent": intent} for text, intent in SAMPLES]
    DATASET_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    texts = [item["text"] for item in payload]
    labels = [item["intent"] for item in payload]

    pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5))),
            ("mlp", MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=600, random_state=42)),
        ]
    )
    pipe.fit(texts, labels)
    joblib.dump(pipe, MODEL_PATH)
    print(f"[AGENT 8 TRAIN] Saved {len(payload)} samples -> {MODEL_PATH}")


if __name__ == "__main__":
    main()
