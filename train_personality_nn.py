import json
import pickle
import os
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline

print("🧠 Loading A.R.I.S.E. Personality Dataset...")

with open("datasets/jarvis_personality_dataset.json", "r", encoding="utf-8") as f:
    dataset = json.load(f)

X_train = []
y_train = []

for item in dataset:
    situation = item["situation"]
    lang = item["lang"]
    label = f"{situation}|{lang}"
    for trigger in item.get("triggers", []):
        X_train.append(trigger.lower())
        y_train.append(label)

print(f"📊 Training Neural Network on {len(X_train)} linguistic triggers...")

# Deep MLP Neural Network Pipeline
personality_pipeline = Pipeline([
    ('tfidf', TfidfVectorizer(ngram_range=(1, 2), analyzer='char_wb', max_features=3000)),
    ('mlp', MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=1000, activation='relu', random_state=42))
])

personality_pipeline.fit(X_train, y_train)

os.makedirs("models", exist_ok=True)
model_path = "models/personality_nn_model.pkl"

with open(model_path, "wb") as f:
    pickle.dump(personality_pipeline, f)

print(f"✅ SUCCESS! Agent 5 Neural Network saved to: {model_path}")
