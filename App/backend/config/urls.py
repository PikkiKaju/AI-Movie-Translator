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
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path
from api.views import (
    CsrfTokenView,
    DeleteLibraryVideoView,
    LibraryView,
    LoginView,
    RegisterView,
    StartProcessingVideoView,
    SupportedOptionsView,
    UserDataView,
    VideoProgressView,
    VideoStreamView,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path("api/csrf/", CsrfTokenView.as_view(), name="csrf_token"),
    path("api/login/", LoginView.as_view(), name="login"),
    path("api/register/", RegisterView.as_view(), name="register"),
    path("api/start_processing_video/", StartProcessingVideoView.as_view(), name="start_processing_video"),
    path("api/options/", SupportedOptionsView.as_view(), name="supported_options"),
    path("api/library/", LibraryView.as_view(), name="library"),
    path("api/library/<uuid:video_id>/", DeleteLibraryVideoView.as_view(), name="delete_library_video"),
    path("api/videos/<uuid:video_id>/progress/", VideoProgressView.as_view(), name="video_progress"),
    path("api/videos/<uuid:video_id>/stream/", VideoStreamView.as_view(), name="video_stream"),
    path("api/account/", UserDataView.as_view(), name="account"),
    path("api/user_data/", UserDataView.as_view(), name="user_data"),
    #path("api/get_video_processing_status/", GetVideoProcessingStatusView.as_view(), name="get_video_processing_status"),
    #path("api/play_video/", PlayVideoView.as_view(), name="play_video"),
    #path("api/manage_video/", ManageVideoView.as_view(), name="edit_video"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
