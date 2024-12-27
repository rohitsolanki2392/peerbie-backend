import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView

from api.exceptions import ErrorPermissions
from utils.helpers import validate_assign_reward
from users.models import Profile
from ..models import Invite

# from payments.models import Reward, RewardTrigger
from notifications.models import InAppNotificationType
from ..serializers import InviteSerializer


class InvitesListView(BaseView):
    """
    Lists all the inivitations of the user.
    Check details of post parameters.

    method -- Invitation methods options 0 - SMS, 1 - EMAIL
    methodValue -- email or phone number, if user is not there, this value is checked as username when user sign up
    context -- Invitation context, options 0 - SIGNUP, 1 - NETWORK
    contextId -- Circle Uid to which user is invited to join
    user -- Username of user, which invitation is send, optional parameter in case of signup invitation

    url: alpha/users/<username>/invitations/
    """

    fields = [
        {
            "name": "context_id",
            "required": False,
            "description": "Context Id",
            "schema": coreschema.String(),
        },
        {
            "name": "context",
            "required": False,
            "description": "context",
            "schema": coreschema.String(),
        },
        {
            "name": "method_value",
            "required": False,
            "description": "Method Value",
            "schema": coreschema.String(),
        },
        {
            "name": "method",
            "required": False,
            "description": "method",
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

    serializer_class = InviteSerializer

    def get(self, request, username):
        profile = get_object_or_404(Profile.objects.only("id"), uid=username)
        user = profile.user
        if not self.user.profile.uid == username:
            raise ErrorPermissions()

        queryset = Invite.objects.filter(invited_user=user)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(
                page, many=True, network=self.network, user=self.user
            )
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(
                queryset, many=True, network=self.network, user=self.user
            )
        return Response(serializer.data)

    def post(self, request, username):
        if self.user.profile.uid != username:
            raise ErrorPermissions()

        if self.data.get("user", None):
            user = self.data.get("user")
            profile = get_object_or_404(Profile.objects.only("id"), uid=username)
            user = profile.user
        else:
            user = None
        method = self.data.get("method")
        method_value = self.data.get("method_value")
        context = self.data.get("context", 0)
        context_id = self.data.get("context_id")
        if not context_id:
            context_id = self.network.uid if self.network else None

        invite = Invite()
        invite.method = int(method) if method.isdigit() else method
        invite.context = int(context) if context and context.isdigit() else context
        invite.method_value = method_value
        invite.context_id = context_id
        invite.invited_user = self.user
        if user:
            invite.user = user
        invite.save()
        if invite.context == Invite.ContextTypes.NETWORK.value and invite.network:
            inappnotification_type = InAppNotificationType.objects.get(
                slug="network-invite"
            )
            invite.create_inappnotifications(inappnotification_type, self.user)
            validate_assign_reward.delay(
                instance_id=str(invite.uid),
                instance_type="Invite",
                user_id=user.id,
                network_id=str(invite.network_id),
            )

            # if RewardTrigger.objects.filter(context_uid=str(context_id), trigger='invite',
            #                                 context=RewardTrigger.Contexts.NETWORK.value).exists():
            #     reward_trigger = RewardTrigger.objects.filter(context_uid=str(context_id), trigger='invite',
            #                                                   context=RewardTrigger.Contexts.NETWORK.value).first()
            #     Reward.assign_to_user(user=self.user, reward_trigger=reward_trigger,
            #                           context=RewardTrigger.Contexts.NETWORK.value, condition_table=invite)
        elif invite.context == Invite.ContextTypes.CHANNEL.value:
            pass
        serializer = InviteSerializer(
            instance=invite, network=self.network, user=self.user
        )
        return Response(serializer.data)


class InviteDetailView(BaseView):
    """
    Endpoint to get the details of invitation and to delete the invitation

    url: alpha/invitations/<invite_uid/
    """

    serializer_class = InviteSerializer

    def get(self, request, invite_uid):
        invite = get_object_or_404(Invite, pk=invite_uid)

        serializer = InviteSerializer(
            instance=invite, network=self.network, user=self.user
        )
        return Response(serializer.data)

    def delete(self, request, invite_uid):

        invite = get_object_or_404(Invite, pk=invite_uid)
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        invite.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)