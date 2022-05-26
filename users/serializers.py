from datetime import datetime
from django.contrib.auth.models import User
from django.db.models import Q
from validate_email import validate_email

from django.conf import settings
from django.utils.translation import ugettext as _

# from uploads.models import Upload
from users.models import Profile, UserAddress, ContactInformation, Tag

from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
# from rest_framework.exceptions import PermissionDenied
from networks.models import Member

from geo.serializers import AddressSerializer, CountrySerializer
from uploads.serializers import UploadSerializer
from utils.cache.utils import cached
from api.serializers import BaseModelSerializer


class AuthTokenObtainPairSerializer(TokenObtainPairSerializer):

    default_error_messages = {
        'no_active_account': _('No active account found with the given credentials')
    }

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        return token

    def validate(self, attrs):
        username = attrs.get('username')
        if validate_email(username):
            user_obj = User.objects.filter(Q(username=username) | Q(email=username)).first()
            credentials = {
                'username': user_obj.username,
                'password': attrs.get("password")
            }
        else:
            credentials = {
                'username': username,
                'password': attrs.get('password')
            }
        data = super().validate(credentials)
        refresh = self.get_token(self.user)
        data['refresh'] = str(refresh)
        data['access'] = str(refresh.access_token)
        data['expires'] = (datetime.now() + refresh.access_token.lifetime).strftime('%Y-%m-%d %H:%M:00+0000')
        serializer = ProfileSerializer(instance=self.user.profile)
        data.update(serializer.data)
        # Add extra responses here
        return data


class AuthTokenRefreshSerializer(TokenRefreshSerializer):

    def validate(self, attrs):
        access_token_lifetime = settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME']
        expires = (datetime.now() + access_token_lifetime).strftime('%Y-%m-%d %H:%M:00+0000')
        data = super().validate(attrs)
        data['expires'] = expires
        return data


class UserAddressSerializer(serializers.ModelSerializer):

    # address = AddressSerializer()
    address = serializers.SerializerMethodField()

    class Meta:
        """Defining serializer meta data."""

        model = UserAddress
        exclude = ('network', )

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(UserAddressSerializer, self).__init__(*args, **kwargs)

    def get_address(self, obj):
        return AddressSerializer(obj.address).data if obj.address_id else None


class ProfileSerializer(serializers.ModelSerializer):
    """Serializer of Device data, entered when a device first registered."""

    name = serializers.SerializerMethodField()
    username = serializers.CharField(source='user.username')
    userId = serializers.SerializerMethodField(method_name='get_userid')
    muteSettings = serializers.SerializerMethodField(method_name='get_mutesettings')
    dailyDigestSettings = serializers.SerializerMethodField(method_name='get_dailydigestsettings')
    contactsMute = serializers.SerializerMethodField(method_name='get_contactsmute')
    tags = serializers.SerializerMethodField()
    postsLastSeen = serializers.CharField(source='posts_last_seen')
    zoom_linked = serializers.SerializerMethodField()
    zoom_expires = serializers.SerializerMethodField()
    dateJoined = serializers.CharField(source='user.date_joined')
    commentCount = serializers.SerializerMethodField(method_name='get_commentcount')
    postCount = serializers.SerializerMethodField(method_name='get_postcount')
    rsvpCount = serializers.SerializerMethodField(method_name='get_rsvpcount')
    flagCount = serializers.SerializerMethodField(method_name='get_flagcount')
    # purchaseCount = serializers.SerializerMethodField()
    # availableVoucherCount = serializers.SerializerMethodField()
    membershipCount = serializers.CharField(source='get_membership_count')
    # voucherCount = serializers.SerializerMethodField()
    # images = UploadSerializer(many=True, read_only=True)
    images = serializers.SerializerMethodField(method_name='get_images')

    country = serializers.SerializerMethodField(method_name='get_country')

    # country = CountrySerializer()
    # galleryCount = serializers.SerializerMethodField()
    currentLocation = UserAddressSerializer(source='current_location')
    hometownLocation = UserAddressSerializer(source='hometown_location')
    # availabilityStatus = serializers.CharField(source='availability_status')
    # availabilityStatusChoices = serializers.CharField(source='availability_status_choices')
    phoneNumber = serializers.CharField(source='phone_number')
    unreadInAppNotificationsCount = serializers.SerializerMethodField(method_name='get_unreadinappnotificationscount')
    firstName = serializers.CharField(source='user.first_name')
    lastName = serializers.CharField(source='user.last_name')
    email = serializers.CharField(source='user.email')
    muted = serializers.SerializerMethodField()

    @property
    def get_recent_author_image(self):
        if self.image:
            return  # self.image.simplified
        return None

    class Meta:
        """Defining serializer meta data."""

        model = Profile
        exclude = ('posts_last_seen', 'user_platform', 'modified',
                   'startup_uid', 'phone_number', 'last_seen', 'point',
                   'zoom_token', 'zoom_user_id', 'zoom_acc_id', 'user', 'contact', 'image',
                   'city', 'startup_type', 'language',
                   'current_location', 'hometown_location')

    def get_images(self, obj):
        return UploadSerializer(obj.images.all(), many=True).data if obj.images.exists() else None

    def get_country(self, obj):
        return CountrySerializer(obj.country).data if obj.country_id else None

    def get_name(self, obj):
        return obj.get_full_name

    def get_userid(self, obj):
        return obj.user_id

    def get_mutesettings(self, obj):
        return obj.user.user_notification.filter(
            mute=True,
            network__isnull=False).values_list('network_id', flat=True)

    def get_dailydigestsettings(self, obj):
        return obj.user.user_notification.filter(
            daily_digest=True, network__isnull=False).values_list('network_id', flat=True)

    def get_contactsmute(self, obj):
        return obj.user.user_notification.filter(mute=True, contact__isnull=False).exists()

    def get_tags(self, obj):
        return [tag['label'] for tag in Tag.objects.filter(user_id=obj.user_id).values('label')]

    def get_zoom_linked(self, obj):
        if obj.zoom_token:
            return True
        return False

    def get_zoom_expires(self, obj):
        if obj.zoom_token:
            return obj.zoom_token['expires']
        return None

    def get_commentcount(self, obj):
        return obj.comments_filtered.count()

    def get_postcount(self, obj):
        return obj.active_post_count

    def get_rsvpcount(self, obj):
        return obj.active_event_rsvps.count()

    def get_flagcount(self, obj):
        return obj.flags.count()

    # def get_galleryCount(self, obj):
    #     return GalleryItem.objects.filter(image__owner=obj.user).count()

    def get_unreadinappnotificationscount(self, obj):
        if obj.notifications_last_seen:
            return obj.user.messages.filter(created__gt=obj.notifications_last_seen).count()
        else:
            return obj.user.messages.count()

    def get_muted(self, obj):
        return obj.user.user_notification.first().uid if obj.user.user_notification.exists() else None


class ContactInformationSerializer(serializers.ModelSerializer):

    class Meta:
        model = ContactInformation
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        self.member = kwargs.pop('member', None)

        super(ContactInformationSerializer, self).__init__(*args, **kwargs)


class TagSerializer(serializers.ModelSerializer):

    class Meta:
        model = Tag
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(TagSerializer, self).__init__(*args, **kwargs)


# class ImageSerializer(serializers.ModelSerializer):
#     class Meta:
#         model = Upload
#         fields = ['sizes', 'thumbnails', 'uid', 'url']


class ImageSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {
            'sizes': obj.sizes,
            'thumbnails': obj.thumbnails,
            'uid': obj.uid,
            'url': obj.url,
        }


class UserSerializer(BaseModelSerializer):

    # @cached
    def _summarized(self, obj):
        data = self._simplified(obj)
        membership = self.get_membership(obj)
        if membership:
            data.update(membership)
        return data

    @cached(timeout=600)
    def get_membership(self, obj):
        data = {}
        if self.network and Member.objects.filter(user=obj, network=self.network).exists():
            member = Member.objects.filter(user=obj, network=self.network).values('formatted_role',
                                                                                  'uid', 'primary_role').first()
            data['formatted_role'] = member['formatted_role']
            data['primary_role'] = member['primary_role']
            data['member_id'] = member['uid']
        return data

    @cached
    def _simplified(self, obj):
        return {
            'username': obj.username,
            'first_name': obj.first_name,
            'last_name': obj.last_name,
            'images': ImageSerializer(obj.profile.images.all(), many=True).data,
            'userId': obj.id,
            'name': obj.profile.get_full_name,
            'email': obj.email,
            # 'resource_uri': obj.profile.get_api_uri()
        }

#
# class UserSerializer(serializers.ModelSerializer, BaseSerializer):
#     images = ImageSerializer(source='profile.images', many=True, read_only=True)
#     userId = serializers.CharField(source='id', read_only=True)
#     name = serializers.CharField(source='profile.get_full_name', read_only=True)
#     # name = serializers.SerializerMethodField()
#
#     formatted_role = serializers.SerializerMethodField()
#     member_id = serializers.SerializerMethodField()
#     primary_role = serializers.SerializerMethodField()
#
#     class Meta:
#         model = User
#         fields = ['username', 'first_name', 'last_name', 'images', 'userId', 'name',
#                   'formatted_role', 'member_id', 'primary_role', 'email']
#
#     @staticmethod
#     @cached
#     def get_serialized_user(obj, network=None, user=None):
#         if network and user:
#             return UserSerializer(instance=obj, network=network, user=user, read_only=True).data
#         elif network:
#             return UserSerializer(instance=obj, network=network, read_only=True).data
#         elif user:
#             return UserSerializer(instance=obj, user=user, read_only=True).data
#
#         return UserSerializer(instance=obj, read_only=True).data
#
#
#     # def get_name(self, obj):
#     #     full_name = obj.get_full_name() or obj.username
#     #     if full_name == obj.username:
#     #         full_name = full_name.replace(full_name[:8], '*' * 8)
#     #     return full_name
#
#
#     @cached(timeout=30)
#     def has_memebrship(self, obj, network):
#         if self.network and Member.objects.filter(user=obj, network=network).exists():
#             member = Member.objects.filter(user=obj, network=network).values('formatted_role', 'uid', 'primary_role').first()
#             return member
#         return None
#
#     # @cached
#     def get_formatted_role(self, obj):
#         member = self.has_memebrship(obj, self.network)
#         if member:
#             return member['formatted_role']
#         return None
#
#     # @cached
#     def get_member_id(self, obj):
#         member = self.has_memebrship(obj, self.network)
#         if member:
#             return member['uid']
#         return None
#
#     # @cached
#     def get_primary_role(self, obj):
#         member = self.has_memebrship(obj, self.network)
#         if member:
#             return member['primary_role']
#         return None


# class SimplifiedUserSerializer(serializers.ModelSerializer):
#     images = ImageSerializer(source='profile.images', many=True, read_only=True)
#     userId = serializers.CharField(source='id', read_only=True)
#     name = serializers.CharField(source='profile.get_full_name', read_only=True)
#     resource_uri = serializers.CharField(source='profile.get_api_uri', read_only=True)
#     # name = serializers.SerializerMethodField()
#
#     class Meta:
#         model = User
#         fields = ['username', 'first_name', 'last_name', 'images', 'userId', 'name', 'resource_uri']
#
#
#     @staticmethod
#     @cached
#     def get_serialized_user(obj):
#         return SimplifiedUserSerializer(instance=obj, read_only=True).data


class ActivityLogSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        return self._simplified(obj)

    @cached
    def _simplified(self, obj):
        return {
            'label': obj.label,
            'user': UserSerializer(obj.member.user, network=obj.network, user=obj.member.user).data,
            'created': obj.created,
            'uid': obj.uid,
            'text': obj.text,
            'tasks': [{'uid': task.uid, 'title': task.title} for task in obj.todos]
        }
