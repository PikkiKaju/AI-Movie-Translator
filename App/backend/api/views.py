"""Browser-facing Django routes and the client for the private processing service."""

import math
from uuid import UUID

import httpx
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.db.models import Prefetch
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .const import ALLOWED_VIDEO_HOSTS, SUPPORTED_LANGUAGE_LEVELS, SUPPORTED_LANGUAGES
from .models import Subtitles, Video, VideoProgress
from .serializers import (
    LoginSerializer,
    RegisterSerializer,
    StartProcessingVideoSerializer,
    UserDataSerializer,
    VideoTitleSerializer,
    VideoProgressSerializer,
)

_UNAVAILABLE = "The video processing service is temporarily unavailable. Try again."
_INVALID_RESPONSE = "The video processing service returned an unexpected response."


class ProcessingError(RuntimeError):
    def __init__(self, detail, status_code):
        super().__init__(detail)
        self.status_code = status_code

    def to_response(self):
        return Response({"detail": str(self)}, status=self.status_code)


def _processing_client():
    return httpx.Client(
        base_url=settings.PROCESSING_API_URL,
        timeout=httpx.Timeout(20.0, connect=2.0, write=60.0),
    )


def _processing_request(client, method, path, **kwargs):
    try:
        response = client.request(method, path, **kwargs)
    except httpx.RequestError:
        raise ProcessingError(_UNAVAILABLE, status.HTTP_503_SERVICE_UNAVAILABLE) from None

    try:
        body = response.json()
    except ValueError:
        body = None

    if response.is_success and isinstance(body, dict):
        return body

    if response.is_client_error or response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
        detail = body.get("detail") if isinstance(body, dict) else None
        if isinstance(detail, list) and detail and isinstance(detail[0], dict):
            detail = detail[0].get("msg")
        if not isinstance(detail, str) or not detail.strip():
            detail = _UNAVAILABLE if response.is_server_error else "The processing request failed."
        raise ProcessingError(detail[:300], response.status_code)
    raise ProcessingError(_INVALID_RESPONSE, status.HTTP_502_BAD_GATEWAY)


def _processing_id(payload, key):
    raw_id = payload.get(key)
    if isinstance(raw_id, str):
        try:
            return UUID(raw_id)
        except ValueError:
            pass
    raise ProcessingError(_INVALID_RESPONSE, status.HTTP_502_BAD_GATEWAY)


def _duration(payload):
    value = payload.get("duration")
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ProcessingError(_INVALID_RESPONSE, status.HTTP_502_BAD_GATEWAY)
    return value


def _media_state(payload):
    media_status = payload.get("status")
    if media_status == "ready":
        return media_status, _duration(payload), None
    if media_status in ("queued", "downloading"):
        return media_status, None, None
    if media_status == "failed":
        error = _processing_error(payload, "The video could not be prepared.")
        return media_status, None, error
    raise ProcessingError(_INVALID_RESPONSE, status.HTTP_502_BAD_GATEWAY)


def _subtitle_state(payload):
    ready_through = payload.get("ready_through")
    if (
        type(ready_through) not in (int, float)
        or not math.isfinite(ready_through)
        or ready_through < 0
    ):
        raise ProcessingError(_INVALID_RESPONSE, status.HTTP_502_BAD_GATEWAY)

    job_status = payload.get("status")
    if job_status in ("queued", "processing"):
        subtitle_status = "ready" if ready_through > 0 else "processing"
    elif job_status in ("completed", "failed"):
        subtitle_status = job_status
    else:
        raise ProcessingError(_INVALID_RESPONSE, status.HTTP_502_BAD_GATEWAY)

    return {
        "status": subtitle_status,
        "ready_through": ready_through,
        "above_target_count": payload.get("above_target_count", 0),
        "error": (
            _processing_error(payload, "Subtitle processing failed.")
            if subtitle_status == "failed"
            else None
        ),
        "retryable": False,
    }


def _processing_error(payload, fallback):
    detail = payload.get("error")
    return detail[:300] if isinstance(detail, str) and detail.strip() else fallback


def _error_state(error, *, missing):
    is_missing = error.status_code == status.HTTP_404_NOT_FOUND
    return {
        "error": missing if is_missing else str(error),
        "retryable": error.status_code >= 500,
    }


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


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class StartProcessingVideoView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = StartProcessingVideoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        url = data.get("url", "")
        try:
            with _processing_client() as client:
                if url:
                    media = _processing_request(
                        client, "POST", "/api/media/from-url", json={"url": url}
                    )
                    title = media.get("title")
                    if not isinstance(title, str) or not title.strip():
                        raise ProcessingError(_INVALID_RESPONSE, status.HTTP_502_BAD_GATEWAY)
                else:
                    file = data["file"]
                    media = _processing_request(
                        client,
                        "POST",
                        "/api/media",
                        files={"file": (file.name, file.file, file.content_type or "video/mp4")},
                    )
                    title = file.name
                media_id = _processing_id(media, "media_id")
                media_status, duration, _ = _media_state(media)
        except ProcessingError as error:
            return error.to_response()

        with transaction.atomic():
            video = Video.objects.create(
                user=request.user,
                title=title[:255],
                url=url,
                duration=duration or 0,
                processing_media_id=media_id,
            )
            subtitle = Subtitles.objects.create(
                video=video,
                language=data["language"],
                language_level=data["language_level"],
            )

        return Response(
            {
                "video_id": str(video.id),
                "subtitle_id": str(subtitle.id),
                "subtitle_status": subtitle.status,
                "media_status": media_status,
            },
            status=status.HTTP_202_ACCEPTED,
        )


class StartSubtitlesView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, subtitle_id):
        subtitle = get_object_or_404(
            Subtitles.objects.select_related("video"),
            id=subtitle_id,
            video__user=request.user,
        )
        media_id = subtitle.video.processing_media_id
        if media_id is None:
            return Response(
                {"detail": "The video is unavailable."}, status=status.HTTP_409_CONFLICT
            )

        try:
            with _processing_client() as client:
                media = _processing_request(client, "GET", f"/api/media/{media_id}")
                media_status, _, media_error = _media_state(media)
                if media_status != "ready":
                    return Response(
                        {"detail": media_error or "The video is still being prepared."},
                        status=status.HTTP_409_CONFLICT,
                    )

                job = _processing_request(
                    client,
                    "POST",
                    f"/api/media/{media_id}/jobs",
                    json={"target_cefr": subtitle.language_level, "language": subtitle.language},
                )
                job_id = _processing_id(job, "job_id")
                state = _subtitle_state(job)
        except ProcessingError as error:
            return error.to_response()

        subtitle.processing_job_id = job_id
        subtitle.status = state["status"]
        subtitle.save(update_fields=["processing_job_id", "status"])
        return Response({"subtitle_id": str(subtitle.id), **state}, status=status.HTTP_202_ACCEPTED)


class SupportedOptionsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            {
                "supported_languages": SUPPORTED_LANGUAGES,
                "supported_language_levels": SUPPORTED_LANGUAGE_LEVELS,
                "allowed_video_hosts": sorted(ALLOWED_VIDEO_HOSTS),
            }
        )


class LibraryView(APIView):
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

        library = []
        with _processing_client() as client:
            for video in videos:
                media_status, duration, error, retryable = _library_media(client, video)
                progress = video.user_progress[0] if video.user_progress else None
                library.append(
                    {
                        "id": str(video.id),
                        "title": video.title,
                        "url": video.url,
                        "video_file": (
                            reverse("video_stream", kwargs={"video_id": video.id})
                            if media_status == "ready"
                            else None
                        ),
                        "duration": duration,
                        "media_status": media_status,
                        "error": error,
                        "retryable": retryable,
                        "uploaded_at": video.uploaded_at,
                        "updated_at": video.updated_at,
                        "progress": {
                            "current_time": progress.current_time,
                            "is_completed": progress.is_completed,
                        }
                        if progress
                        else None,
                        "subtitles": [
                            _library_subtitle(client, subtitle, media_status, error, retryable)
                            for subtitle in video.subtitles.all()
                        ],
                    }
                )
        return Response(library)


def _library_media(client, video):
    media_id = video.processing_media_id
    if media_id is None:
        return "failed", video.duration, "This video needs to be added again.", False

    try:
        media = _processing_request(client, "GET", f"/api/media/{media_id}")
        media_status, duration, error = _media_state(media)
        return media_status, duration if duration is not None else video.duration, error, False
    except ProcessingError as error:
        state = _error_state(error, missing="The video is no longer available.")
        return "failed", video.duration, state["error"], state["retryable"]


def _library_subtitle(client, subtitle, media_status, media_error, media_retryable):
    state = {
        "status": "pending",
        "ready_through": 0.0,
        "above_target_count": 0,
        "error": None,
        "retryable": False,
    }
    if media_status == "failed":
        state.update(status="failed", error=media_error, retryable=media_retryable)
    elif subtitle.processing_job_id:
        try:
            job = _processing_request(client, "GET", f"/api/jobs/{subtitle.processing_job_id}")
            state = _subtitle_state(job)
        except ProcessingError as error:
            state.update(
                status="failed",
                **_error_state(error, missing="The subtitle job is no longer available."),
            )

    return {
        "id": str(subtitle.id),
        "language": subtitle.language,
        "language_level": subtitle.language_level,
        "subtitle_url": None,
        **state,
    }


class VideoProgressView(
    APIView
):  # returns when user stopped watching the video and duration of the video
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


class DeleteLibraryVideoView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, video_id):
        video = get_object_or_404(Video, id=video_id, user=request.user)
        serializer = VideoTitleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        video.title = serializer.validated_data["title"]
        video.save(update_fields=["title", "updated_at"])
        return Response({"title": video.title}, status=status.HTTP_200_OK)

    def delete(self, request, video_id):
        video = get_object_or_404(Video, id=video_id, user=request.user)
        media_files = [
            video.video_file,
            *(subtitle.subtitle_file for subtitle in video.subtitles.all()),
        ]
        video.delete()

        for media_file in media_files:
            if media_file:
                media_file.delete(save=False)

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
