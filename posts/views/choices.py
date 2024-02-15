import logging
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from django.shortcuts import get_object_or_404

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from api.views import BaseView

from ..models import Choice, Post
from ..forms import ChoiceForm, ChoiceChangeForm
from ..serializers import ChoiceSerializer

loger = logging.getLogger("commands")


class ChoiceForPostListView(BaseView):
    """
    Provides the lists of choices associated with question.

    url: alpha/posts/<post_uid>/choices/

    form: questions.forms.ChoiceForm

    """

    fields = []
    for f in ChoiceForm().fields:
        fields.append(
            {
                "name": f,
                "required": ChoiceForm().fields[f].required,
                "description": ChoiceForm().fields[f].help_text,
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
    serializer_class = ChoiceSerializer

    def get(self, request, post_uid):

        post = get_object_or_404(Post.objects.only("uid"), pk=post_uid)
        choices = []

        choices = Choice.objects.filter(post=post)

        return self.paginate(choices)

    def check_resource_ownership(self, post):
        """Makes sure the current user has access to the resource."""

        if not self.user.is_authenticated:
            raise ErrorCredentials()

        if self.user != post.author:
            raise ErrorPermissions()

        return

    def post(self, request, post_uid):

        post = get_object_or_404(Post, pk=post_uid)
        self.check_resource_ownership(post)
        form = ChoiceForm(self.data)
        if form.is_valid():
            choice = form.save()
            choice.post = post
            choice.save()
            serializer = ChoiceSerializer(instance=choice)
            post = Post.objects.get(uid=post_uid)
            post.summarized["choices"] = ChoiceSerializer(
                post.choices.all(), many=True
            ).data
            post.update_related_counts
            post.modified = post.modified
            post.save()
            post.delete_from_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        else:
            raise ErrorBadRequest(form.errors)


class ChoiceForPostDetailView(BaseView):
    """
    Provides the detail of choice.

    url: alpha/posts/<post_uid>/choices/<choice_uid>/

    form: questions.forms.ChoiceChangeForm

    """

    fields = []
    for f in ChoiceChangeForm().fields:
        fields.append(
            {
                "name": f,
                "required": ChoiceChangeForm().fields[f].required,
                "description": ChoiceChangeForm().fields[f].help_text,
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

    serializer_class = ChoiceSerializer

    def check_resource_ownership(self, post):
        """Makes sure the current user has access to the resource."""

        if not self.user.is_authenticated:
            raise ErrorCredentials()

        if self.user != post.author:
            raise ErrorPermissions()

        return

    def get(self, request, post_uid, choice_uid):
        post = get_object_or_404(Post.objects.only("uid"), pk=post_uid)
        choice = get_object_or_404(Choice.objects.select_related("post"), pk=choice_uid)
        if choice.post.uid != post.uid:
            raise ErrorPermissions()
        serializer = ChoiceSerializer(instance=choice)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, post_uid, choice_uid):

        post = get_object_or_404(Post, pk=post_uid)
        choice = get_object_or_404(Choice, pk=choice_uid)
        if choice.post != post:
            raise ErrorPermissions()
        self.check_resource_ownership(post)

        form = ChoiceChangeForm(self.data, instance=choice)
        if form.is_valid():
            choice = form.save()
            choice.save()
            serializer = ChoiceSerializer(instance=choice)
            post.summarized["choices"] = ChoiceSerializer(
                post.choices.all(), many=True
            ).data
            post.update_related_counts
            post.modified = post.modified
            post.save()
            post.delete_from_cache()
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            raise ErrorBadRequest(form.errors)
