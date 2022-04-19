import json
# import re
from datetime import datetime, timedelta

from django.shortcuts import get_object_or_404, Http404
from django.utils.translation import ugettext as _
from django.db.models import Q
from django.db.models.aggregates import Count
from django.contrib.gis.geos import Point
from django.contrib.contenttypes.models import ContentType
from django.conf import settings

from api.exceptions import ErrorPermissions, ErrorBadRequest
from api.views import BaseView

from django.views.generic import TemplateView

from networks.tasks import update_notification_last_read
from ..models import InAppNotifications, InAppNotificationType, UsersInAppNotification
from users.models import User, ContactInformation, Tag
# from posts.models import Post
from devices.models import Device
from relationships.models import Relationship
from users.tasks import update_last_seen

from networks.models import Network, Member, ChannelMember, filterable_roles

from ..serializers import InAppNotificationSerializer, NetworkInAppNotificationSerializer


class ParseError(Exception):
    pass


class InAppNotificationsListView(BaseView):

    """
    Lists all the notifications associated with the user.
    This view is also used to filter the notifications associated for the contacts.
    Send `contentType=contacts` to get notifications for the contacts.

    To filter messages for posts, events etc, we can pass categories=events
    choices are, events, classifieds, posts, questions, members, networks.

    url: alpha/users/<username>/messgaes/
    """

    serializer_class = InAppNotificationSerializer

    def check_user_relations(self, username):
        """Make sure the logged in user is requesting his own messages"""
        if not self.user.username == username:
            if not self.user.to_users.filter(from_user__username=username).exists() or not \
                    self.user.contactinformation_set.filter(user_contact__user__username=username).exists():
                raise ErrorPermissions()

    def filter_results(self, queryset):
        """Filters the messages"""
        params = self.request.GET

        # filter by scope
        filter_type = params.get('type', None)
        if filter_type:
            queryset = queryset.filter(inappnotification_type__type=InAppNotificationType.Types.from_slug(filter_type))

        follow = params.get('follow', False)
        if follow:
            if params.get('contentType') and params.get('contentType') == 'contacts':
                follow_user_ids = Relationship.objects.filter(
                    from_user=self.user, network__isnull=True).distinct().values_list('to_user', flat=True)
            else:
                follow_user_ids = Relationship.objects.filter(
                    from_user=self.user, network__isnull=False).distinct().values_list('to_user', flat=True)
            queryset = queryset.filter(user_id__in=follow_user_ids)

        tag = params.get('tag', None)
        if tag and Tag.objects.filter(user=self.user, label=tag).first():
            tag = Tag.objects.filter(user=self.user, label=tag).first()
            profile_ids = ContactInformation.objects.filter(
                user_contact__isnull=False, tags=tag, imported_users=self.user).values_list('user_contact', flat=True)
            user_ids = User.objects.filter(id__in=profile_ids)
            queryset = queryset.filter(user_id__in=user_ids)

        channel_id = params.get('channel', None)
        if channel_id:
            queryset = queryset.filter(channel_id=channel_id)

        network_id = params.get('network', None)
        if network_id:
            queryset = queryset.filter(network_id=network_id)

        # Fulltext filter
        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)

        if 'only_me' in params:
            queryset = queryset.filter(custom_privacy=[self.user.id])

        if 'role' in params:
            search_pattern = '"role": "%s"' % (params['role'])
            queryset = queryset.filter(role_details__icontains=search_pattern)
        for key in filterable_roles():
            if key in params:
                search_pattern = '"%s": "%s"' % (key, params[key])
                queryset = queryset.filter(content_privacy__icontains=search_pattern)
        if 'network_type' in params and params['network_type'] in settings.CONFIGURATIONS:
            network_type = settings.CONFIGURATIONS[params['network_type']]['value']
            queryset = queryset.filter(network__network_type=network_type)
        return queryset

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(',')
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest(_('Invalid near parameter'))

    # def get(self, request, username):
    #     """Lists all messages associated with a user, requiring the user
    #     to be logged in.
    #     To filter messages for posts, events etc, we can pass categories=events
    #     choices are, events, classifieds, posts, questions, members, networks.
    #     """
    #     params = self.request.GET
    #     self.check_user_relations(username)
    #     profile = self.user.profile
    #     update_user_details = params.get('update_user_details', False)
    #     if not update_user_details:
    #         update_last_seen.delay(str(profile.id), content_type='profile_last_seen')
    #
    #     if params.get('contentType') and params.get('contentType') == 'contacts':
    #         queryset = InAppNotifications.objects.filter(
    #             network__isnull=True, created__gte=datetime.now() - timedelta(days=60))
    #         user_ids = ContactInformation.objects.filter(
    #             imported_users=self.user, user_contact__isnull=False).values_list('user_contact__user_id', flat=True)
    #         user_ids = [id for id in user_ids]
    #         user_ids.extend(self.user.profile.contact.imported_users.all().values_list('id', flat=True))
    #         user_ids.append(self.user.id)
    #         post_uids = Post.objects.filter(
    #             content_type=ContentType.objects.get_for_model(ContactInformation),
    #             author_id__in=user_ids).values_list('uid', flat=True)
    #         post_uids = [str(uid) for uid in post_uids]
    #         posts_queryset = queryset.filter(
    #             content_type=ContentType.objects.get_for_model(Post)).filter(content_uid__in=post_uids)
    #
    #         queryset = posts_queryset | queryset.filter(
    #             user_id__in=user_ids, inappnotification_type__type=InAppNotificationType.Types.ACTIVITY.value)
    #     else:
    #         # Get the messages associated with the user
    #         queryset = self.user.messages.filter(created__gte=datetime.now() - timedelta(days=60))
    #         for member in Member.objects.filter(
    #                 state=Member.States.Active.value, user=self.user).select_related('membership_level'):
    #             member_qs = InAppNotifications.objects.filter(network__uid=member.network_id, channel__isnull=True)
    #             if member and member.content_privacy_conditions:
    #                 member_qs = member_qs.filter(Q(
    #                     content_privacy__isnull=True, custom_privacy__isnull=True) |
    #                     member.content_privacy_conditions | Q(custom_privacy__icontains=self.user.id))
    #             queryset = queryset | member_qs
    #         channel_uids = ChannelMember.objects.filter(member__user_id=self.user.id).values_list(
    #             'channel_id', flat=True)
    #         queryset = queryset | InAppNotifications.objects.filter(channel__isnull=False,
    #                                                                 channel_id__in=channel_uids)
    #
    #     queryset = queryset.exclude(
    #         inappnotification_type__type=InAppNotificationType.Types.ACCOUNT.value)
    #
    #     account_notifications = self.user.profile.get_content_account_inappnotifications()
    #     comment_uids = account_notifications.filter(
    #         inappnotification_type__slug__in=['comment-mention', 'comment-reply']).values_list('content_uid', flat=True)
    #     queryset = queryset.exclude(
    #         content_uid__in=comment_uids, inappnotification_type__slug='post-comment',
    #         inappnotification_type__type=InAppNotificationType.Types.ACTIVITY.value)
    #     queryset = queryset | account_notifications
    #     queryset = self.filter_results(queryset)
    #     queryset = queryset.filter(created__gte=(datetime.now() - timedelta(days=60)).date()).select_related(
    #         'network', 'user', 'user__profile', 'channel', 'inappnotification_type', 'content_type').prefetch_related(
    #         'user__profile__images')
    #     queryset = queryset.distinct()
    #     queryset = queryset.exclude(user=self.user)
    #     queryset = queryset.exclude(user__isnull=True)
    #     update_notification_last_read.delay(user_id=self.user.id)
    #
    #     return self.paginate(queryset)

    def get(self, request, username):
        """Lists all messages associated with a user, requiring the user
        to be logged in.
        To filter messages for posts, events etc, we can pass categories=events
        choices are, events, classifieds, posts, questions, members, networks.
        """
        params = self.request.GET
        self.check_user_relations(username)
        profile = self.user.profile
        update_user_details = params.get('update_user_details', False)
        if not update_user_details:
            update_last_seen.delay(str(profile.id), content_type='profile_last_seen')
        queryset = InAppNotifications.objects.filter(
            uid__in=UsersInAppNotification.objects.filter(user=self.user).values_list('notification_id'))

        if params.get('contentType') and params.get('contentType') == 'contacts':
            queryset = queryset.filter(network__isnull=True,
                                       inappnotification_type__type=InAppNotificationType.Types.ACTIVITY.value)

        queryset = self.filter_results(queryset)
        queryset = queryset.select_related(
            'network', 'user', 'user__profile', 'channel', 'inappnotification_type', 'content_type').prefetch_related(
            'user__profile__images')
        queryset = queryset.exclude(user=self.user)
        queryset = queryset.exclude(user__isnull=True)
        queryset = queryset.distinct()

        update_notification_last_read.delay(user_id=self.user.id)

        return self.paginate(queryset)


class InAppNotificationsForNetworkListView(BaseView):

    """
    Lists all the notifications associated with the network.

    To filter messages for posts, events etc, we can pass categories=events
    choices are, events, classifieds, posts, questions, members, networks.

    url: alpha/networks/<network_uid>/messgaes/
    """

    serializer_class = NetworkInAppNotificationSerializer

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        from django.contrib.gis.geos import Point
        try:
            latitude, longitude = string.split(',')
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest(_('Invalid near parameter'))

    def filter_results(self, queryset, network_id, member=None):
        """Filters the messages"""
        params = self.request.GET
        queryset = queryset.exclude(
            user=self.user, inappnotification_type__type=InAppNotificationType.Types.ACTIVITY.value)

        # filter by scope
        filter_type = params.get('type', None)
        if filter_type:
            queryset = queryset.filter(inappnotification_type__type=InAppNotificationType.Types.from_slug(filter_type))

        channel_id = params.get('channel', None)
        if channel_id:
            queryset = queryset.filter(channel_id=channel_id)

        follow = params.get('follow', False)
        if follow:
            follow_user_ids = Relationship.objects.filter(
                from_user=self.user, network_id=network_id).distinct().values_list('to_user', flat=True)
            queryset = queryset.filter(user_id__in=follow_user_ids)

        if member and member.content_privacy_conditions:
            queryset = queryset.filter(Q(
                content_privacy__isnull=True, custom_privacy__isnull=True) |
                member.content_privacy_conditions | Q(custom_privacy__icontains=self.user.id))

        channel_uids = ChannelMember.objects.filter(
            channel__network_id=network_id, member=member).values_list('channel_id', flat=True)
        queryset = queryset.filter(Q(channel__isnull=True) | Q(channel_id__in=channel_uids))

        params = self.request.GET
        if 'role' in params:
            search_pattern = '"role": "%s"' % (params['role'])
            queryset = queryset.filter(role_details__icontains=search_pattern)

        for key in filterable_roles():
            if key in params:
                search_pattern = '"%s": "%s"' % (key, params[key])
                queryset = queryset.filter(content_privacy__icontains=search_pattern)

        if 'only_me' in params:
            queryset = queryset.filter(custom_privacy=[self.user.id])

        # Fulltext filter
        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)
        return queryset.distinct().select_related('user', 'user__profile', 'channel')

    def check_network_ownership(self, network):
        if self.user == network.admin:
            return True
        raise ErrorPermissions()

    def get(self, request, network_uid):
        """Lists all messages based on location.
        """
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        self.network = Network.objects.filter(uid=network_uid).first()
        if not self.network:
            raise Http404

        member = Member.objects.filter(user=self.user, network_id=network_uid).first()
        if not member:
            raise ErrorPermissions()

        # update_user_details = request.GET.get('update_user_details', False)
        # if not update_user_details:
        #     update_last_seen.delay(str(member.uid), content_type='member')

        channel_uids = ChannelMember.objects.filter(
            channel__network_id=network_uid, member=member).values_list('channel_id', flat=True)
        queryset = InAppNotifications.objects.filter(created__gte=datetime.now() - timedelta(days=30)).filter(
            Q(user__isnull=False, network_id=network_uid,
              inappnotification_type__type=InAppNotificationType.Types.ACTIVITY.value) &
            Q(Q(channel__isnull=True) |
              Q(channel_id__in=channel_uids)))
        account_notifications = self.user.profile.get_content_account_inappnotifications(
            network=network_uid).exclude(inappnotification_type__slug='new-member-request')

        comment_uids = account_notifications.filter(
            inappnotification_type__slug__in=['comment-mention', 'comment-reply']).values_list('content_uid', flat=True)
        queryset = queryset.exclude(
            content_uid__in=comment_uids, inappnotification_type__slug='post-comment',
            inappnotification_type__type=InAppNotificationType.Types.ACTIVITY.value)
        queryset = queryset | account_notifications
        if self.user == self.network.admin:
            member_request_notifications = InAppNotifications.objects.filter(
                inappnotification_type__slug='new-member-request', network=self.network)
            queryset = queryset | member_request_notifications
        queryset = self.filter_results(queryset, network_uid, member)
        if member.role and member.role.slug == 'external':
            queryset = queryset.filter(external_notification=True)
        queryset = queryset.exclude(user=self.user)

        update_notification_last_read.delay(member_uid=member.uid)
        return self.paginate(queryset)


class MessageListViewForContents(BaseView):

    serializer_class = InAppNotificationSerializer

    def get(self, request, content_type, content_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        ct_type = ContentType.objects.get(model=content_type)
        model = ct_type.model_class()
        if not model.objects.filter(pk=content_uid).exists():
            raise ErrorBadRequest(_("Invalid content_type %(type)s and content_uid %(uid)s") % {'type': content_type,
                                                                                                'uid': content_uid})
        else:
            content = model.objects.filter(pk=content_uid).first()
            users_list = ['author', 'user', 'admin', 'to_user']
            user = None
            for item in users_list:
                if not user:
                    user = getattr(content, item, None)

            if user and self.user == user:
                queryset = InAppNotifications.objects.filter(content_type=ct_type, content_uid=content_uid)
                return self.paginate(queryset)
            else:
                raise ErrorPermissions()


class NotificationReports(TemplateView):
    initial = {'key': 'value'}
    template_name = 'notifications_report.html'

    def dispatch(self, request, *args, **kwargs):
        return super(NotificationReports, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(NotificationReports, self).get_context_data(**kwargs)
        notification_uid = kwargs.get('notification_uid')
        notification = get_object_or_404(InAppNotifications, uid=notification_uid)
        qs = notification.report_notification.all()
        user_data = {}
        data = {}
        for i in qs.values(
                'device__user_id', 'status_message', 'device__udid', 'device__token').annotate(
                dcount=Count('status_message')).order_by('-dcount'):
            user = User.objects.filter(id=i['device__user_id']).first()
            status = "%(status)s" % {'status': "Success" if not i['status_message'] else str(i['status_message'])}
            device = Device.objects.filter(udid=i['device__udid'], token=i['device__token']).first()
            if user and device:
                if user in user_data:
                    user_data[user].append('<br><div class="row"><div class="col-sm-2">\
                        %(os)s</div><div class="col-sm-6">%(udid)s</div><div class="col-sm-4">\
                        %(status)s</div></div>' % {
                        'os': Device.OperatingSystems.to_slug(device.os),
                        'udid': device.udid,
                        'status': status})
                else:
                    user_data[user] = ['<div class="row"><div class="col-sm-2">\
                    %(os)s</div><div class="col-sm-6">%(udid)s</div><div class="col-sm-4">\
                    %(status)s</div></div>' % {
                        'os': Device.OperatingSystems.to_slug(device.os),
                        'udid': device.udid,
                        'status': status}]
                count = 1 if i['dcount'] == 0 else i['dcount']
                if status in data:
                    data[status] += count
                else:
                    data[status] = count
        total = qs.count()
        for item in data:
            a = (float(data[item]) / total) * 100
            data[item] = float('%.2f' % a)
        context.update({'graphical_data': json.dumps(data), 'user_data': user_data})
        return context
