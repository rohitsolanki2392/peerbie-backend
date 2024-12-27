from utils.helpers import validate_assign_reward
from .generic import (
    GenericForUserListView,
    GenericDetailView,
    GenericForContentListView,
)

from ..models import Like, Comment

# from offers.models import Offer
# from events.models import Event
from posts.models import Post
from uploads.models import GalleryItem
from networks.models import Member
from issues.models import Issue, Customer

from notifications.models import InAppNotificationType
from ..serializers import LikeSerializer


class LikeForUserListView(GenericForUserListView):
    __generic_class__ = Like
    serializer_class = LikeSerializer

    def create_hook(self, obj):
        "Log a like on an offer"
        from posts.models import Post

        # from payments.models import Reward, RewardTrigger

        credit = None
        slug = "like"

        if obj.content.__class__.__name__ == "Comment" and isinstance(
            obj.content.content, Post
        ):
            if obj.content.content.type == Post.Types.QUESTION.value:
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="question-comment-like"
                )
                obj.create_inappnotifications(
                    user=self.user, inappnotification_type=inappnotification_type
                )
            else:
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="post-comment-like"
                )
                obj.create_inappnotifications(
                    user=self.user, inappnotification_type=inappnotification_type
                )
        elif isinstance(obj.content, Post):
            inappnotification_type = None
            if obj.content.type == Post.Types.POST.value:
                slug = "post-like"
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="post-like"
                )
            if obj.content.type == Post.Types.QUESTION.value:
                slug = "question-like"
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="question-like"
                )
            if obj.content.type == Post.Types.EVENT.value:
                slug = "event-like"
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="event-like"
                )
            if obj.content.type == Post.Types.OFFER.value:
                slug = "offer-like"
            if inappnotification_type:
                obj.create_inappnotifications(
                    user=self.user, inappnotification_type=inappnotification_type
                )
            # if obj.content.network and RewardTrigger.objects.filter(
            #         slug='post-like', context=RewardTrigger.Contexts.NETWORK.value,
            #         context_uid=str(obj.content.network.uid)).exists():
            #     reward_trigger = RewardTrigger.objects.get(slug='post-like')
            #     Reward.assign_to_user(user=obj.content.author, credit_value=reward_trigger.amount,
            #                           context=obj.content.network, reward_trigger=reward_trigger,
            #                           network=obj.content.network)
            if obj.content.network:
                credit = validate_assign_reward.delay(
                    instance_id=str(obj.uid),
                    instance_type="Like",
                    slug="post-like",
                    user_id=obj.user.id,
                    network_id=str(obj.network_id),
                )

        if getattr(obj.content, "network", None):
            network = obj.content.network
        elif getattr(obj.content, "content", None) and getattr(
            obj.content.content, "network", None
        ):
            network = obj.content.content.network
        else:
            network = None
        if network and network.points_earning:
            member = Member.objects.filter(network=network, user=self.user).first()
            # if RewardTrigger.objects.filter(
            #         slug=slug, context=RewardTrigger.Contexts.NETWORK.value, context_uid=str(network.uid)).exists():
            #     reward_trigger = RewardTrigger.objects.filter(
            #         slug=slug, context=RewardTrigger.Contexts.NETWORK.value,
            #         context_uid=str(network.uid)).first()
            #     credit = Reward.assign_to_user(
            #         user=self.user, context=network, reward_trigger=reward_trigger, network=network,
            #         condition_table=obj, member=member)
            member_id = member.uid if member else None
            credit = validate_assign_reward.delay(
                instance_id=str(obj.uid),
                instance_type="Like",
                slug=slug,
                member_id=str(member_id),
                user_id=obj.user.id,
                network_id=str(network.uid),
            )
        # else:
        #     if RewardTrigger.objects.filter(slug=slug, context=RewardTrigger.Contexts.SYSTEM.value).exists():
        #         reward_trigger = RewardTrigger.objects.filter(
        #             slug=slug,
        #             context=RewardTrigger.Contexts.SYSTEM.value).first()
        #         credit = Reward.assign_to_user(user=self.user, reward_trigger=reward_trigger,
        #                                        condition_table=obj, network=network)
        try:
            obj.content.delete_from_cache()
        except:
            pass
        return credit


# class LikeForOfferListView(GenericForContentListView):
#     __generic_class__ = Like
#     __content_class__ = Offer


class LikeForIssueListView(GenericForContentListView):
    __generic_class__ = Like
    __content_class__ = Issue
    serializer_class = LikeSerializer


class LikeForCustomerListView(GenericForContentListView):
    __generic_class__ = Like
    __content_class__ = Customer
    serializer_class = LikeSerializer


class LikeForGalleryItemListView(GenericForContentListView):
    __generic_class__ = Like
    __content_class__ = GalleryItem
    serializer_class = LikeSerializer


class LikeDetailView(GenericDetailView):
    __generic_class__ = Like
    serializer_class = LikeSerializer


class LikeForPostListView(GenericForContentListView):
    __generic_class__ = Like
    __content_class__ = Post
    serializer_class = LikeSerializer

    def get(self, request, content_pk):
        post = Post.objects.get(uid=content_pk)
        queryset = Like.objects.filter(content_uid=post.uid).order_by("-created")
        return self.process_queryset(request, queryset)


class LikeForCommentListView(GenericForContentListView):
    __generic_class__ = Like
    __content_class__ = Comment
    serializer_class = LikeSerializer