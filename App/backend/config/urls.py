"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from api.stream import caption_events, video_stream
from api.views import (
    CsrfTokenView,
    DeleteLibraryVideoView,
    LibraryView,
    LoginView,
    LogoutView,
    RegisterView,
    StartProcessingVideoView,
    StartSubtitlesView,
    SupportedOptionsView,
    UserDataView,
    VideoProgressView,
)
from django.contrib import admin
from django.urls import path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/csrf/", CsrfTokenView.as_view(), name="csrf_token"),
    path("api/login/", LoginView.as_view(), name="login"),
    path("api/logout/", LogoutView.as_view(), name="logout"),
    path("api/register/", RegisterView.as_view(), name="register"),
    path(
        "api/start_processing_video/",
        StartProcessingVideoView.as_view(),
        name="start_processing_video",
    ),
    path("api/options/", SupportedOptionsView.as_view(), name="supported_options"),
    path("api/library/", LibraryView.as_view(), name="library"),
    path(
        "api/library/<uuid:video_id>/",
        DeleteLibraryVideoView.as_view(),
        name="delete_library_video",
    ),
    path(
        "api/videos/<uuid:video_id>/progress/", VideoProgressView.as_view(), name="video_progress"
    ),
    path("api/videos/<uuid:video_id>/stream/", video_stream, name="video_stream"),
    path("api/account/", UserDataView.as_view(), name="account"),
    path("api/user_data/", UserDataView.as_view(), name="user_data"),
    path(
        "api/subtitles/<uuid:subtitle_id>/start/",
        StartSubtitlesView.as_view(),
        name="start_subtitles",
    ),
    path("api/subtitles/<uuid:subtitle_id>/realtime/", caption_events, name="get_real_time_subs"),
]
