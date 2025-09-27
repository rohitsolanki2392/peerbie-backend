import logging
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

# import ast
from datetime import datetime
from itertools import chain
from django.conf import settings
from django.utils.translation import ugettext as _

from django.shortcuts import get_object_or_404
from django.db.models import Q
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from api.views import BaseView

from rest_framework.response import Response
from rest_framework import status

from ..models import Folder, FolderContents
from ..forms import FolderForm
from ..serializers import FolderSerializer, FolderListSerializer

from notifications.models import InAppNotificationType, InAppNotifications
from networks.models import Member, Network, Channel, ChannelMember
from issues.models import Issue, Product, Project
from posts.models import Post
from posts.serializers import PostSerializer
from utils.views.branchio import generate_branch_io_share_url
from utils.helpers import get_privacy_filtered_results
from users.models import Profile

from issues.serializers import IssueSerializer

loger = logging.getLogger("commands")

WEBUSERNAME = settings.WEBUSERNAME

web_user = User.objects.get(username=WEBUSERNAME)


class FolderListView(BaseView):
    """
    Lists all the folders.

    url: alpha/folders/

    form: folders.forms.FolderForm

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
            "name": "collaboration",
            "required": False,
            "description": "Collaboration",
            "schema": coreschema.Boolean(),
        },
        {
            "name": "archived",
            "required": False,
            "description": "Archived",
            "schema": coreschema.Boolean(),
        },
        {
            "name": "channel",
            "required": False,
            "description": "Channel",
            "schema": coreschema.String(),
        },
        {
            "name": "network",
            "required": True,
            "description": "Network",
            "schema": coreschema.String(),
        },
    ]
    for f in FolderForm().fields:
        fields.append(
            {
                "name": f,
                "required": FolderForm().fields[f].required,
                "description": FolderForm().fields[f].help_text,
                "schema": coreschema.String(),
            }
        )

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

    serializer_class = FolderListSerializer

    def check_folder_credentials(self, folder):

        if folder.user == self.user:
            return True

        if not self.user.is_authenticated:
            raise ErrorCredentials()

        # If the request is from web for preview the content then allow
        if web_user == self.user:
            return True

        if folder.channel and self.user == folder.channel.moderator:
            return True

        # May need a work around here
        # if not folder.collaboration and folder.user != self.user:
        #     raise ErrorCredentials()
        if folder.collaboration:
            if folder.custom_privacy and self.user.id not in folder.custom_privacy:
                raise ErrorCredentials()
            if folder.network and folder.content_privacy:
                folders = Folder.objects.filter(uid=folder.uid)
                network = folder.network
                member = Member.objects.filter(user=self.user, network=network).first()
                if not member:
                    raise ErrorCredentials()
                if member.content_privacy_conditions:
                    folders = folders.filter(
                        Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                        | member.content_privacy_conditions
                        | Q(custom_privacy__icontains=member.user_id)
                    )

                    if folder not in folders:
                        raise ErrorCredentials()

        return True

    def get(self, request):
        collaboration = self.request.GET.get("collaboration", None)
        archived = self.request.GET.get("archived", False)
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        # Fulltext filter
        params = self.request.GET

        network = params.get("network", None)
        # channel_uid = params.get("channel", None)
        collaboration = params.get("collaboration", None)
        filter_type = params.get("type", None)
        collection_type = params.get("collection_type", None)

        if network:
            network = get_object_or_404(Network, uid=network)
            if not Member.objects.filter(user=self.user, network=network).exists():
                raise ErrorPermissions()
            if archived:
                queryset = Folder.archived_objects.filter(
                    network=network,
                    issue_collection=False,
                    visible_users__contains=[self.user.id],
                ).filter(Q(user=self.user) | Q(visible=True))
                # author_folders = Folder.archived_objects.filter(user=self.user, issue_collection=False)
            else:
                queryset = Folder.active_objects.filter(
                    network=network,
                    issue_collection=False,
                    visible_users__contains=[self.user.id],
                ).filter(Q(user=self.user) | Q(visible=True))
                # author_folders = Folder.active_objects.filter(user=self.user, issue_collection=False)
            # queryset = folders.filter()

            # author_folders = author_folders.filter(network=network)

            # queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)
        # queryset = author_folders | queryset
        else:
            raise ErrorBadRequest("Network is required")
            # if archived:
            #     folders = Folder.archived_objects.filter(issue_collection=False)
            #     # author_folders = Folder.archived_objects.filter(user=self.user, issue_collection=False)
            # else:
            #     folders = Folder.active_objects.filter(issue_collection=False)
            #     # author_folders = Folder.active_objects.filter(user=self.user, issue_collection=False)
            # queryset = folders.filter(visible_users=self.user)
            # queryset = queryset.filter(user=self.user) | queryset.filter(visible=True)
        if "role" in params:
            search_pattern = '"role": "%s"' % (params["role"])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        query = params.get("query", "")
        if query:
            queryset = queryset.filter(
                Q(name__icontains=query)
                | Q(user__first_name__icontains=query)
                | Q(user__last_name__icontains=query)
                | Q(content_privacy__icontains=query)
            )
        if filter_type:
            if filter_type == "own":
                queryset = queryset.filter(user=self.user)
            elif filter_type == "following":
                queryset = queryset.filter(following_users=self.user)
            else:
                queryset = queryset.exclude(
                    Q(user=self.user) | Q(following_users=self.user)
                )
        if collection_type == "My_collections":
            queryset = queryset.filter(user=self.user)
        elif collection_type == "Other_collections":
            queryset = queryset.exclude(user=self.user)
        elif collection_type == "Following_collections":
            queryset = queryset.filter(following_users=self.user)

        if collaboration:
            collaboration = True if collaboration == "true" else False
            queryset = queryset.filter(collaboration=collaboration)
        queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.distinct()

        return self.paginate(queryset.order_by("repeat_cycle", "-open_count"))

    def post(self, request):

        if self.user.is_authenticated:
            data = self.data.copy()
            custom_privacy = data.get("custom_privacy", None)
            content_privacy = data.get("content_privacy", None)
            archived = data.get("archived", False)
            channel = data.get("channel", None)
            network = data.get("network", None)
            if network and not Network.objects.filter(uid=network).exists():
                raise ErrorBadRequest("'%s' is not a valid network" % network)
            network = Network.objects.get(uid=network)
            if channel:
                if not Channel.objects.filter(uid=channel).exists():
                    raise ErrorBadRequest("'%s' is not a valid sub network" % channel)
                else:
                    channel = Channel.objects.get(uid=channel)
                    if not channel.network == network:
                        raise ErrorCredentials()
                if not Member.objects.filter(
                    Q(network=network, user=self.user, state=Member.States.Active.value)
                    & Q(expires__isnull=True)
                    | Q(expires__gt=datetime.utcnow())
                ).exists():
                    raise ErrorPermissions()

                if not ChannelMember.objects.filter(
                    channel=channel,
                    member__user=self.user,
                    state=ChannelMember.States.Active.value,
                ).exists():
                    raise ErrorPermissions()

            collaboration = data.get("collaboration", True)
            if collaboration in ["True", "true", True, 1, "1"]:
                collaboration = True
            elif collaboration in ["False", "false", False, 0, "0"]:
                collaboration = False
            data["collaboration"] = collaboration
            if archived in ["True", "true", True, 1, "1"]:
                archived = True
            else:
                archived = False
            data["archived"] = archived

            form = FolderForm(data)

            if form.is_valid():
                folder = form.save()
                folder.user = self.user
                if channel:
                    folder.channel = channel
                folder.save()

                if not folder.custom_privacy:
                    folder.custom_privacy = custom_privacy
                if content_privacy:
                    folder.content_privacy = content_privacy
                folder.save()
                if folder.visible:
                    if folder.collaboration:
                        inappnotification_type = InAppNotificationType.objects.get(
                            slug="new-folder-with-collaboration"
                        )
                    else:
                        inappnotification_type = InAppNotificationType.objects.get(
                            slug="new-folder"
                        )
                    folder.create_inappnotifications(self.user, inappnotification_type)
                Post.create_folder_post(folder)
                folder.share_url = generate_branch_io_share_url(folder)
                folder.save()
                folder = Folder.objects.filter(uid=folder.uid).annotate_for_user(
                    self.user
                )[0]
                serializer = FolderSerializer(
                    instance=folder, network=self.network, user=self.user
                )
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class FolderForUserListView(FolderListView):
    """
    Lists all the folder associated with the user.

    url: alpha/users/<username>/folders/

    """

    fields = [
        {
            "name": "follow",
            "required": True,
            "description": "Follow",
            "schema": coreschema.Boolean(),
        },
        {
            "name": "archived",
            "required": False,
            "description": "Archived",
            "schema": coreschema.Boolean(),
        },
    ]

    field_definitions = []
    for field in fields:
        field_definitions.append(
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
        )

    schema = ManualSchema(fields=field_definitions)

    serializer_class = FolderListSerializer

    def get(self, request, username):
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        archived = request.GET.get("archived", False)
        # queryset = folders.filter(Q(custom_privacy__icontains=self.user.id) | Q(custom_privacy__isnull=True))
        # queryset = queryset.filter(user=self.user) | queryset.filter(visible=True)
        # Fulltext filter
        # queryset = author_folders | queryset
        params = self.request.GET

        # channel_uid = params.get("channel", None)
        network = params.get("network", None)
        collaboration = params.get("collaboration", None)
        if network:
            network = get_object_or_404(Network, uid=network)
        else:
            network = self.network
        if not network:
            raise ErrorBadRequest("network should be included")
        if archived:
            queryset = Folder.archived_objects.filter(
                network=network, user=user, issue_collection=False
            )
        else:
            queryset = Folder.active_objects.filter(
                network=network, user=user, issue_collection=False
            )
        if "role" in params:
            search_pattern = '"role": "%s"' % (params["role"])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        query = params.get("query", "")
        channel = params.get("channel", "")
        if query:
            queryset = queryset.filter(name__icontains=query)
        if collaboration:
            collaboration = True if collaboration == "true" else False
            queryset = queryset.filter(collaboration=collaboration)
        if channel and Channel.objects.filter(uid=channel).exists():
            queryset = queryset.filter(channel_id=channel)
        queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.distinct()

        return self.paginate(queryset.order_by("repeat_cycle", "-open_count"))

    def post(self, request, username):
        print("request.data", request.data)
        profile = get_object_or_404(Profile, uid=username)
        print("profddddddddddddddddddddile", profile)
        user = profile.user
        folder = self.data.get("folder")
        archived = self.data.get("archived", False)

        follow = self.data.get("follow", True)
        if follow in ["True", "true", True, 1, "1"]:
            follow = True
        elif follow in ["False", "false", False, 0, "0"]:
            follow = False

        if archived:
            queryset = Folder.archived_objects
        else:
            queryset = Folder.active_objects

        if folder and not queryset.filter(uid=folder).exists():
            raise ErrorBadRequest()
        folder = queryset.filter(uid=folder).first()
        if follow and user not in folder.following_users.all():
            folder.following_users.add(user)
        elif not follow and user in folder.following_users.all():
            folder.following_users.remove(user)
        folder = queryset.filter(uid=folder.uid).annotate_for_user(self.user)[0]
        serializer = FolderSerializer(
            instance=folder, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class FolderDetailView(FolderListView):
    """
    Provides the detail of folder.

    url: alpha/folders/<folder_uid>/

    form: folders.forms.FolderForm

    """

    serializer_class = FolderSerializer

    def check_resource_ownership(self, folder):
        """Makes sure the current user has access to the resource."""

        if not self.user.is_authenticated:
            raise ErrorCredentials()

        if self.user != folder.user:
            raise ErrorPermissions()

        return

    def get(self, request, folder_uid):
        folders = Folder.objects

        folder = get_object_or_404(folders, pk=folder_uid)
        if not self.check_folder_credentials(folder):
            raise ErrorCredentials()
        queryset = folders.filter(
            uid=folder_uid, visible_users__contains=[self.user.id]
        ).annotate_for_user(self.user)
        # if folder.network and Member.objects.filter(network=folder.network, user=self.user).exists():
        #     member = Member.objects.filter(network=folder.network, user=self.user).first()
        #     # if folder.user != self.user:
        #     #     queryset = get_privacy_filtered_results(member, queryset, self.user)
        folder = queryset.first()
        if not folder:
            raise ErrorPermissions()
        serializer = FolderSerializer(
            instance=folder, user=self.user, network=folder.network
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, folder_uid):
        archived = request.GET.get("archived", False)
        folders = Folder.objects

        folder = get_object_or_404(folders, pk=folder_uid)

        if not self.check_folder_credentials(folder):
            raise ErrorPermissions()

        self.check_resource_ownership(folder)
        data = self.data.copy()

        channel = data.get("channel", None)
        archived = data.get("archived", False)
        network = folder.network
        if channel:
            if not Channel.objects.filter(uid=channel).exists():
                raise ErrorBadRequest("'%s' is not a valid sub network" % channel)
            else:
                channel = Channel.objects.get(uid=channel)
                if not channel.network == network:
                    raise ErrorCredentials()
            if not Member.objects.filter(
                Q(network=network, user=self.user, state=Member.States.Active.value)
                & Q(expires__isnull=True)
                | Q(expires__gt=datetime.utcnow())
            ).exists():
                raise ErrorPermissions()

            if not ChannelMember.objects.filter(
                channel=channel,
                member__user=self.user,
                state=ChannelMember.States.Active.value,
            ).exists():
                raise ErrorPermissions()

        content_privacy = data.get("content_privacy", None)
        custom_privacy = data.get("custom_privacy", None)
        collaboration = data.get("collaboration", False)

        if collaboration in ["True", "true", True, 1, "1"]:
            collaboration = True
        elif collaboration in ["False", "false", False, 0, "0"]:
            collaboration = False
        data["collaboration"] = collaboration
        if archived in ["True", "true", True, 1, "1"]:
            archived = True
        elif archived in ["False", "false", False, 0, "0"]:
            archived = False
        data["archived"] = archived

        form = FolderForm(data, instance=folder)
        if form.is_valid():
            folder = form.save()
            folder.content_privacy = content_privacy
            folder.custom_privacy = custom_privacy
            folder.collaboration = collaboration
            if channel:
                folder.channel = channel
            else:
                folder.channel = None
            folder.save()
            folder.delete_from_cache()
            folder = folders.filter(uid=folder_uid).annotate_for_user(self.user)[0]
            serializer = FolderSerializer(instance=folder, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            raise ErrorBadRequest(form.errors)

    def delete(self, request, folder_uid):
        folders = Folder.objects

        folder = get_object_or_404(folders, pk=folder_uid)
        if not self.check_folder_credentials(folder):
            raise ErrorPermissions()
        folder.delete()
        InAppNotifications.objects.filter(
            content_type=ContentType.objects.get_for_model(folder),
            content_uid=folder.uid,
        ).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FolderContentsView(FolderListView):
    """
    Lists all the contents associated with the folder.
    url: alpha/folders/<folder_uid>/contents/
    """

    fields = [
        {
            "name": "content_type",
            "required": False,
            "description": "Content Type",
            "schema": coreschema.String(),
        },
        {
            "name": "content_uid",
            "required": False,
            "description": "content uid",
            "schema": coreschema.String(),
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

    serializer_class = PostSerializer

    def get(self, request, folder_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        archived = request.GET.get("archived", False)
        if archived:
            folders = Folder.archived_objects
        else:
            folders = Folder.active_objects

        folder = get_object_or_404(folders, pk=folder_uid)
        if self.check_folder_credentials(folder):
            queryset = folder.attachments
            params = self.request.GET
            query = params.get("query", None)
            channel_uid = params.get("channel", None)
            if query:
                queryset = queryset.fulltext(query)
            member = None
            if folder.network:
                network = folder.network
                member = Member.objects.filter(network=network, user=self.user).first()
                queryset = get_privacy_filtered_results(
                    member, queryset, self.user, channel_uid
                )
            else:
                queryset = queryset.filter(
                    Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                    | Q(custom_privacy__icontains=self.user.id)
                    | Q(user=self.user)
                )
            post_uids = queryset.values_list("content_uid", flat=True)
            queryset = Post.objects.filter(uid__in=post_uids)
            queryset = queryset.annotate_for_user(self.user)
            return self.paginate(queryset)
        else:
            raise ErrorPermissions()

    def post(self, request, folder_uid):
        data = self.data.copy()
        archived = data.get("archived", False)
        if archived:
            folders = Folder.archived_objects
        else:
            folders = Folder.active_objects

        folder = get_object_or_404(folders, pk=folder_uid)
        if self.check_folder_credentials(folder):
            if not folder.collaboration and folder.user != self.user:
                raise ErrorCredentials()
            content = None
            content_type = data.get("content_type", "")
            content_pk = data.get("content_uid", "")
            content_type = ContentType.objects.filter(model=content_type).first()
            if not content_type:
                raise ErrorBadRequest(_("Invalid contentType"))
            else:
                content = (
                    content_type.model_class().objects.filter(pk=content_pk).first()
                )
                if not content:
                    raise ErrorBadRequest(_("Invalid contentType and contentUid pairs"))
            if not FolderContents.objects.filter(
                folder=folder, content_type=content_type, content_uid=content.pk
            ).exists():
                attachment = FolderContents(
                    folder=folder, content=content, user=self.user
                )
                attachment.content_privacy = content.content_privacy
                attachment.custom_privacy = content.custom_privacy
                attachment.channel = content.channel
                if isinstance(content, Issue):
                    content.folder = folder
                    content.save()
                attachment.save()
                if folder.visible and folder.collaboration:
                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="folder-content-added"
                    )
                    attachment.create_inappnotifications(
                        self.user, inappnotification_type
                    )
            else:
                raise ErrorBadRequest(_("Content already exists in folder"))
            folder.delete_from_cache()
            folder = folders.filter(uid=folder_uid).annotate_for_user(self.user)[0]
            serializer = FolderSerializer(instance=folder, user=self.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        else:
            raise ErrorPermissions()

    def delete(self, request, folder_uid):
        params = self.request.GET
        archived = params.get("archived", False)
        if archived:
            folders = Folder.archived_objects
        else:
            folders = Folder.active_objects

        folder = get_object_or_404(folders, pk=folder_uid)
        if self.check_folder_credentials(folder):
            content_type = params.get("contentType", "")
            content_pk = params.get("contentUid", "")
            content_type = ContentType.objects.filter(model=content_type).first()
            if not content_type:
                raise ErrorBadRequest(_("Invalid contentType"))
            else:
                content = (
                    content_type.model_class().objects.filter(pk=content_pk).first()
                )
                if not content:
                    raise ErrorBadRequest(_("Invalid contentType and contentUid pairs"))
            attachment = FolderContents.objects.filter(
                folder=folder, content_type=content_type, content_uid=content_pk
            ).first()
            if attachment and (
                attachment.user == self.user or folder.user == self.user
            ):
                attachment.delete()
                folder.delete_from_cache()
                InAppNotifications.objects.filter(
                    content_type=ContentType.objects.get_for_model(attachment),
                    content_uid=attachment.uid,
                ).delete()
                if folder.visible and folder.collaboration:
                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="folder-content-removed"
                    )
                    folder.create_inappnotifications(self.user, inappnotification_type)
            else:
                raise ErrorCredentials()
            return Response(status=status.HTTP_204_NO_CONTENT)


class IssueCollectionsListView(BaseView):
    """
    Lists all the issue collections.

    url: alpha/networks/<network_uid>/issue_collections/
    """

    serializer_class = FolderListSerializer

    def check_folder_credentials(self, folder):

        if folder.user == self.user:
            return True

        if not self.user.is_authenticated:
            raise ErrorCredentials()
        # May need a work around here
        # if not folder.collaboration and folder.user != self.user:
        #     raise ErrorCredentials()
        if folder.channel and self.user == folder.channel.moderator:
            return True
        if folder.collaboration:
            if folder.custom_privacy and self.user.id not in folder.custom_privacy:
                raise ErrorCredentials()
            if folder.network_id and folder.content_privacy:
                folders = Folder.objects.filter(uid=folder.uid)
                network = folder.network_id
                member = Member.objects.filter(
                    user=self.user, network__uid=network
                ).first()
                if not member:
                    raise ErrorCredentials()
                if member.content_privacy_conditions:
                    folders = folders.filter(
                        Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                        | member.content_privacy_conditions
                        | Q(custom_privacy__icontains=member.user_id)
                    )

                    if folder not in folders:
                        raise ErrorCredentials()
        else:
            if not folder.content_privacy and not folder.custom_privacy:
                return True

        return True

    def get(self, request, network_uid):
        collaboration = self.request.GET.get("collaboration", None)
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        network = get_object_or_404(Network.objects.only("uid"), uid=network_uid)
        archived = request.GET.get("archived", False)
        if archived:
            folders = Folder.archived_objects
        else:
            folders = Folder.active_objects
        queryset = folders.filter(
            network=network, issue_collection=True, visible_users__contains=[self.user.id]
        )
        # author_folders = folders.filter(user=self.user)
        # queryset = folders.filter(Q(custom_privacy__icontains=self.user.id) | Q(custom_privacy__isnull=True))
        queryset = queryset.filter(user=self.user) | queryset.filter(visible=True)

        # Fulltext filter
        params = self.request.GET

        # network = params.get('network', None)
        # channel_uid = params.get("channel", None)
        collaboration = params.get("collaboration", None)
        member = Member.objects.filter(user=self.user, network=network).first()
        if not member:
            raise ErrorPermissions()
        # queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)
        # queryset = queryset | author_folders

        if "role" in params:
            search_pattern = '"role": "%s"' % (params["role"])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        if "status" in params:
            status = params.get("status")
            queryset = queryset.filter(slug__icontains=status)
        if "product" in params:
            product = params.get("product")
            queryset = queryset.filter(slug__icontains=product)

        query = params.get("query", "")
        if query:
            queryset = queryset.filter(name__icontains=query)
        if collaboration:
            collaboration = True if collaboration == "true" else False
            queryset = queryset.filter(collaboration=collaboration)

        in_progess_collection = queryset.filter(
            slug__icontains="in_progress"
        ).annotate_for_user(self.user)
        open_collection = queryset.filter(slug__icontains="open").annotate_for_user(
            self.user
        )
        fixed_collection = queryset.filter(slug__icontains="fixed").annotate_for_user(
            self.user
        )
        closed_collection = queryset.filter(slug__icontains="closed").annotate_for_user(
            self.user
        )
        pool_collection = queryset.filter(slug__icontains="pool").annotate_for_user(
            self.user
        )
        released_collection = queryset.filter(
            slug__icontains="released"
        ).annotate_for_user(self.user)

        queryset = list(
            chain(
                in_progess_collection,
                open_collection,
                fixed_collection,
                closed_collection,
                pool_collection,
                released_collection,
            )
        )
        # queryset = queryset.distinct()

        return self.paginate(queryset)


class IssueCollectionsContentsView(IssueCollectionsListView):
    """
    Lists all the contents associated with the folder.
    url: alpha/networks/<network_uid>/issue_collections/<collection_uid>/
    """

    fields = [
        {
            "name": "content_type",
            "required": False,
            "description": "Content Type",
            "schema": coreschema.String(),
        },
        {
            "name": "content_uid",
            "required": False,
            "description": "content uid",
            "schema": coreschema.String(),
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

    serializer_class = IssueSerializer

    def get(self, request, network_uid, folder_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        folders = Folder.objects

        folder = get_object_or_404(folders, pk=folder_uid)
        if self.check_folder_credentials(folder):
            post_uids = folder.attachments.values_list("content_uid", flat=True)
            queryset = Issue.objects.filter(visible_users__contains=[self.user.id]).filter(
                Q(uid__in=post_uids) | Q(folder=folder)
            )
            params = self.request.GET
            query = params.get("query", None)
            # channel_uid = params.get("channel", None)
            if query:
                queryset = queryset.fulltext(query)
            if folder.network_id:
                network = folder.network_id
                if not Member.objects.filter(
                    network__uid=network, user=self.user
                ).exists():
                    raise ErrorCredentials()

                # queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)

            # else:
            #     queryset = queryset.filter(Q(content_privacy__isnull=True, custom_privacy__isnull=True) |
            #                                Q(custom_privacy__icontains=self.user.id) |
            #                                Q(user=self.user))
            if folder.archived:
                products = Product.archived_objects.filter(
                    visible_users__contains=[self.user.id]
                )
                projects = Project.archived_objects.filter(
                    visible_users__contains=[self.user.id]
                )
            else:
                products = Product.active_objects.filter(visible_users__contains=[self.user.id])
                projects = Project.active_objects.filter(visible_users__contains=[self.user.id])

            # products = get_privacy_filtered_results(member, product_qs, self.user, channel_uid)
            # projects = get_privacy_filtered_results(member, project_qs, self.user, channel_uid)
            queryset = queryset.filter(
                Q(product__isnull=True) | Q(product__in=products)
            )
            queryset = queryset.filter(
                Q(project__isnull=True) | Q(project__in=projects)
            )
            queryset = queryset.distinct()
            queryset = queryset.order_by("priority", "-modified")
            queryset = queryset.annotate_for_user(self.user)
            return self.paginate(queryset)
        else:
            raise ErrorPermissions()

    def post(self, request, network_uid, folder_uid):
        folders = Folder.objects

        folder = get_object_or_404(folders, pk=folder_uid)
        if self.check_folder_credentials(folder):
            if not folder.collaboration and folder.user != self.user:
                raise ErrorCredentials()
            data = self.data.copy()
            content = None
            content_type = data.get("content_type", "")
            content_pk = data.get("content_uid", "")
            content_type = ContentType.objects.filter(model=content_type).first()
            if not content_type:
                raise ErrorBadRequest(_("Invalid contentType"))
            else:
                content = (
                    content_type.model_class().objects.filter(pk=content_pk).first()
                )
                if not content:
                    raise ErrorBadRequest(_("Invalid contentType and contentUid pairs"))
            if not FolderContents.objects.filter(
                folder=folder, content_type=content_type, content_uid=content.pk
            ).exists():
                attachment = FolderContents(
                    folder=folder, content=content, user=self.user
                )
                attachment.content_privacy = content.content_privacy
                attachment.custom_privacy = content.custom_privacy
                attachment.channel = content.channel
                attachment.save()
                if isinstance(content, Issue):
                    content.folder = folder
                    content.save()
            else:
                raise ErrorBadRequest(_("Content already exists in folder"))
            folder.delete_from_cache()
            folder = folders.filter(uid=folder.uid).annotate_for_user(self.user)[0]

            serializer = IssueSerializer(
                instance=content, network=self.network, user=self.user
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        else:
            raise ErrorPermissions()

    def delete(self, request, network_uid, folder_uid):
        params = self.request.GET
        folder = get_object_or_404(Folder, uid=folder_uid)
        if self.check_folder_credentials(folder):
            content_type = params.get("content_type", "")
            content_pk = params.get("content_uid", "")
            content_type = ContentType.objects.filter(model=content_type).first()
            if not content_type:
                raise ErrorBadRequest(_("Invalid contentType"))
            else:
                content = (
                    content_type.model_class().objects.filter(pk=content_pk).first()
                )
                if not content:
                    raise ErrorBadRequest(_("Invalid contentType and contentUid pairs"))
            attachment = FolderContents.objects.filter(
                folder=folder, content_type=content_type, content_uid=content_pk
            ).first()
            if attachment and (
                attachment.user == self.user or folder.user == self.user
            ):
                attachment.delete()
                folder.delete_from_cache()
            else:
                raise ErrorCredentials()
            return Response(status=status.HTTP_204_NO_CONTENT)


# class ArchivedFoldersListView(BaseView):
#     """
#     Lists all the issue collections.

#     url: alpha/networks/<network_uid>/archived_folder/
#     """

#     serializer_class = FolderSerializer

#     def get(self, request, network_uid):
#         collaboration = self.request.GET.get('collaboration', None)
#         if not self.user.is_authenticated:
#             raise ErrorPermissions()

#         network = get_object_or_404(Network.objects.only('uid'), uid=network_uid)
#         folders = Folder.archived_objects.filter(network=network, issue_collection=True)
#         author_folders = folders.filter(user=self.user)
#         queryset = folders.filter(Q(custom_privacy__icontains=self.user.id) | Q(custom_privacy__isnull=True))
#         queryset = queryset.filter(user=self.user) | queryset.filter(visible=True)

#         # Fulltext filter
#         params = self.request.GET

#         # network = params.get('network', None)
#         channel_uid = params.get("channel", None)
#         collaboration = params.get('collaboration', None)
#         member = Member.objects.filter(user=self.user, network=network).first()
#         if not member:
#             raise ErrorPermissions()
#         queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)
#         queryset = queryset | author_folders

#         if 'role' in params:
#             search_pattern = '"role": "%s"' % (params['role'])
#             queryset = queryset.filter(content_privacy__icontains=search_pattern)

#         if 'status' in params:
#             status = params.get('status')
#             queryset = queryset.filter(slug__icontains=status)
#         if 'product' in params:
#             product = params.get('product')
#             queryset = queryset.filter(slug__icontains=product)

#         query = params.get('query', '')
#         if query:
#             queryset = queryset.filter(name__icontains=query)
#         if collaboration:
#             collaboration = True if collaboration == 'true' else False
#             queryset = queryset.filter(collaboration=collaboration)

#         in_progess_collection = queryset.filter(slug__icontains='in_progress').annotate_for_user(self.user)
#         open_collection = queryset.filter(slug__icontains='open').annotate_for_user(self.user)
#         fixed_collection = queryset.filter(slug__icontains='fixed').annotate_for_user(self.user)
#         closed_collection = queryset.filter(slug__icontains='closed').annotate_for_user(self.user)
#         pool_collection = queryset.filter(slug__icontains='pool').annotate_for_user(self.user)
#         released_collection = queryset.filter(slug__icontains='released').annotate_for_user(self.user)

#         queryset = list(chain(in_progess_collection, open_collection, fixed_collection,
#                         closed_collection, pool_collection, released_collection))
#         # queryset = queryset.distinct()

#         return self.paginate(queryset)


class FoldersListCountView(BaseView):
    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        network = get_object_or_404(Network.objects.only("uid"), uid=network_uid)
        folders = Folder.archived_objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )
        author_folders = folders.filter(user=self.user)
        queryset = folders.filter(
            Q(custom_privacy__icontains=self.user.id) | Q(custom_privacy__isnull=True)
        )
        queryset = queryset.filter(visible=True)

        # Fulltext filter
        # params = self.request.GET

        # network = params.get('network', None)
        # channel_uid = params.get("channel", None)
        member = Member.objects.filter(user=self.user, network=network).first()
        if not member:
            raise ErrorPermissions()
        # queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)
        queryset = queryset | author_folders

        data = {"archived_counts": queryset.count()}
        return Response(data, status=status.HTTP_200_OK)