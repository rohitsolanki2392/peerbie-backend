from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView

from api.exceptions import ErrorPermissions
from ..models import Invite
from payments.models import Reward, RewardTrigger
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

    serializer_class = InviteSerializer

    def get(self, request, username):

        user = get_object_or_404(User, username=username)
        if not self.user.username == username:
            raise ErrorPermissions()

        queryset = Invite.objects.filter(invited_user=user)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(page, many=True, context={'network': self.network, 'user': self.user})
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(
                queryset, many=True, context={'network': self.network, 'user': self.user})
        return Response(serializer.data)

    def post(self, request, username):
        if self.user.username != username:
            raise ErrorPermissions()

        if request.POST.get('user', None):
            user = request.POST.get('user')
            user = get_object_or_404(User, username=user)
        else:
            user = None
        method = request.POST.get('method')
        method_value = request.POST.get('methodValue')
        context = request.POST.get('context')
        context_id = request.POST.get('contextId')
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
        if invite.context == Invite.ContextTypes.NETWORK and invite.network:
            inappnotification_type = InAppNotificationType.objects.get(slug='network-invite')
            invite.create_inappnotifications(inappnotification_type, self.user)

            if RewardTrigger.objects.filter(context_uid=str(context_id), trigger='invite',
                                            context=RewardTrigger.Contexts.NETWORK).exists():
                reward_trigger = RewardTrigger.objects.filter(context_uid=str(context_id), trigger='invite',
                                                              context=RewardTrigger.Contexts.NETWORK).first()
                Reward.assign_to_user(user=self.user, reward_trigger=reward_trigger,
                                      context=RewardTrigger.Contexts.NETWORK, condition_table=invite)
        elif invite.context == Invite.ContextTypes.CHANNEL:
            pass
        serializer = InviteSerializer(instance=invite, context={'network': self.network, 'user': self.user})
        return Response(serializer.data)


class InviteDetailView(BaseView):
    """
    Endpoint to get the details of invitation and to delete the invitation

    url: alpha/invitations/<invite_uid/
    """
    serializer_class = InviteSerializer

    def get(self, request, invite_uid):
        invite = get_object_or_404(Invite, pk=invite_uid)

        serializer = InviteSerializer(instance=invite, context={'network': self.network, 'user': self.user})
        return Response(serializer.data)

    def delete(self, request, invite_uid):

        invite = get_object_or_404(Invite, pk=invite_uid)
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        invite.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
