# ✅ backend.py (Fine-Tuned With All Fixes)
import speech_recognition as sr
import edge_tts # type: ignore
import asyncio
import pygame # type: ignore
import threading
import time
import requests
import io
import re

speaking_status_callback = None

def set_speaking_status_callback(callback):
    global speaking_status_callback
    speaking_status_callback = callback

class ConversationalAI:
    def __init__(self):
        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()
        self.voice = "en-IN-NeerjaNeural"
        self.last_input = ""
        pygame.mixer.init(frequency=24000, size=-16, channels=2, buffer=512)
        self.is_speaking = False
        self.is_listening = True
        self.paused_response = None
        self.api_config = {
            "url": "https://openrouter.ai/api/v1/chat/completions",
            "headers": {
                "Authorization": "Bearer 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",
                "Content-Type": "application/json"
            },
            "model": "z-ai/glm-4.5-air:free"
        }
        self.conversation_history = []
        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=1)

    def clean_for_speech(self, text):
        text = re.sub(r"[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF\U0001F700-\U0001F77F]", "", text)
        text = re.sub(r"[^\w\s.,?!$₹€£-]", "", text)
        return text
    
    def is_safe_prompt(self, user_input):
        moderation_prompt = (
            f"You are a safety filter. A user said: '{user_input}'. "
            "Is this safe, non-violent, and legal? Only answer 'yes' or 'no'."
        )
        payload = {
            "model": self.api_config["model"],
            "messages": [{"role": "user", "content": moderation_prompt}]
        }
        try:
            res = requests.post(self.api_config["url"], headers=self.api_config["headers"], json=payload)
            if res.status_code != 200:
                print(f"Moderation failed with status {res.status_code}: {res.text}")
                return True  # fallback: assume safe

            json_data = res.json()
            choices = json_data.get("choices")
            if not choices or "message" not in choices[0]:
                print(f"Moderation failed: unexpected format\n{json_data}")
                return True  # fallback: assume safe

            answer = choices[0]["message"]["content"].strip().lower()
            return "yes" in answer
        except Exception as e:
            print(f"Moderation failed: {e}")
            return True  # fallback: assume safe




    def listen_continuously(self):
        with self.microphone as source:
            while self.is_listening:
                try:
                    audio = self.recognizer.listen(source, timeout=1, phrase_time_limit=8)
                    user_input = self.recognizer.recognize_google(audio, language="en-IN").strip() # type: ignore
                    if user_input and user_input != self.last_input:
                        self.last_input = user_input
                        print("🗣️ You:", user_input)
                        if speaking_status_callback:
                            speaking_status_callback("user_speaking")
                        if self.is_speaking and pygame.mixer.music.get_busy():
                            pygame.mixer.music.stop()
                            self.is_speaking = False
                            self.paused_response = self.current_response_text
                        if "agent shutdown" in user_input.lower():
                            self._safe_run_async(self.speak_response_async("I am quiet now."))
                            self.shutdown()
                            return
                        self.process_user_input(user_input)
                except sr.WaitTimeoutError:
                    continue
                except sr.UnknownValueError:
                    continue
                except Exception as e:
                    print(f"❌ Error: {e}")

    def process_user_input(self, user_input):
        if not self.is_safe_prompt(user_input):
            self._safe_run_async(self.speak_response_async("I'm sorry, I can't help with that."))
            return

        self.conversation_history.append({"role": "user", "content": user_input})
        if speaking_status_callback:
            speaking_status_callback("ai_speaking")
        ai_text = self.get_ai_response(user_input)
        if ai_text:
            self.current_response_text = ai_text
            print(f"🤖 AI: {ai_text}")
            self._safe_run_async(self.speak_response_async(ai_text))
            self.conversation_history.append({"role": "assistant", "content": ai_text})

    def get_ai_response(self, user_input):
        try:
            # messages = [{"role": "system", "content": "You are a positive, kind assistant. Reject illegal or unethical queries politely."}]
            messages = [
                {"role": "system", "content": (
                    "You are a positive, kind, and helpful AI assistant."
                    " You always avoid harmful or illegal topics."
                    " Engage in friendly and generic conversations when possible."
                    " Keep responses clear, supportive, and appropriate."
                )}
            ]
            messages += self.conversation_history[-10:]
            payload = {"model": self.api_config["model"], "messages": messages, "temperature": 0.7}
            res = requests.post(self.api_config["url"], headers=self.api_config["headers"], json=payload, timeout=30)
            if res.status_code == 200:
                return res.json()["choices"][0]["message"]["content"].strip()
            else:
                return "I'm having trouble connecting to the AI service."
        except Exception as e:
            print(f"❌ AI Response Error: {e}")
            return "Something went wrong."

    async def speak_response_async(self, text):
        try:
            self.is_speaking = True
            clean_text = self.clean_for_speech(text)
            communicate = edge_tts.Communicate(clean_text, self.voice)
            audio_bytes = b""
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_bytes += chunk["data"]
            if audio_bytes:
                audio_io = io.BytesIO(audio_bytes)
                pygame.mixer.music.load(audio_io)
                pygame.mixer.music.play()
                while pygame.mixer.music.get_busy():
                    await asyncio.sleep(0.1)
                    if not self.is_speaking:
                        break
            if self.paused_response:
                self._safe_run_async(self.speak_response_async(self.paused_response))
                self.paused_response = None
        except Exception as e:
            print(f"❌ Speak error: {e}")
            self.is_speaking = False
        finally:
            self.is_speaking = False
            if speaking_status_callback:
                speaking_status_callback("idle")

    def _safe_run_async(self, coro):
        try:
            asyncio.run(coro)
        except RuntimeError:
            asyncio.create_task(coro)

    def start_conversation(self):
        listen_thread = threading.Thread(target=self.listen_continuously, daemon=True)
        listen_thread.start()
        try:
            while self.is_listening:
                time.sleep(0.1)
        except KeyboardInterrupt:
            self.shutdown()

    def shutdown(self):
        print("🛑 Agent shutting down...")
        self.is_listening = False
        pygame.mixer.music.stop()
        pygame.mixer.quit()
        print("👋 AI Agent stopped.")





