from flask import Flask, Response, jsonify, request, send_from_directory # type: ignore
from flask_cors import CORS # type: ignore
import threading
import json
import time
import os
from backend import ConversationalAI, set_speaking_status_callback

app = Flask(__name__)
CORS(app)
bot = None
speaking_status = "idle"

@app.route("/start-listening", methods=["POST"])
def start_listening():
    global bot
    if bot is None:
        print("🤖 Initializing AI Agent...")
        bot = ConversationalAI()
        def update_speaking_status(status):
            global speaking_status
            speaking_status = status
        set_speaking_status_callback(update_speaking_status)
        bot.start_conversation()
    return jsonify({"status": "listening_started"})

@app.route("/stop-listening", methods=["POST"])
def stop_listening():
    global bot
    if bot:
        bot.shutdown()
    return jsonify({"status": "listening_stopped"})
    
@app.route('/')
def serve_index():
    return send_from_directory('.', 'index.html')
    
@app.route("/events")
def stream_events():
    def event_stream():
        last = 0
        global speaking_status
        while True:
            if bot and len(bot.conversation_history) > last:
                yield f"data: {json.dumps(bot.conversation_history[last])}\n\n"
                last += 1
            yield f"data: {json.dumps({'role': 'status', 'content': speaking_status})}\n\n"
            time.sleep(0.3)
    return Response(event_stream(), mimetype="text/event-stream")

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=False, host='0.0.0.0', port=port)
