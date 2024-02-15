from datetime import datetime, timedelta
from django.shortcuts import get_object_or_404
from django.contrib.contenttypes.models import ContentType

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorBadRequest
from .generic import (
    GenericForUserListView,
    GenericDetailView,
    GenericForContentListView,
)
from ..forms import RSVPForm
from ..serializers import RSVPSerializer
from ..models import RSVP

from posts.models import Post
from payments.models import RewardTrigger, Reward
from networks.models import Member
from notifications.models import InAppNotificationType


class RSVPForUserListView(GenericForUserListView):
    """
    Create event rsvp (POST) /Lists all the rsvps(GET) associated with the user.

    attending -- 0/1/2 [0->No,1->Yes,2->Maybe]
    contentType -- event (only for POST)
    contentUid -- event_uid (only for POST)

    url: alpha/users/<username>/rsvps/

    form: generic.forms.RSVPForm

    """

    __generic_class__ = RSVP
    serializer_class = RSVPSerializer

    def filter_hook(self, queryset):
        "Provides an 'active' filter to the clients"

        now = datetime.utcnow()
        one_year = timedelta(365)

        attending = self.request.GET.get("attending", None)
        if attending:
            queryset = queryset.extra(
                where=["generic_rsvp.attending = %s"], params=[attending]
            )

        active_queryset = queryset.extra(
            tables=["posts_post"],
            where=[
                "content_type_id=%s",
                "posts_post.uid=generic_rsvp.content_uid",
                "posts_post.state = %s",
                "posts_post.public = %s",
                "posts_post.starts <= %s",
                "posts_post.ends > %s",
            ],
            params=[
                ContentType.objects.get_for_model(Post).pk,
                Post.States.ACTIVE.value,
                True,
                now + one_year,
                now,
            ],
            select={
                "ends": "SELECT ends from posts_post WHERE posts_post.uid=generic_rsvp.content_uid",
            },
        )
        active_queryset = active_queryset.order_by("ends")

        # Filter on events that are 'current'
        if self.request.GET.get("filter", None) == "active":
            return active_queryset
        """else:
            expired_queryset = queryset.extra(
                tables=['posts_post'],
                where= [
                    "content_type_id=%s",
                    "posts_post.uid=generic_rsvp.content_uid",
                    "posts_post.public = %s",
                    "posts_post.ends < %s",
                ],
                params=[
                    ContentType.objects.get_for_model(Post).pk,
                    True,
                    now
                ],
                select = {
                    'ends' : 'SELECT ends from posts_post WHERE posts_post.uid=generic_rsvp.content_uid',
                }
            )
            expired_queryset = expired_queryset.order_by('-ends')
            from itertools import chain
            queryset = list(chain(active_queryset, expired_queryset))"""

        return queryset

    def create_hook(self, obj):
        "Log a like on an offer"

        # create message for event-attendance
        # ~ if obj.content.author_id:
        inappnotification_type = InAppNotificationType.objects.get(
            slug="event-attendance"
        )
        # ~ user = obj.content.author
        obj.create_inappnotifications(
            user=self.user, inappnotification_type=inappnotification_type
        )

        attending = self.data.get("attending", 0)
        network = obj.content.network
        post = Post.objects.get(uid=obj.content_uid)
        summarized = post.summarized
        summarized["rsvp_count"] = post.rsvps.count()
        summarized["rsvp_maybe_count"] = post.rsvps.filter(attending=2).count()
        summarized["rsvp_no_count"] = post.rsvps.filter(attending=0).count()
        summarized["rsvp_yes_count"] = post.rsvps.filter(attending=1).count()
        post.summarized = summarized
        post.update_related_counts
        post.save()
        post.delete_from_cache()
        if network and network.points_earning and int(attending) == 1:
            member = Member.objects.filter(network=network, user=self.user).first()
            if RewardTrigger.objects.filter(
                slug="event-attendance",
                context=RewardTrigger.Contexts.NETWORK.value,
                context_uid=str(network.uid),
            ).exists():
                reward_trigger = RewardTrigger.objects.filter(
                    slug="event-attendance",
                    context=RewardTrigger.Contexts.NETWORK.value,
                    context_uid=str(network.uid),
                ).first()
                Reward.assign_to_user(
                    user=self.user,
                    context=network,
                    reward_trigger=reward_trigger,
                    condition_table=obj,
                    member=member,
                )


class RSVPDetailView(GenericDetailView):
    """
    Update RSVP.

    attending -- 0/1/2 [0->No,1->Yes,2->Maybe]

    url: alpha/users/<username>/rsvps/rsvp_uid/

    form: generic.forms.RSVPForm

    """

    __generic_class__ = RSVP
    serializer_class = RSVPSerializer

    def put(self, request, username, pk):
        rsvp = get_object_or_404(RSVP, pk=pk)
        form = RSVPForm(self.data)
        if form.is_valid():
            rsvp.attending = self.data["attending"]
            rsvp.save()
            post = Post.objects.get(uid=rsvp.content_uid)
            post.update_related_counts
            post.save()
            post.delete_from_cache()
            return Response(rsvp.serialized_data, status=status.HTTP_201_CREATED)
        else:
            raise ErrorBadRequest(form.errors)


class RSVPForPostListView(GenericForContentListView):
    """
    Get Post RSVPs

    attending -- 0/1/2 [0->No,1->Yes,2->Maybe]

    url: /alpha/events/event_uid/rsvps/

    """

    __generic_class__ = RSVP
    __content_class__ = Post
    serializer_class = RSVPSerializer

    def create_hook(self, obj):
        "Log a like on an offer"

        post = Post.objects.get(uid=obj.content_uid)
        summarized = post.summarized
        summarized["rsvp_count"] = post.rsvps.count()
        summarized["rsvp_maybe_count"] = post.rsvps.filter(attending=2).count()
        summarized["rsvp_no_count"] = post.rsvps.filter(attending=0).count()
        summarized["rsvp_yes_count"] = post.rsvps.filter(attending=1).count()
        post.summarized = summarized
        post.update_related_counts
        post.save()
        post.delete_from_cache()
        inappnotification_type = InAppNotificationType.objects.get(
            slug="event-attendance"
        )
        obj.create_inappnotifications(
            user=self.user, inappnotification_type=inappnotification_type
        )

    def filter_hook(self, queryset):
        if self.request.GET.get("attending", None):
            attending = self.request.GET.get("attending")
            queryset = queryset.extra(
                where=["generic_rsvp.attending = %s"], params=[attending]
            )
        return queryset
