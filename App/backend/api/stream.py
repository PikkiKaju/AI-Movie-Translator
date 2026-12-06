"""Authorize media requests in Django and relay the FastAPI response."""

import httpx
from django.conf import settings
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import aget_object_or_404
from django.views.decorators.http import require_GET, require_safe

from .models import Subtitles, Video

_RESPONSE_HEADERS = (
    "Accept-Ranges",
    "Cache-Control",
    "Content-Length",
    "Content-Range",
    "Content-Type",
    "ETag",
    "Last-Modified",
    "X-Accel-Buffering",
)


async def _relay(request, path, forward_headers):
    headers = {name: request.headers[name] for name in forward_headers if name in request.headers}
    headers["Accept-Encoding"] = "identity"
    # SSE can sit idle while the next subtitle batch is being processed.
    client = httpx.AsyncClient(
        base_url=settings.PROCESSING_API_URL,
        timeout=httpx.Timeout(10, read=None if "Last-Event-ID" in forward_headers else 30),
    )
    try:
        upstream = await client.send(
            client.build_request(request.method, path, headers=headers), stream=True
        )
    except httpx.RequestError:
        await client.aclose()
        return JsonResponse({"detail": "Video processing service is unavailable."}, status=502)

    response_headers = {
        name: upstream.headers[name] for name in _RESPONSE_HEADERS if name in upstream.headers
    }
    if request.method == "HEAD":
        await client.aclose()
        return HttpResponse(status=upstream.status_code, headers=response_headers)

    async def content():
        try:
            async for chunk in upstream.aiter_raw():
                yield chunk
        finally:
            await client.aclose()

    return StreamingHttpResponse(content(), status=upstream.status_code, headers=response_headers)


@require_safe
async def video_stream(request, video_id):
    """Forward byte ranges only after checking library ownership."""
    user = await request.auser()
    if not user.is_authenticated:
        return JsonResponse({"detail": "Sign in to watch this video."}, status=401)

    video = await aget_object_or_404(
        Video, id=video_id, user=user, processing_media_id__isnull=False
    )
    return await _relay(
        request, f"/api/media/{video.processing_media_id}/video", ("Range", "If-Range")
    )


@require_GET
async def caption_events(request, subtitle_id):
    """Pass through the replay cursor and stream batches for the signed-in owner."""
    user = await request.auser()
    if not user.is_authenticated:
        return JsonResponse({"detail": "Sign in to read these subtitles."}, status=401)

    subtitles = await aget_object_or_404(
        Subtitles, id=subtitle_id, video__user=user, processing_job_id__isnull=False
    )
    return await _relay(
        request, f"/api/jobs/{subtitles.processing_job_id}/events", ("Last-Event-ID",)
    )
