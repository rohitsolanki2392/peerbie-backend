from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404
from django.utils.translation import ugettext as _

from django.http import JsonResponse

from rest_framework.response import Response
from api.views import BaseView
from api.exceptions import ErrorPermissions, ErrorBadRequest
from users.serializers import ProfileSerializer
from notifications.serializers import UserNotificationSerializer
from notifications.models import UserNotification
from users.models import Profile
from networks.models import Member
from rest_framework_simplejwt.authentication import JWTAuthentication


class UserListView(BaseView):
    """
    User Types Listng View.

    A BaseView derivative class with token authentication,
    for listing user types. Values are predefined.

    """

    serializer_class = ProfileSerializer

    def get(self, request, format=None):
        """Get the list of  user types defined in the system."""
        queryset = Profile.objects.all()

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(page, many=True)
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(queryset, many=True)
        return Response(serializer.data)


class UserDetailView(BaseView):
    """docstring for UserDetailView"""

    serializer_class = ProfileSerializer

    def get(self, request, username, format=None):
        user = get_object_or_404(User, username=username)
        profile = Profile.objects.get(user=user)

        serializer = ProfileSerializer(instance=profile)
        return Response(serializer.data)


class UserMuteView(BaseView):
    """docstring for UserMuteView"""

    serializer_class = UserNotificationSerializer

    def get(self, request, username, format=None):
        """Get the user's details"""
        user = get_object_or_404(User, username=username)
        queryset = UserNotification.objects.filter(user=user)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(page, many=True)
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(queryset, many=True)
        return Response(serializer.data)


class UserVisibilityView(BaseView):
    """Docstring."""

    def get_serializer_class(self):
        return None

    def get(self, request, username, format=None):
        """Get the user's details"""
        user = get_object_or_404(User, username=username)
        members = Member.objects.filter(user=user)
        visibility_list = []
        for member in members:
            visibility_list.append({
                "uid": member.uid,
                "visibility": member.visibility

            })
        return JsonResponse({"success": True, "data": visibility_list}, status=200)

    def post(self, request, username, format=None):
        """Allows updates on the user profile"""
        # Load user and make sure the current user can modify it
        user = get_object_or_404(User, username=username)
        if not self.user == user:
            raise ErrorPermissions()

        data = self.request.POST.copy()
        membership_uids = data.get('memberUid', None)
        visibility = data.get('visibility')
        visibility_list = []
        # Change user circle visibility settings
        if membership_uids:
            for member_uid in [uid.strip() for uid in membership_uids.split(',')]:
                member = Member.objects.filter(uid=member_uid).first()
                if member:
                    if visibility in [True, 1, '1', 'True', 'true']:
                        member.visibility = True
                    else:
                        member.visibility = False
                    member.save()
                    visibility_list.append({
                        "uid": member.uid,
                        "visibility": member.visibility

                    })

            return JsonResponse({"success": True, "data": visibility_list}, status=200)
        raise ErrorBadRequest(_("memberUid is not found"))
