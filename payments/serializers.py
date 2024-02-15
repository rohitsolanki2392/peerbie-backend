import json
from datetime import datetime

from networks.serializers import NetworkBaseSerializer
from users.serializers import UserSerializer
from api.serializers import BaseModelSerializer
from utils.cache.utils import cached


class TransactionSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            # 'name': obj.name,
            "network": self.get_network(obj),
            "amount": obj.amount,
            "state": obj.get_state_display(),
            "status": obj.status,
            "start_date": obj.start_date,
            "renewable_date": obj.renewable_date,
            "number_of_seats": obj.number_of_seats,
            "subscription_stripe_data": self.get_subscription_stripe_data(obj),
            "action": obj.action_string,
            "user": self.get_user(obj),
            "subscription_plan": self.get_subscription_plan(obj),
        }
        # data['network']['subscription_plan'] = self.get_subscription_plan(obj)
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

    def get_user(self, obj):
        return UserSerializer(
            instance=obj.user, network=obj.network, context={"network": obj.network}
        ).data

    def get_network(self, obj):
        if obj.network:
            return NetworkBaseSerializer(instance=obj.network).data
        return None

    def get_subscription_plan(self, obj):
        if obj.subscription_template:
            return obj.subscription_template.summarized
        return None

    def get_subscription_stripe_data(self, obj):
        try:
            return json.loads(obj.stripe_response_details)
        except Exception:
            return obj.stripe_response_details


class CurrentPlanSerializerForNormalUser(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "start_date": obj.start_date,
            "renewable_date": self.get_renewable_date(obj),
            "network": self.get_network(obj),
            "number_of_seats": obj.number_of_seats,
            "trial_end": self.get_trial_end(obj),
            "cancel_at": self.get_cancel_at(obj),
            "purchased_plan": self.get_subscription_plan(obj),
            "status": self.get_status(obj),
            "source": obj.source,
            "subscription_plan": self.get_subscription_plan(obj),
        }
        # data['network']['subscription_plan'] = self.get_subscription_plan(obj)
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    def get_network(self, obj):
        if obj.network_id:
            return NetworkBaseSerializer(instance=obj.network).data
        return None

    def get_cancel_at(self, obj):
        return obj.cancel_at

    def get_subscription_plan(self, obj):
        if obj.subscription_template:
            return obj.subscription_template.summarized
        return None

    def get_trial_end(self, obj):
        if obj.subscription_template and obj.subscription_template.trial_period == 0:
            return 0
        if obj.trial_end:
            if obj.trial_end > datetime.now():
                return (obj.trial_end - datetime.now()).days
        return 0

    def get_purchased_plan(self, obj):
        return obj.subscription_created_date != obj.termination_request_date

    def get_renewable_date(self, obj):
        return obj.get_renewable_date()

    def get_subscription_stripe_data(self, obj):
        return obj.get_subscription_summarized(update=False, use_cached=True)

    def get_status(self, obj):
        return obj.get_status


class CurrentPlanSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "user": self.get_user(obj),
            "start_date": obj.start_date,
            "renewable_date": self.get_renewable_date(obj),
            "network": self.get_network(obj),
            "number_of_seats": obj.number_of_seats,
            "trial_end": self.get_trial_end(obj),
            "cancel_at": self.get_cancel_at(obj),
            "cancelled": self.get_cancelled(obj),
            "is_cancelled": self.get_is_cancelled(obj),
            "payment_method": "cash"
            if obj.is_manual_payment
            else self.get_payment_method(obj),
            "purchased_plan": self.get_subscription_plan(obj),
            "status": self.get_status(obj),
            "source": obj.source,
            "invoice": self.get_invoice(obj),
            "subscription_stripe_data": self.get_subscription_stripe_data(obj),
            "subscription_plan": self.get_subscription_plan(obj),
        }
        # data['network']['subscription_plan'] = self.get_subscription_plan(obj)
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    def get_renewable_date(self, obj):
        return obj.get_renewable_date()

    def get_user(self, obj):
        return UserSerializer(
            instance=obj.user, network=obj.network, context={"network": obj.network}
        ).data

    def get_network(self, obj):
        if obj.network_id:
            return NetworkBaseSerializer(instance=obj.network).data
        return None

    def get_canceled_at(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.termination_request_date

    def get_cancelled(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.cancelled
        return False

    def get_cancel_at(self, obj):
        return obj.cancel_at

    def get_subscription_plan(self, obj):
        if obj.subscription_template:
            return obj.subscription_template.summarized
        return None

    def get_trial_end(self, obj):
        if obj.subscription_template and obj.subscription_template.trial_period == 0:
            return 0
        if obj.trial_end:
            if obj.trial_end > datetime.now():
                return (obj.trial_end - datetime.now()).days
        return 0

    def get_subscription_stripe_data(self, obj):
        return obj.get_subscription_summarized(update=False, use_cached=True)

    def get_invoice(self, obj):
        return obj.get_invoice(subscription=None, use_cached=True)

    def get_is_cancelled(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.termination_date

    def get_payment_method(self, obj):
        return obj.user.profile.get_stripe_payment_method(update=False)

    def get_purchased_plan(self, obj):
        return obj.subscription_created_date != obj.termination_request_date

    def get_status(self, obj):
        return obj.get_status


class NetworkCurrentPlanBaseSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "start_date": obj.start_date,
            "renewable_date": self.get_renewable_date(obj),
            "network": self.get_network(obj),
            "number_of_seats": obj.number_of_seats,
            "subscription_plan": self.get_subscription_plan(obj),
            "trial_end": self.get_trial_end(obj),
            "cancel_at": self.get_cancel_at(obj),
            "cancelled": self.get_cancelled(obj),
            "is_cancelled": self.get_is_cancelled(obj),
            "payment_method": "cash"
            if obj.is_manual_payment
            else self.get_payment_method(obj),
            # 'purchased_plan': self.get_subscription_plan(obj),
            "status": self.get_status(obj),
            "source": obj.source,
            "plan_quotas": obj.subscription_template.plan_quotas
            if obj.subscription_template
            else {
                "number_of_customers": -1,
                "number_of_custom_flows": -1,
                "number_of_admins": -1,
                "number_of_products": -1,
                "number_of_projects": -1,
                "file_size": -1,
                "data_history_days": -1,
                "number_of_todos": -1,
            }
            # 'invoice': self.get_invoice(obj),
            # 'subscription_stripe_data': self.get_subscription_stripe_data(obj),
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    def get_renewable_date(self, obj):
        return obj.get_renewable_date()

    def get_network(self, obj):
        if self.network:
            return NetworkBaseSerializer(instance=self.network).data
        elif obj.network_id:
            return NetworkBaseSerializer(instance=obj.network).data
        return None

    def get_canceled_at(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.termination_request_date

    def get_cancelled(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.cancelled
        return False

    def get_cancel_at(self, obj):
        return obj.cancel_at

    def get_subscription_plan(self, obj):
        if obj.subscription_template:
            return obj.subscription_template.summarized
        return None

    def get_trial_end(self, obj):
        if obj.subscription_template and obj.subscription_template.trial_period == 0:
            return 0
        if obj.trial_end:
            if obj.trial_end > datetime.now():
                return (obj.trial_end - datetime.now()).days
        return 0

    def get_subscription_stripe_data(self, obj):
        return obj.get_subscription_summarized(update=False, use_cached=True)

    def get_invoice(self, obj):
        return obj.get_invoice(subscription=None, use_cached=True)

    def get_is_cancelled(self, obj):
        if obj.subscription_created_date != obj.termination_request_date:
            return obj.termination_date

    def get_payment_method(self, obj):
        if obj.is_manual_payment:
            return None
        return obj.user.profile.get_stripe_payment_method(update=False)

    def get_purchased_plan(self, obj):
        return obj.subscription_created_date != obj.termination_request_date

    def get_status(self, obj):
        return obj.get_status


class NetworkRewardSerializer(BaseModelSerializer):
    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop("network", None)
        self.user = kwargs.pop("user", None)
        request_data = kwargs.pop("request_data", {})
        self.filter_by = request_data.get("filter_by", "Daily")
        self.year = request_data.get("year", None)
        self.sorted_members_current_rank = kwargs.pop(
            "sorted_members_current_rank", None
        )
        self.sorted_members_prev_rank = kwargs.pop("sorted_members_prev_rank", None)
        super(NetworkRewardSerializer, self).__init__(*args, **kwargs)

    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update(
            {
                "points": self.get_points(obj),
                "starting_point": self.get_starting_point(obj),
                "current_rank": self.get_current_rank(obj),
                "previous_rank": self.get_previous_rank(obj),
            }
        )
        return data

    @cached(version=4)
    def _simplified(self, obj):
        data = UserSerializer(obj.user, property="simplified").data
        data.update(
            {
                "primary_role": obj.get_primary_role,
                "formatted_role": obj.get_formatted_role,
                "uid": obj.uid,
            }
        )
        return data

    def get_points(self, obj):
        starting_point, points = obj.get_points(self.filter_by, self.year)
        return points

    def get_starting_point(self, obj):
        starting_point, points = obj.get_points(self.filter_by, self.year)
        return starting_point

    def get_current_rank(self, obj):
        if self.sorted_members_current_rank is not None:
            try:
                if self.filter_by == "All Time":
                    return (
                        list(self.sorted_members_current_rank).index(
                            self.member.user_id
                        )
                        + 1
                    )
                else:
                    return list(self.sorted_members_current_rank).index(obj.uid) + 1
            except ValueError:
                return len(self.sorted_members_current_rank) + 1
        return obj.get_current_rank(self.filter_by, self.year)

    def get_previous_rank(self, obj):
        if self.sorted_members_prev_rank is not None:
            try:
                if self.filter_by == "All Time":
                    return 1
                else:
                    return list(self.sorted_members_prev_rank).index(obj.uid) + 1
            except ValueError:
                return len(self.sorted_members_prev_rank) + 1
        return obj.get_previous_rank(self.filter_by, self.year)


class RewardTriggerSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "trigger_type": obj.trigger_type,
            "quick_action": obj.quick_action,
            "quick_action_points": obj.quick_action_points,
            "quick_action_time_minutes": obj.quick_action_time_minutes,
            "template_master": obj.template_master_id,
            "image": obj.image,
            "role": obj.role,
            "uid": obj.uid,
            "member_message": obj.member_message,
            "network": obj.network_id,
            "title": obj.title,
            "slug": obj.slug,
            "member_limit": obj.member_limit,
            "total_quantity": obj.total_quantity,
            "notifications_enabled": obj.notifications_enabled,
            "active": obj.active,
            "trigger": obj.trigger,
            "count": obj.count,
            "period": obj.period,
            "reward_type": obj.reward_type,
            "reward_value": obj.reward_value,
            "context": obj.context,
            "context_uid": obj.context_uid,
            "fine_print": obj.fine_print,
            "instruction": obj.instruction,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class NetworkMemberRewardSerializer(BaseModelSerializer):
    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop("network", None)
        self.user = kwargs.pop("user", None)
        request_data = kwargs.pop("request_data", {})
        self.filter_by = request_data.get("filter_by", "Daily")
        self.year = request_data.get("year", None)
        self.query_set = kwargs.pop("queryset", {})
        self.members_id = kwargs.pop("members_id", {})
        self.sorted_members_current_rank = kwargs.pop(
            "sorted_members_current_rank", None
        )
        self.sorted_members_prev_rank = kwargs.pop("sorted_members_prev_rank", None)

        if isinstance(self.filter_by, list):
            self.filter_by = self.filter_by[0]

        super(NetworkMemberRewardSerializer, self).__init__(*args, **kwargs)

    # @cached(timeout=600)
    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update(
            {
                "points": self.get_points(obj),
                "starting_point": self.get_starting_point(obj),
                "current_rank": self.get_current_rank(obj),
                "previous_rank": self.get_previous_rank(obj),
            }
        )
        return data

    # @cached(version=4)
    def _simplified(self, obj):
        data = UserSerializer(obj.user, property="simplified").data
        data.update(
            {
                "primary_role": obj.get_primary_role,
                # 'formatted_role': obj.get_formatted_role,
                "uid": obj.uid,
            }
        )
        return data

    # @cached(timeout=600)
    def get_points(self, obj):
        starting_point, points = obj.get_points(self.filter_by, self.year)
        return points

    # @cached(timeout=600)
    def get_starting_point(self, obj):
        starting_point, points = obj.get_points(self.filter_by, self.year)
        return starting_point

    # @cached(timeout=600)
    def get_current_rank(self, obj):
        if self.sorted_members_current_rank is not None:
            try:
                if self.filter_by == "All Time":
                    return (
                        list(self.sorted_members_current_rank).index(
                            self.member.user_id
                        )
                        + 1
                    )
                else:
                    return list(self.sorted_members_current_rank).index(obj.uid) + 1
            except ValueError:
                return len(self.sorted_members_current_rank) + 1
        return obj.get_current_rank(self.filter_by, self.year, self.members_id)

    # @cached(timeout=600)
    def get_previous_rank(self, obj):
        if self.sorted_members_prev_rank is not None:
            try:
                if self.filter_by == "All Time":
                    return 1
                else:
                    return list(self.sorted_members_prev_rank).index(obj.uid) + 1
            except ValueError:
                return len(self.sorted_members_prev_rank) + 1
        return obj.get_previous_rank(self.filter_by, self.year, self.members_id)


class RewardBaseSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    def _simplified(self, obj):
        data = {
            "description": obj.description,
            "content_type": obj.content_type.model if obj.content_type else None,
            "content_uid": obj.content_uid,
            "created": obj.created,
            "uid": obj.uid,
            "reward_type": obj.reward_type,
            "reward_value": obj.reward_value,
        }
        return data
