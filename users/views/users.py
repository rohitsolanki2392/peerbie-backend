from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404

from rest_framework.response import Response
from api.views import BaseView
from users.serializers import ProfileSerializer
from notifications.serializers import UserNotificationSerializer
from notifications.models import UserNotification
from users.models import Profile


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
