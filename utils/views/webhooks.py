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
from posts.models import Post
from notifications.models import InAppNotifications, InAppNotificationType
from rest_framework.permissions import AllowAny
from posts.serializers import PostSerializer
from notifications.serializers import InAppNotificationSerializer
from networks.serializers import ChannelSerializer
from folders.serializers import FolderSerializer


class AppRedirectView(GenericView):

    def get(self, request, *args, **kwargs):
        key = self.request.GET['key']
        value = self.request.GET['value']
        media_url = settings.MEDIA_URL
        app_link = "bulaapp://" + key + '/' + value
        if key == 'networks':
            network = get_object_or_404(Network, pk=value)
            name = network.name
            if len(name) > 9:
                name = network.name[:7] + '..'
            title = network.title
            try:
                logo = network.safe_logo['thumbnails']['112']
            except:
                if network.network_type == 0:
                    logo = media_url + 'media/school.jpg'
                elif network.network_type == 1:
                    logo = media_url + 'media/university.jpg'
                elif network.network_type == 2:
                    logo = media_url + 'media/community.jpg'
                elif network.network_type == 3:
                    logo = media_url + 'media/neighborhood.jpg'
                elif network.network_type == 4:
                    logo = media_url + 'media/memberships.jpg'
                elif network.network_type == 5:
                    logo = media_url + 'media/work.jpg'

        else:
            name = ""
            title = ""
            logo = ""

        return render(request, 'app_link.html', {
            'app_link': app_link,
            'name': name, 'title': title,
            'logo': logo, 'MEDIA_URL': media_url
        })


def socket_io(request):
    return render(request, 'index.html', locals())


class GetPostView(BaseView):
    """
    Provides the detail of post if the member has the authority

    url: get_posts/<post_uid>/<member_uid>/

    """
    permission_classes = (AllowAny,)

    allowed_methods = ['get']

    def get(self, request, post_uid, membership_uid):
        post = get_object_or_404(Post, pk=post_uid)
        member = get_object_or_404(Member, pk=membership_uid)
        posts = Post.objects.filter(uid=post_uid, collection_post=False)
        network = member.network
        if member.content_privacy_conditions:
            posts = posts.filter(
                Q(content_privacy__isnull=True, custom_privacy__isnull=True) |
                member.content_privacy_conditions |
                Q(custom_privacy__icontains=member.user_id))

        channel_uids = ChannelMember.objects.filter(channel__network=network,
                                                    member__user=member.user,
                                                    state=ChannelMember.States.Active.value).values_list(
            'channel_id', flat=True)
        posts = posts.filter(Q(channel__isnull=True) | Q(channel_id__in=channel_uids))
        posts = posts.annotate_for_user(member.user)
        if post in posts:
            post = posts[0]
            serializer = PostSerializer(instance=post, network=network, user=member.user)
            return Response(serializer.data, status=status.HTTP_200_OK)

        return Response({}, status=status.HTTP_200_OK)


class GetNotificationView(BaseView):
    """
    Provides the detail of notification if the member/user has the authority

    url: get_posts/

    """
    permission_classes = (AllowAny,)

    allowed_methods = ['get']

    def get(self, request, notification_uid):
        username = self.request.GET.get('username', None)
        user = get_object_or_404(User, username=username)
        notification = get_object_or_404(InAppNotifications, pk=notification_uid)
        queryset = user.messages.filter(uid=notification_uid, user__isnull=False)
        network = self.request.GET.get('network', None) or notification.network_id
        try:
            Network.objects.filter(uid=network).exists()
        except:
            return Response({'network': 'Invalid network provived'}, status=status.HTTP_200_OK)

        try:
            if network:
                member = Member.objects.get(user=user, network__uid=network)
                network = member.network
                member_qs = InAppNotifications.objects.filter(
                    network=member.network, channel__isnull=True, uid=notification_uid)
                if member and member.content_privacy_conditions:
                    member_qs = member_qs.filter(
                        Q(content_privacy__isnull=True, custom_privacy__isnull=True) |
                        member.content_privacy_conditions |
                        Q(custom_privacy__icontains=user.id))
                queryset = queryset | member_qs
                channel_uids = ChannelMember.objects.filter(
                    member__user=user).values_list('channel_id', flat=True)
                queryset = queryset | InAppNotifications.objects.filter(
                    uid=notification_uid, channel__isnull=False, channel_id__in=channel_uids)

            queryset = queryset.exclude(
                inappnotification_type__type=InAppNotificationType.Types.ACCOUNT.value)

            queryset = queryset | user.profile.get_content_account_inappnotifications().filter(uid=notification_uid)
            queryset = queryset.exclude(user__isnull=True)
            queryset = queryset.distinct()
            queryset = queryset.exclude(user=user)

            if queryset.exists():
                serializer = InAppNotificationSerializer(instance=queryset[0], network=network, user=user)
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
    allowed_methods = ['get']

    def get(self, request, channel_uid, membership_uid):
        channel = get_object_or_404(Channel, pk=channel_uid)
        member = get_object_or_404(Member, pk=membership_uid)
        channel_member = ChannelMember.objects.filter(
            channel=channel, member=member).first()
        if channel_member and channel_member.state == ChannelMember.States.Active.value:
            serializer = ChannelSerializer(instance=channel, network=member.network, user=member.user)
            return Response(serializer.data, status=status.HTTP_200_OK)
            return channel_member.summarized_for_list_view
        elif channel.access == Channel.AccessTypes.Open:
            serializer = ChannelSerializer(instance=channel, network=member.network, user=member.user)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response({}, status=status.HTTP_200_OK)


class GetFolderView(BaseView):
    """
    Provides the detail of folder if the member has the authority

    url: get_folders/<folder_uid>/<member_uid>/

    """

    allowed_methods = ['get']
    permission_classes = (AllowAny,)

    def get(self, request, folder_uid, membership_uid):
        folder = get_object_or_404(Folder, pk=folder_uid)
        member = get_object_or_404(Member, pk=membership_uid)
        network = member.network
        if folder.user == member.user:
            serializer = FolderSerializer(instance=folder, network=network, user=member.user)
            return Response(serializer.data, status=status.HTTP_200_OK)

        if folder.collaboration:
            if folder.custom_privacy and member.user.id not in folder.custom_privacy:
                return Response({}, status=status.HTTP_200_OK)
            if folder.network:
                if folder.content_privacy:
                    folders = Folder.objects.filter(uid=folder.uid)
                    if member.content_privacy_conditions:
                        folders = folders.filter(Q(content_privacy__isnull=True, custom_privacy__isnull=True) |
                                                 member.content_privacy_conditions |
                                                 Q(custom_privacy__icontains=member.user_id))

                        if folder not in folders:
                            return Response({}, status=status.HTTP_200_OK)
                        else:
                            serializer = FolderSerializer(instance=folder, network=network, user=member.user)
                            return Response(serializer.data, status=status.HTTP_200_OK)
                elif folder.channel:
                    if ChannelMember.objects.filter(channel__network=network, member=member,
                                                    state=ChannelMember.States.Active.value).exists():
                        channel_uids = ChannelMember.objects.filter(
                            channel__network=network,
                            member=member,
                            state=ChannelMember.States.Active.value).values_list(
                            'channel_id', flat=True)
                        queryset = Folder.objects.filter(uid=folder.uid)
                        queryset = queryset.filter(Q(channel__isnull=True) | Q(channel_id__in=channel_uids))
                        if folder not in queryset:
                            return Response({}, status=status.HTTP_200_OK)
                        else:
                            serializer = FolderSerializer(instance=folder, network=network, user=member.user)
                            return Response(serializer.data, status=status.HTTP_200_OK)
                else:
                    serializer = FolderSerializer(instance=folder, network=network, user=member.user)
                    return Response(serializer.data, status=status.HTTP_200_OK)

        return Response({}, status=status.HTTP_200_OK)
