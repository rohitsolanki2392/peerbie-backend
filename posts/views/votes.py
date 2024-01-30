import logging

from django.shortcuts import get_object_or_404
from django.utils.translation import ugettext as _

import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorBadRequest, ErrorCredentials
from api.views import BaseView

from ..models import Choice, Post
from ..forms import VoteForm
from ..serializers import VoteSerializer

from notifications.models import InAppNotificationType
from payments.models import Reward, RewardTrigger
from networks.models import Member

loger = logging.getLogger("commands")


class VoteForPostListView(BaseView):

    serializer_class = VoteSerializer

    fields = []
    for f in VoteForm().fields:
        fields.append(
            {
                "name": f,
                "required": VoteForm().fields[f].required,
                "description": VoteForm().fields[f].help_text,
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

    def post(self, request, post_uid):

        post = get_object_or_404(Post, pk=post_uid)

        form = VoteForm(self.data)
        if self.user.is_authenticated:
            if form.is_valid():
                choice = Choice.objects.get(uid=self.data["choice"])
                if self.user.votes.filter(choice=choice).exists():
                    raise ErrorBadRequest(_("User already voted for this question"))
                if post.state != Post.States.ACTIVE.value:
                    raise ErrorBadRequest(_("Trying to vote for an inactive question"))
                vote = form.save()
                vote.choice = choice
                vote.user = self.user
                vote.save()
                choice.save()
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="question-vote"
                )
                post.create_inappnotifications(self.user, inappnotification_type)
                section = post.summarized.get("section", {})
                post.summarized = post.get_serialized_data
                if section:
                    post.summarized["section"] = section
                post.update_related_counts
                post.save()
                post.delete_from_cache()

                reward_trigger = RewardTrigger.objects.filter(
                    trigger="vote", context=RewardTrigger.Contexts.SYSTEM.value
                ).first()
                member = None
                if post.network:
                    reward_trigger = RewardTrigger.objects.filter(
                        context_uid=str(post.network.uid),
                        trigger="vote",
                        context=RewardTrigger.Contexts.NETWORK.value,
                    ).first()
                    member = Member.objects.filter(
                        network=post.network, user=self.user
                    ).first()
                if reward_trigger:
                    Reward.assign_to_user(
                        user=self.user,
                        reward_trigger=reward_trigger,
                        context=reward_trigger.context,
                        condition_table=self,
                        member=member,
                    )
                serializer = VoteSerializer(instance=vote)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorCredentials()
