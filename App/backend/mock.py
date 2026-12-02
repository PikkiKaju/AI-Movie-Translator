
from flask import Flask, jsonify, request
from flask_socketio import SocketIO, join_room
from threading import Lock
import uuid
import time

app = Flask(__name__)

socketio = SocketIO(
    app,
    cors_allowed_origins="*"
)

jobs_lock = Lock()
jobs = {}


@socketio.on("join_job")
def handle_join_job(data):
    job_id = data.get("job_id") if isinstance(data, dict) else None

    if not job_id:
        return

    with jobs_lock:
        job = jobs.get(job_id)
        if job is None:
            return

        join_room(job_id)
        for message in job["messages"]:
            socketio.emit("subtitle_chunk", message, room=request.sid)
        if job["complete"]:
            socketio.emit("processing_complete", {"job_id": job_id}, room=request.sid)

    print(f"Client joined job: {job_id}")


def simulate_processing(job_id):

    subtitle_chunks = [
        {
            "start": i,
            "end": i + 1,
            "text": f"Teskt {i}"
        } for i in range(10)
    ]

    for index, chunk in enumerate(subtitle_chunks):

        time.sleep(1) if index < 4 else time.sleep(3) if index == 4 else time.sleep(1)

        message = {
            "job_id": job_id,
            "sequence": index + 1,
            "type": "subtitle_chunk",
            "data": chunk
        }

        with jobs_lock:
            jobs[job_id]["messages"].append(message)
            socketio.emit("subtitle_chunk", message, room=job_id)

        print("Sent:", message)

    with jobs_lock:
        jobs[job_id]["complete"] = True
        message = {
            "job_id": job_id,
        }
        socketio.emit("processing_complete", message, room=job_id)

        print("completed")


@app.route("/api/process-audio/", methods=["POST"])
def process_audio():

    audio_file = request.files.get("file")

    if audio_file is None or not audio_file.filename:
        return jsonify({
            "status": "error",
            "detail": "Nie przesłano pliku.",
        }), 400

    # Identyfikator konkretnego zadania
    job_id = str(uuid.uuid4())

    with jobs_lock:
        jobs[job_id] = {"messages": [], "complete": False}

    # Uruchomienie symulacji w tle
    socketio.start_background_task(
        simulate_processing,
        job_id
    )

    return jsonify({
        "status": "ok",
        "filename": audio_file.filename,
        "job_id": job_id
    }), 200


if __name__ == "__main__":
    socketio.run(
        app,
        host="127.0.0.1",
        port=8002,
        debug=True,
        allow_unsafe_werkzeug=True
    )
