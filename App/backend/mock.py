from flask import Flask, jsonify, request

app = Flask(__name__)


@app.route("/api/process-audio/", methods=["POST"])
def process_audio():
    audio_file = request.files.get("file")

    if audio_file is None or not audio_file.filename:
        return jsonify({
            "status": "error",
            "detail": "Nie przesłano pliku.",
        }), 400

    return jsonify({
        "status": "ok",
        "filename": audio_file.filename,
    }), 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8001)