import time
import uuid
import threading
import requests
import tkinter as tk

class HumanVerificationAgent:
    """
    AGENT 3: Human-in-the-Loop (HITL) Security Verification Specialist
    Sends simultaneous approval requests to:
    1. User's Mobile Phone via ntfy.sh Push Notification (with Approve / Reject buttons)
    2. Laptop Screen via Sci-Fi Security Authorization HUD Popup
    Waits until the user approves or rejects from either device (60s timeout).
    """
    def __init__(self, ntfy_topic: str = "arise_security_sir_7744"):
        self.ntfy_topic = ntfy_topic
        self.ntfy_url = f"https://ntfy.sh/{self.ntfy_topic}"

    def request_authorization(self, intent_data: dict, security_data: dict) -> bool:
        action = intent_data.get("action_type", "unknown")
        location = intent_data.get("location", "unknown")
        target = intent_data.get("target", "unknown")
        details = intent_data.get("details", {})
        risk_score = security_data.get("risk_score", 90)

        request_id = str(uuid.uuid4())[:8]
        decision_state = {"approved": None}  # None = waiting, True = approved, False = rejected

        summary_text = (
            f"Action: {action.upper()}\n"
            f"Location: {location}\n"
            f"Target: {target}\n"
            f"Details: {details}\n"
            f"Risk Score: {risk_score}%"
        )

        # 1. Send Push Notification with Action Buttons to Mobile Phone
        def send_phone_alert():
            try:
                approve_url = f"https://ntfy.sh/{self.ntfy_topic}_resp"
                headers = {
                    "Title": f"ARISE SECURITY ALERT ({risk_score}% RISK)",
                    "Priority": "urgent",
                    "Tags": "warning,shield",
                    "Actions": (
                        f"http, APPROVE, {approve_url}, body='APPROVE:{request_id}', clear=true; "
                        f"http, REJECT, {approve_url}, body='REJECT:{request_id}', clear=true"
                    )
                }
                requests.post(
                    self.ntfy_url,
                    data=f"Sir, confirmation required:\n{summary_text}".encode("utf-8"),
                    headers=headers,
                    timeout=5
                )
                print(f"📱 [Agent 3] Security alert sent to Phone (Topic: {self.ntfy_topic})")
            except Exception as e:
                print(f"⚠️ [Agent 3] Phone notification failed: {e}")

        # 2. Listen for Phone Button Response in Background
        def listen_phone_response():
            resp_stream_url = f"https://ntfy.sh/{self.ntfy_topic}_resp/json"
            try:
                with requests.get(resp_stream_url, stream=True, timeout=65) as r:
                    for line in r.iter_lines():
                        if decision_state["approved"] is not None:
                            break
                        if line:
                            decoded = line.decode("utf-8")
                            if f"APPROVE:{request_id}" in decoded:
                                print("📱 [Agent 3] APPROVED via Mobile Phone!")
                                decision_state["approved"] = True
                                break
                            elif f"REJECT:{request_id}" in decoded:
                                print("📱 [Agent 3] REJECTED via Mobile Phone!")
                                decision_state["approved"] = False
                                break
            except Exception:
                pass

        # 3. Show Sci-Fi Security HUD Popup on Laptop Screen
        def show_laptop_popup():
            root = tk.Tk()
            root.title("A.R.I.S.E. SECURITY PROTOCOL")
            root.attributes("-topmost", True)
            root.configure(bg="#060B14")

            w, h = 460, 320
            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
            root.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

            tk.Label(
                root, text="⚠️ SECURITY AUTHORIZATION REQUIRED",
                font=("Consolas", 13, "bold"), fg="#FF3366", bg="#060B14"
            ).pack(pady=(15, 5))

            tk.Label(
                root, text="Sent to your Phone & Screen — Confirm to proceed:",
                font=("Consolas", 9), fg="#00FFCC", bg="#060B14"
            ).pack(pady=(0, 10))

            box = tk.Text(
                root, height=7, width=50, bg="#0D1726", fg="#E0F7FA",
                font=("Consolas", 10), bd=1, relief="solid"
            )
            box.insert("1.0", summary_text)
            box.config(state="disabled")
            box.pack(padx=20, pady=5)

            btn_frame = tk.Frame(root, bg="#060B14")
            btn_frame.pack(pady=15)

            def on_approve():
                print("💻 [Agent 3] APPROVED via Laptop HUD!")
                decision_state["approved"] = True
                root.destroy()

            def on_reject():
                print("💻 [Agent 3] REJECTED via Laptop HUD!")
                decision_state["approved"] = False
                root.destroy()

            tk.Button(
                btn_frame, text="✅ APPROVE", command=on_approve,
                bg="#00CC88", fg="#000000", font=("Consolas", 11, "bold"), width=14
            ).pack(side="left", padx=10)

            tk.Button(
                btn_frame, text="❌ REJECT", command=on_reject,
                bg="#FF3366", fg="#FFFFFF", font=("Consolas", 11, "bold"), width=14
            ).pack(side="right", padx=10)

            def check_external_decision():
                if decision_state["approved"] is not None:
                    try:
                        root.destroy()
                    except Exception:
                        pass
                else:
                    root.after(300, check_external_decision)

            root.after(300, check_external_decision)
            root.mainloop()

        # Start Phone Alert & Listener Threads
        threading.Thread(target=send_phone_alert, daemon=True).start()
        threading.Thread(target=listen_phone_response, daemon=True).start()

        # Show Laptop Popup (blocks until decision made on either Phone or Laptop)
        show_laptop_popup()

        return bool(decision_state["approved"])
