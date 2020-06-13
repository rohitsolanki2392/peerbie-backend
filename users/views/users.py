from datetime import datetime
from django.db.models import Q
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404
from django.utils.translation import ugettext as _
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.contenttypes.models import ContentType
from django.http import JsonResponse
from djangorestframework_camel_case.parser import CamelCaseJSONParser

from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt.views import TokenObtainPairView


from api.views import BaseView
from api.exceptions import ErrorPermissions, ErrorBadRequest
from users.serializers import ProfileSerializer, ContactInformationSerializer, AuthTokenObtainPairSerializer
from notifications.serializers import UserNotificationSerializer, UserContentNotificationSerializer
from notifications.models import UserNotification, UserContentNotification
from users.models import Profile, ContactInformation, Tag
from networks.models import Member, Network
from users.forms import ContactInformationForm


class NoUnderscoreBeforeNumberCamelCaseJSONParser(CamelCaseJSONParser):
    json_underscoreize = {'no_underscore_before_number': True}


class UserListView(BaseView):
    """
    User Types Listng View.

    A BaseView derivative class with token authentication,
    for listing user types. Values are predefined.

    """

    serializer_class = ProfileSerializer
    # parser_classes = (NoUnderscoreBeforeNumberCamelCaseJSONParser,)

    def get(self, request, format=None):
        """Get the list of  user types defined in the system."""
        queryset = Profile.objects.all()
        return self.paginate(queryset)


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

        return self.paginate(queryset)


class UserVisibilityView(BaseView):
    """Docstring."""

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
        # Change user network visibility settings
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


class ChangePasswordView(BaseView):
    """
    Endpoint for updating user password

    url: /alpha/users/<username>/password/change/

    parameters:
        username,
        apiKey,
        old_password,
        new_password1,
        new_password2,

    """

    serializer_class = ProfileSerializer

    def put(self, request, username):
        user = get_object_or_404(User, username=username)
        if not self.user == user:
            raise ErrorPermissions()
        form = PasswordChangeForm(user=user, data=self.DATA)
        if form.is_valid():
            form.save()
            serializer = ProfileSerializer(instance=user.profile)
            return Response(serializer.data, status=status.HTTP_200_OK)
        raise ErrorBadRequest(form.errors)


class UserContentMuteView(BaseView):
    """
    Lists all the networks.

    url: alpha/users/<username>/mutecontents/
    """

    serializer_class = UserContentNotificationSerializer

    def get(self, request, username):
        """Returns a list of networks associated with a account"""

        params = request.GET

        user = get_object_or_404(User, username=username)
        queryset = UserContentNotification.objects.filter(user=user)
        network = params.get('network', None)
        if network and Network.objects.filter(uid=network).exists():
            network = Network.objects.get(uid=network)
            queryset = queryset.filter(network=network)

        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)

        return self.paginate(queryset)

    def post(self, request, username):

        data = request.POST.copy()
        user = get_object_or_404(User, username=username)
        mute = UserContentNotification(user=user)
        network_uid = data.get('networkUid', None)
        content_uid = data.get('contentUid', None)
        content_type = data.get('contentType', None)

        if network_uid and Network.objects.filter(uid=network_uid).exists():
            network = Network.objects.get(uid=network_uid)
            mute.network = network
        if content_type and content_uid:
            mute.content_type = ContentType.objects.get(model=content_type)
            mute.content_uid = content_uid
        mute.save()
        if not mute.network and mute.content.network:
            mute.network = mute.content.network
            mute.save()
        serializer = UserContentNotificationSerializer(
            instance=mute, context={'network': self.network, 'user': self.user})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class UserContentMuteDetailView(BaseView):
    """
    Get the mute record and allows to edit and delete the details.

    url: alpha/users/<username>/mutecontents/<mute_uid>/

    """

    serializer_class = UserContentNotificationSerializer

    def get(self, request, username, mute_uid):
        mute = get_object_or_404(UserContentNotification, pk=mute_uid)

        serializer = UserContentNotificationSerializer(
            instance=mute, context={'network': self.network, 'user': self.user})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, username, mute_uid):
        mute = get_object_or_404(UserContentNotification, pk=mute_uid)
        if mute.user != self.user:
            raise ErrorPermissions()
        mute.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserMuteDetailView(BaseView):
    """
    Get the mute record and allows to edit and delete the details.

    url: alpha/users/<username>/mute/<mute_uid>/

    """
    serializer_class = UserNotificationSerializer

    def get(self, request, username, mute_uid):
        mute = get_object_or_404(UserNotification, pk=mute_uid)
        if mute.user.username != username:
            raise ErrorPermissions()

        serializer = UserNotificationSerializer(instance=mute, context={'network': self.network, 'user': self.user})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, username, mute_uid):
        mute = get_object_or_404(UserNotification, pk=mute_uid)
        if mute.user != self.user:
            raise ErrorPermissions()

        data = self.DATA.copy()
        mute_period = data.get('mute_period')
        if mute_period:
            mute.mute_period = UserNotification.MutePeriod.from_slug(mute_period)
        notification_type = data.get('notification_type')
        if notification_type:
            mute.notification_type = UserNotification.NotificationType.from_slug(notification_type)
        notification_method = data.get('notification_method')
        if notification_method:
            mute.notification_method = UserNotification.NotificationMethod.from_slug(notification_method)

        mute.mute_from = datetime.utcnow()
        mute.save()
        serializer = UserNotificationSerializer(instance=mute, context={'network': self.network, 'user': self.user})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, username, mute_uid):
        mute = get_object_or_404(UserNotification, pk=mute_uid)
        if mute.user != self.user:
            raise ErrorPermissions()
        mute.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ContactsListView(BaseView):
    """
    Lists all the contacts imported by the user. No Pagination is provided for this endpoint.

    url: alpha/users/<username>/contacts/

    form: users.forms.ContactInformationForm

    Note: Pass the parameters in form as a single string in the format
    key=value separated by comma and delimited by "|" symbol.
    This endpoint also allows to associate or disassociate contacts with the user.
    """

    serializer_class = ContactInformationSerializer

    def get(self, request, username):

        user = get_object_or_404(User, username=username)
        if not self.user.username == username:
            raise ErrorPermissions()

        queryset = ContactInformation.objects.filter(user_contact__user__isnull=False, imported_users=user)

        return self.paginate(queryset)

    def post(self, request, username):
        if self.user.username != username:
            raise ErrorPermissions()
        contacts = request.POST.get('contacts', None)
        result = []
        for contact in contacts.split("|"):
            data = {}
            for item in contact.split(","):
                j = item.split("=")
                k = iter(j)
                d = dict(zip(k, k))
                data.update(d)
            if 'phone' in data and ContactInformation.objects.filter(phone1=data['phone']).exists():
                contact = ContactInformation.objects.filter(phone1=data['phone'])[0]
            elif 'email' in data and ContactInformation.objects.filter(email=data['email']).exists():
                contact = ContactInformation.objects.filter(email=data['email'])[0]
            else:
                form = ContactInformationForm(data)
                if form.is_valid():
                    contact = form.save()
            if not isinstance(contact, ContactInformation):
                continue
            contact.first_name = contact.first_name or data.get('firstname', None)
            contact.last_name = contact.last_name or data.get('lastname', None)
            contact.email = contact.email or data.get('email', None)
            contact.phone1 = contact.phone1 or data.get('phone', None)
            if not contact.user and User.objects.filter(
                Q(username=contact.phone1) | Q(username=contact.email) |
                    Q(email=contact.email)).exists():
                user = User.objects.filter(
                    Q(username=contact.phone1) | Q(username=contact.email) | Q(email=contact.email))[0]
                user.profile.contact = contact
                contact.save()
                user.profile.save()

            if contact.user:
                if self.user != contact.user:
                    tag = Tag.objects.get_or_create(label='friend', user=self.user)[0]
                    contact.tags.add(tag)

            contact.save()
            if self.user not in contact.imported_users.all():
                contact.imported_users.add(self.user)
                contact.save()
            result.append(contact.first_name)

        return Response({"success": "ok"}, status=status.HTTP_200_OK)

    def put(self, request, username):
        if self.user.username != username:
            raise ErrorPermissions()

        contacts = self.DATA.get('contacts', None)
        associated = []
        if contacts is not None:
            for contact in contacts.split("|"):
                data = {}
                for item in contact.split(","):
                    j = item.split("=")
                    k = iter(j)
                    d = dict(zip(k, k))
                    data.update(d)
                if 'phone' in data and ContactInformation.objects.filter(phone1=data['phone']).exists():
                    contact = ContactInformation.objects.filter(phone1=data['phone'])[0]
                elif 'email' in data and ContactInformation.objects.filter(email=data['email']).exists():
                    contact = ContactInformation.objects.filter(email=data['email'])[0]
                else:
                    form = ContactInformationForm(data)
                    if form.is_valid():
                        contact = form.save()
                    if not isinstance(contact, ContactInformation):
                        continue
                    contact.first_name = contact.first_name or data.get('firstname', None)
                    contact.last_name = contact.last_name or data.get('lastname', None)
                    contact.email = contact.email or data.get('email', None)
                    contact.phone1 = contact.phone1 or data.get('phone', None)
                if not contact.user and User.objects.filter(
                    Q(username=contact.phone1) | Q(username=contact.email) |
                        Q(email=contact.email)).exists():
                    user = User.objects.filter(
                        Q(username=contact.phone1) | Q(username=contact.email) |
                        Q(email=contact.email))[0]
                    user.profile.contact = contact
                    contact.save()
                    user.profile.save()

                if contact.user:
                    if self.user != contact.user:
                        tag = Tag.objects.get_or_create(label='friend', user=self.user)[0]
                        if tag not in contact.tags.all():
                            contact.tags.add(tag)

                contact.save()
                if self.user not in contact.imported_users.all():
                    contact.imported_users.add(self.user)
                    contact.save()
                associated.append(contact.first_name)

        disassociate = self.DATA.get('disassociate', None)
        disassociated = []
        if disassociate is not None:
            for items in disassociate.split("|"):
                data = {}
                for item in items.split(","):
                    j = item.split("=")
                    k = iter(j)
                    d = dict(zip(k, k))
                    data.update(d)
                if 'phone' in data and ContactInformation.objects.filter(phone1=data['phone']).exists():
                    contact = ContactInformation.objects.filter(phone1=data['phone'])[0]
                elif 'email' in data and ContactInformation.objects.filter(email=data['email']).exists():
                    contact = ContactInformation.objects.filter(email=data['email'])[0]
                else:
                    contact = None
                if contact and self.user in contact.imported_users.all():
                    contact.imported_users.remove(self.user)
                    for tag in Tag.objects.filter(user=self.user):
                        if tag in contact.tags.all():
                            contact.tags.remove(tag)
                    contact.save()

                    disassociated.append(contact.first_name)
        return Response({'associated': len(associated), 'disassociated': len(disassociated)}, status=status.HTTP_200_OK)


class AuthTokenObtainPairView(TokenObtainPairView):
    serializer_class = AuthTokenObtainPairSerializer
