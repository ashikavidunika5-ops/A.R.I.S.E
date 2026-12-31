import os
from google import genai
from agents.intent_agent import IntentLocationAgent
from agents.security_agent import SecurityGuardAgent
from agents.verification_agent import HumanVerificationAgent
from agents.action_agent import ActionExecutionAgent
from agents.personality_agent import PersonalityAgent
from agents.vision_agent import VisionInterfaceAgent
from agents.device_bridge_agent import DeviceBridgeAgent

class AriseSupervisor:
    """
    AGENT 6: A.R.I.S.E. Master Orchestrator (The CEO - 7-Agent Architecture)
    Coordinates all specialized sub-agents in a strict safety-first pipeline:
    User Command -> Agent 1 (Intent/Location) -> Agent 2 (Security NN)
                 -> [If High Risk] Agent 3 (Phone + Laptop Verification)
                 -> Agent 4 (Universal Action/Stop) / Agent 7 (Neural Screen Vision)
                 -> Agent 5 (Human-Level J.A.R.V.I.S. Response)
    """
    def __init__(self, gemini_api_key: str, ntfy_topic: str = "arise_security_sir_7744"):
        self.client = genai.Client(api_key=gemini_api_key)
        self.memory_file = "arise_memory.txt"

        # Initialize all Sub-Agents
        self.agent1_intent = IntentLocationAgent(self.client)
        self.agent2_security = SecurityGuardAgent()
        self.agent3_verify = HumanVerificationAgent(ntfy_topic=ntfy_topic)
        self.device_bridge = DeviceBridgeAgent(agent3_verify=self.agent3_verify)
        self.agent4_action = ActionExecutionAgent(self.client)
        self.agent5_personality = PersonalityAgent(self.client)
        self.agent7_vision = VisionInterfaceAgent(self.client)
        from agents.file_locator_agent import FileLocatorAgent
        self.agent8_locator = FileLocatorAgent(agent3_verify=self.agent3_verify)


        print("🧠 [A.R.I.S.E. Supervisor] All 7 Multi-Agents Online & Synchronized!")

    def _load_memory(self) -> str:
        if os.path.exists(self.memory_file):
            with open(self.memory_file, "r", encoding="utf-8") as f:
                return f.read().strip()
        return ""

    def _save_memory(self, new_fact: str):
        if new_fact and len(new_fact.strip()) > 3:
            with open(self.memory_file, "a", encoding="utf-8") as f:
                f.write(f"\n- {new_fact.strip()}")
            print(f"💾 [Memory Updated]: {new_fact.strip()}")

    def emergency_stop(self):
        self.agent4_action.emergency_stop()

    def _detect_universal_override(self, cmd: str):
        """Fast neural/keyword override for universal off, close, download cancel, and screen vision."""
        c = cmd.lower()
       
                    
        # 1. Screen / Interface Vision triggers
        vision_keywords = [
            "screen", "interface", "මේක මොකක්ද", "බලන්න", "error", "පේන්නේ",
            "download වෙලා", "download එක බලන්න", "මොන සින්දුවද", "click", "ඔබන්න"
        ]
        if any(k in c for k in vision_keywords) and not any(x in c for x in ["open", "දාන්න", "play", "close", "වහන්න", "off"]):
            return "vision_interface", cmd

        # 2. Cancel Download triggers
        if "download" in c and any(k in c for k in ["නවත්තන්න", "cancel", "stop", "අයින්", "off"]):
            return "cancel_download", ""

        # 3. Universal Stop / Off / Close triggers
        stop_words = ["off කරන්න", "off kerenne", "නවත්තන්න", "nawaththanna", "අයින් කරන්න", "ain kerenne", "වහන්න", "wahanna", "close", "stop", "turn off", "shut"]
        if any(k in c for k in stop_words):
            if any(m in c for m in ["pause", "පෝස්"]):
                return "stop_media", ""
            return "close_app", cmd

        return None, None

    def process_command(self, user_command: str, speak_callback=None) -> dict:
        _norm_cmd = " ".join((user_command or "").lower().strip(".,!? ").split())
        if _norm_cmd in ("okay arise bye", "ok arise bye", "okay, arise bye", "ok, arise bye"):
            self._voice_standby = True
            return {
                "reply": "Okay, Sir. At your service.",
                "language": "en",
                "action_type": "standby",
                "media_standby": True,
            }
        if getattr(self, "_voice_standby", False):
            if "arise" not in _norm_cmd.split():
                return {
                    "reply": "",
                    "language": "en",
                    "action_type": "ignore",
                    "media_standby": False,
                }
            self._voice_standby = False
            if _norm_cmd in ("arise", "hey arise", "ok arise", "okay arise"):
                return {
                    "reply": "Online and ready, Sir.",
                    "language": "en",
                    "action_type": "wake",
                    "media_standby": False,
            }
        _raw_cmd = str(user_command or "").strip()
        _only_cmd = " ".join(_raw_cmd.lower().replace(".", " ").split())
        _only_on_phrases = (
            "open only arise mode",
            "start only arise mode",
            "enable only arise mode",
            "only arise mode on",
            "open only a rise mode",
            "open only iris mode",
            "open only eyes mode",
            "open only arrays mode",
            "open only iris mod",
            "open only arise mod",
            "open only arrays mod",
            "open arise mode",
            "only arise mode",
            "only a rise mode",
            "only iris mode",
            "only arrays mode",
            "only iris mod",
            "only arise mod",
            "only arrays mod",
        )
        _only_off_phrases = (
            "off the only arise mode",
            "off only arise mode",
            "turn off only arise mode",
            "close only arise mode",
            "exit only arise mode",
            "stop only arise mode",
            "only arise mode off",
            "off only a rise mode",
            "off only iris mode",
            "off only eyes mode",
            "off only arrays mode",
            "off only iris mod",
            "off only arise mod",
            "off only arrays mod",
            "turn off arise mode",
            "close arise mode",
            "exit arise mode",
        )


        if any(p in _only_cmd for p in _only_on_phrases):
            self._only_arise_mode = True
            return {
                "reply": "Okay, Sir.",
                "language": "en",
                "action_type": "standby",
                "media_standby": False,
            }
        if any(p in _only_cmd for p in _only_off_phrases):
            self._only_arise_mode = False
            return {
                "reply": "Okay, Sir. Now normal mode is active.",
                "language": "en",
                "action_type": "wake",
                "media_standby": False,
                }
        if getattr(self, "_only_arise_mode", False):
            import re as _only_re
            if not _only_re.search(r"(?<!\w)arise(?!\w)", _raw_cmd, flags=_only_re.IGNORECASE):
                return {
                    "reply": "",
                    "language": "en",
                    "action_type": "standby",
                    "media_standby": True,
                }
            user_command = _only_re.sub(r"(?<!\w)arise(?!\w)", "", _raw_cmd, flags=_only_re.IGNORECASE).strip(" ,.-")
            if not user_command:
                return {
                    "reply": "Yes, Sir.",
                    "language": "en",
                    "action_type": "wake",
                    "media_standby": False,
                }


        memory = self._load_memory()

        # 1. AGENT 1: Understand Intent & Location
        plan = self.agent1_intent.analyze_command(user_command, memory)
        action_type = plan.get("action_type", "chat")
        lang = self.agent5_personality.detect_language(user_command)
        if not hasattr(self, "memory_agent"):
            from agents.memory_agent import MemoryAgent as _MemoryAgent
            self.memory_agent = _MemoryAgent()
        _mem_res = self.memory_agent.handle(user_command, lang=lang)
        if _mem_res.get("handled"):
            return {
                "reply": _mem_res["reply"],
                "language": _mem_res["language"],
                "action_type": "memory",
                "media_standby": False,
            }
        self.memory_agent.record_turn(user_command, "")
        if not hasattr(self, "rl_agent"):
            from agents.rl_feedback_agent import RLFeedbackAgent as _RLFeedbackAgent
            self.rl_agent = _RLFeedbackAgent()
        _rl_res = self.rl_agent.handle(user_command, lang=lang)
        if _rl_res.get("handled"):
            return {
                "reply": _rl_res["reply"],
                "language": _rl_res["language"],
                "action_type": "rl_feedback",
                "media_standby": False,
            }
        self.rl_agent.record_outcome(user_command, action_type)



        # Check Universal Stop / Vision overrides
        override_action, override_target = self._detect_universal_override(user_command)
        if override_action:
            action_type = override_action
            plan["action_type"] = override_action
            if override_target:
                plan["target"] = override_target

        if self.agent8_locator.can_handle(user_command):
            res = self.agent8_locator.handle(user_command, lang=lang)
            if res.get("handled"):
                return {"reply": res["reply"], "language": lang, "action_type":"file locator", "media_standby": False}
        bridge_intent, _ = self.device_bridge.classify_intent(user_command)
        if bridge_intent:
            _selected = getattr(self, "selected_items", None) or self.device_bridge.get_explorer_selected_items()
            return self.device_bridge.handle_command(
                user_command,
                lang=lang,
                selected_items=_selected,
            )



        if plan.get("new_memory"):
            self._save_memory(plan["new_memory"])

        # Handle pure conversation, intro, or sleep directly via Agent 5
        if action_type in ["chat", "sleep"]:
            reply = self.agent5_personality.craft_response(
                situation="general" if action_type == "chat" else "sleep",
                user_command=user_command,
                lang=lang
            )
            return {"reply": reply, "language": lang, "action_type": action_type, "media_standby": False}

        # Handle Screen / Interface Understanding via Agent 7
        if action_type == "vision_interface":
            vision_reply = self.agent7_vision.process_visual_request(user_command, lang)
            return {"reply": vision_reply, "language": lang, "action_type": "vision_interface", "media_standby": False}

        # 2. AGENT 2: Security & Risk Guard Evaluation
        security = self.agent2_security.evaluate_risk(plan)
        if action_type in ["close_tab", "close_app", "stop_media", "pause_media", "cancel_download"]:
            security["is_high_risk"] = False

        # 3. AGENT 3: Human-in-the-Loop Verification (If High Risk)
        if security["is_high_risk"]:
            hold_msg = self.agent5_personality.craft_response("security_hold", user_command, lang)
            if speak_callback:
                speak_callback(hold_msg, lang)

            approved = self.agent3_verify.request_authorization(plan, security)
            if not approved:
                denied_msg = self.agent5_personality.craft_response("security_denied", user_command, lang)
                return {"reply": denied_msg, "language": lang, "action_type": "blocked", "media_standby": False}

            approved_msg = self.agent5_personality.craft_response("security_approved", user_command, lang)
            if speak_callback:
                speak_callback(approved_msg, lang)

        # 4. AGENT 4: Execute Action / Universal Stop / Media Play
        exec_summary = self.agent4_action.execute_plan(plan, user_command, speak_callback)

        # 5. AGENT 5: Craft Final Human-Level J.A.R.V.I.S. Response
        
        if user_command.strip().lower() in ("open it", "open that", "open this", "ඒක open කරන්න", "ඕක open කරන්න"):
           last_path = getattr(self, "_last_found_path", None)
           if last_path:
            import os

            if os.name == "nt":
                os.startfile(last_path)
            msg = (
                f"සර්, '{os.path.basename(last_path)}' open කළා ({last_path})."
                if lang == "si"
                else f"Sir, opened '{os.path.basename(last_path)}' from {last_path}."
            )
            return {
                "reply": msg,
                "language": lang,
                "action_type": "open_file",
                "execution_summary": msg,
                "media_standby": False,
            }
        
        if action_type in ("find_file", "open_file") and exec_summary:
            if " at: " in exec_summary:
               self._last_found_path = exec_summary.split(" at: ", 1)[1].strip()
            elif "තියෙන තැන: " in exec_summary:
               self._last_found_path = exec_summary.split("තියෙන තැන: ", 1)[1].strip()

            return {
                  "reply": exec_summary,
                  "language": lang,
                  "action_type": action_type,
                  "execution_summary": exec_summary,
                  "media_standby": False,
        }          
        if action_type == "play_media":
            final_reply = (
                "සර්, මම සින්දුව දැම්මා. ආයෙත් මට කතා කරන්න ඕන නම් A.R.I.S.E. කියලා කතා කරන්න."
                if lang == "si" else
                "Sir, I've started the media. Just call out A.R.I.S.E. whenever you need me again."
            )
            return {
                "reply": final_reply,
                "language": lang,
                "action_type": action_type,
                "execution_summary": exec_summary,
                "media_standby": True
            }

        final_reply = self.agent5_personality.craft_response(
            situation="task_done",
            user_command=user_command,
            lang=lang,
            execution_summary=exec_summary
        )

        return {
            "reply": final_reply,
            "language": lang,
            "action_type": action_type,
            "execution_summary": exec_summary,
            "media_standby": False
        }
