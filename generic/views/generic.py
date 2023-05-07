import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from django import db
from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils.translation import ugettext as _
from django.contrib.contenttypes.models import ContentType

from issues.models import ToDo

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView
from api.exceptions import ErrorBadRequest, ErrorPermissions, ErrorParameterNeeded
from utils.helpers import validate_assign_reward
from posts.models import Post
from users.models import Profile


class GenericViewConfigurationError(Exception):
    pass


class ContentError(Exception):
    pass


class GenericListViewBase(BaseView):

    serializer_class = None

    __generic_class__ = None  # a subclass of GenericBase

    #
    # Hooks to allow derived classes to add signals and so on
    #

    fields = [
        {
            "name": "content_type",
            "required": True,
            "description": "Content Type",
            "schema": coreschema.String()
        },
        {
            "name": "content_uid",
            "required": True,
            "description": "Content Uid",
            "schema": coreschema.String()
        },
        {
            "name": "parent",
            "required": False,
            "description": "Parent",
            "schema": coreschema.String()
        },
        {
            "name": "hashtags",
            "required": False,
            "description": "Hashtags",
            "schema": coreschema.String()
        },
        {
            "name": "mentioned_users",
            "required": False,
            "description": "Mentioned Users",
            "schema": coreschema.String()
        },
        {
            "name": "member",
            "required": False,
            "description": "Member",
            "schema": coreschema.String()
        },
        {
            "name": "location",
            "required": False,
            "description": "Location",
            "schema": coreschema.String()
        },
        {
            "name": "url",
            "required": False,
            "description": "Url",
            "schema": coreschema.String()
        },
        {
            "name": "images",
            "required": False,
            "description": "images",
            "schema": coreschema.Array()
        },
        {
            "name": "attachment_type",
            "required": False,
            "description": "Attachment Type",
            "schema": coreschema.String()
        },

    ]

    schema = ManualSchema(fields=[coreapi.Field(
        field['name'],
        required=field['required'],
        description=field['description'],
        location="path",
        schema=field['schema']) for field in fields])

    def filter_hook(self, queryset):
        """Override to apply an arbitrary filter on the objects returned"""
        return queryset

    def delete_hook(self, obj):
        "Called once an object is deleted. The return value is ignored"
        pass

    def create_hook(self, obj):
        """
        Called once an object is created, after commiting it to the database.

        Note: If changes are made to the object, they'll need to be saved again
        from this hook.
        """
        pass

    @property
    def generic_class(self):
        klass = getattr(self.__class__, '__generic_class__', None)
        if not klass:
            raise GenericViewConfigurationError("Subclasses of \
                    GenericForContentListView must specify what kind of \
                    content they support by specifying the __generic_class__ \
                    attribute")
        return klass

    def apply_sort_order(self, queryset):
        """Returns a queryset ordered by using the 'sort' parameter in the
        request.
        """
        sort = self.request.GET.get('sort', None)
        options = self.generic_class.get_sort_options()
        order = options.get(sort, None)
        if sort and not order:
            raise ErrorBadRequest('Invalid sort parameter')
        elif order:
            return queryset.order_by(order)

        return queryset

    def process_queryset(self, request, queryset):
        queryset = self.apply_sort_order(queryset)

        queryset = self.filter_hook(queryset)

        return self.paginate(queryset)


class GenericForUserListView(GenericListViewBase):
    # Returns all generics of a particular class linked to a user
    allowed_methods = ['get', 'post', 'delete']

    def guess_content(self):
        """Tries to guess the content type and UID the client is sending by
        following a series of steps. If at the end of the process no object
        is found, an exception is thrown.

        Returns:
            - on success returns a (content_type, content_uid) tuple.
        """
        supported_types = self.generic_class.get_supported_types()

        # Try to find a paramater in the form %(supportedType)sUid
        for content_type in supported_types.keys():
            content_pk = self.data.get('%sUid' % content_type, '')
            if content_pk:
                return (supported_types[content_type], content_pk)

        # Check for contentType parameter
        content_type = self.data.get('content_type', '')
        # Simple change to support "galleryItem"
        if content_type == "galleryItem":
            content_type = "galleryitem"
        content_class = supported_types.get(content_type, None)

        if not content_class:
            raise ContentError('content_type')

        # Finally, get the UID for the object
        content_pk = self.data.get('content_uid', '')

        if not content_pk:
            raise ContentError('content_uid')
        return (content_class, content_pk)

    def get(self, request, username):
        # first make sure the user exists
        print ("ssssasdadasd")
        profile = get_object_or_404(Profile.objects.only('id'), uid=username)
        user = profile.user

        # If the user is not the same user that is logged in, just crap out
        if not str(self.user.profile.uid) == username:
            raise ErrorPermissions()

        # filter the queryset by user and content type
        queryset = self.generic_class.for_user(user)

        # Fulltext filter
        params = self.request.GET
        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)

        # Active filter
        filter_string = params.get('filter', '')
        if filter_string == 'active' and hasattr(queryset, 'active'):
            queryset = queryset.active(query)
        if filter_string == 'inactive' and hasattr(queryset, 'inactive'):
            queryset = queryset.inactive(query)

        return self.process_queryset(request, queryset)

    def delete(self, request, username):
        """Deletes all generics matching the parameters"""
        profile = get_object_or_404(Profile.objects.only('id'), uid=username)
        user = profile.user

        # If the user is not the same user that is logged in, just crap out
        if not str(self.user.profile.uid) == username:
            raise ErrorPermissions()

        # filter by content
        content_class, content_pk = self.guess_content()
        content = get_object_or_404(content_class, pk=content_pk)

        # filter the queryset by content, then user
        queryset = self.generic_class.for_content(content)
        queryset = queryset.filter(user=user)

        # Delete and return
        for gen in queryset:
            gen.delete()

        # Calling the hook
        self.delete_hook(gen)

        return Response(status=status.HTTP_204_NO_CONTENT)

    def post(self, request, username):
        """Creates a generic instance hanging from this content, requires the
        following data in the POST request:

            - username
            - apiKey

        Anything else in the dictionary will be sent to the generic constructor
        as-is, and data that isn't required by the object at all will be
        ignored.
        """

        # If the user is not the same user that is logged in, just crap out
        if not str(self.user.profile.uid) == username:
            raise ErrorPermissions()

        # Try to guess the content type and UID
        try:
            content_class, content_pk = self.guess_content()
        except ContentError as e:
            print (e)
            raise ErrorParameterNeeded(e)

        if content_class._meta.model_name == 'todo':
            content = get_object_or_404(ToDo.all_objects.all(), pk=content_pk)
        else:
            content = get_object_or_404(content_class, pk=content_pk)

        # send to the create method & validate
        try:
            gen = self.generic_class.create(self.user, content, self.data)
            self.create_hook(gen)
            try:
                if self.network and self.network.points_earning and gen:
                    validate_assign_reward.delay(instance_id=gen.uid,
                                                 instance_type=self.generic_class.__name__,
                                                 user_id=self.user.id, network_id=self.network.uid)
            except:
                pass
        except ValidationError as e:
            raise ErrorBadRequest(e)
        except db.IntegrityError:
            raise ErrorBadRequest(_("This resource can only be created once per user and content"))
        return Response(
            self.serializer_class(instance=gen, user=self.user, network=self.network).data,
            status=status.HTTP_201_CREATED)


class GenericForContentListView(GenericListViewBase):

    allowed_methods = ['get', 'post', 'delete']
    __restrict_user__ = False
    __content_class__ = None

    """Returns all generics of the `content_type` linked to a piece of
    content.

    Important members:
        __content_class__: defines what content classes are supported by this
        generic.
        __restrict_user__: tells the view to only return those generics that
        were created by the current user.
    """

    @property
    def content_class(self):
        klass = getattr(self.__class__, '__content_class__', None)
        if not klass:
            raise GenericViewConfigurationError("Subclasses of \
                    GenericForContentListView must specify what kind of \
                    content they support by specifying the __content_class__ \
                    attribute")
        return klass

    def get(self, request, content_pk):
        # filter the queryset by content instance
        content_type = ContentType.objects.get_for_model(self.content_class)

        queryset = self.generic_class.objects.filter(
            content_type=content_type, content_uid=content_pk)
        return self.process_queryset(request, queryset)

    def post(self, request, content_pk):
        """Creates a generic instance hanging from this content, requires the
        following data in the POST request:

            - username
            - apiKey

        Anything else in the dictionary will be sent to the generic constructor
        as-is, and data that isn't required by the object at all will be
        ignored.
        """
        if not str(self.user.profile.uid) == self.data.get('username', None):
            raise ErrorPermissions()

        # check the content we are attaching this to exists
        content = get_object_or_404(self.content_class, pk=content_pk)

        # send to the create method & validate
        # credit = None
        try:
            gen = self.generic_class.create(self.user, content, self.data)
            self.create_hook(gen)
        except ValidationError as e:
            raise ErrorBadRequest(e.error_list)
        except db.IntegrityError:
            raise ErrorBadRequest(_("This resource can only be created once per user and content"))
        except Exception as e:
            raise ErrorBadRequest(e)
        # if gen.__class__.__name__ == 'Comment':
        #     if 'hashtags' in self.data:
        #         for hashtag in self.data['hashtags'].split(','):
        #             hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=content.network)[0]
        #             if hashtag not in gen.tags.all():
        #                 gen.tags.add(hashtag)
        #     if 'mentioned_users' in self.data:
        #         for mentioned_user in self.data.get('mentioned_users').split(','):
        #             mentioned_user = mentioned_user.strip()
        #             if User.objects.filter(username=mentioned_user).exists():
        #                 user = User.objects.get(username=mentioned_user)
        #                 if user not in gen.mentioned_users.all():
        #                     gen.mentioned_users.add(user)
        # result = gen.simplified
        # if credit:
        #     result['earnedCredit'] = credit.simplified_with_totalcredit
        try:
            if self.network and self.network.points_earning and gen:
                credit = validate_assign_reward.delay(instance_id=gen.uid, instance_type=self.generic_class.__name__,
                                                      user_id=self.user.id, network_id=self.network.uid)
        except:
            pass
        return Response(
            self.serializer_class(instance=gen, user=self.user, network=self.network).data,
            status=status.HTTP_201_CREATED)

    def delete(self, request, content_pk):

        get_object_or_404(self.content_class, pk=content_pk)

        content_type = ContentType.objects.get_for_model(self.content_class)

        # retrieves the object for the user for deletion
        queryset = self.generic_class.objects.filter(
            content_type=content_type, content_uid=content_pk, user=self.user)

        if queryset:
            for gen in queryset:
                gen.delete()
        else:
            raise ErrorBadRequest(_('No such content exist for user'))

        # Calling the hook
        self.delete_hook(gen)

        return Response(status=status.HTTP_204_NO_CONTENT)


class GenericDetailView(BaseView):
    allowed_methods = ['get', 'delete']
#
    __generic_class__ = None  # a subclass of GenericBase

    #
    # Hooks
    #
    def delete_hook(self, obj):
        "Called once an object is deleted. The return value is ignored"
        pass

    @property
    def generic_class(self):
        klass = getattr(self.__class__, '__generic_class__', None)
        if not klass:
            raise GenericViewConfigurationError("Subclasses of \
                    GenericForContentListView must specify what kind of \
                    content they support by specifying the __generic_class__ \
                    attribute")
        return klass

    def get(self, request, username, pk):
        """Get the simplified version of the generic.

        Note: this method requires the object instance to have a `simplified`
        property.
        """
        gen = get_object_or_404(self.generic_class, pk=pk)
        # if self.user and self.user.is_authenticated and gen.content.__class__.__name__ == 'Event':
        #     return gen.simplified_for_user(self.user)
        return Response(
            self.serializer_class(instance=gen, user=self.user, network=self.network).data,
            status=status.HTTP_200_OK)

    def delete(self, request, username, pk):
        """Deletes the generic object."""

        # make sure the user can only operate on he's own items
        if not str(self.user.profile.uid) == username:
            raise ErrorPermissions()

        # fetch the item and delete it
        gen = get_object_or_404(self.generic_class, pk=pk)

        if isinstance(gen.content, Post):
            gen.content.delete_from_cache()
        if hasattr(gen, 'post') and gen.post:
            gen.post.delete_from_cache()

        # Delete and send the signal to any listeners out there
        gen.delete()

        # Call the hook
        self.delete_hook(gen)

        return Response(status=status.HTTP_204_NO_CONTENT)
