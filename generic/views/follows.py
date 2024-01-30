from .generic import (
    GenericForUserListView,
    GenericDetailView,
    GenericForContentListView,
)

from ..models import Follow
from network_settings.models import Location

from notifications.models import InAppNotificationType
from ..serializers import FollowSerializer


class FollowForUserListView(GenericForUserListView):
    __generic_class__ = Follow
    serializer_class = FollowSerializer

    def filter_hook(self, queryset):
        """Override to sort follows by featured"""
        queryset = queryset.order_by("-created")

        return queryset

    def create_hook(self, obj):
        "Log a like on an offer"
        # inappnotification_type = InAppNotificationType.objects.get(slug='shop-follow')
        # obj.create_inappnotifications(user=self.user, inappnotification_type=inappnotification_type)
        credit = None
        if obj.content.account and not obj.content.account.aggregate:
            credit = None
        return credit


class FollowDetailView(GenericDetailView):
    __generic_class__ = Follow
    serializer_class = FollowSerializer


class FollowForLocationListView(GenericForContentListView):
    __generic_class__ = Follow
    __content_class__ = Location
    serializer_class = FollowSerializer

    def create_hook(self, obj):
        inappnotification_type = InAppNotificationType.objects.get(
            slug="location-follow"
        )
        obj.create_inappnotifications(
            user=self.user, inappnotification_type=inappnotification_type
        )
