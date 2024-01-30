from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User
from django.utils.translation import ugettext as _

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView

from api.exceptions import ErrorPermissions, ErrorBadRequest
from ..models import Tag, ContactInformation, Profile
from ..serializers import TagSerializer


class TagsListView(BaseView):
    """
    Lists all the tags of the user, Associates tag for contacts.
    In POST request the paramaters are

    label -- new label of the tag
    contacts -- uids of contacts seperated by '|'

    url: alpha/users/<musername>/tags/
    """

    serializer_class = TagSerializer

    def get(self, request, username):

        profile = get_object_or_404(Profile.objects.only("id"), uid=username)
        user = profile.user
        if not self.user.profile.uid == username:
            raise ErrorPermissions()

        queryset = Tag.objects.filter(user=user)

        return self.paginate(queryset)

    def post(self, request, username):
        if self.user.profile.uid != username:
            raise ErrorPermissions()
        contacts = self.data.get("contacts", None)
        tag = self.data.get("tag", None)
        if not tag:
            raise ErrorBadRequest(_("tag needs to be specified."))
        if not contacts:
            raise ErrorBadRequest(_("contact uids needs to be specified."))
        contact_uids = [uid.strip() for uid in contacts.split("|")]
        tag = Tag.objects.get_or_create(user=self.user, label=tag)[0]
        for contact in ContactInformation.objects.filter(
            uid__in=contact_uids, imported_users=self.user
        ):
            if tag not in contact.tags.all():
                contact.tags.add(tag)
        serializer = TagSerializer(instance=tag)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class TagDetailView(BaseView):
    """
    Retrieve tag details, update tag label, disassociates contacts and delete tag.
    In PUT request the paramaters are

    tag -- new label of the tag
    contacts -- uids of contacts seperated by '|'

    url: alpha/users/<musername>/tags/<uid>/
    """

    serializer_class = TagSerializer

    def get(self, request, username, uid):
        if self.user.profile.uid != username:
            raise ErrorPermissions()
        tag = get_object_or_404(Tag, user=self.user, uid=uid)
        serializer = TagSerializer(instance=tag)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def put(self, request, username, uid):
        if self.user.profile.uid != username:
            raise ErrorPermissions()
        tag = get_object_or_404(Tag, user=self.user, uid=uid)
        label = self.data.get("tag")
        contacts = self.data.get("contacts", None)
        if label:
            try:
                tag.label = label
                tag.save()
            except Exception as e:
                raise ErrorBadRequest(e)
        if contacts:
            contact_uids = [pk.strip() for pk in contacts.split("|")]
            for contact in ContactInformation.objects.filter(uid__in=contact_uids):
                if tag not in contact.tags.all():
                    contact.tags.add(tag)
            for contact in ContactInformation.objects.filter(
                imported_users=self.user
            ).exclude(uid__in=contact_uids):
                if tag in contact.tags.all():
                    contact.tags.remove(tag)
        serializer = TagSerializer(instance=tag)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def delete(self, request, username, uid):
        if self.user.profile.uid != username:
            raise ErrorPermissions()
        tag = get_object_or_404(Tag, user=self.user, uid=uid)
        tag.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)
