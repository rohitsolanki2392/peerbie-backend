import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from itertools import chain
from datetime import datetime
from django.conf import settings
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User
from api.views import BaseView
from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorContentArchived
from notifications.models import InAppNotificationType, InAppNotifications
from utils.views.branchio import generate_branch_io_share_url

from rest_framework.response import Response
from rest_framework import status

from generic.models import Invite
from posts.models import Post
from ..models import Network, Member, Channel, ChannelMember
from ..forms import ChannelForm
from issues.models import ToDo
from folders.models import ToDoList
from networks.tasks import update_visible_contents_of_channel

# from users.models import ContactInformation, Tag
from ..serializers import ChannelSerializer, ChannelMemberSerializer, MemberSerializer
from utils.helpers import update_visible_users_with_member_creation


WEBUSERNAME = settings.WEBUSERNAME

web_user = User.objects.get(username=WEBUSERNAME)


class ChannelListView(BaseView):
    """
    Lists all the channels of the network with given network uid.

    filter -- Filter channels with given query

    url: alpha/networks/<network_uid>/channels/

    form: networks.forms.ChannelForm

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
    ]
    for f in ChannelForm().fields:
        fields.append(
            {
                "name": f,
                "required": ChannelForm().fields[f].required,
                "description": ChannelForm().fields[f].help_text,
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

    serializer_class = ChannelSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network.objects.only("uid"), pk=network_uid)
        archived = request.GET.get("archived", False)
        if archived:
            channels = Channel.archived_objects
            queryset = Channel.archived_objects.filter(network=network)
        else:
            channels = Channel.objects
            queryset = Channel.objects.filter(network=network)
        hidden_channels = queryset.filter(
            access=Channel.AccessTypes.Hidden.value
        ).values_list("uid", flat=True)
        queryset = queryset.exclude(access=Channel.AccessTypes.Hidden.value)
        if self.user.is_authenticated:
            hidden_networks = channels.filter(
                uid__in=ChannelMember.objects.filter(
                    member__user=self.user, channel__uid__in=hidden_channels
                ).values_list("channel__uid", flat=True)
            )
            queryset = hidden_networks | queryset

            if Member.objects.filter(
                Q(network=network, user=self.user, state=Member.States.Active.value)
                & Q(expires__isnull=True)
                | Q(expires__gt=datetime.utcnow())
            ).exists():
                member = Member.objects.filter(
                    Q(network=network, user=self.user, state=Member.States.Active.value)
                    & Q(expires__isnull=True)
                    | Q(expires__gt=datetime.utcnow())
                ).first()
                if member and member.content_privacy_conditions:
                    # if member.role.slug == 'external':
                    #     queryset = queryset.filter(Q(content_privacy__role='external') |
                    #                                Q(custom_privacy__icontains=member.user.id))
                    # else:
                    queryset = queryset.filter(
                        Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                        | member.content_privacy_conditions
                        | Q(custom_privacy__icontains=member.user.id)
                    )
                else:
                    queryset = queryset.filter(
                        Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                        | Q(custom_privacy__icontains=self.user.id)
                        | Q(moderator=self.user)
                    )

        query = self.request.GET.get("query", "")
        # queryset1 = queryset.filter(channel__isnull=True)
        # queryset = queryset.exclude(channel__isnull=True)

        admin_channels = (
            channels.filter(network=network, moderator=self.user)
            .select_related("logo", "moderator", "network")
            .order_by("name")
            .annotate_for_user(self.user)
        )
        channels_uids = ChannelMember.objects.filter(
            state=ChannelMember.States.Active.value,
            channel__network=network,
            member__user=self.user,
        ).values_list("channel_id", flat=True)
        member_channels = (
            channels.exclude(uid__in=admin_channels.values_list("uid", flat=True))
            .filter(uid__in=channels_uids)
            .select_related("logo", "moderator", "network")
            .order_by("name")
            .annotate_for_user(self.user)
        )
        other_channels = (
            queryset.filter(
                access__in=[
                    Channel.AccessTypes.Open.value,
                    Channel.AccessTypes.Closed.value,
                ]
            )
            .exclude(uid__in=admin_channels.values_list("uid", flat=True))
            .exclude(uid__in=member_channels.values_list("uid", flat=True))
            .select_related("logo", "moderator", "network")
            .order_by("name")
            .annotate_for_user(self.user)
        )

        if query:
            admin_channels = admin_channels.fulltext(query)
            member_channels = member_channels.fulltext(query)
            other_channels = other_channels.fulltext(query)
        queryset = list(chain(admin_channels, member_channels, other_channels))
        return self.paginate(queryset)

    def post(self, request, network_uid):

        # Load the resource
        network = get_object_or_404(Network, pk=network_uid)
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        if not Member.objects.filter(
            network=network, user=self.user, state=Member.States.Active.value
        ).exists():
            raise ErrorPermissions()
        if "access" in self.data and self.data["access"] == 4:
            if self.user != network.admin:
                raise ErrorPermissions()
        name = self.data.get("name")
        if Channel.objects.filter(name=name, network=network).exists():
            raise ErrorBadRequest("Channel with same name already exists")
        form = ChannelForm(self.data)
        archived = self.data.get("archived", False)

        if form.is_valid():

            channel = form.save()
            channel.network = network
            channel.moderator = self.user
            custom_privacy = self.data.get("custom_privacy", None)
            if archived in ["True", "true", True, 1, "1"]:
                channel.archived = True
            else:
                channel.archived = False
            if custom_privacy:
                # if not custom_privacy.startswith('['):
                #     tag = Tag.objects.filter(user=self.user, label=custom_privacy).first()
                #     if tag:
                #         user_ids = ContactInformation.objects.filter(tags=tag, imported_users=self.user).values_list(
                #             'user_contact__user_id', flat=True)
                #         custom_privacy = str([id for id in user_ids if id])
                channel.custom_privacy = custom_privacy

            if not channel.custom_privacy:
                channel.custom_privacy = custom_privacy

            if self.data.get("content_privacy", None):
                channel.content_privacy = self.data.get("content_privacy")

            channel.save()
            channel.share_url = generate_branch_io_share_url(channel)
            form.save_m2m(channel)
            channel.save()
            member = Member.objects.filter(
                network=channel.network,
                user=channel.moderator,
                state=Member.States.Active.value,
            )[0]
            channel_member = ChannelMember(member=member, channel=channel)
            channel_member.save()
            channel.delete_from_cache()
            channel_member.delete_from_cache()
            channel_member.member.delete_from_cache()
            channel_member.member.user.profile.delete_from_cache()
            update_visible_users_with_member_creation.delay(
                str(member.uid), channel_uid=channel.uid
            )
            Post.create_channel_post(channel)
            inappnotification_type = InAppNotificationType.objects.get(slug='new-channel-member')
            channel_member.create_inappnotifications(inappnotification_type, user=self.user)
            channel = Channel.all_objects.filter(uid=channel.uid).annotate_for_user(
                self.user
            )[0]
            serializer = ChannelSerializer(instance=channel)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        else:
            raise ErrorBadRequest(form.errors)


class ChannelDetailView(ChannelListView):

    """
    Provides the detail of channel of the network with given network uid and channel uid.

    url: alpha/channels/<channel_uid>/

    form: networks.forms.ChannelForm

    """

    serializer_class = ChannelSerializer

    def load_and_check_ownership(self, channel_uid):
        """
        Loads database objects and checks ownership.
        """
        channel = get_object_or_404(Channel.all_objects.all(), pk=channel_uid)
        # if not Member.objects.filter(
        #         network=channel.network, type=Member.Types.Admin.value,
        #         user=self.user).exists() or not (self.user == channel.moderator):
        #     raise ErrorPermissions()
        if not (
            Member.objects.filter(
                network=channel.network, type=Member.Types.Admin.value, user=self.user
            ).exists()
            or channel.network.admin == self.user
            or self.user == channel.moderator
        ):
            raise ErrorPermissions()
        return channel

    def get(self, request, channel_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        channel = get_object_or_404(Channel.all_objects.all(), pk=channel_uid)

        member = None
        if Member.objects.filter(
            Q(network=channel.network, user=self.user, state=Member.States.Active.value)
            & Q(expires__isnull=True)
            | Q(expires__gt=datetime.utcnow())
        ).exists():
            member = Member.objects.filter(
                Q(
                    network=channel.network,
                    user=self.user,
                    state=Member.States.Active.value,
                )
                & Q(expires__isnull=True)
                | Q(expires__gt=datetime.utcnow())
            )[0]

        # if web_user == self.user:
        #     return channel.simplified_for_user(self.user)

        if channel.access == Channel.AccessTypes.Hidden.value:
            if (
                not member
                or not ChannelMember.objects.filter(
                    channel=channel, member=member
                ).exists()
            ):
                raise ErrorPermissions()
        channel = Channel.all_objects.filter(uid=channel.uid).annotate_for_user(
            self.user
        )[0]
        channel.delete_from_cache()
        serializer = ChannelSerializer(instance=channel)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def put(self, request, channel_uid):

        channel = self.load_and_check_ownership(channel_uid)
        form = ChannelForm(self.data, instance=channel)
        archived = self.data.get("archived", False)
        if form.is_valid():
            channel = form.save()
            if archived in ["True", "true", True, 1, "1"]:
                channel.archived = True
            else:
                channel.archived = False
            channel.content_privacy = self.data.get("content_privacy", None)
            channel.custom_privacy = self.data.get("custom_privacy", None)
            channel.save()
            form.save_m2m(channel)
            channel.save()
            channel.delete_from_cache()
            channel = Channel.all_objects.filter(uid=channel.uid).annotate_for_user(
                self.user
            )[0]
            serializer = ChannelSerializer(instance=channel)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        else:
            raise ErrorBadRequest(form.errors)

    def delete(self, request, channel_uid):
        channel = self.load_and_check_ownership(channel_uid)
        # Offer.objects.filter(channel=channel).delete()
        # Event.objects.filter(channel=channel).delete()
        # Question.objects.filter(channel=channel).delete()
        for post in Post.objects.filter(channel=channel):
            post.choices.all().delete()
            post.delete()
        ToDo.objects.filter(channel=channel).delete()
        ToDoList.objects.filter(channel=channel).delete()
        InAppNotifications.objects.filter(channel=channel).delete()
        for channel_member in ChannelMember.objects.filter(channel=channel):
            member = channel_member.member
            channel_member.delete()
            update_visible_contents_of_channel.delay(
                str(channel_member.channel_id), channel_member.member.user_id
            )
            if (
                member.role.slug == "external"
                and not ChannelMember.objects.filter(member=member).exists()
            ):
                member.delete()
        channel.delete_from_cache()
        channel.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChannelMemberListView(BaseView):
    """
    Lists all the members of the channel with given channel uid.
    Note: POST only accepts parameter user = username of member, state of memberships is defined by subgroup privacy
    params -- user = username for POST

    url: alpha/channels/<channel_uid/members/

    """

    fields = [
        {
            "name": "user",
            "required": False,
            "description": "Usernames separated by '|'",
            "schema": coreschema.String(),
        },
        {
            "name": "action",
            "required": False,
            "description": "Action",
            "schema": coreschema.String(),
        },
        {
            "name": "delete_users",
            "required": False,
            "description": "Usernames separated by '|'",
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

    serializer_class = ChannelMemberSerializer

    def get(self, request, channel_uid):

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        channel = get_object_or_404(Channel.all_objects.all(), pk=channel_uid)

        member = None
        if Member.objects.filter(
            Q(network=channel.network, user=self.user, state=Member.States.Active.value)
            & Q(expires__isnull=True)
            | Q(expires__gt=datetime.utcnow())
        ).exists():
            member = Member.objects.filter(
                Q(
                    network=channel.network,
                    user=self.user,
                    state=Member.States.Active.value,
                )
                & Q(expires__isnull=True)
                | Q(expires__gt=datetime.utcnow())
            )[0]

        if member is None:
            raise ErrorPermissions()

        if channel.access == Channel.AccessTypes.Hidden.value:
            if (
                not member
                or not ChannelMember.objects.filter(
                    channel=channel, member=member
                ).exists()
            ):
                raise ErrorPermissions()
        state = self.request.GET.get("state", None)
        if state:
            queryset = ChannelMember.objects.filter(
                channel=channel, state=ChannelMember.States.from_slug(state)
            )
        else:
            queryset = ChannelMember.objects.filter(channel=channel)
        # queryset = queryset.exclude(channel__access=Channel.AccessTypes.External.value)
        # queryset.weighted_by_type().order_by('weight_type')
        queryset = queryset.select_related("member", "member__user", "member__network")
        return self.paginate(queryset)

    def post(self, request, channel_uid):

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        channel = get_object_or_404(Channel, pk=channel_uid)

        # if channel.access == Channel.AccessTypes.External.value and self.user != channel.moderator:
        #     raise ErrorPermissions()
        if channel.archived:
            raise ErrorContentArchived()

        username = self.data.get("user", None)
        action = self.data.get("action", "normal")
        action = (
            ChannelMember.Types.Admin.value
            if action == "admin"
            else ChannelMember.Types.Normal.value
        )
        channel_member = ChannelMember.objects.filter(
            channel=channel, member__user=self.user
        ).first()
        delete_users = self.data.get("delete_users", None)
        if self.user == channel.moderator or (
            channel_member and channel_member.type == ChannelMember.Types.Admin.value
        ):
            result = []
            if username:
                usernames = [i.strip() for i in username.split("|")]
                users = User.objects.filter(profile__uid__in=usernames)
                for user in users:
                    member = Member.objects.filter(
                        Q(
                            network=channel.network,
                            user=user,
                            state=Member.States.Active.value,
                        )
                        & Q(expires__isnull=True)
                        | Q(expires__gt=datetime.utcnow())
                    ).first()
                    if member:
                        if not ChannelMember.objects.filter(
                            channel=channel, member=member
                        ):
                            channel_member = ChannelMember(
                                channel=channel,
                                member=member,
                                state=ChannelMember.States.Active.value,
                                type=action,
                            )
                            channel_member.save()
                            update_visible_users_with_member_creation.delay(
                                str(member.uid), channel_uid=channel.uid
                            )

                            if Invite.objects.filter(
                                user__isnull=True,
                                method_value=member.user.profile.uid,
                                context_id=channel.uid,
                                context=Invite.ContextTypes.CHANNEL.value,
                                state=Invite.States.ACTIVE.value,
                            ).exists():
                                Invite.objects.filter(
                                    user__isnull=True,
                                    method_value=member.user.profile.uid,
                                    context_id=channel.uid,
                                    context=Invite.ContextTypes.CHANNEL.value,
                                    state=Invite.States.ACTIVE.value,
                                ).update(user=member.user)

                            if Invite.objects.filter(
                                user=member.user,
                                context_id=channel.uid,
                                context=Invite.ContextTypes.CHANNEL.value,
                                state=Invite.States.ACTIVE.value,
                            ).exists():

                                invite = (
                                    Invite.objects.filter(
                                        user=member.user,
                                        context_id=channel.uid,
                                        context=Invite.ContextTypes.CHANNEL.value,
                                        state=Invite.States.ACTIVE.value,
                                    )
                                    .order_by("created")
                                    .first()
                                )

                                if (
                                    invite
                                    and Member.objects.filter(
                                        user=invite.invited_user, network=member.network
                                    ).exists()
                                ):
                                    member.referred_object = Member.objects.filter(
                                        user=invite.invited_user, network=member.network
                                    ).first()
                                    member.save()
                                Invite.objects.filter(
                                    user=member.user,
                                    context_id=channel.uid,
                                    context=Invite.ContextTypes.CHANNEL.value,
                                    state=Invite.States.ACTIVE.value,
                                ).update(state=Invite.States.ARCHIVED.value)

                            result.append(
                                ChannelMemberSerializer(instance=channel_member).data
                            )

                            inappnotification_type = InAppNotificationType.objects.get(
                                slug="new-channel-member-by-admin"
                            )
                            channel_member.create_inappnotifications(
                                inappnotification_type, user=channel.moderator
                            )
            if delete_users:
                delete_users = [i.strip() for i in delete_users.split("|")]
                user_ids = User.objects.filter(
                    profile__uid__in=delete_users
                ).values_list("id", flat=True)
                for channel_member in ChannelMember.objects.filter(
                    channel=channel, member__user__id__in=user_ids
                ).select_related("member"):
                    member = channel_member.member
                    channel_member.delete()
                    update_visible_contents_of_channel.delay(
                        str(channel_member.channel_id), channel_member.member.user_id
                    )
                    if (
                        member.role.slug == "external"
                        and not ChannelMember.objects.filter(member=member).exists()
                    ):
                        member.delete()
            return Response(result, status=status.HTTP_200_OK)

        else:
            user = User.objects.get(profile__uid=username)
            member = None
            if Member.objects.filter(
                Q(network=channel.network, user=user, state=Member.States.Active.value)
                & Q(expires__isnull=True)
                | Q(expires__gt=datetime.utcnow())
            ).exists():
                member = Member.objects.filter(
                    Q(
                        network=channel.network,
                        user=user,
                        state=Member.States.Active.value,
                    )
                    & Q(expires__isnull=True)
                    | Q(expires__gt=datetime.utcnow())
                )[0]

            if member is None:
                raise ErrorPermissions()
            if channel.access == Channel.AccessTypes.Hidden.value:
                if channel.moderator == self.user:
                    if not ChannelMember.objects.filter(
                        channel=channel, member=member
                    ).exists():
                        channel_member = ChannelMember(
                            channel=channel,
                            member=member,
                            state=ChannelMember.States.Active.value,
                            type=action,
                        )
                        channel_member.save()
                        update_visible_users_with_member_creation.delay(
                            str(member.uid), channel_uid=channel.uid
                        )
                        inappnotification_type = InAppNotificationType.objects.get(
                            slug="new-channel-member"
                        )
                        channel_member.create_inappnotifications(
                            inappnotification_type, user=self.user
                        )
                    else:
                        channel_member = ChannelMember.objects.filter(
                            channel=channel, member=member
                        ).first()
                else:
                    raise ErrorPermissions()
            elif channel.access == Channel.AccessTypes.Open.value:
                if not ChannelMember.objects.filter(
                    channel=channel, member=member
                ).exists():
                    channel_member = ChannelMember(
                        channel=channel,
                        member=member,
                        state=ChannelMember.States.Active.value,
                    )
                    channel_member.save()
                    update_visible_users_with_member_creation.delay(
                        str(member.uid), channel_uid=channel.uid
                    )

                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="new-channel-member"
                    )
                    channel_member.create_inappnotifications(
                        inappnotification_type, user=self.user
                    )
                else:
                    channel_member = ChannelMember.objects.filter(
                        channel=channel, member=member
                    ).first()
            elif channel.access == Channel.AccessTypes.Closed.value:
                if not ChannelMember.objects.filter(
                    channel=channel, member=member
                ).exists():
                    channel_member = ChannelMember(
                        channel=channel,
                        member=member,
                        state=ChannelMember.States.Requested.value,
                    )
                    channel_member.save()
                    update_visible_users_with_member_creation.delay(
                        str(member.uid), channel_uid=channel.uid
                    )

                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="new-channel-member-request"
                    )
                    channel_member.create_inappnotifications(
                        inappnotification_type, user=self.user
                    )
                else:
                    channel_member = ChannelMember.objects.filter(
                        channel=channel, member=member
                    ).first()
            elif channel.access == Channel.AccessTypes.External.value:
                # if member.role.slug == 'external':
                if not ChannelMember.objects.filter(
                    channel=channel, member=member
                ).exists():
                    channel_member = ChannelMember(
                        channel=channel,
                        member=member,
                        state=ChannelMember.States.Active.value,
                    )
                    channel_member.save()
                    update_visible_users_with_member_creation.delay(
                        str(member.uid), channel_uid=channel.uid
                    )

                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="new-channel-member"
                    )
                    channel_member.create_inappnotifications(
                        inappnotification_type, user=self.user
                    )
                else:
                    channel_member = ChannelMember.objects.filter(
                        channel=channel, member=member
                    ).first()

            if Invite.objects.filter(
                user__isnull=True,
                method_value=member.user.profile.uid,
                context_id=channel.uid,
                context=Invite.ContextTypes.CHANNEL.value,
                state=Invite.States.ACTIVE.value,
            ).exists():
                Invite.objects.filter(
                    user__isnull=True,
                    method_value=member.user.profile.uid,
                    context_id=channel.uid,
                    context=Invite.ContextTypes.CHANNEL.value,
                    state=Invite.States.ACTIVE.value,
                ).update(user=member.user)

            if Invite.objects.filter(
                user=member.user,
                context_id=channel.uid,
                context=Invite.ContextTypes.CHANNEL.value,
                state=Invite.States.ACTIVE.value,
            ).exists():
                invite = (
                    Invite.objects.filter(
                        user=member.user,
                        context_id=channel.uid,
                        context=Invite.ContextTypes.CHANNEL.value,
                        state=Invite.States.ACTIVE.value,
                    )
                    .order_by("created")
                    .first()
                )

                if (
                    invite
                    and Member.objects.filter(
                        user=invite.invited_user, network=member.network
                    ).exists()
                ):
                    member.referred_object = Member.objects.filter(
                        user=invite.invited_user, network=member.network
                    ).first()
                    member.save()
            Invite.objects.filter(
                user=member.user,
                context_id=channel.uid,
                context=Invite.ContextTypes.CHANNEL.value,
                state=Invite.States.ACTIVE.value,
            ).update(state=Invite.States.ARCHIVED.value)

            if channel_member:
                channel.delete_from_cache()
                channel_member.delete_from_cache()
                channel_member.member.delete_from_cache()
                channel_member.member.user.profile.delete_from_cache()
                serializer = ChannelMemberSerializer(
                    instance=channel_member, network=self.network, user=self.user
                )
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            return Response({}, status=status.HTTP_200_OK)


class ChannelMemberUserListView(BaseView):
    """
    Lists all the channels of the network with where user is a member.

    url: alpha/users/<username>/memberships/<member_uid>/channels/

    """

    fields = [
        {
            "name": "channel_id",
            "required": True,
            "description": "Channel uid'",
            "schema": coreschema.String(),
        }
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

    serializer_class = ChannelSerializer

    def get(self, request, username, member_uid):
        user = User.objects.get(profile__uid=username)

        if not self.user.is_authenticated or self.user != user:
            raise ErrorPermissions()

        member = get_object_or_404(Member, pk=member_uid)
        archived = request.GET.get("archived", False)
        if archived:
            queryset = Channel.archived_objects.filter(network=member.network)
        else:
            queryset = Channel.objects.filter(network=member.network)
        if member and member.content_privacy_conditions:
            queryset = queryset.filter(
                Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                | member.content_privacy_conditions
                | Q(custom_privacy__icontains=self.user.id)
                | Q(moderator=self.user)
            )
        else:
            queryset = queryset.filter(
                Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                | Q(custom_privacy__icontains=self.user.id)
                | Q(moderator=self.user)
            )
        return self.paginate(queryset)

    def post(self, request, username, member_uid):
        user = User.objects.get(profile__uid=username)

        if not self.user.is_authenticated or self.user != user:
            raise ErrorPermissions()

        member = get_object_or_404(Member, pk=member_uid)
        channel_uid = self.data.get("channel_id", None)

        if not channel_uid:
            raise ErrorBadRequest({"channel_id": "sub network id required."})

        channel = get_object_or_404(Channel, pk=channel_uid)
        if channel.archived:
            raise ErrorContentArchived()
        channel_member = ChannelMember(channel=channel, member=member)
        channel_member.save()
        update_visible_users_with_member_creation.delay(
            str(member.uid), channel_uid=channel.uid
        )

        if channel_member.state == ChannelMember.States.Active.value:
            inappnotification_type = InAppNotificationType.objects.get(
                slug="new-channel-member"
            )
            channel_member.create_inappnotifications(
                inappnotification_type, user=self.user
            )
        else:
            inappnotification_type = InAppNotificationType.objects.get(
                slug="new-channel-member-request"
            )
            channel_member.create_inappnotifications(
                inappnotification_type, user=self.user
            )
        channel.delete_from_cache()
        channel_member.delete_from_cache()
        member.delete_from_cache()
        member.user.profile.delete_from_cache()
        serializer = ChannelMemberSerializer(
            instance=channel_member, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ChannelMemberDetailView(BaseView):
    """
    Provides the detail member of the channel with given channel uid and member_uid.

    url: alpha/channels/<channel_uid/members/<member_uid>/
    """

    fields = [
        {
            "name": "state",
            "required": False,
            "description": "State",
            "schema": coreschema.String(),
        },
        {
            "name": "action",
            "required": False,
            "description": "Action",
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

    serializer_class = ChannelMemberSerializer

    def get(self, request, channel_uid, member_uid):

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        channel = get_object_or_404(Channel, pk=channel_uid)
        channel_member = get_object_or_404(ChannelMember, pk=member_uid)

        if channel_member.channel != channel:
            raise ErrorPermissions()

        serializer = ChannelMemberSerializer(
            instance=channel_member, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def put(self, request, channel_uid, member_uid):

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        channel = get_object_or_404(Channel, pk=channel_uid)
        channel_member = get_object_or_404(ChannelMember, pk=member_uid)
        admin_member = ChannelMember.objects.filter(
            member__user=self.user,
            channel=channel,
            type=ChannelMember.Types.Admin.value,
        ).exists()
        if (channel_member.channel != channel) or (
            channel.moderator != self.user and not admin_member
        ):
            raise ErrorPermissions()
        if (
            channel.access != Channel.AccessTypes.Open.value
            and channel.moderator != self.user
            and not admin_member
        ):
            raise ErrorPermissions()

        state = self.data.get("state", None)
        action = self.data.get("action", None)
        action = (
            ChannelMember.Types.Admin.value
            if action == "admin"
            else ChannelMember.Types.Normal.value
        )
        if channel.moderator == self.user or admin_member:
            channel_member.type = action
            channel_member.save()
        if (
            state
            and ChannelMember.States.from_slug(state)
            == ChannelMember.States.Active.value
        ):
            channel_member.state = ChannelMember.States.Active.value
            channel_member.save()

            inappnotification_type = InAppNotificationType.objects.get(
                slug="new-channel-member"
            )
            channel_member.create_inappnotifications(
                inappnotification_type, user=self.user
            )
        channel.delete_from_cache()
        channel_member.delete_from_cache()
        channel_member.member.delete_from_cache()
        channel_member.member.user.profile.delete_from_cache()
        serializer = ChannelMemberSerializer(
            instance=channel_member, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def delete(self, request, channel_uid, member_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        channel = get_object_or_404(Channel, pk=channel_uid)
        channel_member = get_object_or_404(ChannelMember, pk=member_uid)
        member = channel_member.member

        if channel_member.channel != channel:
            raise ErrorPermissions()
        if self.user != channel_member.member.user and self.user != channel.moderator:
            raise ErrorPermissions()
        channel_member.delete_from_cache()
        channel_member.member.delete_from_cache()
        channel_member.member.user.profile.delete_from_cache()
        channel_member.delete()
        update_visible_contents_of_channel.delay(
            str(channel_member.channel_id), channel_member.member.user_id
        )
        if (
            member.role.slug == "external"
            and not ChannelMember.objects.filter(member=member).exists()
        ):
            member.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MembersInChannelsListView(BaseView):

    """
    Lists all the members of the channel with given channel uid.
    Note: POST only accepts parameter user = username of member, state of memberships is defined by subgroup privacy
    params -- user = username for POST

    url: alpha/channels/<channel_uid/network_members/

    """

    serializer_class = MemberSerializer

    def get(self, request, channel_uid):

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        channel = get_object_or_404(Channel, pk=channel_uid)

        member = None
        if Member.objects.filter(
            Q(network=channel.network, user=self.user, state=Member.States.Active.value)
            & Q(expires__isnull=True)
            | Q(expires__gt=datetime.utcnow())
        ).exists():
            member = Member.objects.filter(
                Q(
                    network=channel.network,
                    user=self.user,
                    state=Member.States.Active.value,
                )
                & Q(expires__isnull=True)
                | Q(expires__gt=datetime.utcnow())
            )[0]

        if member is None:
            raise ErrorPermissions()

        member_uids = ChannelMember.objects.filter(channel=channel).values_list(
            "member_id", flat=True
        )
        queryset = Member.objects.filter(uid__in=member_uids)
        params = self.request.GET
        query = params.get("query", "")
        if query:
            queryset = queryset.textsearch(query)
        return self.paginate(queryset)


class ChannelsListCountView(BaseView):
    """
    Lists all the channels of the network with where user is a member.

    url: alpha/users/<username>/memberships/<member_uid>/channels_count/

    """

    serializer_class = ChannelMemberSerializer

    def get(self, request, username, member_uid):
        user = User.objects.get(profile__uid=username)

        if not self.user.is_authenticated or self.user != user:
            raise ErrorPermissions()

        """member = get_object_or_404(Member, pk=member_uid)

        network = member.network
        queryset = Channel.archived_objects.filter(network=network)
        hidden_channels = queryset.filter(access=Channel.AccessTypes.Hidden.value).values_list('uid', flat=True)
        queryset = queryset.exclude(access=Channel.AccessTypes.Hidden.value)
        hidden_networks = queryset.filter(uid__in=ChannelMember.objects.filter(
            member=member,
            channel__uid__in=hidden_channels).values_list('channel__uid', flat=True))
        queryset = hidden_networks | queryset

        if member and member.content_privacy_conditions:
            queryset = queryset.filter(
                Q(content_privacy__isnull=True, custom_privacy__isnull=True) |
                member.content_privacy_conditions |
                Q(custom_privacy__icontains=member.user.id))
        else:
            queryset = queryset.filter(
                Q(content_privacy__isnull=True, custom_privacy__isnull=True) |
                Q(custom_privacy__icontains=self.user.id) |
                Q(moderator=self.user))"""

        member = get_object_or_404(Member, pk=member_uid)

        network = member.network
        channels = Channel.archived_objects
        queryset = Channel.archived_objects.filter(network=network)

        hidden_channels = queryset.filter(
            access=Channel.AccessTypes.Hidden.value
        ).values_list("uid", flat=True)
        queryset = queryset.exclude(access=Channel.AccessTypes.Hidden.value)
        hidden_networks = channels.filter(
            uid__in=ChannelMember.objects.filter(
                member__user=self.user, channel__uid__in=hidden_channels
            ).values_list("channel__uid", flat=True)
        )
        queryset = hidden_networks | queryset

        if member and member.content_privacy_conditions:
            queryset = queryset.filter(
                Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                | member.content_privacy_conditions
                | Q(custom_privacy__icontains=member.user.id)
            )
        else:
            queryset = queryset.filter(
                Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                | Q(custom_privacy__icontains=self.user.id)
                | Q(moderator=self.user)
            )
        admin_channels = (
            channels.filter(network=network, moderator=self.user)
            .select_related("logo", "moderator", "network")
            .order_by("name")
            .annotate_for_user(self.user)
        )
        channels_uids = ChannelMember.objects.filter(
            state=ChannelMember.States.Active.value,
            channel__network=network,
            member__user=self.user,
        ).values_list("channel_id", flat=True)
        member_channels = (
            channels.exclude(uid__in=admin_channels.values_list("uid", flat=True))
            .filter(uid__in=channels_uids)
            .select_related("logo", "moderator", "network")
            .order_by("name")
            .annotate_for_user(self.user)
        )
        other_channels = (
            queryset.filter(
                access__in=[
                    Channel.AccessTypes.Open.value,
                    Channel.AccessTypes.Closed.value,
                ]
            )
            .exclude(uid__in=admin_channels.values_list("uid", flat=True))
            .exclude(uid__in=member_channels.values_list("uid", flat=True))
            .select_related("logo", "moderator", "network")
            .order_by("name")
            .annotate_for_user(self.user)
        )

        data = {
            "archived_counts": admin_channels.count()
            + member_channels.count()
            + other_channels.count()
        }
        return Response(data, status=status.HTTP_200_OK)


class BaseChannelListView(BaseView):
    def get(self, request, network_uid):
        if self.user.is_authenticated:
            network = Network.objects.filter(uid=network_uid).first()
            if network:
                member = Member.objects.filter(user=self.user, network=network).first()
                if member:
                    queryset = ChannelMember.objects.filter(member=member)
                    return Response(
                        [
                            {"id": member.channel_id, "name": member.channel.name}
                            for member in queryset
                        ],
                        status=status.HTTP_200_OK,
                    )

        return Response({}, status=status.HTTP_200_OK)