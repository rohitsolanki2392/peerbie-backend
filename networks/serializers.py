# from django.contrib.auth.models import User
# from django.contrib.postgres import fields
import ast

from rest_framework import serializers
from datetime import date, datetime

# from network_settings.models import Role
from networks.models import (
    Network,
    Member,
    ChannelMember,
    UserActivityLog,
    NetworkSSOConfig,
    Domain,
)
from notifications.models import UserNetworkNotificationSetting, UserNotification

# from uploads.models import Upload
# from users.models import Profile
# from django.contrib.contenttypes.models import ContentType
from users.serializers import UserSerializer
from uploads.serializers import UploadSerializer

# from network_settings.serializers import SubscriptionTemplateSerializer
from utils.cache.utils import cached
from api.serializers import BaseSerializer, BaseModelSerializer
from users.models import IdentityProvider
from payments.models import NetworkCurrentPlan
from posts.models import Post
from issues.models import Customer
from relationships.models import Relationship


class NetworkSerializer(BaseModelSerializer):
    @cached
    def _summarized(self, obj):

        if getattr(obj, "pending_memberships_count", None):
            pending_membership_count = getattr(obj, "pending_memberships_count")
        else:
            pending_membership_count = obj.get_pending_membership_count

        if getattr(obj, "active_memberships_count", None):
            active_members_count = getattr(obj, "active_memberships_count")
        else:
            active_members_count = obj.get_active_members_count

        data = {
            "uid": obj.uid,
            "android_app_url": obj.and_app_url,
            "ios_app_url": obj.ios_app_url,
            "logo": self.get_logo(obj),
            "network_type": obj.network_type,
            "list_locations": obj.list_locations,
            "ios_app_id": obj.ios_app_id,
            "title": obj.title,
            "muted": self.get_muted(obj),
            "availability_status_choices": obj.availability_status_choices,
            "state": obj.state,
            "sharability": obj.sharability,
            "active_members_count": active_members_count,
            "android_app_id": obj.and_app_id,
            "email": self.get_admin_info(obj)["email"],
            "validation_value": obj.validation_value,
            "android_package_name": obj.and_package_name,
            "static_locations": obj.static_locations,
            "ios_package_name": obj.ios_package_name,
            "pending_membership_count": pending_membership_count,
            "about": obj.about,
            "roles": obj.get_roles(),
            "subscription_templates": obj.subscriptions.all(),
            "city_name": obj.city.name if obj.city_id else None,
            "invite_only": obj.api_request_state == obj.ApiRequestStates.Invite_Only.value,
            "name": obj.formatted_name,
            "points_earning": obj.points_earning,
            "admin_username": self.get_admin_info(obj)["username"],
            "membership_uid": self.get_membership_uid(obj),
            "share_url": obj.share_url,
            "sub_type": obj.get_sub_type,
            "privacy_settings": obj.privacy_settings,
            "points_table_privacy": obj.points_table_privacy,
            "welcome": obj.welcome,
            "timezone": obj.timezone,
            "coverage": obj.coverage,
            "status_change_notification": obj.status_change_notification,
            "quick_messages": obj.quick_messages,
            "city_id": obj.city_id,
            "follow_to_message": obj.follow_to_message,
            "reminder_settings": (
                ast.literal_eval(obj.reminder_settings)
                if obj.reminder_settings and isinstance(obj.reminder_settings, str)
                else obj.reminder_settings
            ),
            "integration_enabled": obj.integration_enabled,
            "ai_conf": obj.ai_conf,
            "ai_enabled": obj.AIEnabledConf.to_slug(obj.ai_enabled),
            "company_goals": obj.company_goals,
            "company_size": obj.company_size,
            "knowledge_base": obj.llm_collection.uid if obj.llm_collection else None,
            "twin_count": obj.digital_twin_total_count,
            "twin_left": obj.digital_twin_left,
            "is_agent_enabled": obj.is_agent_enabled,
            "is_lucy_enabled": obj.is_lucy_enabled,
            "lucy_count": obj.lucy_count,
            "lucy_left": obj.lucy_left,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    @cached(timeout=82800)
    def get_admin_info(self, obj):
        from users.models import Profile

        return {
            "username": Profile.objects.filter(user_id=obj.admin_id).values("uid").first()["uid"],
            "email": obj.admin.email,
        }

    def get_muted(self, obj):
        if self.user and self.user.is_authenticated:
            return (
                UserNetworkNotificationSetting.objects.filter(user=self.user, network_id=obj.uid)
                .values("uid")
                .first()["uid"]
                if UserNetworkNotificationSetting.objects.filter(user=self.user, network_id=obj.uid).exists()
                else None
            )
        else:
            return None

    def get_membership_uid(self, obj):
        if self.member:
            return self.member.uid
        elif self.user and self.user.is_authenticated and Member.objects.filter(user=self.user, network=obj).exists():
            membership = Member.objects.filter(user=self.user, network=obj).values("uid").first()
            return membership["uid"] if membership else None
        return None

    def get_logo(self, obj):
        return UploadSerializer(obj.logo).data if obj.logo_id else None


class NetworkBaseSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached(timeout=21600)
    def _simplified(self, obj):

        if self.member and getattr(self.member, "pending_membership_count", None):
            pending_membership_count = self.member.pending_membership_count
        else:
            pending_membership_count = obj.get_pending_membership_count

        if self.member and getattr(self.member, "active_members_count", None):
            active_members_count = self.member.active_members_count
        else:
            active_members_count = obj.get_active_members_count

        return {
            "uid": obj.uid,
            "name": obj.name,
            "logo": self.get_logo(obj),
            "network_type": obj.network_type,
            "android_app_url": obj.and_app_url,
            "ios_app_url": obj.ios_app_url,
            "invite_only": obj.api_request_state == obj.ApiRequestStates.Invite_Only.value,
            "validation_value": obj.validation_value,
            "admin_username": self.get_admin_info(obj)["username"],
            "roles": obj.get_roles(),
            "share_url": obj.share_url,
            "pending_membership_count": pending_membership_count,
            "email": self.get_admin_info(obj)["email"],
            "sub_type": obj.get_sub_type,
            "active_members_count": active_members_count,
            "points_earning": obj.points_earning,
            "privacy_settings": obj.privacy_settings,
            "city_name": obj.city.name if obj.city_id else None,
            "city_id": obj.city_id,
            "follow_to_message": obj.follow_to_message,
            "subscription": self.get_subscription(obj),
        }

    @cached(timeout=82800)
    def get_admin_info(self, obj):
        from users.models import Profile

        return {
            "username": Profile.objects.filter(user_id=obj.admin_id).values("uid").first()["uid"],
            "email": obj.admin.email,
        }

    def get_subscription(self, obj):

        if self.network:
            current_plan = self.network.network_current_plan.first()
        else:
            current_plan = obj.network_current_plan.select_related("subscription_template").first()

        if not current_plan:
            return {}

        trial_end = 0
        if current_plan.subscription_template and current_plan.subscription_template.trial_period == 0:
            trial_end = 0
        if current_plan.trial_end:
            if current_plan.trial_end > datetime.now():
                trial_end = (current_plan.trial_end - datetime.now()).days

        return {
            "subscription_plan": (
                current_plan.subscription_template.summarized if current_plan.subscription_template else None
            ),
            "add_ons": current_plan.add_ons,
            "trial_end": trial_end,
            "cancel_at": current_plan.cancel_at,
            "purchased_plan": current_plan.subscription_created_date != current_plan.termination_request_date,
            "renewable_date": current_plan.get_renewable_date(),
        }

    def get_logo(self, obj):
        return UploadSerializer(obj.logo).data if obj.logo_id else None


class MemberListSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({"state": obj.state})
        return data

    @cached(timeout=18000)
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "my_todo_list_id": obj.todolist_id,
            "role_slug": self.get_role_slug(obj),
            "favorite_id": obj.folder_id,
            "validation_method": self.get_validation_method(obj),
            "manager": self.get_manager(obj),
            "network": NetworkBaseSerializer(obj.network, member=obj).data,
            "start_day": obj.start_day,
            "end_day": obj.end_day,
            "bio_line": obj.bio_line,
            "role": self.get_role(obj),
            "member_type": obj.member_type,
            "availability_status": obj.availability_status,
            "visibility": obj.visibility,
            "joined": obj.joined,
            "paid": obj.paid,
            "activity_notification_count": obj.activity_notification_count,
            # 'account_notification_count': obj.account_notification_count,
            "privacy_settings": obj.privacy_settings,
            "apps_used": obj.apps_used,
            "workplace_today": obj.workplace_today,
            "knowledge_base": obj.plm_collection.uid if obj.plm_collection else None,
            "twin": obj.twin_id,
            "ai_comment": obj.ai_comment,
            "workspace_summary": obj.workspace_summary,
            "is_lucy_enabled": obj.is_lucy_enabled,
        }

    def get_role_slug(self, obj):
        return obj.member_role.role.slug if (obj.member_role and obj.member_role.role) else None

    def get_role(self, obj):
        return obj.role.name if obj.role else None

    def get_validation_method(self, obj):
        return obj.role.validation_method if obj.role else None

    def get_manager(self, obj):
        if hasattr(obj, "manager_exists"):
            return bool(getattr(obj, "manager_exists"))
        return True if Member.objects.filter(manager=obj).exists() else False


class MemberSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update(
            {
                "posts_last_seen": obj.posts_last_seen,
                "my_relations": self.my_relations(obj),
                "state": obj.state,
                "validated": obj.validated,
            }
        )
        return data

    def my_relations(self, obj):
        my_relations = obj.my_relations
        my_relations["following"] = {}
        relationship = Relationship.objects.filter(network=obj.network, from_user=self.user, to_user=obj.user).first()
        if self.user and relationship:
            my_relations["following"] = {
                "uid": relationship.uid,
                "state": relationship.state_slug,
            }
        return my_relations

    @cached(version=2)
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "my_todo_list_id": obj.todolist_id,
            "user": self.get_user(obj),
            "member_role": self.member_role(obj),
            "favorite_id": obj.folder_id,
            "validation_method": self.get_validation_method(obj),
            "manager": self.get_manager(obj),
            "network": (
                NetworkBaseSerializer(self.network, member=obj).data
                if self.network
                else NetworkBaseSerializer(obj.network, member=obj).data
            ),
            "start_day": obj.start_day,
            "end_day": obj.end_day,
            "bio_line": obj.bio_line,
            "formatted_role": obj.formatted_role,
            "todolist_id": obj.todolist_id,
            "member_type": obj.member_type,
            "availability_status": obj.availability_status,
            "verification_email": obj.verification_email,
            "visibility": obj.visibility,
            "joined": obj.joined,
            "paid": obj.paid,
            "user_items": obj.user_items,
            "muted": self.get_muted(obj),
            "privacy_settings": obj.privacy_settings,
            "apps_used": obj.apps_used,
            "is_manager": self.get_manager(obj),
            "workplace_today": obj.workplace_today,
            "knowledge_base": obj.plm_collection.uid if obj.plm_collection else None,
            "twin": obj.twin_id,
            "ai_comment": obj.ai_comment,
            "workspace_summary": obj.workspace_summary,
            "is_lucy_enabled": obj.is_lucy_enabled,
        }

    def get_muted(self, obj):
        mute = (
            UserNotification.objects.filter(muted_user=obj.user, network=obj.network, user=self.user)
            .values("uid")
            .first()
        )
        return mute["uid"] if mute else None

    def get_user(self, obj):
        return UserSerializer(obj.user, network=obj.network).data

    def member_role(self, obj):
        data = {}
        if obj.member_role_id:
            data = obj.get_member_role_info(obj.user)
        data["info"] = obj.role_details
        return data

    def get_validation_method(self, obj):
        return obj.role.validation_method if obj.role else None

    def get_manager(self, obj):
        if hasattr(obj, "manager_exists"):
            return bool(getattr(obj, "manager_exists"))
        return True if Member.objects.filter(manager=obj).exists() else False


class MemberBaseSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        data["workplace_today"] = obj.workplace_today
        data["start_day"] = obj.start_day
        data["end_day"] = obj.end_day

        return data

    @cached(version=3)
    def _simplified(self, obj):
        data = UserSerializer(obj.user, property="simplified").data
        data.update(
            {
                "primary_role": obj.get_primary_role,
                "formatted_role": obj.get_formatted_role,
                "manager": True if Member.objects.filter(manager=obj).exists() else False,
                "uid": obj.uid,
                "availability_status": obj.availability_status,
                "paid": obj.paid,
                "privacy_settings": obj.privacy_settings,
                "workplace_today": obj.workplace_today
            }
        )
        return data


class ChannelMemberSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "bio_line": obj.member.bio_line,
            "formatted_role": obj.member.formatted_role,
            "member_role": self.get_member_role(obj),
            "state": obj.state,
            "user": self.get_user(obj),
            "my_todo_list_id": obj.member.todolist_id,
            "channel_member_type": obj.member_type,
            "availability_status": obj.member.availability_status,
            "joined": obj.member.joined,
            "posts_last_seen": obj.member.posts_last_seen,
            "favorite_id": obj.member.folder_id,
            "expires": obj.member.expires,
            "channel_member_uid": obj.uid,
            "member_type": obj.member_type,
            "access": obj.channel.access,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_member_role(self, obj):
        data = {}
        if obj.member.member_role_id:
            data = obj.member.get_member_role_info(obj.member.user)
        data["info"] = obj.member.role_details
        return data

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.member.user, network=obj.member.network, user=obj.member.user).data


class ChannelSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({"membership": self.get_memberships(obj), "muted": self.get_muted(obj)})
        return data

    @cached
    def _simplified(self, obj):
        return {
            "access": obj.access,
            "network": obj.network.name,
            "network_uid": obj.network.uid,
            "uid": obj.uid,
            "content_privacy": obj.content_privacy,
            "custom_privacy": obj.formatted_custom_privacy,
            "description": obj.description,
            "logo": self.get_logo(obj),
            "moderator": self.get_moderator(obj),
            "name": obj.name,
            "post_count": obj.post_count,
            "request_count": obj.request_count,
            "share_url": obj.share_url,
            "user_ids": obj.user_ids,
            "member_count": obj.member_count,
            "archived": obj.archived,
            "ai_team_analysis": obj.ai_team_analysis,
            "ai_team_analysis_date": obj.ai_team_analysis_date

        }

    def get_memberships(self, obj):
        if getattr(obj, "channel_member_id", None):
            membership = ChannelMember.objects.get(uid=obj.channel_member_id)
            return ChannelMemberSerializer(instance=membership).data if membership else {}
        return {}

    def get_muted(self, obj):
        return getattr(obj, "rel_muted", None)

    def get_moderator(self, obj):
        return UserSerializer(obj.moderator, network=obj.network, user=obj.moderator).data

    def get_logo(self, obj):
        return UploadSerializer(obj.logo).data if obj.logo_id else None


class DomainSerializer(BaseSerializer, serializers.ModelSerializer):
    class Meta:
        model = Domain
        fields = [f.name for f in Domain._meta.get_fields() if f.name not in ["created_by", "network"]]

    def create(self, validated_data):
        validated_data["created_by"] = self.context.get("request").user
        validated_data["network"] = (
            Network.objects.filter(uid=self.context.get("view").kwargs.get("network_uid")).only("uid").first()
        )
        instance = super().create(validated_data)
        return instance


class NetworkSSOConfigSerializer(BaseSerializer, serializers.ModelSerializer):
    class Meta:
        model = NetworkSSOConfig
        fields = [f.name for f in NetworkSSOConfig._meta.get_fields() if f.name not in ["created_by", "network"]]

    def validate(self, attrs):

        if self.context.get("view").action == "create":
            if NetworkSSOConfig.objects.filter(network_id=self.context.get("view").kwargs.get("network_uid")).exists():
                raise serializers.ValidationError("SSO configuration already exists for this network", code="invalid")
        return attrs

    def create(self, validated_data):
        validated_data["created_by"] = self.context.get("request").user
        validated_data["network"] = (
            Network.objects.filter(uid=self.context.get("view").kwargs.get("network_uid")).only("uid").first()
        )
        validated_data["attributes"] = {
            "attr_email": "name_id",
            "attr_username": "name_id",
            "attr_user_permanent_id": "name_id",
        }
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


class ExternalChannelMemberSerializer(BaseModelSerializer):
    @cached(timeout=600, version=2)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "bio_line": obj.member.bio_line,
            "formatted_role": obj.member.formatted_role,
            "member_role": self.get_member_role(obj),
            "state": obj.state,
            "user": self.get_user(obj),
            "channel_member_type": obj.member_type,
            "availability_status": obj.member.availability_status,
            "joined": obj.member.joined,
            "favorite_id": obj.member.folder_id,
            "expires": obj.member.expires,
            "channel_member_uid": obj.uid,
            "member_type": obj.member_type,
            "access": obj.channel.access,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_member_role(self, obj):
        data = {}
        if obj.member.member_role:
            data = obj.member.member_role.role.summarized_for_user(obj.member.user, obj.member)
        data["info"] = obj.member.role_details
        return data

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.member.user, network=obj.member.network, user=obj.member.user).data


class ZapContentSerializer(BaseModelSerializer):
    @cached(timeout=600, version=2)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "title": obj.title,
            "description": obj.body if isinstance(obj, Post) else obj.description,
            "url": obj.share_url,
            "created": obj.created,
            "type": "customer" if isinstance(obj, Customer) else obj.type,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)