from api.views import BaseView
from rest_framework.response import Response
from users.serializers import ProfileSerializer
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
