from django import db
from django.shortcuts import get_object_or_404
from django.utils.translation import ugettext as _
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.models import User

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorPermissions, ErrorBadRequest
from users.models import ContactInformation, Profile
from notifications.models import InAppNotificationType
from networks.models import Network, Member

from ..models import Welcome, ValidationError
from ..serializers import WelcomeSerializer
from .generic import GenericForUserListView, GenericForContentListView


class WelcomeForUserListView(GenericForUserListView):
    __generic_class__ = Welcome
    serializer_class = WelcomeSerializer

    def create_hook(self, obj):
        "Log a welcome on an network"

        if isinstance(obj.content, Network):
            inappnotification_type = InAppNotificationType.objects.get(
                slug="network-welcome"
            )
            obj.create_inappnotifications(
                user=self.user, inappnotification_type=inappnotification_type
            )
        return


class WelcomeContentListView(GenericForContentListView):

    serializer_class = WelcomeSerializer

    def post(self, request, content_pk):
        """Creates a generic instance hanging from this content, requires the
        following data in the POST request:

            - username
            - apiKey

        Anything else in the dictionary will be sent to the generic constructor
        as-is, and data that isn't required by the object at all will be
        ignored.
        """
        # if not self.user.username == self.data.get('username', None):
        #     raise ErrorPermissions()

        # check the content we are attaching this to exists
        content = get_object_or_404(self.content_class, pk=content_pk)

        users = self.data.get("users", None)
        if not users:
            try:
                users = [content.user]
            except:
                users = [self.user]
        else:
            users = [user.strip() for user in users.split(",")]
            user_ids = Profile.objects.filter(uid__in=users).values_list(
                "user_id", flat=True
            )
            users = User.objects.filter(id__in=user_ids)
        for user in users:
            # send to the create method & validate
            gen = None

            try:
                gen = self.generic_class.create(
                    self.user, content, self.data, welcomed_user=user
                )
                self.create_hook(gen)
            except ValidationError as e:
                raise ErrorBadRequest(e.errors)
            except db.IntegrityError:
                if len(users) > 1:
                    raise ErrorBadRequest(
                        _(
                            "This resource already exists for this user %s for this content"
                        )
                        % user.username
                    )
                else:
                    raise ErrorBadRequest(
                        _("This resource can only be created once per user and content")
                    )
            except Exception as e:
                raise ErrorBadRequest(e.message)
        return Response(gen.serialized_data, status=status.HTTP_201_CREATED)

    def delete(self, request, content_pk):

        get_object_or_404(self.content_class, pk=content_pk)

        content_type = ContentType.objects.get_for_model(self.content_class)

        # retrieves the object for the user for deletion
        queryset = self.generic_class.objects.filter(
            content_type=content_type, content_uid=content_pk, welcomed_user=self.user
        )

        if queryset:
            for gen in queryset:
                gen.delete()
        else:
            raise ErrorBadRequest(_("No such content exist for user"))

        # Calling the hook
        self.delete_hook(gen)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WelcomeForNetworkListView(WelcomeContentListView):
    __generic_class__ = Welcome
    __content_class__ = Network
    serializer_class = WelcomeSerializer

    def create_hook(self, obj):
        "Log a welcome on an network"

        inappnotification_type = InAppNotificationType.objects.get(
            slug="network-welcome"
        )
        obj.create_inappnotifications(
            user=self.user, inappnotification_type=inappnotification_type
        )
        return

    def post(self, request, content_pk):
        # check the content we are attaching this to exists
        content = get_object_or_404(self.content_class, pk=content_pk)

        if not content.welcome:
            raise ErrorBadRequest(_("Request is not allowed on this resource."))

        return super(WelcomeForNetworkListView, self).post(request, content_pk)


class WelcomeForContactListView(WelcomeContentListView):
    __generic_class__ = Welcome
    __content_class__ = ContactInformation
    serializer_class = WelcomeSerializer

    def create_hook(self, obj):
        "Log a welcome on an network"

        inappnotification_type = InAppNotificationType.objects.get(
            slug="contact-welcome"
        )
        obj.create_inappnotifications(
            user=self.user, inappnotification_type=inappnotification_type
        )
        return

    def get(self, request, username):
        # filter the queryset by content instance
        content_type = ContentType.objects.get_for_model(self.content_class)
        profile = get_object_or_404(Profile.objects.only("id"), uid=username)
        content = profile.contact

        queryset = self.generic_class.objects.filter(
            content_type=content_type, content_uid=content.uid
        )

        return self.process_queryset(request, queryset)

    def post(self, request, username):
        """Creates a generic instance hanging from this content, requires the
        following data in the POST request:

            - username
            - apiKey

        Anything else in the dictionary will be sent to the generic constructor
        as-is, and data that isn't required by the object at all will be
        ignored.
        """
        if not str(self.user.profile.uid) == self.data.get("username", None):
            raise ErrorPermissions()

        # check the content we are attaching this to exists
        profile = get_object_or_404(Profile.objects.only("id"), uid=username)
        content = profile.contact

        # send to the create method & validate
        gen = None

        try:
            gen = self.generic_class.create(
                user, content, self.data, welcomed_user=self.user
            )
            self.create_hook(gen)
        except ValidationError as e:
            raise ErrorBadRequest(e.errors)
        except db.IntegrityError:
            raise ErrorBadRequest(
                _("This resource can only be created once per user and content")
            )
        except Exception as e:
            raise ErrorBadRequest(e.message)
        return Response(gen.serialized_data, status=status.HTTP_201_CREATED)

    def delete(self, request, username):

        profile = get_object_or_404(Profile.objects.only("id"), uid=username)
        content = profile.contact

        content_type = ContentType.objects.get_for_model(self.content_class)

        # retrieves the object for the user for deletion
        queryset = self.generic_class.objects.filter(
            content_type=content_type, content_uid=content.uid, welcomed_user=self.user
        )

        if queryset:
            for gen in queryset:
                gen.delete()
        else:
            raise ErrorBadRequest(_("No such content exist for user"))

        # Calling the hook
        self.delete_hook(gen)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WelcomeForMemberListView(WelcomeContentListView):
    __generic_class__ = Welcome
    __content_class__ = Member
    serializer_class = WelcomeSerializer

    def create_hook(self, obj):
        "Log a welcome on an network"

        inappnotification_type = InAppNotificationType.objects.get(
            slug="member-welcome"
        )
        obj.create_inappnotifications(
            user=self.user, inappnotification_type=inappnotification_type
        )
        return
