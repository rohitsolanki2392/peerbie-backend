from datetime import datetime

from django.urls import reverse
from django.db.models import Q
from networks.models import ChannelMember
from rest_framework_simplejwt.tokens import RefreshToken


def admin_url_for_object(object, wrap_in_tag=False):
    """
    Returns the Admin URL for editing any Django object
    """

    url = reverse('admin:%s_%s_change' % (object._meta.app_label,
                                          object._meta.model_name), args=[object.pk])

    # If the user wants the object wrapped in a link tag
    if wrap_in_tag:
        result = u'<a href="%s">%s</a>' % (url, object.__unicode__())
    else:
        result = url

    return result


def get_privacy_filtered_results(member, queryset):
    network = member.network
    queryset = queryset.filter(network=network)
    if ChannelMember.objects.filter(
            channel__network=network, member__user=member.user, state=ChannelMember.States.Active.value).exists():
        channel_uids = ChannelMember.objects.filter(
            channel__network=network,
            member__user=member.user,
            state=ChannelMember.States.Active.value).values_list('channel_id', flat=True)
        queryset = queryset.filter(Q(channel__isnull=True) | Q(channel_id__in=channel_uids))
    else:
        queryset = queryset.filter(channel__isnull=True)

    if member.content_privacy_conditions:
        queryset = queryset.filter(
            Q(content_privacy__isnull=True, custom_privacy__isnull=True) | member.content_privacy_conditions |
            Q(custom_privacy__icontains=member.user.id))
    else:
        queryset = queryset.filter(
            Q(content_privacy__isnull=True, custom_privacy__isnull=True) |
            Q(custom_privacy__icontains=member.user.id))
    return queryset


def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)

    return {
        'refresh': str(refresh),
        'access': str(refresh.access_token),
        'expires': str((datetime.now() + refresh.access_token.lifetime).strftime('%Y-%m-%d %H:%M:00+0000'))
    }
