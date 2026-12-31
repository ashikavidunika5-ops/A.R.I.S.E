import os
import json
import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline

# Create required directories
os.makedirs("datasets", exist_ok=True)
os.makedirs("models", exist_ok=True)
os.makedirs("agents", exist_ok=True)

print("🚀 Initializing A.R.I.S.E. Multi-Agent Neural Training Pipeline...")

# ==========================================================
# 1. INTENT & LOCATION NEURAL NETWORK DATASET & TRAINING
# ==========================================================
intent_data = [
    # Play Media (YouTube)
    ("youtube eke sinduwak danna", "play_media"),
    ("play music on youtube", "play_media"),
    ("youtube gihin alan walker faded play kerenna", "play_media"),
    ("sinduwak play kerenna", "play_media"),
    ("play video on youtube", "play_media"),
    ("youtube eke video ekk balanna ona", "play_media"),
    
    # Open URL / Search
    ("google eke search kerenna", "open_url"),
    ("open google", "open_url"),
    ("github.com ekata yanna", "open_url"),
    ("chatgpt open kerenna", "open_url"),
    ("browser eka open kerenna", "open_url"),
    
    # High-Risk / Communication Actions (Security Guard will catch these!)
    ("boss ta email ekk danna", "send_email"),
    ("send an email to my boss", "send_email"),
    ("email ekk yawanna ona", "send_email"),
    ("amma ta whatsapp msg ekk danna", "send_message"),
    ("send whatsapp message", "send_message"),
    ("desktop eke thiyena file eka delete kerenna", "delete_file"),
    ("delete this file", "delete_file"),
    ("computer eka shutdown kerenna", "system_shutdown"),
    
    # File Operations
    ("desktop eke monawada thiyenne", "list_files"),
    ("list files in downloads", "list_files"),
    ("mage cv file eka hoyanna", "find_file"),
    ("find file invoice", "find_file"),
    ("arise file eka open kerenna", "open_file"),
    ("open that file", "open_file"),
    ("me file eka explain kerenna", "explain_file"),
    
    # System & Vision Control
    ("calculator eka open kerenna", "system_cmd"),
    ("notepad open kerenna", "system_cmd"),
    ("skip ad click kerenna", "vision_click"),
    ("close button eka click kerenna", "vision_click"),
    ("tab eka wahanna", "close_tab"),
    ("okkoma tabs close kerenna", "close_all_tabs"),
    
    # Chat / Sleep
    ("kohomada arise", "chat"),
    ("who are you", "chat"),
    ("thank you arise", "sleep"),
    ("stop listening", "sleep"),
]

df_intent = pd.DataFrame(intent_data, columns=["command", "intent"])
df_intent.to_csv("datasets/intent_dataset.csv", index=False)

intent_pipeline = Pipeline([
    ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
    ("nn", MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=1000, random_state=42))
])
intent_pipeline.fit(df_intent["command"], df_intent["intent"])
joblib.dump(intent_pipeline, "models/intent_nn_model.pkl")
print("✅ [Agent 1] Intent & Location Neural Network trained & saved!")

# ==========================================================
# 2. SECURITY & RISK GUARD NEURAL NETWORK DATASET & TRAINING
# ==========================================================
# Label 0 = SAFE (Low Risk), Label 1 = HIGH RISK (Requires Phone/Laptop Approval)
security_data = [
    ("play_media youtube song", 0),
    ("open_url google search", 0),
    ("list_files desktop", 0),
    ("find_file document", 0),
    ("open_file pdf", 0),
    ("explain_file code", 0),
    ("system_cmd calculator", 0),
    ("vision_click skip ad", 0),
    ("close_tab browser", 0),
    ("chat greeting", 0),
    ("sleep standby", 0),
    
    # High-Risk Actions (Label 1)
    ("send_email boss", 1),
    ("send_email client", 1),
    ("send_message whatsapp", 1),
    ("delete_file important", 1),
    ("delete_file desktop", 1),
    ("system_shutdown pc", 1),
    ("system_restart computer", 1),
    ("close_all_tabs browser", 1),
    ("transfer_money bank", 1),
    ("post_social_media upload", 1),
]

df_sec = pd.DataFrame(security_data, columns=["action_context", "is_high_risk"])
df_sec.to_csv("datasets/security_risk_dataset.csv", index=False)

security_pipeline = Pipeline([
    ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
    ("nn", MLPClassifier(hidden_layer_sizes=(32, 16), max_iter=1000, random_state=42))
])
security_pipeline.fit(df_sec["action_context"], df_sec["is_high_risk"])
joblib.dump(security_pipeline, "models/security_nn_model.pkl")
print("✅ [Agent 2] Security & Risk Guard Neural Network trained & saved!")

# ==========================================================
# 3. PERSONALITY & RESPONSE DATASET (J.A.R.V.I.S. STYLE)
# ==========================================================
personality_data = [
    {"situation": "play_media", "lang": "si", "reply": "එළ Sir, දැන්ම YouTube එකෙන් play කරන්නම්."},
    {"situation": "play_media", "lang": "en", "reply": "Right away, Sir. Pulling that up on YouTube now."},
    {"situation": "open_url", "lang": "si", "reply": "හරි Sir, browser එකෙන් open කරන ගමන්."},
    {"situation": "open_url", "lang": "en", "reply": "Accessing the web for you now, Sir."},
    {"situation": "security_hold", "lang": "si", "reply": "Sir, මේක ටිකක් sensitive වැඩක්. මම ඔයාගේ phone එකටයි screen එකටයි confirmation request එකක් යැව්වා. Approve කරපු ගමන් වැඩේ කරන්නම්."},
    {"situation": "security_hold", "lang": "en", "reply": "Sir, security protocols require your explicit authorization for this action. I've sent a confirmation prompt to your phone and screen."},
    {"situation": "security_denied", "lang": "si", "reply": "හරි Sir, security verification එක cancel වුණ නිසා මම ඒ වැඩේ නැවැත්තුවා."},
    {"situation": "security_approved", "lang": "si", "reply": "Authorization confirmed, Sir. වැඩේ දැන්ම execute කරනවා."},
    {"situation": "task_done", "lang": "si", "reply": "වැඩේ සම්පූර්ණයි Sir. තව මොනවද කරන්න ඕන?"},
    {"situation": "task_done", "lang": "en", "reply": "Task completed, Sir. Awaiting your next directive."},
]

with open("datasets/jarvis_personality_dataset.json", "w", encoding="utf-8") as f:
    json.dump(personality_data, f, ensure_ascii=False, indent=2)

print("✅ [Agent 5] J.A.R.V.I.S. Personality Dataset generated & saved!")
print("\n🎉 ALL NEURAL NETWORKS & DATASETS READY IN 'models/' AND 'datasets/'!")
