import uuid

from django.conf import settings
from django.db import models

from .const import STATUSES


class Video(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    url = models.TextField()
    video_file = models.FileField(upload_to="videos/", blank=True, null=True)
    processing_media_id = models.UUIDField(blank=True, null=True)
    duration = models.FloatField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class Subtitles(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name="subtitles")
    language = models.CharField(max_length=10)
    language_level = models.CharField(max_length=20, default="A2")
    subtitle_file = models.FileField(upload_to="subtitles/", blank=True, null=True)
    processing_job_id = models.UUIDField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUSES, default="pending")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["video", "language", "language_level"],
                name="unique_video_language_and_level",
            )
        ]

    def __str__(self):
        return f"{self.video.title} - {self.language}"


class VideoProgress(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="video_progress"
    )
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name="viewing_progress")
    current_time = models.FloatField(default=0)
    is_completed = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    subtitles = models.ForeignKey(
        Subtitles, on_delete=models.SET_NULL, null=True, blank=True, related_name="video_progress"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "video"], name="unique_user_video_progress")
        ]

    def __str__(self):
        return f"{self.user} - {self.video.title}"
