"""peerbie URL Configuration

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/3.0/topics/http/urls/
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
from django.contrib import admin
from django.conf import settings
# from django.conf.urls.static import static
from django.urls import include, path

from rest_framework.documentation import include_docs_urls


from utils.views.webhooks import GetPostView, GetNotificationView,\
    GetChannelView, GetFolderView
from devices.views import ExternalOnDemandNotification
from notifications.views.notifications import NotificationReports


urlpatterns = [
    path('admin/', admin.site.urls),
    path('alpha/', include('api.urls')),
    path('api_docs/', include_docs_urls(title='GearUP API')),
    path('external/send_ondemand_notifications/', ExternalOnDemandNotification.as_view(), name='web-hook'),
    path('get_posts/<uuid:post_uid>/<uuid:membership_uid>/', GetPostView.as_view(), name='get-post-member'),
    path('get_notification/<uuid:notification_uid>/', GetNotificationView.as_view(), name='get-notification-socketio'),
    path('notifications/report/<uuid:notification_uid>/', NotificationReports.as_view(), name='notifications-report'),
    path('get_channels/<uuid:channel_uid>/<uuid:membership_uid>/', GetChannelView.as_view(),
         name='get-subcircle-member'),
    path('get_folders/<uuid:folder_uid>/<uuid:membership_uid>/', GetFolderView.as_view(), name='get-folder-member'),
]

if settings.DEBUG:
    import debug_toolbar

    urlpatterns = [
        path('__debug__/', include(debug_toolbar.urls)),
    ] + urlpatterns

    # urlpatterns + static(settings.STATIC_URL,
    #                      document_root=settings.STATIC_ROOT)
