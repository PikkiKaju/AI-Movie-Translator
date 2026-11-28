import tempfile

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import Video


class VideoStreamViewTests(TestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_directory.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        user = get_user_model().objects.create_user(
            username="video-viewer",
            password="test-password",
        )
        self.video = Video.objects.create(
            user=user,
            title="Test video",
            url="https://example.com/video",
        )
        self.video.video_file.save("test.mp4", ContentFile(b"0123456789"), save=True)

        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.url = f"/api/videos/{self.video.id}/stream/"

    def test_range_request_returns_partial_content(self):
        response = self.client.get(self.url, HTTP_RANGE="bytes=2-5")

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response["Accept-Ranges"], "bytes")
        self.assertEqual(response["Content-Range"], "bytes 2-5/10")
        self.assertEqual(response["Content-Length"], "4")
        self.assertEqual(b"".join(response.streaming_content), b"2345")

    def test_out_of_bounds_range_returns_416(self):
        response = self.client.get(self.url, HTTP_RANGE="bytes=10-12")

        self.assertEqual(response.status_code, 416)
        self.assertEqual(response["Content-Range"], "bytes */10")
