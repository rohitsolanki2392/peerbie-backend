# from django.contrib.auth.models import User
# from django.contrib.postgres import fields
from rest_framework import serializers
from datetime import date, datetime

from network_settings.models import Role
from networks.models import Network, Member, ChannelMember, UserActivityLog, NetworkSSOConfig, Domain
from notifications.models import UserNetworkNotificationSetting, UserNotification
# from uploads.models import Upload
# from users.models import Profile
# from django.contrib.contenttypes.models import ContentType
from users.serializers import UserSerializer
from uploads.serializers import UploadSerializer
from network_settings.serializers import SubscriptionTemplateSerializer
from utils.cache.utils import cached
from api.serializers import BaseSerializer, BaseModelSerializer
from users.models import IdentityProvider
from payments.models import NetworkCurrentPlan


class NetworkSerializer(serializers.ModelSerializer, BaseSerializer):

    android_app_url = serializers.CharField(source='and_app_url')
    android_app_id = serializers.CharField(source='and_app_id')
    android_package_name = serializers.CharField(source='and_package_name')
    # logo = UploadSerializer()
    logo = serializers.SerializerMethodField()
    muted = serializers.SerializerMethodField()
    active_members_count = serializers.SerializerMethodField()
    pending_membership_count = serializers.SerializerMethodField()
    name = serializers.CharField(source='formatted_name')
    roles = serializers.SerializerMethodField()
    subscription_templates = SubscriptionTemplateSerializer(many=True, source='subscriptions')
    city_name = serializers.SerializerMethodField()
    email = serializers.CharField(source='admin.email')
    invite_only = serializers.SerializerMethodField()
    admin_username = serializers.CharField(source='admin.username')
    membership_uid = serializers.SerializerMethodField()
    sub_type = serializers.CharField(source='get_sub_type')
    # points_table_privacy_slug = serializers.CharField(source='points_table_privacy_as_slug')

    class Meta:
        model = Network
        fields = ('uid', 'android_app_url', 'ios_app_url', 'logo', 'network_type',
                  'list_locations', 'ios_app_id', 'title', 'muted', 'availability_status_choices',
                  'state', 'sharability', 'active_members_count', 'android_app_id', 'email',
                  'validation_value', 'android_package_name', 'static_locations', 'ios_package_name',
                  'ios_app_id', 'ios_package_name', 'pending_membership_count', 'about', 'roles',
                  'subscription_templates', 'city_name', 'invite_only', 'name', 'points_earning',
                  'admin_username', 'membership_uid', 'share_url', 'sub_type', 'privacy_settings',
                  'points_table_privacy', 'points_table_privacy_as_slug', 'welcome', 'timezone',
                  'coverage', 'status_change_notification', 'quick_messages', 'city_id', 'reminder_settings')

    def get_logo(self, obj):
        # return UploadSerializer(obj.logo).data if obj.logo_id else None
        return obj.get_logo()

    def get_muted(self, obj):
        if self.user and self.user.is_authenticated:
            return UserNetworkNotificationSetting.objects.filter(
                user=self.user, network=obj).values('uid').first()['uid'] \
                if UserNetworkNotificationSetting.objects.filter(
                user=self.user, network=obj).exists() else None
        else:
            return None

    def get_active_members_count(self, obj):
        return obj.get_active_members_count

    def get_pending_membership_count(self, obj):
        return obj.get_pending_membership_count()

    # def get_active_members_count(self, obj):
    #     return Member.objects.filter(network=obj, state=Member.States.Active.value).count()
    #
    # def get_pending_membership_count(self, obj):
    #     return Member.objects.filter(
    #         network=obj, state=Member.States.Pending.value).count()

    def get_roles(self, obj):
        # roles = []
        # role_list = obj.roles.filter(type=Role.RoleTypes.MEMBER.value).values('slug', 'name', 'validation_method')
        # for role in role_list:
        #     roles.append({
        #         'slug': role['slug'],
        #         'name': role['name'],
        #         'validationMethod': role['validation_method']
        #     })
        return obj.get_roles()

    def get_invite_only(self, obj):
        return obj.api_request_state == obj.ApiRequestStates.Invite_Only.value

    def get_city_name(self, obj):
        return obj.city.name if obj.city_id else None

    def get_membership_uid(self, obj):
        if self.user and self.user.is_authenticated:
            membership = Member.objects.filter(user=self.user, network=obj).values('uid').first()
            return membership['uid'] if membership else None
        return None


class NetworkBaseSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached(timeout=21600)
    def _simplified(self, obj):
        return {
            'uid': obj.uid,
            'name': obj.name,
            'logo': self.get_logo(obj),
            'network_type': obj.network_type,
            'android_app_url': obj.and_app_url,
            'ios_app_url': obj.ios_app_url,
            'invite_only': self.get_invite_only(obj),
            'validation_value': obj.validation_value,
            'admin_username': obj.admin.username,
            'roles': self.get_roles(obj),
            'share_url': obj.share_url,
            'pending_membership_count': self.get_pending_membership_count(obj),
            'email': obj.admin.email,
            'sub_type': obj.sub_type,
            'active_members_count': self.get_active_members_count(obj),
            'points_earning': obj.points_earning,
            'privacy_settings': obj.privacy_settings,
            'city_name': self.get_city_name(obj),
            'city_id': obj.city_id,
            'subscription': self.get_subscription(obj)
         }

    def get_city_name(self, obj):
        return obj.city.name if obj.city_id else None

    def get_subscription(self, obj):
        current_plan = NetworkCurrentPlan.objects.filter(network=obj).first()
        if not current_plan:
            return {}

        trial_end = 0
        if current_plan.subscription_template and current_plan.subscription_template.trial_period == 0:
            trial_end = 0
        if current_plan.trial_end:
            if current_plan.trial_end > datetime.now():
                trial_end = (current_plan.trial_end - datetime.now()).days

        return {
            'subscription_plan': current_plan.subscription_template.summarized
            if current_plan.subscription_template else None,
            'trial_end': trial_end,
            'cancel_at': current_plan.cancel_at,
            'purchased_plan': current_plan.subscription_created_date != current_plan.termination_request_date,
            'renewable_date': current_plan.get_renewable_date()
        }

    def get_logo(self, obj):
        return obj.get_logo()

    def get_invite_only(self, obj):
        return obj.api_request_state == obj.ApiRequestStates.Invite_Only.value

    def get_active_members_count(self, obj):
        return obj.get_active_members_count

    def get_pending_membership_count(self, obj):
        return obj.get_pending_membership_count()

    def get_roles(self, obj):
        return obj.get_roles()

#
# class NetworkBaseSerializer(serializers.ModelSerializer, BaseSerializer):
#
#     android_app_url = serializers.CharField(source='and_app_url')
#     # logo = UploadSerializer()
#     logo = serializers.SerializerMethodField()
#     name = serializers.CharField(source='formatted_name')
#     invite_only = serializers.SerializerMethodField()
#     admin_username = serializers.CharField(source='admin.username')
#     roles = serializers.SerializerMethodField()
#     email = serializers.CharField(source='admin.email')
#     pending_membership_count = serializers.SerializerMethodField()
#     sub_type = serializers.CharField(source='get_sub_type')
#     active_members_count = serializers.SerializerMethodField()
#     city_name = serializers.SerializerMethodField()
#     subscription = serializers.SerializerMethodField()
#
#     class Meta:
#         model = Network
#         fields = ('uid', 'name', 'logo', 'network_type', 'android_app_url', 'ios_app_url',
#                   'invite_only', 'validation_value', 'admin_username', 'roles', 'share_url',
#                   'pending_membership_count', 'email', 'sub_type', 'active_members_count',
#                   'points_earning', 'privacy_settings', 'city_name', 'city_id', 'subscription',
#                   )
#
#     def __init__(self, *args, **kwargs):
#         super(NetworkBaseSerializer, self).__init__(*args, **kwargs)
#
#     def get_city_name(self, obj):
#         return obj.city.name if obj.city_id else None
#
#     def get_subscription(self, obj):
#         current_plan = NetworkCurrentPlan.objects.filter(network=obj).first()
#         if not current_plan:
#             return {}
#
#         trial_end = 0
#         if current_plan.subscription_template and current_plan.subscription_template.trial_period == 0:
#             trial_end = 0
#         if current_plan.trial_end:
#             if current_plan.trial_end > datetime.now():
#                 trial_end = (current_plan.trial_end - datetime.now()).days
#
#         return {
#             'subscription_plan': current_plan.subscription_template.summarized
#             if current_plan.subscription_template else None,
#             'trial_end': trial_end,
#             'cancel_at': current_plan.cancel_at,
#             'purchased_plan': current_plan.subscription_created_date != current_plan.termination_request_date,
#             'renewable_date': current_plan.get_renewable_date()
#         }
#
#     def get_logo(self, obj):
#         return UploadSerializer(obj.logo).data if obj.logo_id else None
#
#     def get_invite_only(self, obj):
#         return obj.api_request_state == obj.ApiRequestStates.Invite_Only.value
#
#     def get_active_members_count(self, obj):
#         return Member.objects.filter(network=obj, state=Member.States.Active.value).count()
#
#     def get_pending_membership_count(self, obj):
#         return Member.objects.filter(
#             network=obj, state=Member.States.Pending.value).count()
#
#     def get_roles(self, obj):
#         roles = []
#         role_list = obj.roles.filter(type=Role.RoleTypes.MEMBER.value).values('slug', 'name', 'validation_method')
#         for role in role_list:
#             roles.append({
#                 'slug': role['slug'],
#                 'name': role['name'],
#                 'validationMethod': role['validation_method']
#             })
#         return roles


class MemberListSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({'state': obj.state})
        return data

    @cached(timeout=18000)
    def _simplified(self, obj):
        return {
            'uid': obj.uid,
            'my_todo_list_id': obj.todolist_id,
            'role_slug': self.get_role_slug(obj),
            'favorite_id': obj.folder_id,
            'validation_method': self.get_validation_method(obj),
            'manager': self.get_manager(obj),
            'network': NetworkBaseSerializer(obj.network).data,
            'start_day': self.get_start_day(obj),
            'end_day': self.get_end_day(obj),
            'bio_line': obj.bio_line,
            'role': self.get_role(obj),
            'member_type': obj.member_type,
            'availability_status': obj.availability_status,
            'visibility': obj.visibility,
            'joined': obj.joined, 'paid': obj.paid,
            'activity_notification_count': obj.activity_notification_count,
            # 'account_notification_count': obj.account_notification_count,
            'privacy_settings': obj.privacy_settings,
        }

    def get_role_slug(self, obj):
        return obj.member_role.role.slug if (obj.member_role and obj.member_role.role) else None

    def get_role(self, obj):
        return obj.role.name if obj.role else None

    def get_validation_method(self, obj):
        return obj.role.validation_method if obj.role else None

    def get_manager(self, obj):
        return True if Member.objects.filter(manager=obj).exists() else False

    def get_start_day(self, obj):
        return UserActivityLog.objects.filter(
            user=obj.user, network=obj.network,
            start_time__date=date.today()).exists()

    def get_end_day(self, obj):
        return UserActivityLog.objects.filter(
            user=obj.user, network=obj.network,
            end_time__date=date.today()).exists()


class MemberSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({'posts_last_seen': obj.posts_last_seen,
                     'my_relations': obj.my_relations,
                     'state': obj.state, 'validated': obj.validated})
        return data

    @cached(version=2)
    def _simplified(self, obj):
        return {
            'uid': obj.uid,
            'my_todo_list_id': obj.todolist_id,
            'user': self.get_user(obj),
            'member_role': self.member_role(obj),
            'favorite_id': obj.folder_id,
            'validation_method': self.get_validation_method(obj),
            'manager': self.get_manager(obj),
            'network': NetworkBaseSerializer(obj.network).data,
            'start_day': self.get_start_day(obj),
            'end_day': self.get_end_day(obj),
            'bio_line': obj.bio_line,
            'formatted_role': obj.formatted_role,
            'todolist_id': obj.todolist_id,
            'member_type': obj.member_type,
            'availability_status': obj.availability_status,
            'verification_email': obj.verification_email,
            'visibility': obj.visibility,
            'joined': obj.joined, 'paid': obj.paid,
            'user_items': obj.user_items,
            'muted': self.get_muted(obj),
            'privacy_settings': obj.privacy_settings,
        }

    def get_muted(self, obj):
        mute = UserNotification.objects.filter(
            muted_user=obj.user, network=obj.network, user=self.user).first()
        return mute.pk if mute else None

    def get_user(self, obj):
        return UserSerializer(obj.user, network=obj.network).data

    def member_role(self, obj):
        data = {}
        if obj.member_role:
            data = obj.member_role.role.summarized_for_user(obj.user, obj)
        data['info'] = obj.role_details
        return data

    def get_validation_method(self, obj):
        return obj.role.validation_method if obj.role else None

    def get_manager(self, obj):
        return True if Member.objects.filter(manager=obj).exists() else False

    def get_start_day(self, obj):
        return UserActivityLog.objects.filter(
            user=obj.user, network=obj.network,
            start_time__date=date.today()).exists()

    def get_end_day(self, obj):
        return UserActivityLog.objects.filter(
            user=obj.user, network=obj.network,
            end_time__date=date.today()).exists()


class MemberBaseSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached(version=3)
    def _simplified(self, obj):
        data = UserSerializer(obj.user, property='simplified').data
        data.update({
            'primary_role': obj.get_primary_role,
            'formatted_role': obj.get_formatted_role,
            'manager': True if Member.objects.filter(manager=obj).exists() else False,
            'uid': obj.uid,
            'availability_status': obj.availability_status,
            'paid': obj.paid,
            'privacy_settings': obj.privacy_settings,
        })
        return data


# class MemberBaseSerializer(serializers.ModelSerializer, BaseSerializer):
#     images = ImageSerializer(source='user.profile.images', many=True, read_only=True)
#     username = serializers.CharField(source='user.username')
#     first_name = serializers.CharField(source='user.first_name')
#     last_name = serializers.CharField(source='user.last_name')
#     user_id = serializers.CharField(source='user.id')
#     name = serializers.CharField(source='user.profile.get_full_name', read_only=True)
#     primary_role = serializers.CharField(source='get_primary_role')
#     formatted_role = serializers.CharField(source='get_formatted_role')
#     manager = serializers.SerializerMethodField()
#
#     class Meta:
#         model = Member
#         fields = ('username', 'uid', 'first_name', 'last_name', 'user_id', 'formatted_role',
#                   'images', 'name', 'primary_role', 'formatted_role', 'availability_status', 'paid',
#                   'manager')
#
#     def __init__(self, *args, **kwargs):
#         self.network = kwargs.pop('network', None)
#         self.user = kwargs.pop('user', None)
#         super(MemberBaseSerializer, self).__init__(*args, **kwargs)
#
#     def get_manager(self, obj):
#         return True if Member.objects.filter(manager=obj).exists() else False


class ChannelMemberSerializer(serializers.ModelSerializer, BaseSerializer):

    bio_line = serializers.CharField(source='member.bio_line')
    member_role = serializers.SerializerMethodField(method_name='get_member_role')
    favorite_id = serializers.CharField(source='member.folder_id')
    formatted_role = serializers.JSONField(source='member.formatted_role')
    joined = serializers.CharField(source='member.joined')
    channel_member_type = serializers.CharField(source='member_type')
    # member_type = serializers.CharField(source='member.get_type_display')
    my_todo_list_id = serializers.CharField(source='member.todolist_id')
    posts_last_seen = serializers.CharField(source='member.posts_last_seen')
    channel_member_uid = serializers.CharField(source='uid')
    # total_reward = serializers.CharField(source='member.points')
    # month_reward = serializers.CharField(source='member.month_points')
    availability_status = serializers.CharField(source='member.availability_status')
    user = serializers.SerializerMethodField(method_name='get_user')
    expires = serializers.CharField(source='member.expires')
    access = serializers.CharField(source='channel.access')

    class Meta:
        model = ChannelMember
        fields = ['uid', 'bio_line', 'formatted_role', 'member_role',
                  'state', 'user', 'my_todo_list_id',
                  'channel_member_type', 'availability_status',
                  'joined', 'posts_last_seen', 'favorite_id',
                  'expires', 'channel_member_type', 'joined',
                  'channel_member_uid', 'member_type', 'access'
                  # 'month_reward', 'total_reward'
                  ]

    @cached
    def get_member_role(self, obj):
        data = {}
        if obj.member.member_role:
            data = obj.member.member_role.role.summarized_for_user(obj.member.user, obj.member)
        data['info'] = obj.member.role_details
        return data

    # @cached
    # def get_access(self, obj):
    #     return Channel.AccessTypes.to_slug(obj.channel.access)

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.member.user, network=obj.member.network, user=obj.member.user).data


class ChannelSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({'membership': self.get_memberships(obj), 'muted': self.get_muted(obj)})
        return data

    @cached
    def _simplified(self, obj):
        return {
            'access': obj.access,
            'network': obj.network.name,
            'network_uid': obj.network.uid,
            'uid': obj.uid,
            'content_privacy': obj.content_privacy,
            'custom_privacy': obj.formatted_custom_privacy,
            'description': obj.description,
            'logo': self.get_logo(obj),
            'moderator': self.get_moderator(obj),
            'name': obj.name,
            'post_count': obj.post_count,
            'request_count': obj.request_count,
            'share_url': obj.share_url,
            'user_ids': obj.user_ids,
            'member_count': obj.member_count,
            'archived': obj.archived,
        }

    def get_memberships(self, obj):
        if getattr(obj, 'channel_member_id', None):
            membership = ChannelMember.objects.get(uid=obj.channel_member_id)
            return ChannelMemberSerializer(instance=membership).data if membership else {}
        return {}

    def get_muted(self, obj):
        return getattr(obj, 'rel_muted', None)

    def get_moderator(self, obj):
        return UserSerializer(obj.moderator, network=obj.network, user=obj.moderator).data

    def get_logo(self, obj):
        return UploadSerializer(obj.logo).data if obj.logo_id else None


class DomainSerializer(BaseSerializer, serializers.ModelSerializer):

    class Meta:
        model = Domain
        fields = [f.name for f in Domain._meta.get_fields() if f.name not in ['created_by', 'network']]

    def create(self, validated_data):
        validated_data["created_by"] = self.context.get('request').user
        validated_data["network"] = Network.objects.filter(
            uid=self.context.get('view').kwargs.get('network_uid')).only('uid').first()
        instance = super().create(validated_data)
        return instance


class NetworkSSOConfigSerializer(BaseSerializer, serializers.ModelSerializer):

    class Meta:
        model = NetworkSSOConfig
        fields = [f.name for f in NetworkSSOConfig._meta.get_fields() if f.name not in ['created_by', 'network']]

    def validate(self, attrs):

        if self.context.get("view").action == "create":
            if NetworkSSOConfig.objects.filter(network_id=self.context.get('view').kwargs.get('network_uid')).exists():
                raise serializers.ValidationError("SSO configuration already exists for this network", code='invalid')
        return attrs

    def create(self, validated_data):
        validated_data["created_by"] = self.context.get('request').user
        validated_data["network"] = Network.objects.filter(
            uid=self.context.get('view').kwargs.get('network_uid')).only('uid').first()
        validated_data["attributes"] = {
            "attr_email": "name_id", "attr_username": "name_id",
            "attr_user_permanent_id": "name_id"}
        instance = super().create(validated_data)
        return instance


class NetworkIdentityProviderSerializer(BaseSerializer, serializers.ModelSerializer):

    class Meta:
        model = IdentityProvider
        exclude = ["token_info", "delta_link"]


class NetworkIdentityProviderUpdateSerializer(BaseSerializer, serializers.ModelSerializer):

    class Meta:
        model = IdentityProvider
        fields = ["config"]


class ExternalChannelMemberSerializer(serializers.ModelSerializer, BaseSerializer):

    bio_line = serializers.CharField(source='member.bio_line')
    formatted_role = serializers.JSONField(source='member.formatted_role')
    joined = serializers.CharField(source='member.joined')
    channel_member_type = serializers.CharField(source='member_type')
    channel_member_uid = serializers.CharField(source='uid')
    availability_status = serializers.CharField(source='member.availability_status')
    user = serializers.SerializerMethodField(method_name='get_user')
    expires = serializers.CharField(source='member.expires')
    access = serializers.CharField(source='channel.access')

    class Meta:
        model = ChannelMember
        fields = ['uid', 'bio_line', 'formatted_role',
                  'state', 'user',
                  'channel_member_type', 'availability_status',
                  'joined', 'expires', 'channel_member_type', 'joined',
                  'channel_member_uid', 'member_type', 'access']

    @cached
    def get_member_role(self, obj):
        data = {}
        if obj.member.member_role:
            data = obj.member.member_role.role.summarized_for_user(obj.member.user, obj.member)
        data['info'] = obj.member.role_details
        return data

    # @cached
    # def get_access(self, obj):
    #     return Channel.AccessTypes.to_slug(obj.channel.access)

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.member.user, network=obj.member.network, user=obj.member.user).data
