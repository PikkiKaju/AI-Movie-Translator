from django.contrib import admin
from .models import Video, Subtitles, VideoProgress

admin.site.register(Video)
admin.site.register(Subtitles)
admin.site.register(VideoProgress)