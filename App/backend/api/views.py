import mimetypes
import logging
import math
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import requests
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db.models import Prefetch
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
import yt_dlp
from django.core.files import File
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
import socketio
import threading
from django.db import close_old_connections, transaction
import queue
import json
from django.http import StreamingHttpResponse
from django.contrib.auth.decorators import login_required

from .models import Subtitles, Video, VideoProgress
from .serializers import (
    LoginSerializer,
    RegisterSerializer,
    StartProcessingVideoSerializer,
    UserDataSerializer,
    VideoProgressSerializer,
)
from .const import ALLOWED_VIDEO_HOSTS, SUPPORTED_LANGUAGES, SUPPORTED_LANGUAGE_LEVELS, SUB_BUFFER_SIZE

logger = logging.getLogger(__name__)

sio = socketio.Client(
    reconnection=True,
    logger=False,
    engineio_logger=False
)

subtitle_file_lock = threading.Lock()
subtitle_queues = {}
subtitle_queues_lock = threading.Lock()

def publish_subtitle_event(subtitle_id, event):
    with subtitle_queues_lock:
        event_queue = subtitle_queues.get(str(subtitle_id))

    if event_queue is not None:
        event_queue.put(event)

class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": "Account created successfully."},
            status=status.HTTP_201_CREATED,
        )


class CsrfTokenView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request._request)})


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = authenticate(
            request=request._request,
            username=serializer.validated_data["email"].strip().lower(),
            password=serializer.validated_data["password"],
        )
        if user is None:
            return Response(
                {"detail": "Invalid email or password."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        login(request._request, user)
        return Response({"detail": "Signed in successfully."})


def process_video_job(video_id, subtitle_id):
    close_old_connections()
    try:
        video = Video.objects.get(id=video_id)
        subtitle_request = Subtitles.objects.get(id=subtitle_id, video=video)

        with TemporaryDirectory() as temp_dir:
            options = {
                "format": "bestvideo*+bestaudio/best",
                "merge_output_format": "mp4",
                "postprocessors": [
                    {
                        "key": "FFmpegVideoConvertor",
                        "preferedformat": "mp4",
                    }
                ],
                "outtmpl": str(Path(temp_dir) / "%(id)s.%(ext)s"),
                "noplaylist": True,
                "max_filesize": 500 * 1024 * 1024,
                "socket_timeout": 20,
                "quiet": True,
                "no_warnings": True,
            }

            with yt_dlp.YoutubeDL(options) as downloader:
                info = downloader.extract_info(video.url, download=True)

            files = [
                path for path in Path(temp_dir).iterdir()
                if path.is_file()
                and not path.name.endswith((".part", ".ytdl"))
            ]
            if len(files) != 1:
                raise RuntimeError("The video download did not produce exactly one file.")

            video.title = info.get("title") or "Untitled video"
            with files[0].open("rb") as downloaded_file:
                video.video_file.save(
                    files[0].name,
                    File(downloaded_file),
                    save=False,
                )
            video.save(update_fields=["title", "video_file", "updated_at"])

        with TemporaryDirectory() as audio_dir:
            audio_path = Path(audio_dir) / f"{video.id}.mp3"
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-i", video.video_file.path,
                    "-vn",
                    "-acodec", "libmp3lame",
                    "-q:a", "4",
                    str(audio_path),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=300,
            )

            with audio_path.open("rb") as audio_file:
                response = requests.post(
                    settings.WHISPER_URL,
                    files={"file": ("audio.mp3", audio_file, "audio/mpeg")},
                    data={
                        "language": subtitle_request.language,
                        "language_level": subtitle_request.language_level,
                        "subtitle_id": str(subtitle_request.id),
                    },
                    timeout=(10, 300),
                )

        response.raise_for_status()
        try:
            result = response.json()
        except ValueError as exc:
            raise requests.RequestException(
                "The processing service returned invalid JSON."
            ) from exc

        if not isinstance(result, dict):
            raise requests.RequestException(
                "The processing service returned an invalid response."
            )

        job_id = result.get("job_id")
        if not isinstance(job_id, str) or not job_id:
            raise requests.RequestException("Did not return a valid job_id.")

        subtitle_request.status = "processing"
        subtitle_request.save(update_fields=["status"])
        threading.Thread(
            target=listen_to_translator,
            args=(job_id, subtitle_request.id, subtitle_queues),
            daemon=True,
        ).start()
    except Exception:
        logger.exception(
            "Video processing failed. Video: %s, subtitles: %s",
            video_id,
            subtitle_id,
        )
        Subtitles.objects.filter(id=subtitle_id, video_id=video_id).update(
            status="failed"
        )
    finally:
        close_old_connections()


class StartProcessingVideoView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = StartProcessingVideoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        video = Video.objects.create(
            user=request.user,
            title="Preparing video...",
            url=data["url"],
        )
        subtitle_request = Subtitles.objects.create(
            video=video,
            language=data["language"],
            language_level=data["language_level"],
            status="pending",
        )

        try:
            threading.Thread(
                target=process_video_job,
                args=(video.id, subtitle_request.id),
                daemon=True,
            ).start()
        except RuntimeError:
            logger.exception("Could not start video processing.")
            subtitle_request.status = "failed"
            subtitle_request.save(update_fields=["status"])
            return Response(
                {"detail": "Could not start video processing."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "video_id": str(video.id),
                "subtitle_id": str(subtitle_request.id),
                "subtitle_status": subtitle_request.status,
            },
            status=status.HTTP_202_ACCEPTED,
        )


class SupportedOptionsView(APIView): # sends supported languages, language levels, and allowed video hosts to the frontend
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            {
                "supported_languages": SUPPORTED_LANGUAGES,
                "supported_language_levels": SUPPORTED_LANGUAGE_LEVELS,
                "allowed_video_hosts": ALLOWED_VIDEO_HOSTS,
            },
            status=status.HTTP_200_OK,
        )


class LibraryView(APIView): # returns a list of videos and their subtitles
    permission_classes = [IsAuthenticated]

    def get(self, request):
        videos = Video.objects.filter(user=request.user).prefetch_related(
            "subtitles",
            Prefetch(
                "viewing_progress",
                queryset=VideoProgress.objects.filter(user=request.user),
                to_attr="user_progress",
            ),
        )
        video_list = []
        for video in videos:
            subtitles = video.subtitles.all()
            progress = video.user_progress[0] if video.user_progress else None
            subtitle_info = [
                {
                    "id": str(subtitle.id),
                    "language": subtitle.language,
                    "language_level": subtitle.language_level,
                    "status": subtitle.status,
                    "subtitle_url": subtitle.subtitle_file.url if subtitle.subtitle_file else None,
                }
                for subtitle in subtitles
            ]
            video_list.append({
                "id": str(video.id),
                "title": video.title,
                "url": video.url,
                "video_file": video.video_file.url if video.video_file else None,
                "duration": video.duration,
                "uploaded_at": video.uploaded_at,
                "updated_at": video.updated_at,
                "progress": {
                    "current_time": progress.current_time,
                    "is_completed": progress.is_completed,
                } if progress else None,
                "subtitles": subtitle_info,
            })
        return Response(video_list, status=status.HTTP_200_OK)


class VideoProgressView(APIView): # returns when user stopped watching the video and duration of the video
    permission_classes = [IsAuthenticated]

    def post(self, request, video_id):
        video = get_object_or_404(Video, id=video_id, user=request.user)
        serializer = VideoProgressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        subtitle = None
        subtitle_id = data.get("subtitle_id")
        if subtitle_id is not None:
            subtitle = get_object_or_404(
                Subtitles,
                id=subtitle_id,
                video=video,
            )

        with transaction.atomic():
            duration = data.get("duration")
            if duration is not None and duration > 0 and duration != video.duration:
                video.duration = duration
                video.save(update_fields=["duration"])

            progress, _ = VideoProgress.objects.update_or_create(
                user=request.user,
                video=video,
                defaults={
                    "current_time": data["current_time"],
                    "is_completed": data["is_completed"],
                    "subtitles": subtitle,
                },
            )
        return Response(
            {
                "current_time": progress.current_time,
                "is_completed": progress.is_completed,
                "duration": video.duration,
            },
            status=status.HTTP_200_OK,
        )


class VideoStreamView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, video_id):
        video = get_object_or_404(Video, id=video_id, user=request.user)
        if not video.video_file:
            raise Http404("Video file not found.")

        file_size = video.video_file.size
        start = 0
        end = file_size - 1
        response_status = status.HTTP_200_OK
        range_header = request.headers.get("Range")

        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if not match or file_size == 0:
                return self._range_not_satisfiable(file_size)

            first, last = match.groups()
            try:
                if first:
                    start = int(first)
                    end = int(last) if last else file_size - 1
                    if start >= file_size or end < start:
                        return self._range_not_satisfiable(file_size)
                    end = min(end, file_size - 1)
                else:
                    suffix_length = int(last)
                    if suffix_length <= 0:
                        return self._range_not_satisfiable(file_size)
                    start = max(file_size - suffix_length, 0)
                    end = file_size - 1
            except ValueError:
                return self._range_not_satisfiable(file_size)

            response_status = status.HTTP_206_PARTIAL_CONTENT

        content_length = max(0, end - start + 1)

        def stream_file():
            with video.video_file.open("rb") as video_file:
                video_file.seek(start)
                remaining = content_length
                while remaining:
                    chunk = video_file.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        content_type = mimetypes.guess_type(video.video_file.name)[0]
        response = StreamingHttpResponse(
            stream_file(),
            status=response_status,
            content_type=content_type or "application/octet-stream",
        )
        response["Accept-Ranges"] = "bytes"
        response["Content-Length"] = str(content_length)
        if response_status == status.HTTP_206_PARTIAL_CONTENT:
            response["Content-Range"] = f"bytes {start}-{end}/{file_size}"
        return response

    @staticmethod
    def _range_not_satisfiable(file_size):
        response = HttpResponse(status=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE)
        response["Accept-Ranges"] = "bytes"
        response["Content-Range"] = f"bytes */{file_size}"
        return response


class DeleteLibraryVideoView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, video_id):
        video = get_object_or_404(Video, id=video_id, user=request.user)
        subtitles = list(video.subtitles.all())
        subtitle_ids = [subtitle.id for subtitle in subtitles]
        media_files = [video.video_file]
        media_files.extend(subtitle.subtitle_file for subtitle in subtitles)

        with subtitle_file_lock:
            video.delete()
            for media_file in media_files:
                if media_file:
                    media_file.delete(save=False)

            for subtitle_id in subtitle_ids:
                vtt_path = (
                    Path(settings.MEDIA_ROOT)
                    / "subtitles"
                    / f"{subtitle_id}.vtt"
                )
                if vtt_path.is_file():
                    vtt_path.unlink()

        return Response(status=status.HTTP_204_NO_CONTENT)

class UserDataView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserDataSerializer(request.user).data, status=status.HTTP_200_OK)

    def patch(self, request):
        serializer = UserDataSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserDataSerializer(user).data, status=status.HTTP_200_OK)

    def delete(self, request):
        user = request.user
        media_files = []
        videos = Video.objects.filter(user=user).prefetch_related("subtitles")
        for video in videos:
            if video.video_file:
                media_files.append(video.video_file)
            media_files.extend(
                subtitle.subtitle_file
                for subtitle in video.subtitles.all()
                if subtitle.subtitle_file
            )

        for media_file in media_files:
            media_file.delete(save=False)

        logout(request._request)
        user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@login_required
def real_time_subs_view(request, subtitle_id):
    subtitle = get_object_or_404(
        Subtitles,
        id=subtitle_id,
        video__user=request.user,
    )

    event_queue = queue.Queue()

    with subtitle_queues_lock:
        subtitle_queues[str(subtitle_id)] = event_queue

    def stream():
        try:
            while True:
                try:
                    message = event_queue.get(timeout=15)
                except queue.Empty:
                    yield ": keep-alive\n\n"
                    continue

                if message is None:
                    break

                yield f"data: {json.dumps(message)}\n\n"

        finally:
            with subtitle_queues_lock:
                if subtitle_queues.get(str(subtitle_id)) is event_queue:
                    subtitle_queues.pop(str(subtitle_id), None)

    response = StreamingHttpResponse(
        stream(),
        content_type="text/event-stream",
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"

    return response

def listen_to_translator(job_id, subtitle_id, event_queue): # handles the websocket connection to the AI translator service and writes the received subtitle chunks to a VTT file

    close_old_connections()

    try:
        subtitle = Subtitles.objects.get(id=subtitle_id)
    except Subtitles.DoesNotExist:
        return

    vtt_path = (
        Path(settings.MEDIA_ROOT)
        / "subtitles"
        / f"{subtitle_id}.vtt"
    )

    vtt_path.parent.mkdir(parents=True, exist_ok=True)

    def to_vtt_time(seconds):
        milliseconds = round(float(seconds) * 1000)

        hours, remainder = divmod(milliseconds, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        seconds, milliseconds = divmod(remainder, 1000)

        return (
            f"{hours:02}:{minutes:02}:"
            f"{seconds:02}.{milliseconds:03}"
        )

    completed = threading.Event()

    with subtitle_file_lock:
        if not Subtitles.objects.filter(id=subtitle_id).exists():
            return
        with vtt_path.open("w", encoding="utf-8") as file:
            file.write("WEBVTT\n\n")

    @sio.on("connect")
    def on_connect():
        print(f"Connected to translator. Job: {job_id}")

        sio.emit("join_job", {"job_id": job_id})

    @sio.on("subtitle_chunk")
    def on_subtitle_chunk(message):

        if message.get("job_id") != job_id:
            return
        if not Subtitles.objects.filter(id=subtitle_id).exists():
            completed.set()
            sio.disconnect()
            return

        chunk = message.get("data", {})

        try:
            sequence = int(message["sequence"])
            start_seconds = float(chunk["start"])
            end_seconds = float(chunk["end"])

            start = to_vtt_time(start_seconds)
            end = to_vtt_time(end_seconds)
            text = chunk["text"].strip()

            if not text:
                return

            deleted = False
            with subtitle_file_lock:
                if not Subtitles.objects.filter(id=subtitle_id).exists():
                    completed.set()
                    deleted = True
                else:
                    with vtt_path.open(
                        "a",
                        encoding="utf-8",
                        newline="\n"
                    ) as file:
                        file.write(
                            f"{sequence}\n"
                            f"{start} --> {end}\n"
                            f"{text}\n\n"
                        )
                        file.flush()

            if deleted:
                sio.disconnect()
                return

            if end_seconds >= SUB_BUFFER_SIZE and subtitle.status != "ready":
                subtitle.status = "ready"
                subtitle.subtitle_file.name = f"subtitles/{subtitle_id}.vtt"
                subtitle.save(
                    update_fields=["status", "subtitle_file"]
                )

            publish_subtitle_event(subtitle_id, {
                "type": "subtitle_chunk",
                "sequence": sequence,
                "start": start_seconds,
                "end": end_seconds,
                "text": text,
            })

        except (KeyError, TypeError, ValueError):
            logger.exception("Invalid subtitle chunk received.")

    @sio.on("processing_complete")
    def on_processing_complete(message):

        if message.get("job_id") != job_id:
            return
        if not Subtitles.objects.filter(id=subtitle_id).exists():
            completed.set()
            sio.disconnect()
            return

        print(f"Translation processing completed: {job_id}")

        updated = Subtitles.objects.filter(
            id=subtitle_id
        ).update(
            status="completed",
            subtitle_file=f"subtitles/{subtitle_id}.vtt"
        )

        publish_subtitle_event(subtitle_id, {
            "type": "processing_complete"
        })

        publish_subtitle_event(subtitle_id, None)

        completed.set()
        sio.disconnect()

    try:
        sio.connect(
            settings.WEBSOCKET_URL,
            wait_timeout=30
        )

        completed.wait()

    except Exception:
        logger.exception(
            "Socket.IO connection failed. Job: %s",
            job_id
        )
        Subtitles.objects.filter(id=subtitle_id).exclude(status="completed").update(
            status="failed"
        )

        publish_subtitle_event(subtitle_id, {
            "type": "error",
            "message": "Translation failed"
        })

        publish_subtitle_event(subtitle_id, None)

    finally:
        if sio.connected:
            sio.disconnect()

        close_old_connections()
