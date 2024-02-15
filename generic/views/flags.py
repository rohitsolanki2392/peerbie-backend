from .generic import (
    GenericForUserListView,
    GenericDetailView,
    GenericForContentListView,
)

from ..models import Flag

# from offers.models import Offer
# from events.models import Event
from uploads.models import GalleryItem

from notifications.models import InAppNotificationType
from networks.models import Network
from network_settings.models import Location
from issues.models import Issue, Customer
from ..serializers import FlagSerializer

import logging

flag_logger = logging.getLogger("commands")


class FlagForUserListView(GenericForUserListView):
    __generic_class__ = Flag
    serializer_class = FlagSerializer

    def create_hook(self, obj):
        "Logs flags created by a user"
        # from posts.models import Post
        # from questions.models import Question
        user = None
        users_list = ["author", "user", "admin"]
        for item in users_list:
            if not user:
                user = getattr(obj.content, item, None)
        user = self.user or obj.user
        inappnotification_type = InAppNotificationType.objects.get(
            slug="flagged-content"
        )
        msg = obj.create_inappnotifications(
            user=user, inappnotification_type=inappnotification_type
        )
        msg.save()


class FlagForIssueListView(GenericForContentListView):
    __generic_class__ = Flag
    __content_class__ = Issue
    serializer_class = FlagSerializer


class FlagForCustomerListView(GenericForContentListView):
    __generic_class__ = Flag
    __content_class__ = Customer
    serializer_class = FlagSerializer


# class FlagForEventListView(GenericForContentListView):
#     __generic_class__ = Flag
#     __content_class__ = Event

#     def create_hook(self, obj):
#         "Log a flag on an event"
#         # create message for event-flag
#         inappnotification_type = InAppNotificationType.objects.get(slug='event-flag')
#         # ~ user = obj.content.author
#         obj.create_inappnotifications(user=self.user, inappnotification_type=inappnotification_type)


class FlagForGalleryItemListView(GenericForContentListView):
    __generic_class__ = Flag
    __content_class__ = GalleryItem
    serializer_class = FlagSerializer


class FlagDetailView(GenericDetailView):
    __generic_class__ = Flag
    serializer_class = FlagSerializer


class FlagForNetworkListView(GenericForContentListView):
    __generic_class__ = Flag
    __content_class__ = Network
    serializer_class = FlagSerializer


class FlagForLocationListView(GenericForContentListView):
    __generic_class__ = Flag
    __content_class__ = Location
    serializer_class = FlagSerializer

    def create_hook(self, obj):
        inappnotification_type = InAppNotificationType.objects.get(
            slug="location-flagged"
        )
        obj.create_inappnotifications(
            user=self.user, inappnotification_type=inappnotification_type
        )
