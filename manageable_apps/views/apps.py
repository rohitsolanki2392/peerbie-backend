import json
import logging
import uuid
import secrets
import requests
from django.conf import settings
from django.utils import timezone
from django.core.cache import cache
from utils.cache.utils import get_data_from_cache, set_data_to_cache
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.db.models import Q, Case, When, Value, BooleanField
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.throttling import AnonRateThrottle
from django.utils.translation import ugettext as _
from django.db.models.signals import post_save

import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from api.exceptions import (
    ErrorAppIsInUse,
    ErrorCredentials,
    ErrorNotFound,
    ErrorPermissions,
    ErrorBadRequest,
)
from api.views import BaseView
from generic.serializers import CommentSerializer
from issues.serializers import ToDoSerializer, IssueSerializer, CustomerSerializer

# from utils.helpers import get_privacy_filtered_results

from manageable_apps.models import CFReport, CustomAppAttachment, Management, CustomApp, AppTemplate, AiSource, create_default_report
from manageable_apps.forms import AppForm
from manageable_apps.serializers import (
    ManagementSerializer,
    AppSerializer,
    AppSharedFormSerializer,
    AiSourceSerializer,
)
from manageable_apps.tasks import update_table_items
from manageable_apps.utils import WorkFlow
from networks.models import Network, Member
from utils.views.branchio import generate_branch_io_share_url


loger = logging.getLogger("commands")


class AppsListView(BaseView):
    """
    Lists all the folders.

    url: alpha/managements/

    """

    fields = [
        {
            "name": "custom_privacy",
            "required": False,
            "description": "Custom Privacy",
            "schema": coreschema.Array(),
        },
        {
            "name": "content_privacy",
            "required": False,
            "description": "Content Privacy",
            "schema": coreschema.Object(),
        },
        {
            "name": "title",
            "required": True,
            "description": "Title",
            "schema": coreschema.String(),
        },
        {
            "name": "description",
            "required": True,
            "description": "Description",
            "schema": coreschema.String(),
        },
        {
            "name": "channel",
            "required": False,
            "description": "Channel",
            "schema": coreschema.String(),
        },
        {
            "name": "columns",
            "required": True,
            "description": "Table Definitions",
            "schema": coreschema.Object(),
        },
        {
            "name": "actions",
            "required": True,
            "description": "App Actions",
            "schema": coreschema.Object(),
        },
    ]

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    serializer_class = AppSerializer

    http_method_names = ["get", "post"]

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        queryset = (
            CustomApp.objects.filter(network=network)
            .filter(
                Q(
                    visible_users__contains=[self.user.id],
                    status__in=[CustomApp.Status.PUBLISHED.value, CustomApp.Status.DRAFT.value],
                )
                | Q(user=self.user, status=CustomApp.Status.CREATED.value)
            )
            .distinct()
        )

        pinned_apps = member.pinned_apps.values_list("uid", flat=True)
        if pinned_apps.exists():
            queryset = queryset.annotate(
                is_pinned=Case(
                    When(pk__in=pinned_apps, then=Value(True)),
                    default=Value(False),
                    output_field=BooleanField(),
                )
            ).order_by("-is_pinned")

        return self.paginate(queryset)

    def post(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        template = None
        if "template_id" in self.data:
            template_id = self.data.pop("template_id")
            template = get_object_or_404(AppTemplate, pk=template_id)

        attachment_type = self.data.pop("attachment_type", None)
        if not attachment_type:
            attachment_type = self.data.pop("attachmentType", None)

        form = AppForm(self.data, initial={"network_id": network_uid})
        if form.is_valid():
            app = form.save(commit=False)
            app.user = self.user
            app.states = [
                {
                    "uid": str(uuid.uuid4()),
                    "colour": "#ffffff",
                    "textColour": "#333333",
                    "state": "New",
                }
            ]
            app.network = network
            reports = None
            if template:
                post_save.disconnect(create_default_report, sender=CustomApp, dispatch_uid="create_default_report_post_save")
                (actions, states, workflow, columns, icon, colour, form_title, industry, version, reports) = (
                    template.get_template_details
                )
                app.actions = actions
                app.states = states
                app.workflow = workflow
                app.columns = columns
                app.icon = icon
                app.version = version
                app.colour = colour
                app.form_title = form_title
                app.industry = industry
                app.status = 1  # default to published status

            app.share_url = generate_branch_io_share_url(app)

            app.save()
            if template:
                post_save.connect(create_default_report, sender=CustomApp, dispatch_uid="create_default_report_post_save")
            if reports:
                for report in reports:
                    report['app'] = app
                    CFReport.objects.create(**report)

            if not network.plan_quotas:
                network.plan_quotas = {}
            network.plan_quotas["number_of_custom_flows"] = CustomApp.objects.filter(network=network).count()
            network.save()

            image_saved = False
            if self.data.get("images", None):
                image_saved = True
                form.save_m2m_relations(app, self.user)

            if attachment_type:
                if (
                    CustomAppAttachment.AttachmentTypes.from_slug(attachment_type)
                    == CustomAppAttachment.AttachmentTypes.PHOTO.value
                ):
                    if not image_saved:
                        form.save_m2m_relations(app, self.user)
                elif (
                    CustomAppAttachment.AttachmentTypes.from_slug(attachment_type)
                    == CustomAppAttachment.AttachmentTypes.VIDEO.value
                ):
                    form.save_video(app)
                else:
                    form.save_attachment(app, attachment_type)
            app.save()
            app.delete_from_cache()
            serializer = AppSerializer(app)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        raise ErrorBadRequest(form.errors)


class AppDetailView(AppsListView):
    http_method_names = ["get", "put", "delete", "patch"]

    def app_allowed_for_update(self, app):
        """If APP is published then block edit"""
        if app.status == CustomApp.Status.PUBLISHED.value:
            raise ErrorAppIsInUse()

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        app = CustomApp.objects.filter(
            uid=app_uid,
            network=network,
            visible_users__contains=[self.user.id],
        ).first()

        if not app:
            raise ErrorNotFound()
        
        pinned_app_uids = member.pinned_apps.values_list("uid", flat=True)
        if app.pk in pinned_app_uids:
            app.is_pinned = True
        else:
            app.is_pinned = False   
        serializer = AppSerializer(app)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        network = get_object_or_404(Network, pk=network_uid)

        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        app = CustomApp.objects.filter(
            uid=app_uid,
            network=network,
            visible_users__contains=[self.user.id],
        ).first()

        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
            or app.user == self.user
        ):
            raise ErrorPermissions()

        if not app:
            raise ErrorNotFound()

        self.app_allowed_for_update(app)
        try:
            self.data = json.loads(request.body.decode("utf-8"))
        except:
            pass

        if "title" not in self.data:
            self.data["title"] = app.title

        if "description" not in self.data:
            self.data["description"] = app.description

        if "icon" not in self.data and app.icon_id:
            self.data["icon"] = app.icon.uid

        if "colour" not in self.data and app.colour:
            self.data["colour"] = app.colour

        old_states = app.states.copy()
        if "states" in self.data:
            new_states = self.data["states"]
            if not any([state for state in new_states if state["state"] == "New"]):
                new_states.insert(0, [state for state in old_states if state["state"] == "New"][0])
                self.data["states"] = new_states
        else:
            self.data["states"] = app.states

        attachment_type = self.data.pop("attachment_type", None)
        if not attachment_type:
            attachment_type = self.data.pop("attachmentType", None)

        form = AppForm(self.data, instance=app)
        if form.is_valid():
            updated_app = form.save()
            updated_app.save()
            if updated_app.table_items.count() > 200:
                update_table_items.delay(str(updated_app.uid))
            else:
                update_table_items(str(updated_app.uid))
            image_saved = False
            if self.data.get("images", None):
                image_saved = True
                form.save_m2m_relations(updated_app, self.user)

            if attachment_type:
                if (
                    CustomAppAttachment.AttachmentTypes.from_slug(attachment_type)
                    == CustomAppAttachment.AttachmentTypes.PHOTO.value
                ):
                    if not image_saved:
                        form.save_m2m_relations(updated_app, self.user)
                elif (
                    CustomAppAttachment.AttachmentTypes.from_slug(attachment_type)
                    == CustomAppAttachment.AttachmentTypes.VIDEO.value
                ):
                    form.save_video(app)
                else:
                    form.save_attachment(app, attachment_type)

            if not updated_app.share_url:
                updated_app.share_url = generate_branch_io_share_url(updated_app)

            updated_app.save()
            updated_app.delete_from_cache()
            pinned_app_uids = member.pinned_apps.values_list("uid", flat=True)
            if updated_app.pk in pinned_app_uids:
                updated_app.is_pinned = True
            else:
                updated_app.is_pinned = False
            serializer = AppSerializer(updated_app)
            return Response(serializer.data, status=status.HTTP_200_OK)
        raise ErrorBadRequest(form.errors)

    def patch(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        network = get_object_or_404(Network, pk=network_uid)

        try:
            app = CustomApp.objects.get(
                uid=app_uid,
                network=network,
                visible_users__contains=[self.user.id],
            )
        except CustomApp.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)

        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
            or app.user == self.user
        ):
            raise ErrorPermissions()

        if "status" in self.data:
            app.status = CustomApp.Status.from_slug(self.data["status"])
            if not app.share_url:
                app.share_url = generate_branch_io_share_url(app)
            app.save()
            app.delete_from_cache()

        return Response(status=status.HTTP_200_OK)

    def delete(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        network = get_object_or_404(Network, pk=network_uid)

        app = CustomApp.objects.filter(uid=app_uid, network=network).first()

        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
            or app.user == self.user
        ):
            raise ErrorPermissions()

        if not app:
            raise ErrorNotFound()

        app.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AppStatusView(BaseView):

    http_method_names = ["put"]

    def put(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)

        app = CustomApp.objects.filter(
            uid=app_uid,
            network=network,
            visible_users__contains=[self.user.id],
        ).first()
        if not app:
            raise ErrorPermissions()

        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
            or app.user == self.user
        ):
            raise ErrorPermissions()

        app_status = self.data.get("status")
        if app_status not in CustomApp.Status.as_slugs():
            raise ErrorBadRequest("invalid status")
        app.status = CustomApp.Status.from_slug(app_status)
        app.save()
        app.delete_from_cache()
        serializer = AppSerializer(app)
        return Response(serializer.data, status=status.HTTP_200_OK)


class AppStatesView(BaseView):

    http_method_names = ["get"]

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(
            uid=app_uid,
            network=network,
            visible_users__contains=[self.user.id],
        ).first()
        if not app:
            raise ErrorPermissions()

        return Response(app.states, status=status.HTTP_200_OK)


class AppActionsView(BaseView):

    http_method_names = ["get"]

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(
            uid=app_uid,
            network=network,
            visible_users__contains=[self.user.id],
        ).first()
        if not app:
            raise ErrorPermissions()

        return Response(app.actions, status=status.HTTP_200_OK)


class AppDetailViewForSharedForm(AppsListView):
    http_method_names = ["get"]
    permission_classes = (AllowAny,)
    throttle_classes = [AnonRateThrottle]

    def get_rate(self):
        return "3/sec"

    def get(self, request, app_uid):

        # origin_url = request.META.get("HTTP_REFERER", "")

        # if not any(url for url in ['dev.peerbie.com', 'my.peerbie.com'] if url in origin_url):
        #     raise ErrorPermissions()

        app = CustomApp.objects.filter(
            uid=app_uid,
        ).first()

        if not app:
            raise ErrorNotFound()

        serializer = AppSharedFormSerializer(app)
        return Response(serializer.data, status=status.HTTP_200_OK)


class PinAppView(BaseView):
    """
    API endpoint to pin or unpin a CustomApp for a member.
    """
    http_method_names = ["post"]

    def post(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        network = get_object_or_404(Network, pk=network_uid)
        app = get_object_or_404(CustomApp, uid=app_uid, network=network)

        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        if app in member.pinned_apps.all():
            # Unpin the app
            member.pinned_apps.remove(app)
        else:
            # Pin the app
            member.pinned_apps.add(app)
        app.delete_from_cache()
        return Response({"pinned_apps": list(member.pinned_apps.values_list("uid", flat=True))}, status=status.HTTP_200_OK)


class AiSourceView(BaseView):
    """
    API endpoint to manage AI sources for a user.
    POST: Add multiple sources (replaces all existing sources)
    DELETE: Delete a specific source
    """
    http_method_names = ["post", "delete", "get"]
    serializer_class = AiSourceSerializer

    def get(self, request, network_uid, app_uid, state_uid):
        """Get all AI sources for the authenticated user"""
        if not self.user.is_authenticated:
            raise ErrorCredentials()
    
        sources = AiSource.objects.filter(state_uid=state_uid, app_id=app_uid)
        serializer = AiSourceSerializer(sources, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, network_uid, app_uid, state_uid):
        """
        Add multiple AI sources. This replaces all existing sources for the user.
        Expected payload: {"sources": [{"source_uid": "...", "title": "...", "description": "...", "app_id": "..."}, ...]}
        """
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        app = CustomApp.objects.filter(uid=app_uid).first()
        if not app:
            raise ErrorPermissions()

        network = app.network

        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
            or app.user == self.user
        ):
            raise ErrorPermissions()

        sources_data = self.data
        if not isinstance(sources_data, list):
            raise ErrorBadRequest("sources must be a list")

        # Delete all existing sources for this user
        AiSource.objects.filter(state_uid=state_uid, app_id=app_uid).delete()

        # Create new sources
        created_sources = []
        for source_data in sources_data:
            if not source_data.get("title"):
                raise ErrorBadRequest("Each source must have a title")
            
            # Get app if app_id is provided
            app = None
            app_id = source_data.get("app_id")
            if app_id:
                try:
                    app = CustomApp.objects.get(uid=app_id)
                except CustomApp.DoesNotExist:
                    raise ErrorBadRequest(f"CustomApp with uid {app_id} not found")

            mapped_field = source_data.get("mapped_field")
            
            source = AiSource.objects.create(
                user=self.user,
                state_uid=state_uid,
                app_id=app_uid,
                title=source_data.get("title"),
                description=source_data.get("description", ""),
                app=app,
                mapped_field=mapped_field   
            )
            created_sources.append(source)

        serializer = AiSourceSerializer(created_sources, many=True)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class GetUploadTokenView(BaseView):
    """
    Generates a one-time upload token after CAPTCHA verification.
    """
    http_method_names = ["post"]
    permission_classes = (AllowAny,)

    def post(self, request, app_uid):
        captcha_token = self.data.get("captcha_token")
        if not captcha_token:
            raise ErrorBadRequest("Captcha token is required")

        # Verify CAPTCHA
        captcha_secret = getattr(settings, "CAPTCHA_SECRET", None)
        if captcha_secret:
            verify_url = "https://www.google.com/recaptcha/api/siteverify"
            try:
                client_ip = self.get_client_ip(request)
                logging.info(f"CAPTCHA verification - Token length: {len(captcha_token)}, IP: {client_ip}")
                
                response = requests.post(
                    verify_url,
                    data={
                        "secret": captcha_secret,
                        "response": captcha_token,
                        "remoteip": client_ip,
                    },
                    timeout=5,
                )
                result = response.json()
                logging.info(f"CAPTCHA response: {result}")
                
                if not result.get("success"):
                    error_codes = result.get("error-codes", [])
                    logging.error(f"CAPTCHA verification failed: {error_codes}")
                    raise ErrorBadRequest(f"Captcha verification failed: {', '.join(error_codes)}")
            except requests.RequestException as e:
                logging.error(f"CAPTCHA service error: {e}")
                # Fail open or closed depending on policy? Failing closed for security.
                raise ErrorBadRequest("Captcha verification service unavailable")

        # Rate Limiting (Manual implementation using Redis to ensure strict control)
        # Limit: 10 requests per hour per IP
        ip_addr = self.get_client_ip(request)
        rate_limit_key = f"rate_limit:get_upload_token:{ip_addr}"
        
        # Check current rate
        current_requests = get_data_from_cache(rate_limit_key) or 0
        if current_requests >= 10:
            return Response(
                {"detail": "Rate limit exceeded. Try again later."},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )

        # Increment rate limit counter
        if current_requests == 0:
            set_data_to_cache(rate_limit_key, 1, expiry=10800)
        else:
            # Incrementing in Redis directly would be better for atomicity, 
            # but using the existing utils wrapper for now.
            # Ideally: cache.incr(rate_limit_key)
            try:
                cache.incr(rate_limit_key)
            except ValueError:
                set_data_to_cache(rate_limit_key, 1, expiry=10800)

        # Generate Token
        upload_token = secrets.token_hex(32)
        ttl = getattr(settings, "UPLOAD_TOKEN_TTL_SEC", 10800)
        
        token_data = {
            "ip": ip_addr,
            "created_at": timezone.now().isoformat(),
            "used": False,
            "max_size": 15 * 1024 * 1024,  # 15MB
            "allowed_types": ["*"], # Allow all for now, or restrict based on app settings
            "app_uid": str(app_uid)
        }
        
        # Store in Redis
        token_key = f"upload_token:{upload_token}"
        set_data_to_cache(token_key, token_data, expiry=ttl)

        return Response({
            "uploadToken": upload_token,
            "expiresIn": ttl
        }, status=status.HTTP_200_OK)

    def get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip

