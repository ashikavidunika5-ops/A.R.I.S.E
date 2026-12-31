import json
import pickle
import os
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline

print("👁️ Loading A.R.I.S.E. Vision Interface Dataset...")

with open("datasets/vision_dataset.json", "r", encoding="utf-8") as f:
    dataset = json.load(f)

X_train = []
y_train = []

for item in dataset:
    intent = item["intent"]
    lang = item["lang"]
    label = f"{intent}|{lang}"
    for trigger in item.get("triggers", []):
        X_train.append(trigger.lower())
        y_train.append(label)

print(f"🧠 Training Vision Neural Network on {len(X_train)} UI triggers...")

vision_pipeline = Pipeline([
    ('tfidf', TfidfVectorizer(ngram_range=(1, 2), analyzer='char_wb', max_features=3000)),
    ('mlp', MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=1000, activation='relu', random_state=42))
])

vision_pipeline.fit(X_train, y_train)

os.makedirs("models", exist_ok=True)
model_path = "models/vision_nn_model.pkl"

with open(model_path, "wb") as f:
    pickle.dump(vision_pipeline, f)

print(f"✅ SUCCESS! Agent 7 Vision Neural Network saved to: {model_path}")
