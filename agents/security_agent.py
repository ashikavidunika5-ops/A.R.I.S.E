import joblib

class SecurityGuardAgent:
    """
    AGENT 2: Security & Risk Guard Specialist
    Evaluates every action from Agent 1 using:
    1. Trained Security Neural Network (security_nn_model.pkl)
    2. Deterministic High-Risk Policy Guardrails
    Outputs a Risk Score (0-100%) and decides whether Human Verification (Agent 3) is required.
    """
    def __init__(self):
        self.risk_nn = joblib.load("models/security_nn_model.pkl")
        self.critical_actions = {
            "send_email",
            "send_message",
            "delete_file",
            "system_shutdown",
            "close_all_tabs"
        }

    def evaluate_risk(self, intent_data: dict) -> dict:
        action = intent_data.get("action_type", "chat")
        location = intent_data.get("location", "")
        target = intent_data.get("target", "")
        details = str(intent_data.get("details", ""))

        # Combine context for Neural Network analysis
        combined_text = f"{action} {location} {target} {details}".lower().strip()

        # Step 1: Local Security Neural Network Prediction
        nn_pred = int(self.risk_nn.predict([combined_text])[0])
        risk_prob = float(self.risk_nn.predict_proba([combined_text])[0][1])

        # Step 2: Combine Neural Score + Hard Policy Rules
        is_critical_policy = action in self.critical_actions
        is_high_risk = bool(nn_pred == 1 or risk_prob >= 0.65 or is_critical_policy)

        if is_critical_policy:
            risk_score = max(int(risk_prob * 100), 92)
        else:
            risk_score = int(risk_prob * 100)

        decision = "HOLD_FOR_VERIFICATION" if is_high_risk else "ALLOW_EXECUTION"

        return {
            "decision": decision,
            "is_high_risk": is_high_risk,
            "risk_score": risk_score,
            "nn_probability": round(risk_prob, 2),
            "reason": f"Sensitive action '{action}' targeting '{target}' requires human authorization." if is_high_risk else "Low-risk standard operation."
        }
