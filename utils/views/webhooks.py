from django.conf import settings
from django.db.models import Q
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404
from django.views.generic import View as GenericView
from django.shortcuts import render

from rest_framework.response import Response
from rest_framework import status


from api.views import BaseView
from networks.models import Network, Member, ChannelMember, Channel
from folders.models import Folder
from issues.models import ToDo
from posts.models import Post
from notifications.models import InAppNotifications, InAppNotificationType
from rest_framework.permissions import AllowAny
from posts.serializers import PostSerializer
from issues.serializers import ToDoSerializer
from notifications.serializers import InAppNotificationSerializer
from networks.serializers import ChannelSerializer
from folders.serializers import FolderSerializer
from utils.helpers import get_privacy_filtered_results
from generic.models import SectionAttachments

from users.models import Profile


class AppRedirectView(GenericView):
    def get(self, request, *args, **kwargs):
        key = self.request.GET.get("key")
        value = self.request.GET.get("value")
        media_url = settings.MEDIA_URL
        app_link = "bulaapp://" + key + "/" + value
        if key == "networks":
            network = get_object_or_404(Network, pk=value)
            name = network.name
            if len(name) > 9:
                name = network.name[:7] + ".."
            title = network.title
            try:
                logo = network.safe_logo["thumbnails"]["112"]
            except:
                if network.network_type == 0:
                    logo = media_url + "media/school.jpg"
                elif network.network_type == 1:
                    logo = media_url + "media/university.jpg"
                elif network.network_type == 2:
                    logo = media_url + "media/community.jpg"
                elif network.network_type == 3:
                    logo = media_url + "media/neighborhood.jpg"
                elif network.network_type == 4:
                    logo = media_url + "media/memberships.jpg"
                elif network.network_type == 5:
                    logo = media_url + "media/work.jpg"

        else:
            name = ""
            title = ""
            logo = ""

        return render(
            request,
            "app_link.html",
            {
                "app_link": app_link,
                "name": name,
                "title": title,
                "logo": logo,
                "MEDIA_URL": media_url,
            },
        )


def socket_io(request):
    return render(request, "index.html", locals())


class GetPostView(BaseView):
    """
    Provides the detail of post if the member has the authority

    url: get_posts/<post_uid>/<member_uid>/

    """

    permission_classes = (AllowAny,)

    allowed_methods = ["get"]

    def get(self, request, post_uid, membership_uid):
        member = get_object_or_404(
            Member.objects.using(settings.SLAVE_DB_NAME).select_related('user', "network"), 
            pk=membership_uid
        )
        post_obj = Post.objects.using(settings.SLAVE_DB_NAME).filter(
            uid=post_uid, collection_post=False, 
            visible_users__contains=[member.user_id]
        ).first()
        if post_obj:
            if not post_obj.summarized:
                post_obj.summarized = post_obj.get_serialized_data
            serializer = PostSerializer(
                instance=post_obj, network=member.network, member=member, user=member.user
            )
            return Response(serializer.data, status=status.HTTP_200_OK)

        return Response({}, status=status.HTTP_200_OK)


class GetNotificationView(BaseView):
    """
    Provides the detail of notification if the member/user has the authority

    url: get_posts/

    """

    permission_classes = (AllowAny,)

    allowed_methods = ["get"]

    def get(self, request, notification_uid):
        username = self.request.GET.get("username", None)
        profile = get_object_or_404(
            Profile.objects.select_related('user'), uid=username
        )
        user = profile.user
        notification = get_object_or_404(InAppNotifications, pk=notification_uid)
        queryset = user.messages.filter(uid=notification_uid, user__isnull=False)
        network = self.request.GET.get("network", None) or notification.network_id
        try:
            Network.objects.filter(uid=network).exists()
        except:
            return Response(
                {"network": "Invalid network provived"}, status=status.HTTP_200_OK
            )

        try:
            if network:
                member = Member.objects.get(user=user, network__uid=network)
                network = member.network
                member_qs = InAppNotifications.objects.using(settings.SLAVE_DB_NAME).objects.filter(
                    network=member.network, channel__isnull=True, uid=notification_uid
                )
                if member and member.content_privacy_conditions:
                    member_qs = member_qs.filter(
                        Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                        | member.content_privacy_conditions
                        | Q(custom_privacy__icontains=user.id)
                    )
                queryset = queryset | member_qs
                queryset = get_privacy_filtered_results(member, queryset, member.user)
                if queryset.exists():
                    serializer = InAppNotificationSerializer(
                        instance=queryset[0], network=network, user=user
                    )
                    return Response(serializer.data, status=status.HTTP_200_OK)

            queryset = queryset.exclude(
                inappnotification_type__type=InAppNotificationType.Types.ACCOUNT.value
            )

            queryset = (
                queryset
                | user.profile.get_content_account_inappnotifications().filter(
                    uid=notification_uid
                )
            )
            queryset = queryset.exclude(user__isnull=True)
            queryset = queryset.distinct()
            queryset = queryset.exclude(user=user)

            if queryset.exists():
                serializer = InAppNotificationSerializer(
                    instance=queryset[0], network=network, user=user
                )
                return Response(serializer.data, status=status.HTTP_200_OK)
        except Member.DoesNotExist:
            pass
        return Response({}, status=status.HTTP_200_OK)


class GetChannelView(BaseView):
    """
    Provides the detail of channel if the member has the authority

    url: get_channels/<channel_uid>/<member_uid>/

    """

    permission_classes = (AllowAny,)
    allowed_methods = ["get"]

    def get(self, request, channel_uid, membership_uid):
        channel = get_object_or_404(Channel, pk=channel_uid)
        member = get_object_or_404(Member, pk=membership_uid)
        channel_member = ChannelMember.objects.filter(
            channel=channel, member=member
        ).first()
        if channel_member and channel_member.state == ChannelMember.States.Active.value:
            serializer = ChannelSerializer(
                instance=channel, network=member.network, user=member.user
            )
            return Response(serializer.data, status=status.HTTP_200_OK)
        elif channel.access == Channel.AccessTypes.Open:
            serializer = ChannelSerializer(
                instance=channel, network=member.network, user=member.user
            )
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response({}, status=status.HTTP_200_OK)


class GetFolderView(BaseView):
    """
    Provides the detail of folder if the member has the authority

    url: get_folders/<folder_uid>/<member_uid>/

    """

    allowed_methods = ["get"]
    permission_classes = (AllowAny,)

    def get(self, request, folder_uid, membership_uid):
        folder = get_object_or_404(Folder, pk=folder_uid)
        member = get_object_or_404(Member, pk=membership_uid)
        network = member.network
        if folder.user == member.user:
            serializer = FolderSerializer(
                instance=folder, network=network, user=member.user
            )
            return Response(serializer.data, status=status.HTTP_200_OK)
        queryset = Folder.objects.filter(
            uid=folder_uid, visible_users__contains=[self.user.id]
        ).annotate_for_user(member.user)
        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        folder = queryset.first()
        if folder:
            serializer = FolderSerializer(
                instance=folder, network=network, user=member.user
            )
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response({}, status=status.HTTP_200_OK)


class GoogleDirectoryEventView(BaseView):
    allowed_methods = ["post"]
    permission_classes = (AllowAny,)

    def post(self, request):
        from users.models import Profile
        from networks.tasks import create_membership

        data = request.data
        headers = request.headers

        print("Event for X-Goog-Channel-ID [network-uid]", headers["X-Goog-Channel-ID"])
        network = Network.objects.get(uid=headers["X-Goog-Channel-ID"])
        ip = network.identityprovider_set.first()

        member_count = Member.objects.filter(
            network=network, state=Member.States.Active.value
        ).count()
        if headers["X-Goog-Resource-State"] == "delete":
            if User.objects.filter(email=data["primaryEmail"]).exists():
                user = User.objects.filter(username=data["primaryEmail"]).first()
                print("Removing user : ", user.username, data["id"])
                user.delete()
            elif Profile.objects.filter(azure_ad_user_id=data["id"]).exists():
                user = Profile.objects.filter(azure_ad_user_id=data["id"]).first().user
                print("Removing user : ", user.username, data["id"])
                user.delete()
            else:
                print("Removing User: User not found - ", data["primaryEmail"])
        elif headers["X-Goog-Resource-State"] == "added":
            print("Add User: ", data["primaryEmail"])
            create_membership.delay(
                data, network, member_count, invite=ip.config["invite"]
            )

        return Response({"message": "Success"}, status=status.HTTP_200_OK)


class GetToDoView(BaseView):
    """
    Provides the detail of post if the member has the authority

    url: get_todos/<todo_uid>/<member_uid>/

    """

    permission_classes = (AllowAny,)

    allowed_methods = ["get"]

    def get(self, request, todo_uid, membership_uid):

        todo = get_object_or_404(ToDo.all_objects.all(), pk=todo_uid)
        member = get_object_or_404(Member, pk=membership_uid)
        todos = ToDo.all_objects.filter(uid=todo_uid, visible_users__contains=[member.user_id])
        if todo in todos:
            todo = todos[0]

            response = ToDoSerializer(
                instance=todo, network=member.network, user=member.user
            ).data
            attachment = SectionAttachments.objects.filter(
                todo=todo, network=todo.network
            ).first()
            response["sectionTodo"] = True if attachment else False
            response["section_id"] = str(attachment.section.uid) if attachment else None
            return Response(response, status=status.HTTP_200_OK)

        return Response({}, status=status.HTTP_200_OK)