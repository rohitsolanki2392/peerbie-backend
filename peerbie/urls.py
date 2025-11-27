"""peerbie URL Configuration
"""

from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from django.views.generic import TemplateView
from django.contrib.auth import views as auth_views

from rest_framework.documentation import include_docs_urls
from rest_framework.permissions import IsAuthenticated

from utils.views.webhooks import (
    GetPostView,
    GetNotificationView,
    GetChannelView,
    GetFolderView,
    GetToDoView,
)
from devices.views import ExternalOnDemandNotification
from notifications.views.notifications import NotificationReports
from utils.staffadmin import staff_admin
from networks.views.networks import (
    NetworkLocations,
    NetworkCreateToken,
    ExternalAPIView,
)

from utils.views.docs import TermsConditionView, PrivacyPolicyView
from utils.views.saml import saml_metadata_view
from django.views.static import serve
from django.urls import re_path
from payments.views.payments import CouponVerifyView
from users.views.custom_auth_helpers import CustomAuthorizationView, CustomTokenView
from social_core.utils import setting_name
from utils.views.support import health_check


urlpatterns = [
    path("admin/", admin.site.urls),
    path("staff/", staff_admin.urls),
    path("alpha/", include("api.urls")),
    path(
        "api_docs/",
        include_docs_urls(title="PeerBie API", permission_classes=[IsAuthenticated]),
    ),
    path(
        "external/send_ondemand_notifications/",
        ExternalOnDemandNotification.as_view(),
        name="web-hook",
    ),
    path(
        "get_posts/<uuid:post_uid>/<uuid:membership_uid>/",
        GetPostView.as_view(),
        name="get-post-member",
    ),
    path(
        "get_notification/<uuid:notification_uid>/",
        GetNotificationView.as_view(),
        name="get-notification-socketio",
    ),
    path(
        "notifications/report/<uuid:notification_uid>/",
        NotificationReports.as_view(),
        name="notifications-report",
    ),
    path(
        "get_channels/<uuid:channel_uid>/<uuid:membership_uid>/",
        GetChannelView.as_view(),
        name="get-channel-member",
    ),
    path(
        "get_folders/<uuid:folder_uid>/<uuid:membership_uid>/",
        GetFolderView.as_view(),
        name="get-folder-member",
    ),
    # move to networks
    path(
        "networks/edit/<uuid:network_uid>/",
        NetworkLocations.as_view(),
        name="network-edit",
    ),
    path(
        "networks/create_token/<uuid:network_uid>/",
        NetworkCreateToken.as_view(),
        name="network-token-generate",
    ),
    path(
        "url_preview/",
        TemplateView.as_view(template_name="url_preview.html"),
        name="contact-detail",
    ),
    path("terms_conditions/", TermsConditionView.as_view(), name="terms-condition"),
    path("privacy_policy/", PrivacyPolicyView.as_view(), name="privacy-policy"),
    path("saml/metadata/", saml_metadata_view, name="get-saml-meta"),
    path("", include("social_django.urls", namespace="social")),
    path(
        "external/networks/<uuid:auth_key>",
        ExternalAPIView.as_view(),
        name="external-end-point",
    ),
    path(
        "coupon_verify/<str:coupon_code>/",
        CouponVerifyView.as_view(),
        name="coupon-verify-code",
    ),
    path("oauth2/authorize/", CustomAuthorizationView.as_view()),
    path("oauth2/token/", CustomTokenView.as_view()),
    path("oauth2/", include("oauth2_provider.urls", namespace="oauth2_provider")),
    path("accounts/login/", auth_views.LoginView.as_view()),
    path("accounts/logout/", auth_views.LogoutView.as_view()),
    path("docs/", TemplateView.as_view(template_name="docs.html"), name="posts-docs"),
    path(
        "markup-docs",
        TemplateView.as_view(template_name="api_doc.html"),
        name="markup-docs",
    ),
    path(
        "get_todos/<uuid:todo_uid>/<uuid:membership_uid>/",
        GetToDoView.as_view(),
        name="get-todo-member",
    ),
    path("health-check/", health_check, name="health_check"),
]


if settings.DEBUG and not settings.IS_DOCKER_ENV:
    import debug_toolbar

    urlpatterns = [
        path("__debug__/", include(debug_toolbar.urls)),
    ] + urlpatterns

    # urlpatterns + static(settings.STATIC_URL,
    #                      document_root=settings.STATIC_ROOT)

    urlpatterns += [
        re_path(
            r"^static/(?P<path>.*)$",
            serve,
            {
                "document_root": settings.STATIC_ROOT,
            },
        ),
    ]
    if settings.LOCAL_DEV_ENV:
        urlpatterns += [
            re_path(
                r"^uploads/(?P<path>.*)$",
                serve,
                {
                    "document_root": settings.MEDIA_ROOT,
                },
            ),
        ]

admin.site.site_header = settings.ADMIN_HEADER
admin.site.site_title = settings.ADMIN_TITTLE
admin.site.index_title = settings.ADMIN_INDEX_TITTLE
admin.site.site_url = settings.WEB_URL
