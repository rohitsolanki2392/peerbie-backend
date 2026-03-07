# import pytz
# import logging
import json
import logging
import random
import string
import uuid
from datetime import datetime, date, timedelta

# from decimal import Decimal
import stripe
from django.contrib.admin.models import LogEntry, DELETION
from django.contrib.contenttypes.fields import GenericForeignKey
from django.core.cache import cache
from django.db import models
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType

from django.conf import settings
from django.db.models import QuerySet, Q

# from django.dispatch import receiver
from django.db.models.signals import post_save, pre_save
from django.utils.translation import ugettext as _

# from uuidfield.fields import UUIDField

# from utils.models.concretesubclassbase import ConcreteSubclassBase
from rest_framework.response import Response
from stripe.error import InvalidRequestError

from api.exceptions import ErrorBadRequest
from utils.cache.mixins import CacheableMixin
from utils.datastructures import CustomEnum

from geo.models import Country
from generic.models import Voucher
from network_settings.models import Account, SubscriptionTemplate
from users.models import get_system_user, Profile

# from users.models import Profile
from generic.models import Purchase
import peerbie.celery as peerbie_celery

# from uploads.models import Upload
# from notifications.models import InAppNotifications

# DEFAULT_FEE = getattr(settings, "ACCOUNTS_RECEIVABLE_FEE")
# DEFAULT_REWARD_ACCOUNT_FEE = getattr(settings, "REWARD_ACCOUNTS_FEE", 0.0)
# reward_account_interval = getattr(settings, 'REWARD_ACCOUNT_INTERVAL_DAYS', 30)

logger = logging.getLogger(__name__)


class CurrencyManager(models.Manager):
    "Provides a couple extra methods to make dealing with currencies easier"

    def get_default_currency(self):
        symbol = getattr(settings, "PAYMENTS_DEFAULT_CURRENCY", "USD")
        return self.get(symbol=symbol)


class Currency(models.Model):
    """A simple model for currencies"""

    symbol = models.CharField(max_length=3, db_index=True, primary_key=True)
    name = models.CharField(max_length=30)
    dollar_value = models.DecimalField(max_digits=10, decimal_places=2)
    string_format = models.CharField(max_length=10, blank=True, null=True)
    countries = models.ManyToManyField(Country, related_name="currencies")

    objects = CurrencyManager()

    def __str__(self):
        return "%s (%s)" % (self.name, self.symbol)

    # @property
    # def summarized(self):
    #     return {
    #         'name': self.name,
    #         'symbol': self.symbol
    #     }


#
# Operations
#

# Most operations are just a link between a transaction and another object in the
# database created by one of the standard bussiness-logic processes, such as a
# Purchase, a Withdrawal and so on


class TimestampedTransaction(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(default=datetime.utcnow)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    class Meta:
        abstract = True

    # def save(self, *args, **kwargs):
    #     for field in [i.name for i in self._meta.get_fields()
    #                   if (isinstance(i, models.DateTimeField) and getattr(self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     super(TimestampedTransaction, self).save(*args, **kwargs)


class PointTotal(models.Model):
    class Contexts(CustomEnum):
        SYSTEM = 0
        NETWORK = 1
        CONTRIBUTOR = 2
        EXTERNAL = 4

    class States(CustomEnum):
        ACTIVE = 0
        DELETED = 1
        ARCHIVED = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)
    total = models.IntegerField(default=0, null=True, blank=True)
    context = models.IntegerField(
        default=Contexts.SYSTEM.value, choices=Contexts.as_user_friendly()
    )
    context_uid = models.CharField(max_length=36, null=True, blank=True)
    state = models.IntegerField(
        choices=States.as_user_friendly(), default=States.ACTIVE.value
    )
    expires = models.DateTimeField(null=True, blank=True)
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )

    def __str__(self):
        return "%s %s %d" % (self.user, self.context_uid, self.total)


class RewardTrigger(models.Model):
    class Contexts(CustomEnum):
        SYSTEM = 0
        NETWORK = 1
        CONTRIBUTOR = 2
        EXTERNAL = 4

    class Refundable(CustomEnum):
        NONE = 0
        CASH = 1
        POINTS = 2

    class Types(CustomEnum):
        POINT = 0
        BADGE = 1
        OTHER = 2

    class TriggerTypes(CustomEnum):
        REAL_TIME = 0
        SCHEDULE = 1
        ON_DEMAND = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member_message = models.CharField(max_length=250, null=True, blank=True)
    title = models.CharField(max_length=250, null=True, blank=True)
    slug = models.SlugField(max_length=75)
    member_limit = models.IntegerField(default=0, null=True, blank=True)
    total_quantity = models.IntegerField(default=0, null=True, blank=True)
    notifications_enabled = models.BooleanField(default=False)
    active = models.BooleanField(default=False)
    trigger = models.SlugField(max_length=75)
    count = models.IntegerField(default=0, null=True, blank=True)
    period = models.IntegerField(default=0, null=True, blank=True)
    reward_type = models.IntegerField(default=0, choices=Types.as_user_friendly())
    reward_value = models.CharField(max_length=250, null=True, blank=True, default="0")
    context = models.IntegerField(
        default=Contexts.SYSTEM.value, choices=Contexts.as_user_friendly()
    )
    context_uid = models.CharField(max_length=36, null=True, blank=True)
    fine_print = models.CharField(max_length=250, null=True, blank=True)
    template_master = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE
    )
    image = models.ForeignKey(
        "uploads.Upload", null=True, blank=True, on_delete=models.SET_NULL
    )
    instruction = models.TextField(null=True, blank=True)
    role = models.ManyToManyField("network_settings.Role", blank=True)
    trigger_type = models.IntegerField(
        default=TriggerTypes.REAL_TIME.value, choices=TriggerTypes.as_user_friendly()
    )
    quick_action = models.BooleanField(default=False)
    quick_action_points = models.IntegerField(null=True, blank=True, default=0)
    quick_action_time_minutes = models.IntegerField(null=True, blank=True, default=1)

    class Meta:
        # db_table = 'payments_reward_trigger'
        verbose_name = "Reward Trigger"
        verbose_name_plural = "Rewards Triggers"

    def __str__(self):
        return "%s - %s" % (self.title, self.member_message)

    # @property
    # def simplified(self):
    #     "Serialized version of the Credit"

    #     return {
    #         'id': self.id,
    #         'rewardValue': self.reward_value,
    #         'memberMessage': self.member_message,
    #         'slug': self.slug,
    #         'validityPeriod': self.validity_period,
    #         'memberLimit': self.member_limit,
    #         'totalQuantity': self.total_quantity,
    #         'memberLimitValidity': self.member_limit_validity,
    #         'totalQuantityValidity': self.total_quantity_validity,
    #         'notifications_enabled': self.notifications_enabled,
    #         'active': self.active,
    #         'type': self.Types.to_slug(self.type),
    #         'refundable': self.Refundable.to_slug(self.refundable)
    #     }

    # @property
    # def summarized(self):
    #     summary = {
    #         'memberMessage': self.member_message,
    #         'slug': self.slug
    #     }
    #     return summary

    # @property
    # def get_limit(self):
    #     period = None
    #     limit = None
    #     if self.member_limit_validity:
    #         period = (datetime.utcnow() - timedelta(days=self.member_limit_validity)).date()
    #         limit = self.member_limit
    #     elif self.total_quantity_validity:
    #         period = (datetime.utcnow() - timedelta(days=self.total_quantity_validity)).date()
    #         limit = self.total_quantity
    #     return period, limit


class Reward(models.Model):
    "A point to be used as a discount against a payment"

    class Contexts(CustomEnum):
        SYSTEM = 0
        NETWORK = 1
        CONTRIBUTOR = 2
        EXTERNAL = 4

    class TransactionTypes(CustomEnum):
        PURCHASE = 1
        REDEMPTION = 2

    class States(CustomEnum):
        ACTIVE = 0
        DELETED = 1
        ARCHIVED = 2

    class Types(CustomEnum):
        POINT = 0
        BADGE = 1
        OTHER = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(default=datetime.utcnow)
    reward_type = models.IntegerField(
        default=Types.POINT.value, choices=Types.as_user_friendly()
    )
    reward_value = models.CharField(max_length=250, null=True, blank=True, default="0")
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    state = models.IntegerField(
        choices=States.as_user_friendly(), default=States.ACTIVE.value
    )
    currency = models.ForeignKey(
        Currency, related_name="rewards", on_delete=models.CASCADE
    )
    granted_by = models.ForeignKey(
        User, related_name="rewards_given", on_delete=models.CASCADE
    )
    description = models.CharField(max_length=240)
    purchase = models.ForeignKey(
        Purchase,
        related_name="used_for",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    transaction_type = models.PositiveSmallIntegerField(
        choices=TransactionTypes.as_user_friendly(), null=True, blank=True
    )
    point_purchase_payment = models.ForeignKey(
        "payments.RewardAccount",
        related_name="point_purchase_payment",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    expires = models.DateTimeField(blank=True, null=True)
    used = models.DateTimeField(blank=True, null=True)

    reward_trigger = models.ForeignKey(
        RewardTrigger,
        related_name="reward_triggers",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    context = models.IntegerField(
        default=Contexts.SYSTEM.value, choices=Contexts.as_user_friendly()
    )
    context_uid = models.CharField(max_length=36, null=True, blank=True)
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.DO_NOTHING
    )
    member = models.ForeignKey(
        "networks.Member",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="member_reward",
    )
    content_type = models.ForeignKey(
        ContentType, blank=True, null=True, on_delete=models.CASCADE
    )
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)
    content = GenericForeignKey("content_type", "content_uid")

    @property
    def get_reward_points(self):
        try:
            return int(self.reward_value)
        except ValueError:
            return 0

    # def save(self, *args, **kwargs):
    #     "Make the default expiration the creation time + the default expiration"

    #     self.uid = uuid.uuid4() if not self.uid else self.uid
    #     for field in [i.name for i in self._meta.get_fields() if
    #                   (isinstance(i, models.DateTimeField) and getattr(self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     return super(Reward, self).save(*args, **kwargs)

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(
    #         content_type=ContentType.objects.get_for_model(self), content_uid=self.pk).delete()
    #     super(Reward, self).delete(*args, **kwargs)

    # def message_body(self):
    #     body = 'Yay! You have <b>$%d %s</b>. Redeem your points Now! ' \
    #            % (int(self.reward_value), self.reward_trigger.member_message.lower())
    #     return body

    def get_reason(self):
        if self.description:
            return self.description
        return None

    # @property
    # def simplified(self):
    #     "Serialized version of the Reward"

    #     return {
    #         'uid': self.uid,
    #         'created': self.created,
    #         'rewardValue': self.reward_value,
    #         'user': Profile.objects.get(user=self.user).summarized,
    #         'state': self.States.to_slug(self.state),
    #         'currency': self.currency.summarized,
    #         'granted_by': self.granted_by.username,
    #         'description': self.description,
    #         'expires': self.expires,
    #         'pointTrigger': self.reward_trigger.summarized if self.reward_trigger else None,
    #         'contextUid': self.context_uid
    #     }

    # @property
    # def summarized(self):
    #     return self.simplified

    # @property
    # def simplified_with_totalcredit(self):
    #     summary = self.simplified
    #     summary['totalReward'] = float(
    #         sum([c.point for c in self.user.reward_set.filter(state=0, expires__gt=datetime.utcnow())]))
    #     return summary

    def __str__(self):
        return "%s: %s" % (self.reward_value, self.description)

    @classmethod
    def assign_to_user(
        cls,
        user,
        reward_trigger,
        context=0,
        member=None,
        condition_table=None,
        awarded_by=None,
        date_field=None,
        network=None,
        instance=None,
        extra_points=0,
        description=None,
    ):
        """Create reward for users."""
        from posts.models import Post
        from generic.models import Invite
        from networks.models import Member

        # from offers.models import Offer
        # from events.models import Event
        # from questions.models import Question
        # from users.tasks import assign_credit_email
        create = True
        if not network:
            try:
                network = instance.network
            except:
                pass
        if member and not network:
            network = member.network
        if not member and (network and user):
            member = Member.objects.filter(network=network, user=user).first()
        if (
            reward_trigger.total_quantity
            and Reward.objects.filter(
                reward_trigger=reward_trigger, network=network
            ).count()
            >= reward_trigger.total_quantity
        ):
            return None

        if (
            reward_trigger.member_limit
            and Reward.objects.filter(
                reward_trigger=reward_trigger, user=user, network=network
            ).count()
            >= reward_trigger.member_limit
        ):
            return None

        if reward_trigger and reward_trigger.active:
            if context == RewardTrigger.Contexts.NETWORK.value:
                if (member and reward_trigger.role.all()) and (
                    member.member_role.role not in reward_trigger.role
                ):
                    return None

            if reward_trigger.count and not condition_table:
                return None
            else:
                if reward_trigger.count:
                    if isinstance(condition_table, Invite):
                        if Reward.objects.filter(
                            reward_trigger=reward_trigger, user=user, network=network
                        ).exists():
                            last_reward = (
                                Reward.objects.filter(
                                    reward_trigger=reward_trigger, user=user
                                )
                                .order_by("-created")
                                .first()
                                .created
                            )
                            if (
                                Invite.objects.filter(
                                    invited_user=user,
                                    context_id=condition_table.context_id,
                                    created__gte=last_reward,
                                ).count()
                                != reward_trigger.count
                            ):
                                return None
                        else:
                            if (
                                Invite.objects.filter(
                                    invited_user=user,
                                    context_id=condition_table.context_id,
                                ).count()
                                != reward_trigger.count
                            ):
                                return None
                    elif isinstance(condition_table, Post):
                        if Reward.objects.filter(
                            reward_trigger=reward_trigger, user=user, network=network
                        ).exists():
                            last_reward = (
                                Reward.objects.filter(
                                    reward_trigger=reward_trigger, user=user
                                )
                                .order_by("-created")
                                .first()
                                .created
                            )
                            if (
                                condition_table.__class__.objects.filter(
                                    author=user,
                                    network_id=condition_table.network_id,
                                    created__gte=last_reward,
                                ).count()
                                != reward_trigger.count
                            ):
                                return None
                        else:
                            if (
                                condition_table.__class__.objects.filter(
                                    author=user, network_id=condition_table.network_id
                                ).count()
                                != reward_trigger.count
                            ):
                                return None
                    else:
                        if Reward.objects.filter(
                            reward_trigger=reward_trigger, user=user, network=network
                        ).exists():
                            last_reward = (
                                Reward.objects.filter(
                                    reward_trigger=reward_trigger, user=user
                                )
                                .order_by("-created")
                                .first()
                                .created
                            )
                            if getattr(condition_table, "network", None):
                                if (
                                    condition_table.__class__.objects.filter(
                                        user=user,
                                        network=condition_table.network,
                                        created__gte=last_reward,
                                    ).count()
                                    != reward_trigger.count
                                ):
                                    return None
                            else:
                                if (
                                    condition_table.__class__.objects.filter(
                                        user=user, created__gte=last_reward
                                    ).count()
                                    != reward_trigger.count
                                ):
                                    return None
                        else:
                            if getattr(condition_table, "network_id", None):
                                if (
                                    condition_table.__class__.objects.filter(
                                        user=user, network=condition_table.network
                                    ).count()
                                    != reward_trigger.count
                                ):
                                    return None
                            else:
                                if (
                                    condition_table.__class__.objects.filter(
                                        user=user
                                    ).count()
                                    != reward_trigger.count
                                ):
                                    return None

            if (
                reward_trigger.period
                and Reward.objects.filter(
                    reward_trigger=reward_trigger, user=user, network=network
                ).exists()
            ):
                existing_reward = Reward.objects.filter(
                    reward_trigger=reward_trigger, user=user, network=network
                ).first()
                if (
                    datetime.utcnow().date() - existing_reward.created.date()
                ).days < reward_trigger.period:
                    return None

            if create:
                data_dict = {
                    "user": user,
                    "granted_by": get_system_user(),
                    "description": description or reward_trigger.title or "",
                    "currency": Currency.objects.get_default_currency(),
                    "reward_trigger": reward_trigger,
                    "reward_type": reward_trigger.reward_type,
                    "reward_value": reward_trigger.reward_value,
                    "context": reward_trigger.context,
                    "context_uid": reward_trigger.context_uid,
                    "member": member,
                    "network": network,
                }

                reward = cls(**data_dict)

                reward.save()
                gained_points = int(reward.reward_value) + extra_points
                reward_value = "{0}".format(gained_points)
                try:
                    if instance and instance.__class__.__name__ == "ToDo":
                        if instance.status == 3:
                            gained_points, reward_value = instance.calculate_points(
                                int(reward.reward_value)
                            )
                    reward.reward_value = gained_points
                    reward.content = instance

                except Exception as e:
                    logger.exception(str(e))
                    pass
                if awarded_by and isinstance(awarded_by, User):
                    reward.granted_by = awarded_by
                reward.description = description or reward_trigger.title or ""
                reward.save()

                if reward_trigger.reward_type == RewardTrigger.Types.POINT.value:
                    week_date = WeeklyPoints.get_week_starting_day()
                    month_date = MonthlyPoints.get_month_starting_day()
                    daily_points, created = DailyPoints.objects.get_or_create(
                        user=user,
                        member=member,
                        network=network,
                        date=datetime.now().date(),
                    )
                    weekly_points, created_weekly = WeeklyPoints.objects.get_or_create(
                        user=user, member=member, network=network, date=week_date
                    )
                    (
                        monthly_points,
                        created_monthly,
                    ) = MonthlyPoints.objects.get_or_create(
                        user=user, member=member, network=network, date=month_date
                    )
                    if created_monthly:
                        previous_monthly_points = (
                            MonthlyPoints.objects.filter(
                                user=user, member=member, network=network
                            )
                            .exclude(date=month_date)
                            .order_by("-date")
                            .first()
                        )

                        monthly_points.starting_points = (
                            previous_monthly_points.total_point
                            if previous_monthly_points
                            else 0
                        )
                    if created_weekly:
                        # previous_weekday = WeeklyPoints.get_week_starting_day(week_date-timedelta(days=1))
                        previous_weekly_points = (
                            WeeklyPoints.objects.filter(
                                user=user, member=member, network=network
                            )
                            .exclude(date=week_date)
                            .order_by("-date")
                            .first()
                        )

                        weekly_points.starting_points = (
                            previous_weekly_points.total_point
                            if previous_weekly_points
                            else 0
                        )
                    if created:
                        previous_points = (
                            DailyPoints.objects.filter(
                                user=user, member=member, network=network
                            )
                            .exclude(date=datetime.now().date())
                            .order_by("-created")
                            .first()
                        )

                        daily_points.starting_points = (
                            previous_points.total_point if previous_points else 0
                        )

                    daily_points.daily_points += gained_points
                    weekly_points.weekly_points += gained_points
                    monthly_points.monthly_points += gained_points
                    weekly_points.save()
                    daily_points.save()
                    monthly_points.save()
                    qs = PointTotal.objects.filter(user=user, network=network)
                    if qs.exists():
                        point_total = qs.first()
                        point_total.total += gained_points
                        point_total.save()

                    else:
                        point_total = PointTotal(user=user)
                        if network:
                            point_total.network = network
                            point_total.context = PointTotal.Contexts.NETWORK.value
                        point_total.total = gained_points
                        point_total.save()
                PointTotal.objects.filter(user=user, network=network).update(
                    expires=datetime.utcnow()
                )
                return reward
        return None

    @classmethod
    def remove_reward(cls, content_uid, content_class):
        content_type = ContentType.objects.get_for_model(content_class)
        rewards = Reward.objects.filter(
            content_uid=content_uid, content_type=content_type
        )
        for reward in rewards:
            try:
                LogEntry.objects.log_action(
                    user_id=reward.user.id,
                    content_type_id=ContentType.objects.get_for_model(reward).pk,
                    object_id=reward.uid,
                    object_repr=f"{reward.content_type} - {reward.content_uid} - {reward.get_reward_points}",
                    change_message=f"{reward.content_type} - {reward.content_uid} - {reward.get_reward_points} - {str(reward.member)}",
                    action_flag=DELETION,
                )
            except:
                pass
            today = reward.created.date()
            user = reward.user
            network = reward.network
            member = reward.member
            week_date = WeeklyPoints.get_week_starting_day(today=today)
            month_date = MonthlyPoints.get_month_starting_day(today=today)
            daily_points, created = DailyPoints.objects.get_or_create(
                user=user, member=member, network=network, date=today
            )
            weekly_points, created_weekly = WeeklyPoints.objects.get_or_create(
                user=user, member=member, network=network, date=week_date
            )
            monthly_points, created_monthly = MonthlyPoints.objects.get_or_create(
                user=user, member=member, network=network, date=week_date
            )
            if created_monthly:
                previous_monthly_points = (
                    MonthlyPoints.objects.filter(
                        user=user, member=member, network=network
                    )
                    .exclude(date=month_date)
                    .order_by("-date")
                    .first()
                )
                monthly_points.starting_points = (
                    previous_monthly_points.total_point
                    if previous_monthly_points
                    else 0
                )
            if created_weekly:
                previous_weekly_points = (
                    WeeklyPoints.objects.filter(
                        user=user, member=member, network=network
                    )
                    .exclude(date=week_date)
                    .order_by("-date")
                    .first()
                )
                weekly_points.starting_points = (
                    previous_weekly_points.total_point if previous_weekly_points else 0
                )
            if created:
                previous_points = (
                    DailyPoints.objects.filter(
                        user=user, member=member, network=network
                    )
                    .exclude(date=datetime.now().date())
                    .order_by("-created")
                    .first()
                )
                daily_points.starting_points = (
                    previous_points.total_point if previous_points else 0
                )

            try:
                LogEntry.objects.log_action(
                    user_id=reward.user.id,
                    content_type_id=ContentType.objects.get_for_model(daily_points).pk,
                    object_id=daily_points.uid,
                    object_repr=f"{reward.content_type} - {reward.content_uid} - {reward.get_reward_points}",
                    change_message=f"{reward.content_type} - {reward.content_uid} - {reward.get_reward_points} - {str(reward.member)}",
                    action_flag=DELETION,
                )
            except:
                pass

            daily_points.daily_points = (
                daily_points.daily_points - reward.get_reward_points
            )
            daily_points.save()
            weekly_points.weekly_points = (
                weekly_points.weekly_points - reward.get_reward_points
            )
            monthly_points.monthly_points = (
                monthly_points.monthly_points - reward.get_reward_points
            )
            monthly_points.save()
            weekly_points.save()
            qs = PointTotal.objects.filter(user=user, network=network)
            if qs.exists():
                point_total = qs.first()
                point_total.total = point_total.total - reward.get_reward_points
                point_total.save()

            else:
                point_total = PointTotal(user=user)
                if network:
                    point_total.network = network
                    point_total.context = PointTotal.Contexts.NETWORK.value
                point_total.total = 0 - reward.get_reward_points
                point_total.save()
            PointTotal.objects.filter(user=user, network=network).update(
                expires=datetime.utcnow()
            )
            new_reward = reward
            new_reward.reward_value = 0 - reward.get_reward_points
            new_reward.date = today
            new_reward.pk = None
            new_reward.save()

    def create_inappnotifications(self):
        from notifications.models import InAppNotifications, InAppNotificationType

        # create new-points message
        inappnotification_type = InAppNotificationType.objects.get(slug="new-points")
        msg = InAppNotifications(content=self)
        msg.user = self.user
        msg.inappnotification_type = inappnotification_type
        # msg.body = self.message_body()
        msg.save()
        return msg


class DailyPoints(models.Model):
    class Contexts(CustomEnum):
        SYSTEM = 0
        NETWORK = 1
        CONTRIBUTOR = 2
        EXTERNAL = 4

    class States(CustomEnum):
        ACTIVE = 0
        DELETED = 1
        ARCHIVED = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    date = models.DateTimeField(blank=True, null=True, db_index=True)
    updated = models.DateTimeField(auto_now=True)
    context = models.IntegerField(
        default=Contexts.NETWORK.value, choices=Contexts.as_user_friendly()
    )
    context_uid = models.CharField(max_length=36, null=True, blank=True)
    state = models.IntegerField(
        choices=States.as_user_friendly(), default=States.ACTIVE.value
    )
    expires = models.DateTimeField(null=True, blank=True)
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )
    member = models.ForeignKey(
        "networks.Member",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="member_daily_reward",
    )
    starting_points = models.IntegerField(default=0, null=True, blank=True)
    daily_points = models.IntegerField(default=0, null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["date", "member"]),  # Multi-field index
        ]

    def __str__(self):
        return "%s %s %d" % (self.user, self.context_uid, self.daily_points)

    @property
    def total_point(self):
        return self.starting_points + self.daily_points


class WeeklyPoints(models.Model):
    class States(CustomEnum):
        ACTIVE = 0
        DELETED = 1
        ARCHIVED = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    date = models.DateTimeField(blank=True, null=True, db_index=True)
    updated = models.DateTimeField(auto_now=True)
    state = models.IntegerField(
        choices=States.as_user_friendly(), default=States.ACTIVE.value
    )
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )
    member = models.ForeignKey(
        "networks.Member",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="member_weekly_reward",
    )
    starting_points = models.IntegerField(default=0, null=True, blank=True)
    weekly_points = models.IntegerField(default=0, null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["date", "member"]),  # Multi-field index
        ]

    def __str__(self):
        return "%s %s %d" % (self.user, self.network.name, self.weekly_points)

    @property
    def total_point(self):
        return self.starting_points + self.weekly_points

    @staticmethod
    def get_week_starting_day(today=None):
        if not today:
            today = date.today()
        week_starting_day = today - timedelta(days=today.weekday())
        return week_starting_day


class MonthlyPoints(models.Model):
    class States(CustomEnum):
        ACTIVE = 0
        DELETED = 1
        ARCHIVED = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    date = models.DateTimeField(blank=True, null=True, db_index=True)
    updated = models.DateTimeField(auto_now=True)
    state = models.IntegerField(
        choices=States.as_user_friendly(), default=States.ACTIVE.value
    )
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )
    member = models.ForeignKey(
        "networks.Member",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="member_monthly_reward",
    )
    starting_points = models.IntegerField(default=0, null=True, blank=True)
    monthly_points = models.IntegerField(default=0, null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["date", "member"]),  # Multi-field index
        ]

    def __str__(self):
        return "%s %s %d" % (self.user, self.network.name, self.monthly_points)

    @property
    def total_point(self):
        return self.starting_points + self.monthly_points

    @staticmethod
    def get_month_starting_day(today=None):
        if not today:
            today = date.today()
        return date(day=1, month=today.month, year=today.year)


class Transaction(models.Model):
    "An actual payment linking a Voucher to a transaction in the payment gateway"

    class Meta:
        verbose_name = "Transaction"
        verbose_name_plural = "Transactions"
        # db_table = 'payments_paymenttransaction'

    class States(CustomEnum):
        OK = 0
        FAILED = 1
        REFUNDED = 2
        PROCESSING = 3
        CANCELLED = 3

    class Action(CustomEnum):
        ADDPAYMENTMETHOD = 0
        CHANGEPLAN = 1
        CHANGESEAT = 2
        CHANGEINTERVAL = 3
        CANCELLED = 3
        CREATESUBSCRIPTION = 3
        EXTENDTRIAL = 4
        DELETESUBSCRIPTIONITEM = 5
        ADDSUBSCRIPTIONITEM = 6
        MANUALPAYMENT = 6

    PaymentTypes = (
        (None, None),
        (0, "CreditCard"),
        (1, "Apple Pay"),
    )

    class MembershipStatus(CustomEnum):
        Active = 1
        Free = 2
        Expired = 3
        Terminated = 4
        Suspended = 5
        Pending = 6

    class TrialChoices(CustomEnum):
        ON = 0
        OFF = 1
        PAST = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(default=datetime.utcnow)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    state = models.IntegerField(choices=States.as_user_friendly(), default=States.OK)
    voucher = models.ForeignKey(
        Voucher,
        related_name="payments",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    processed = models.DateTimeField(blank=True, null=True)
    currency = models.ForeignKey(
        Currency, related_name="payments", on_delete=models.CASCADE
    )
    payment_method = models.ForeignKey(
        "PaymentMethod",
        related_name="payments",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    refunded = models.DateTimeField(null=True, blank=True)
    apply_credit = models.ForeignKey(
        Reward, related_name="used_in", null=True, blank=True, on_delete=models.SET_NULL
    )

    # Transactional information
    stripe_charge_id = models.CharField(max_length=120, null=True, blank=True)
    stripe_response_details = models.TextField(null=True, blank=True)
    payment_type = models.IntegerField(choices=PaymentTypes, null=True, blank=True)

    subscription_template = models.ForeignKey(
        "network_settings.SubscriptionTemplate",
        null=True,
        blank=True,
        related_name="membership_level",
        on_delete=models.SET_NULL,
    )
    member = models.ForeignKey(
        "networks.Member",
        null=True,
        blank=True,
        related_name="member_transaction",
        on_delete=models.SET_NULL,
    )
    status = models.IntegerField(
        default=1, choices=MembershipStatus.as_user_friendly(), verbose_name="Status"
    )
    start_date = models.DateTimeField(null=True, blank=True, verbose_name="Start Date")
    renewable_date = models.DateTimeField(
        null=True, blank=True, verbose_name="Renew Date"
    )
    termination_request_date = models.DateTimeField(null=True, blank=True)

    number_of_seats = models.IntegerField(default=0)
    on_trial = models.PositiveSmallIntegerField(
        choices=TrialChoices.as_user_friendly(), default=0
    )
    terminated = models.BooleanField(default=False)
    network = models.ForeignKey(
        "networks.Network",
        related_name="network_transaction",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    stripe_subscription_id = models.CharField(max_length=240, null=True, blank=True)
    # To Identify the action taken.
    action = models.IntegerField(
        choices=Action.as_user_friendly(), verbose_name="Action", null=True
    )
    action_string = models.CharField(max_length=240, null=True, blank=True)
    stripe_payment_method_id = models.CharField(max_length=240, null=True, blank=True)

    @property
    def summarized(self):
        "Basic data"
        return {
            "state": self.States.to_slug(self.state),
            "credit": self.apply_credit.summarized if self.apply_credit else None,
            "paymentMethod": self.payment_method.summarized
            if self.payment_method
            else None,
            "processed": self.processed,
        }

    @property
    def simplified(self):
        return self.summarized

    def __str__(self):
        return "$%.2f [%s] - %s" % (
            self.amount,
            self.get_state_display(),
            self.stripe_charge_id,
        )


class NetworkCurrentPlan(models.Model, CacheableMixin):
    """Users current plan details."""

    STRIPE = "stripe"
    APPSUMO = "appsumo"
    MANUAL_PAYMENT = "manual_payment"
    OTHER = "other"
    PAYMENT_SOURCE_CHOICES = (
        (STRIPE, STRIPE),
        (APPSUMO, APPSUMO),
        (OTHER, OTHER),
        (MANUAL_PAYMENT, MANUAL_PAYMENT),
    )

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(default=datetime.utcnow)
    network = models.ForeignKey(
        "networks.Network",
        related_name="network_current_plan",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    number_of_seats = models.PositiveSmallIntegerField(default=0)
    subscription_template = models.ForeignKey(
        "network_settings.SubscriptionTemplate",
        null=True,
        blank=True,
        related_name="user_plan",
        on_delete=models.CASCADE,
    )
    start_date = models.DateTimeField(null=True, blank=True, verbose_name="Start Date")
    renewable_date = models.DateTimeField(
        null=True, blank=True, verbose_name="Renew Date"
    )
    termination_request_date = models.DateTimeField(null=True, blank=True)
    termination_date = models.DateTimeField(null=True, blank=True)
    cancelled = models.BooleanField(default=False)
    transactions = models.ManyToManyField(
        Transaction, related_name="user_current_plan", blank=True
    )
    stripe_subscription_id = models.CharField(max_length=240, null=True, blank=True)
    trial_end = models.DateTimeField(null=True, blank=True, verbose_name="Trial End")
    cancelled_stripe_subscription_id = models.CharField(
        max_length=240, null=True, blank=True
    )
    subscription_created_date = models.DateTimeField(
        null=True, blank=True, verbose_name="Subscription Created"
    )
    subscription_cached = models.TextField(null=True, blank=True)
    renewal_frequency = models.CharField(max_length=20, null=True, blank=True)
    had_trial = models.BooleanField(default=False)
    source = models.CharField(
        choices=PAYMENT_SOURCE_CHOICES, default=STRIPE, max_length=20
    )
    add_ons = models.JSONField(null=True, blank=True)

    @property
    def status(self):
        today = datetime.now()
        if not self.termination_date:
            return "Paid"
        if self.trial_end and self.trial_end > today:
            return "On Trial"

        if self.termination_date:
            if self.termination_date < today:
                "Cancelled"

        return "Expired"

    def get_payment_method(self):
        subscription = self.get_subscription_from_stripe() or {}
        customer_id = subscription.get("customer")
        profile = Profile.objects.filter(stripe_customer_id=customer_id).first()
        if profile:
            return profile.get_stripe_payment_method(update=True)
        return None

    def get_customer_id(self):
        subscription = self.get_parsed_subscription()
        return subscription.get("customer")

    def set_payment_method(self, token, customer_id=None):
        if not customer_id:
            customer_id = self.get_customer_id()
        stripe.api_key = settings.STRIPE_SECRET_KEY
        try:
            stripe.Customer.create_source(
                customer_id,
                source=token,
            )
            return True, ""
        except InvalidRequestError as e:
            return False, e

    def get_parsed_subscription(self):
        if self.subscription_cached:
            try:
                return json.loads(self.subscription_cached)
            except json.JSONDecodeError:
                pass
            except TypeError:
                pass
        else:
            return self.get_subscription_from_stripe()

    def get_subscription_from_stripe(self, subscription_id=None, parsed=False):
        """
        Return the raw or parsed Stripe subscription.
        Updates the local subscription_cached and local state.
        """
        sub_id = self.stripe_subscription_id or subscription_id
        if not sub_id:
            return None
        stripe.api_key = settings.STRIPE_SECRET_KEY
        try:
            subscription = stripe.Subscription.retrieve(sub_id)
            parsed_subscription = self.get_plan_if_multiple(subscription)
            try:
                self.subscription_cached = json.dumps(parsed_subscription)
            except Exception as e:
                self.subscription_cached = "{}"
                logging.error("Could not serialize parsed_subscription: %s", e)
            self.update_from_stripe(subscription, parsed_subscription)
            self.save()
            return parsed_subscription if parsed else subscription
        except Exception as e:
            logging.error("Could not retrieve Stripe subscription %s: %s", sub_id, e)
            return None


    def extend_trial(self, trial_expiry_date):
        data = {}

        try:
            if not self.stripe_subscription_id:
                data = self.network.create_trial_subscription(
                    subscription_template=self.subscription_template, force=True
                )
                subscription_data = data.get("subscription")
                if subscription_data:
                    self.stripe_subscription_id = data.get("subscription").get("id")
                    self.had_trial = True
                    self.save()
            else:
                try:
                    self.check_and_reactivate()
                except:
                    pass
                stripe.Subscription.modify(
                    self.stripe_subscription_id, trial_end=trial_expiry_date
                )
                self.had_trial = True
                self.save()
                try:
                    if self.get_parsed_subscription().get("cancel_at_period_end"):
                        self.set_cancel_at_period_end()
                except:
                    pass
                action_string = "Extend: Trial"
                data = self.update_transaction(
                    Transaction.Action.EXTENDTRIAL.value,
                    self.get_subscription_from_stripe(),
                    subscription_template=self.subscription_template,
                    stripe_charge_id=None,
                    seats=0,
                    action_string=action_string,
                    payment_method_id=None,
                )
        except InvalidRequestError as e:
            subs_expired = False
            if "No such subscription" in e.user_message:
                subs_expired = True
            elif "No such subscription" in e.json_body.get("error", {}).get(
                "message", ""
            ):
                subs_expired = True
            elif "expired" in e.json_body.get("error", {}).get("message", ""):
                subs_expired = True
            data = {"error": e.json_body}
            if subs_expired:
                data = self.network.create_trial_subscription(
                    subscription_template=self.subscription_template, force=True
                )
                subscription_data = data.get("subscription")
                if subscription_data:
                    self.stripe_subscription_id = data.get("subscription").get("id")
                    self.had_trial = True
                    self.save()
        except Exception as e:
            errors = [data.get("error"), e]
            data["error"] = errors
        try:
            subscription = self.get_subscription_from_stripe()
            parsed_subscription = self.get_plan_if_multiple(subscription)
            self.update_from_stripe(subscription, parsed_subscription)
        except Exception as e:
            errors = [data.get("error"), e]
            data["error"] = errors
        return data

    def get_stripe_subscription_item_id(self):
        subscription = self.get_subscription_from_stripe()
        if subscription:
            return subscription.get("items").data[0].id

    def get_current_seats(self):
        subscription = self.get_subscription_from_stripe()
        if subscription:
            return subscription.get("items").data[0]["quantity"]
        return 0

    def apply_coupon(self, coupon_code=None):
        if coupon_code:
            try:
                stripe.Subscription.delete_discount(self.stripe_subscription_id)
            except InvalidRequestError:
                pass
            try:
                stripe.Subscription.modify(
                    self.stripe_subscription_id, coupon=coupon_code
                )
            except InvalidRequestError:
                pass

    def save_coupon_transaction(self, coupon, seats, subscription_period):
        if isinstance(subscription_period, str):
            subscription_period = SubscriptionTemplate.RenewalFreequencies.from_slug(
                subscription_period
            )
        if isinstance(coupon, str):
            coupon = CouponCode.objects.filter(
                Q(stripe_coupon_code=coupon) | Q(code=coupon)
            ).first()
        CouponRedeem.objects.create(
            coupon=coupon,
            subscription_template=self.subscription_template,
            seats=seats,
            renewal_freequency=subscription_period,
            stripe_subscription_id=self.stripe_subscription_id,
            network_plan=self,
        )

    def update_subscription(
        self, new_quantity, payment_method_id, is_trial=False, coupon_code=None
    ):
        self.check_and_reactivate()
        subscription = self.get_subscription_from_stripe()
        charge_id = self.get_stripe_subscription_item_id()
        if subscription:
            if not new_quantity:
                new_quantity = self.get_current_seats()
            if subscription:
                parsed_subscription = self.get_plan_if_multiple(subscription)
                # seats = current_seats + new_quantity
                if (
                    self.subscription_template.fee_type
                    == SubscriptionTemplate.FeeTypes.FIXED.value
                ):
                    new_quantity = 1
                response = stripe.Subscription.modify(
                    self.stripe_subscription_id,
                    items=[{"id": charge_id, "quantity": new_quantity}],
                )
                self.apply_coupon(coupon_code)
                if not is_trial:
                    self.handle_trial(response)
                if parsed_subscription.get("active"):
                    self.number_of_seats = response.get("quantity")

                    if parsed_subscription.get("trial_end", 0):
                        self.trial_end = datetime.fromtimestamp(
                            parsed_subscription.get("trial_end", 0)
                        )
                    self.start_date = datetime.fromtimestamp(
                        response.get("current_period_start")
                    )
                    self.renewable_date = datetime.fromtimestamp(
                        response.get("current_period_end")
                    )
                    self.save()
                action_string = "Seats: {0}".format(new_quantity)
                return self.update_transaction(
                    Transaction.Action.CHANGESEAT.value,
                    response,
                    subscription_template=self.subscription_template,
                    seats=new_quantity,
                    stripe_charge_id=charge_id,
                    action_string=action_string,
                    payment_method_id=payment_method_id,
                )
        return None

    def check_changed_interval(self, subscription_period):
        subscription = self.get_subscription_from_stripe()
        parsed_subscription = self.get_plan_if_multiple(subscription)
        if isinstance(subscription_period, str):
            subscription_period = SubscriptionTemplate.RenewalFreequencies.from_slug(
                subscription_period
            )
        if subscription_period == SubscriptionTemplate.RenewalFreequencies.YEARLY.value:
            return parsed_subscription.get("interval") != "year"
        elif (
            subscription_period
            == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
        ):
            return parsed_subscription.get("interval") != "month"

    def update_yearly(
        self, payment_id, is_trial=False, seats_count=0, coupon_code=None
    ):
        subscription_template = self.subscription_template
        subscription = self.get_subscription_from_stripe()
        parsed_subscription = self.get_plan_if_multiple(subscription)
        if not parsed_subscription.get("interval") == "year":
            price_id = subscription_template.get_yearly_price_id()
            if seats_count == 0:
                seats_count = self.get_current_seats()
            subscription = stripe.SubscriptionItem.modify(
                self.get_stripe_subscription_item_id(),
                price=price_id,
                quantity=seats_count,
            )
            if not coupon_code:
                coupon_code = self.subscription_template.get_coupon(
                    SubscriptionTemplate.RenewalFreequencies.to_slug(
                        SubscriptionTemplate.RenewalFreequencies.YEARLY.value
                    )
                )
            self.apply_coupon(coupon_code)
            if not is_trial:
                self.handle_trial(subscription)
            action_string = "Interval: Annual"
            data = self.update_transaction(
                Transaction.Action.CHANGEINTERVAL.value,
                self.get_subscription_from_stripe(),
                subscription_template=self.subscription_template,
                stripe_charge_id=price_id,
                seats=0,
                action_string=action_string,
                payment_method_id=payment_id,
            )
            response = {"transaction_id": data.get("transaction_id")}
            response.update(self.get_subscription_summarized())
            return response
        return {"error": "Already on annual plan"}

    def downgrade_monthly(
        self, payment_id, is_trial=False, seats_count=0, coupon_code=None
    ):
        subscription_template = self.subscription_template
        subscription = self.get_subscription_from_stripe()
        parsed_subscription = self.get_plan_if_multiple(subscription)
        if not parsed_subscription.get("interval") == "month":
            price_id = subscription_template.get_monthly_price_id()
            if seats_count == 0:
                seats_count = self.get_current_seats()
            subscription = stripe.SubscriptionItem.modify(
                self.get_stripe_subscription_item_id(),
                price=price_id,
                quantity=seats_count,
            )
            self.apply_coupon(coupon_code)
            if not is_trial:
                self.handle_trial(subscription)
            action_string = "Interval: Monthly"
            data = self.update_transaction(
                Transaction.Action.CHANGEINTERVAL.value,
                self.get_subscription_from_stripe(),
                subscription_template=self.subscription_template,
                seats=0,
                stripe_charge_id=price_id,
                action_string=action_string,
                payment_method_id=payment_id,
            )
            response = {"transaction_id": data.get("transaction_id")}
            response.update(self.get_subscription_summarized())
            return response
        return {"error": "Already on monthly plan"}

    def delete_old_subscription_items(self):
        stripe.api_key = settings.STRIPE_SECRET_KEY
        subscription_items = stripe.SubscriptionItem.list(
            subscription=self.stripe_subscription_id
        )
        subscription_items = subscription_items.get("data", [])
        count = len(subscription_items)
        for item in subscription_items:
            if count == 1:
                #  there must be at least one subscription item.
                continue
            stripe.SubscriptionItem.delete(item["id"])
            action_string = "Delete subs item {0} from {1}".format(
                item["id"], self.stripe_subscription_id
            )
            self.update_transaction(
                Transaction.Action.DELETESUBSCRIPTIONITEM.value,
                self.get_subscription_from_stripe(),
                self.subscription_template,
                stripe_charge_id=item["id"],
                seats=item.get("quantity", 0),
                action_string=action_string,
                payment_method_id="",
            )
            count = count - 1

    def purchase_support_subscription(
        self, subscription_template, subscription_period, quantity
    ):
        if not subscription_template.support:
            return
        prices = subscription_template.get_all_prices()
        if (
            SubscriptionTemplate.RenewalFreequencies.from_slug(subscription_period)
            == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
        ):
            prices_list = prices.get("month", [])
        else:
            prices_list = prices.get("year", [])
        count = 0
        for price_id in prices_list:
            if count == 0:
                # stripe must have at least one subscription item. so we are modifying one.
                stripe.SubscriptionItem.modify(
                    self.get_stripe_subscription_item_id(),
                    price=price_id,
                    quantity=quantity,
                )
            else:
                stripe.SubscriptionItem.create(
                    subscription=self.stripe_subscription_id,
                    price=price_id,
                    quantity=quantity,
                )
            count += 1
            action_string = "Add subs item {0} from {1}".format(
                price_id, self.stripe_subscription_id
            )
            self.update_transaction(
                Transaction.Action.ADDSUBSCRIPTIONITEM.value,
                self.get_subscription_from_stripe(),
                self.subscription_template,
                stripe_charge_id=price_id,
                seats=quantity,
                action_string=action_string,
                payment_method_id="",
            )

    def change_subscription_plan(
        self,
        subscription_template,
        subscription_period,
        payment_id,
        seats=None,
        is_trial=False,
        coupon_code=None,
    ):
        self.subscription_template = subscription_template
        price_id = subscription_template.get_price_id(subscription_period)
        # trial_end = datetime.now() + timedelta(days=subscription_template.trial_period)
        # if (self.trial_end - datetime.now()) > timedelta(days=subscription_template.trial_period):
        #     trial_end = datetime.today() + timedelta(days=subscription_template.trial_period)
        if not seats:
            seats = self.get_current_seats()
        if subscription_template.fee_type == SubscriptionTemplate.FeeTypes.FIXED.value:
            seats = 1

        # Delete old subscription items
        self.delete_old_subscription_items()
        # Add new subscription items
        if subscription_template.support:
            self.purchase_support_subscription(
                subscription_template, subscription_period, seats
            )
        else:
            stripe.SubscriptionItem.modify(
                self.get_stripe_subscription_item_id(), price=price_id, quantity=seats
            )
            if not coupon_code:
                coupon_code = subscription_template.get_coupon(subscription_period)
            self.apply_coupon(coupon_code)

        # if trial_end < datetime.now():
        #     trial_end = datetime.now() + timedelta(minutes=1)
        subscription = self.get_subscription_from_stripe()
        if not is_trial:
            self.handle_trial(subscription)
        # if not self.had_trial:
        #     #  stripe.Subscription.modify(self.stripe_subscription_id, trial_end=trial_end)
        #     if subscription_template.trial_period > 0 and subscription.get('billing_cycle_anchor'):
        #         updated_billing_anchor = datetime.fromtimestamp(subscription.get('billing_cycle_anchor')) \
        #                                  + timedelta(days=subscription_template.trial_period)
        #         stripe.Subscription.modify(self.stripe_subscription_id, billing_cycle_anchor=updated_billing_anchor)
        #     self.had_trial = True
        self.save()
        action_string = "Plan: {0}".format(subscription_template.name)
        data = self.update_transaction(
            Transaction.Action.CHANGEPLAN.value,
            self.get_subscription_from_stripe(),
            subscription_template,
            stripe_charge_id=price_id,
            seats=0,
            action_string=action_string,
            payment_method_id=payment_id,
        )
        response = {"transaction_id": data.get("transaction_id")}
        response.update(self.get_subscription_summarized())
        return response

    def handle_trial(self, subscription=None):
        try:
            if not subscription:
                subscription = self.get_subscription_from_stripe()
            # trial_end = datetime.fromtimestamp(subscription.get('trial_end') or 0)
            # if not self.had_trial:
            #     trial_end = datetime.now() + timedelta(days=self.subscription_template.trial_period)
            stripe.Subscription.modify(self.stripe_subscription_id, trial_end="now")
            # if trial_end > datetime.now():
            # stripe.Subscription.modify(self.stripe_subscription_id, billing_cycle_anchor='now')
        except Exception as e:
            print(e)
            pass

    def mark_paid(self, invoice_id):
        import stripe

        stripe.api_key = settings.STRIPE_SECRET_KEY
        success = True
        try:
            response = stripe.Invoice.pay(invoice_id, paid_out_of_band=True)
        except Exception as e:
            success = False
            response = str(e)
        return success, response

    @property
    def generate_invoice_url(self):
        if not self.stripe_subscription_id:
            return ""
        from django.urls import reverse
        return reverse('payments:download_invoice_pdf', kwargs={'subscription_id': self.stripe_subscription_id})

    @property
    def latest_invoice(self):
        return self.generate_invoice_url

    def get_invoices(self, status="open"):
        import stripe

        stripe.api_key = settings.STRIPE_SECRET_KEY
        invoices_list = []
        try:
            response = stripe.Invoice.list(
                subscription=self.stripe_subscription_id, status=status
            )
            for invoice in response.get("data"):
                invoices_list.append(
                    {
                        "id": invoice.get("id"),
                        "created": datetime.fromtimestamp(invoice.get("created"))
                        if invoice.get("created")
                        else None,
                        "period_start": datetime.fromtimestamp(
                            invoice.get("period_start")
                        )
                        if invoice.get("period_start")
                        else None,
                        "period_end": datetime.fromtimestamp(
                            invoice.get("period_start")
                        )
                        if invoice.get("period_end")
                        else None,
                        "amount_paid": invoice.get("amount_paid") / 100,
                        "amount_due": invoice.get("amount_due") / 100,
                        "currency": invoice.get("currency"),
                        "billing_reason": invoice.get("billing_reason"),
                        "number": invoice.get("number"),
                        "attempt_count": invoice.get("attempt_count"),
                        "status": invoice.get("status"),
                        "invoice_pdf": self.generate_invoice_url,
                    }
                )
        except:
            pass
        return invoices_list

    @property
    def paid_amount(self):
        try:
            invoice = stripe.Invoice.upcoming(subscription=self.stripe_subscription_id)
            parsed_subs = self.get_parsed_subscription()
            amount = invoice.get("total", 0)
            return "{0} {1}".format(
                amount / 100, parsed_subs.get("currency", "").upper()
            )
        except:
            return "0 USD"

    @staticmethod
    def get_plan_if_multiple(subscription):
        plan = {
            "billing_cycle_anchor": subscription.get("billing_cycle_anchor", 0),
            "current_period_start": subscription.get("current_period_start", 0),
            "current_period_end": subscription.get("current_period_end", 0),
            "created": subscription.get("created", 0),
            "ended_at": subscription.get("ended_at", 0),
            "start_date": subscription.get("start_date", 0),
            "latest_invoice": subscription.get("latest_invoice"),
            "quantity": subscription.get("quantity"),
            "trial_end": subscription.get("trial_end", 0),
            "trial_start": subscription.get("trial_start", 0),
            "status": subscription.get("status"),
            "customer": subscription.get("customer"),
            "cancel_at_period_end": subscription.get("cancel_at_period_end", False),
        }

        if subscription.get("canceled_at"):
            plan.update(
                {
                    "canceled_at": subscription.get("canceled_at", 0),
                    "cancel_at": subscription.get("cancel_at", 0),
                    "cancel_at_period_end": subscription.get(
                        "cancel_at_period_end", False
                    ),
                }
            )

        if subscription.get("discount"):
            discount = subscription.get("discount").get("coupon").get("percent_off")
            plan["discount"] = discount
        if subscription.get("items"):
            for item in subscription.get("items"):
                plan_amount = plan.get("price", {}).get("unit_amount", 0)
                if plan_amount < item.get("price", {}).get("unit_amount", 0):
                    plan.update(
                        {
                            "price": item.get("price", {}),
                            "active": item.get("plan", {}).get("active"),
                            "currency": item.get("plan", {}).get("currency"),
                            "interval": item.get("plan", {}).get("interval"),
                            "quantity": item.get("quantity"),
                            "amount": item.get("plan", {}).get("amount"),
                        }
                    )
        elif subscription.get("plan"):
            plan.update(
                {
                    "active": subscription.get("plan", {}).get("active"),
                    "interval": subscription.get("plan", {}).get("interval"),
                    # 'interval': subscription.get('plan', {}).get('interval'),
                    "amount": subscription.get("plan", {}).get("amount"),
                    "currency": subscription.get("plan", {}).get("currency"),
                }
            )
        return plan

    def update_transaction(
        self,
        action,
        subscription,
        subscription_template,
        stripe_charge_id=None,
        seats=None,
        action_string="",
        payment_method_id=None,
    ):
        # Create a transaction
        stripe_subscription_id = subscription.get("id")
        status = Transaction.MembershipStatus.Pending.value
        state = Transaction.States.PROCESSING.value
        total_amount = 0
        parsed_subscription = self.get_plan_if_multiple(subscription)
        self.update_from_stripe(subscription, parsed_subscription)
        currency = None
        if parsed_subscription:
            if parsed_subscription.get("active"):
                status = Transaction.MembershipStatus.Active.value
                state = Transaction.States.OK.value
                self.number_of_seats = parsed_subscription.get("quantity")
                if parsed_subscription.get("trial_end", 0):
                    self.trial_end = datetime.fromtimestamp(
                        parsed_subscription.get("trial_end", 0)
                    )
                self.start_date = datetime.fromtimestamp(
                    parsed_subscription.get("current_period_start")
                )
                self.renewable_date = datetime.fromtimestamp(
                    parsed_subscription.get("current_period_end")
                )
                self.save()
            total_amount = parsed_subscription.get("amount", 0)
            currency = parsed_subscription.get("currency")
        start_date = parsed_subscription.get("current_period_start")
        renewable_date = parsed_subscription.get("current_period_end")
        # quantity = subscription.get('quantity')
        from networks.models import Member

        transaction_data = self.get_subscription_summarized(
            payment_method_id=payment_method_id
        )
        member = Member.objects.filter(user=self.user, network=self.network).first()
        transaction = Transaction.objects.create(
            stripe_charge_id=stripe_charge_id,
            stripe_subscription_id=stripe_subscription_id,
            member=member,
            status=status,
            amount=total_amount * seats,
            currency=Currency.objects.filter(symbol__iexact=currency).first(),
            processed=datetime.now(),
            number_of_seats=seats,
            user=self.user,
            state=state,
            subscription_template=self.subscription_template,
            network=self.network,
            start_date=datetime.fromtimestamp(start_date),
            renewable_date=datetime.fromtimestamp(renewable_date),
            stripe_response_details=json.dumps(transaction_data),
            action=action,
            action_string=action_string,
        )
        if subscription_template:
            self.subscription_template = subscription_template
            transaction.subscription_template = subscription_template
            transaction.save()
        self.transactions.add(transaction)
        self.save()
        return {
            "subscription": subscription,
            "start_date": datetime.fromtimestamp(start_date),
            "amount": total_amount * self.number_of_seats,
            "transaction_id": transaction.uid,
            "seats": self.number_of_seats,
            "trial_end": (
                datetime.fromtimestamp(
                    parsed_subscription.get("trial_end") or datetime.today().toordinal()
                )
                - datetime.now()
            ).days,
            "trial_start": datetime.fromtimestamp(
                parsed_subscription.get("trial_start") or 0
            ),
        }

    def get_invoice(self, subscription, use_cached=False):
        if use_cached:
            subscription = self.get_parsed_subscription()
        elif not subscription:
            subscription = self.get_subscription_from_stripe()
        if subscription:
            invoice_id = subscription.get("latest_invoice")
            try:
                invoice = stripe.Invoice.retrieve(invoice_id)
                return {
                    "invoice_url": self.generate_invoice_url,
                    "invoice_pdf": self.generate_invoice_url,
                }
            except:
                return {}

    @property
    def cancel_at(self):
        parsed_subscription = self.get_parsed_subscription()
        if parsed_subscription and parsed_subscription.get("cancel_at"):

            return datetime.fromtimestamp(parsed_subscription.get("cancel_at"))
        return None

    def get_renewable_date(self):
        if self.renewable_date:
            return self.renewable_date
        else:
            subscription = self.get_subscription_from_stripe()
            if not subscription:
                return None
            renewable_date = subscription.get("current_period_end")
            if renewable_date:
                return datetime.fromtimestamp(renewable_date)
        return datetime.now() + timedelta(days=1)

    def update_from_stripe(self, subscription, parsed_subscription):
        self.number_of_seats = parsed_subscription.get("quantity")
        if parsed_subscription.get("trial_end", 0):
            self.trial_end = datetime.fromtimestamp(
                parsed_subscription.get("trial_end", 0)
            )
        self.start_date = datetime.fromtimestamp(
            parsed_subscription.get("current_period_start")
        )
        self.subscription_created_date = datetime.fromtimestamp(
            parsed_subscription.get("created")
        )
        self.renewable_date = datetime.fromtimestamp(
            parsed_subscription.get("current_period_end")
        )
        self.cancelled = parsed_subscription.get("cancel_at_period_end", False)
        # self.network.points_earning = self.subscription_template.points_ladder
        if parsed_subscription.get("active"):
            self.termination_request_date = None
        # else:
        #     self.network.points_earning = False
        # self.network.save()
        cancelled_at = parsed_subscription.get("canceled_at")
        cancel_at = parsed_subscription.get("cancel_at", 0)
        ended_at = parsed_subscription.get("ended_at", 0)
        if parsed_subscription.get("status") == "canceled":
            self.cancelled = True
        if cancelled_at or ended_at:
            self.termination_request_date = datetime.fromtimestamp(cancelled_at)
            self.termination_date = datetime.fromtimestamp(cancel_at or ended_at)
        if (
            not (cancel_at and ended_at)
            and parsed_subscription.get("status") != "canceled"
        ):
            self.termination_date = None
            
        old_status = self.status
        self.save()  # Save self to update properties before checking new status
        
        # If the plan was previously on a Free Trial but no longer is, disable Lucy
        if old_status == "On Trial" and self.status != "On Trial":
            from networks.models import Member
            Member.objects.filter(network=self.network, is_lucy_enabled=True).update(is_lucy_enabled=False)

    def check_and_reactivate(self):
        if self.stripe_subscription_id:

            try:
                stripe.Subscription.modify(
                    self.stripe_subscription_id, cancel_at_period_end=False
                )
            except InvalidRequestError:
                subscription = self.get_subscription_summarized(update=True)
                if subscription and subscription.get('status') == 'canceled':
                    self.cancelled_stripe_subscription_id = self.stripe_subscription_id
                    self.stripe_subscription_id = None
                    self.save()
                    self.network.create_trial_subscription(subscription_template=self.subscription_template, force=True)

    def set_cancel_at_period_end(self):
        if self.stripe_subscription_id:
            try:
                stripe.Subscription.modify(
                    self.stripe_subscription_id, cancel_at_period_end=True
                )
            except InvalidRequestError:
                pass

    def delete_stripe_subscription(self):
        """Delete a stripe subscription."""
        if self.stripe_subscription_id:
            # response = stripe.Subscription.delete(self.stripe_subscription_id)
            response = stripe.Subscription.modify(
                self.stripe_subscription_id, cancel_at_period_end=True
            )
            data = self.get_subscription_summarized()
            self.cancelled_stripe_subscription_id = self.stripe_subscription_id
            self.stripe_subscription_id = None
            self.termination_request_date = datetime.fromtimestamp(
                response.get("canceled_at", 0)
            )
            self.termination_date = datetime.fromtimestamp(response.get("cancel_at", 0))
            self.cancelled = response.get("cancel_at_period_end", False)
            self.save()
            action_string = "Subscription: Cancelled"
            transaction_data = self.update_transaction(
                Transaction.Action.CANCELLED.value,
                response,
                self.subscription_template,
                stripe_charge_id="",
                seats=0,
                action_string=action_string,
                payment_method_id=None,
            )
            data.update({"transaction_id": transaction_data.get("transaction_id")})
            return data

    def get_subscription_summarized(
        self,
        update=False,
        subscription_id=None,
        payment_method_id=False,
        use_cached=False,
    ):
        parsed_subscription = None
        if use_cached:
            parsed_subscription = self.get_parsed_subscription()
        else:
            subscription = self.get_subscription_from_stripe(subscription_id)
            if subscription:
                parsed_subscription = self.get_plan_if_multiple(subscription)
                if update:
                    update_from_plan_from_stripe.delay(
                        self.uid, subscription, parsed_subscription
                    )
        if parsed_subscription:
            number_of_seats = parsed_subscription.get("quantity")
            trial_end = 0
            if parsed_subscription.get("trial_end", 0):
                trial_end = (
                    datetime.fromtimestamp(
                        parsed_subscription.get(
                            "trial_end", datetime.today().toordinal()
                        )
                    )
                    - datetime.now()
                ).days
            start_date = datetime.fromtimestamp(
                parsed_subscription.get("current_period_start")
            )
            renewable_date = datetime.fromtimestamp(
                parsed_subscription.get("current_period_end")
            )
            interval = parsed_subscription.get("interval")
            amount = parsed_subscription.get("amount")
            active = parsed_subscription.get("active")
            next_bill = datetime.fromtimestamp(
                parsed_subscription.get("billing_cycle_anchor", 0)
            )
            data = {
                "number_of_seats": number_of_seats,
                "trial_end": trial_end,
                "start_date": str(start_date or ""),
                "renewable_date": str(renewable_date or ""),
                "discount": 0,
                "interval": interval,
                "amount": amount,
                "active": active,
                "cancel_at_period_end": parsed_subscription.get("cancel_at_period_end"),
                "next_bill": str(next_bill or ""),
                "status": parsed_subscription.get("status"),
                "subscription_plan": self.subscription_template.summarized,
                "user_data": self.user.profile.parse_stripe_data(use_cached=use_cached),
            }
            total_amount = amount * number_of_seats
            if payment_method_id:
                if payment_method_id == True:
                    payment_method_id = None
                payment_method_data = self.user.profile.get_stripe_payment_method(
                    payment_method_id
                )
                data.update({"card": payment_method_data.get("card")})
            discount = parsed_subscription.get("discount")
            if discount:
                if isinstance(discount, dict):
                    discount = discount.get("coupon").get("percent_off")
                if isinstance(discount, int) or isinstance(discount, float):
                    data["discount"] = discount
                    total_amount = total_amount - total_amount * discount / 100
            try:
                data["invoice"] = self.get_invoice(
                    parsed_subscription, use_cached=use_cached
                )
            except:
                data["invoice"] = {}
            data["total_amount"] = total_amount
            return data

    def handle_add_on(self, add_ons=None):
        """
        Handles add-ons for a Stripe subscription.

        Args:
            add_ons (list[dict]): List of add-ons to update, each a dict with 'id' (product or price) and 'quantity'.

        Returns:
            tuple: (success (bool), errors (list of str))
        """
        if add_ons is None:
            add_ons = []

        errors = []
        success = False
        updated_add_ons = []

        try:
            current_plan = self.get_subscription_from_stripe()
            current_subscriptions = current_plan.get('items', {}).get('data', [])
        except Exception as e:
            logging.error("Failed to fetch current subscription from Stripe: %s", e)
            return False, ["Failed to retrieve subscription info"]

        # Prepare lists and dicts for existing subscription
        current_subscription_prices = [
            price_id
            for price_id_list in self.subscription_template.get_all_prices().values()
            for price_id in price_id_list
        ]
        current_subscription_plan = {}
        current_add_ons = {}
        renewal_frequency = None

        # Parse existing subscription items
        for item in current_subscriptions:
            price_id = item.get("price", {}).get("id")
            if price_id in current_subscription_prices:
                # Network plan
                current_subscription_plan = {
                    "id": item.get("id"),
                    "quantity": item.get("quantity") or self.number_of_seats
                }
                renewal_frequency = item.get('plan', {}).get("interval") or "monthly"
            else:
                # Add-on
                current_add_ons[price_id] = {
                    "id": item.get("id"),
                    "quantity": item.get("quantity")
                }

        if not renewal_frequency:
            errors.append("Unable to determine subscription renewal frequency.")
            return False, errors

        modified = False

        for add_on in add_ons:
            prod_or_price_id = add_on.get("id")
            add_on_quantity = add_on.get("quantity")

            if not prod_or_price_id or add_on_quantity is None:
                errors.append(f"Add-on id or quantity missing: {add_on}")
                continue

            # If stored as product_id, look up by product_id ({stripe_product_id=prod_or_price_id})
            add_on_template = SubscriptionTemplate.objects.filter(stripe_price_id=prod_or_price_id).first()
            if not add_on_template:
                # Or, fallback: try by price id if model stores price id
                add_on_template = SubscriptionTemplate.objects.filter(stripe_price_id=prod_or_price_id).first()

            if not add_on_template:
                errors.append(f"Invalid add-on {prod_or_price_id}")
                continue

            if renewal_frequency.lower().startswith('month'):
                price_id = add_on_template.get_monthly_price_id()
            else:
                price_id = add_on_template.get_yearly_price_id()

            # Find existing add-on subscription item ID, if present
            existing = current_add_ons.get(price_id)
            updated_add_ons.append({
                "price": price_id,
                "quantity": add_on_quantity,
                "name": add_on_template.name,
                "id": existing["id"] if existing else None  # <--- id is None for new add-on
            })

            # Detect modification (new add-on or quantity change)
            if not existing or existing.get("quantity") != add_on_quantity:
                modified = True

        # Detect removals: if user removed all add-ons, clear them.
        if not updated_add_ons and current_add_ons:
            modified = True

        response = None
        if modified and not errors:
            try:
                # Always include the subscription plan
                stripe_items = [current_subscription_plan] if current_subscription_plan else []
                # Prepare add-on items for Stripe: only include 'id' OR 'price', never id=None!
                for item in updated_add_ons:
                    if item.get("id"):  # Existing add-on, update by ID
                        stripe_item = {
                            "id": item["id"],
                            "quantity": item["quantity"]
                        }
                    else:  # New add-on, add by price/quantity
                        stripe_item = {
                            "price": item["price"],
                            "quantity": item["quantity"]
                        }
                    stripe_items.append(stripe_item)

                response = stripe.Subscription.modify(
                    self.stripe_subscription_id,
                    items=stripe_items,
                    proration_behavior="none",  # Or your preferred proration behavior
                )

                if response:
                    self.add_ons = updated_add_ons
                    self.save()
                    success = True
                    # Optionally update related objects
                    if updated_add_ons and hasattr(self, 'network'):
                        self.network.add_default_ai_configuration()
                        if not getattr(self.network, 'llm_collection', None):
                            self.network.create_llm_collection()
                        # self.number_of_lucy = updated_add_ons[0].get("quantity")
                        self.save()
                    logging.info("Stripe response: %s", response)
            except Exception as err:
                logging.error("Error modifying Stripe subscription: %s", err)
                errors.append(str(err))

        return success, errors

    @property
    def lucy_count(self):
        try:
            return self.add_ons[0].get("quantity")
        except:
            return 0

    def manage_plan(
        self,
        seats_count,
        subscription_template,
        subscription_period,
        payment_id=None,
        coupon_code=None,
    ):
        if self.is_appsumo:
            return ["Not supported for appsumo"]
        actions = []
        payment_id = payment_id or True
        response = None
        change_plan = False
        current_seats = self.get_current_seats()
        if subscription_template:
            change_plan = subscription_template != self.subscription_template
        change_interval = self.check_changed_interval(subscription_period)
        self.check_and_reactivate()
        # self.handle_trial()
        if subscription_template and change_plan:
            if subscription_period:
                response = Response(
                    self.change_subscription_plan(
                        subscription_template,
                        subscription_period,
                        payment_id,
                        seats_count,
                        coupon_code=coupon_code,
                    )
                )

                actions.append("Subscription Plan Updated")
        else:
            if change_interval:
                if (
                    subscription_period
                    and self.stripe_subscription_id
                    and not change_plan
                ):
                    if (
                        SubscriptionTemplate.RenewalFreequencies.from_slug(
                            subscription_period
                        )
                        == SubscriptionTemplate.RenewalFreequencies.YEARLY.value
                    ):
                        response = Response(
                            self.update_yearly(
                                payment_id,
                                seats_count=seats_count,
                                coupon_code=coupon_code,
                            )
                        )
                        if response.data.get("error"):
                            actions.append(
                                "Change Subscription Frequency Failed:"
                                + response.data.get("error")
                            )
                        else:
                            actions.append("Change Subscription Frequency to Yearly")

                    elif (
                        SubscriptionTemplate.RenewalFreequencies.from_slug(
                            subscription_period
                        )
                        == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
                    ):
                        response = Response(
                            self.downgrade_monthly(
                                payment_id,
                                seats_count=seats_count,
                                coupon_code=coupon_code,
                            )
                        )
                        if response.data.get("error"):
                            actions.append(
                                "Change Subscription Frequency Failed:"
                                + response.data.get("error")
                            )
                        else:
                            actions.append("Change Subscription Frequency to Monthly")
            elif seats_count and current_seats != seats_count:
                if seats_count > 0:
                    response = Response(
                        self.update_subscription(
                            seats_count, payment_id, coupon_code=coupon_code
                        )
                    )
                    actions.append("Seat Count Updated")
                else:
                    raise ErrorBadRequest(_("Total Seats must be higher than zero"))
            else:  # No change happens here. Just payment plan is updated
                actions.append("No change in plan")
                price_id = ""
                try:
                    if (
                        SubscriptionTemplate.RenewalFreequencies.from_slug(
                            subscription_period
                        )
                        == SubscriptionTemplate.RenewalFreequencies.YEARLY.value
                    ):
                        price_id = subscription_template.get_yearly_price_id()
                    elif (
                        SubscriptionTemplate.RenewalFreequencies.from_slug(
                            subscription_period
                        )
                        == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
                    ):
                        price_id = subscription_template.get_monthly_price_id()
                except:
                    pass

                action_string = "Updated payment method" if payment_id else "No change"
                data = self.update_transaction(
                    Transaction.Action.CHANGEINTERVAL.value,
                    self.get_subscription_from_stripe(),
                    subscription_template=self.subscription_template,
                    seats=0,
                    stripe_charge_id=price_id,
                    action_string=action_string,
                    payment_method_id=payment_id,
                )
                response_data = {"transaction_id": data.get("transaction_id")}
                response_data.update(self.get_subscription_summarized())
                response = Response(response_data)
        return actions, response

    def check_if_subscription_is_active(self):
        stripe.api_key = settings.STRIPE_SECRET_KEY
        if self.stripe_subscription_id:
            try:
                data = stripe.Subscription.retrieve(self.stripe_subscription_id)
                return data.get("status") not in ["canceled", "incomplete_expired"]
            except InvalidRequestError:
                return False
        return False

    @classmethod
    def create_appsumo_subscription(cls, network):
        if NetworkCurrentPlan.objects.filter(network=network).exists():
            return False
        coupon = CouponRedeem.objects.filter(user=network.admin).first()
        if not coupon:
            print("No coupon found.")
            return False
        if coupon.coupon.coupon_type != CouponCode.APPSUMO:
            return False
        if coupon.network_plan:
            print("No coupon found for this network.")
            return False
        else:
            plan = NetworkCurrentPlan.objects.create(
                network=network,
                user=network.admin,
                number_of_seats=coupon.seats,
                source=NetworkCurrentPlan.APPSUMO,
                renewal_frequency=SubscriptionTemplate.RenewalFreequencies.LIFETIME.value,
                subscription_template=SubscriptionTemplate.objects.filter(
                    name="Pro"
                ).first(),
            )
            # try:
            #
            #     plan.subscription_template = SubscriptionTemplate.objects.filter(name='Pro').first()
            #     plan.save()
            # except Exception as e:
            #     raise
            coupon.network_plan = plan
            coupon.save()
            return plan

    @classmethod
    def create_f2s6_subscription(cls, network):
        if NetworkCurrentPlan.objects.filter(network=network).exists():
            return False
        coupon = CouponRedeem.objects.filter(user=network.admin).first()
        if not coupon:
            print("No coupon found for this network.")
            return False
        if coupon.coupon.coupon_type != CouponCode.F6S:
            return False
        if coupon.network_plan:
            print("No coupon found for this network.")
            return False
        if (
            coupon.stripe_subscription_id
            and NetworkCurrentPlan.objects.filter(
                stripe_subscription_id=coupon.stripe_subscription_id
            ).exists()
        ):
            return False
        else:
            plan = NetworkCurrentPlan.objects.create(
                network=network,
                user=network.admin,
                number_of_seats=coupon.seats,
                source=coupon.coupon.coupon_type,
                renewal_frequency=coupon.coupon.renewal_freequency,
                subscription_template=coupon.subscription_template,
                stripe_subscription_id=coupon.stripe_subscription_id,
            )
            try:
                plan.get_subscription_from_stripe()
            except Exception as e:
                print(e)
            coupon.network_plan = plan
            coupon.save()
            return plan

    @classmethod
    def create_ces_subscription(cls, network):
        if NetworkCurrentPlan.objects.filter(network=network).exists():
            return False
        coupon = CouponRedeem.objects.filter(user=network.admin).first()
        if not coupon:
            print("No coupon found for this network.")
            return False
        if coupon.coupon.coupon_type != CouponCode.CES:
            return False
        if coupon.network_plan:
            print("No coupon found for this network.")
            return False
        if (
            coupon.stripe_subscription_id
            and NetworkCurrentPlan.objects.filter(
                stripe_subscription_id=coupon.stripe_subscription_id
            ).exists()
        ):
            return False
        else:
            plan = NetworkCurrentPlan.objects.create(
                network=network,
                user=network.admin,
                number_of_seats=coupon.seats,
                source=coupon.coupon.coupon_type,
                renewal_frequency=coupon.coupon.renewal_freequency,
                subscription_template=coupon.subscription_template,
                stripe_subscription_id=coupon.stripe_subscription_id,
            )
            try:
                plan.get_subscription_from_stripe()
            except Exception as e:
                print(e)
            coupon.network_plan = plan
            coupon.save()
            return plan

    @property
    def is_appsumo(self):
        return self.source == self.APPSUMO

    @property
    def is_manual_payment(self):
        return self.source == self.MANUAL_PAYMENT

    @property
    def is_free(self):
        if self.subscription_template:
            return self.subscription_template.name.lower() in ["free", "starter"]
        return (
            not self.stripe_subscription_id
            and self.renewal_frequency
            == SubscriptionTemplate.RenewalFreequencies.LIFETIME.value
        )

    @property
    def get_status(self):
        if self.is_manual_payment:
            if self.renewable_date >= datetime.today():
                return "active"
            return "past_due"

        elif self.is_appsumo:
            return "active"
        elif self.is_free:
            return "active"
        data = self.get_subscription_summarized(update=False, use_cached=True) or {}
        return data.get("status")

    def manual_payment(self, renewal_freequency, subscription_template, seats=1):
        self.number_of_seats = seats
        self.source = self.MANUAL_PAYMENT
        self.renewal_frequency = renewal_freequency
        self.subscription_template = subscription_template
        self.cancelled_stripe_subscription_id = self.stripe_subscription_id
        self.stripe_subscription_id = None
        self.subscription_cached = None
        self.termination_request_date = None
        # self.renewable_date = None
        self.termination_date = None
        self.cancelled = False
        self.save()
        total_amount = subscription_template.get_amount(renewal_freequency) or 0
        action_string = f"Manual payment {subscription_template} {renewal_freequency} for{seats} seats"
        now = datetime.now()
        if renewal_freequency == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value:
            renewable_date = date(day=now.day + 1, month=now.month + 1, year=now.year)
            interval = "Monthly"
        else:
            renewable_date = date(day=now.day + 1, month=now.month, year=now.year + 1)
            interval = "Yearly"
        self.renewable_date = renewable_date
        # self.renewable_date
        self.save()
        transaction_id = (
            f"PBINC-00{Transaction.objects.filter(network=self.network).count()+1}"
        )
        transaction = None
        self.delete_from_cache()
        try:
            transaction = Transaction.objects.create(
                stripe_charge_id="",
                stripe_subscription_id="",
                member=None,
                status=Transaction.MembershipStatus.Active.value,
                amount=total_amount * seats,
                currency=Currency.objects.filter(symbol__iexact="USD").first(),
                processed=now,
                number_of_seats=seats,
                user=self.user,
                state=Transaction.States.OK.value,
                subscription_template=self.subscription_template,
                network=self.network,
                start_date=now.today(),
                renewable_date=renewable_date,
                stripe_response_details="{}",
                action=Transaction.Action.MANUALPAYMENT.value,
                action_string=action_string,
            )
        except Exception as e:
            logger.exception(e)
        if transaction:
            transaction_id = f"PBINC-00{transaction.uid.clock_seq}"

        from payments.tasks import send_manual_payment_receipt

        send_manual_payment_receipt.delay(
            self.pk, interval, seats, total_amount * seats, transaction_id
        )
        return action_string

    def assign_services_to_network(self, clear=False):
        if not self.subscription_template:
            logger.warn("No subscription template.")
            return False
        if clear:
            log.warn("Clearing all services for network {self.Network}")
            self.network.service.clear()
        for service in self.subscription_template.enabled_services.all():
            self.network.service.add(service)
            logger.info(f"Adding service {service} to {self.network}")
        self.network.save()


def delete_from_cache(sender, instance, created, raw, **kwargs):
    """Delete model from cache."""
    logger.info(f"NetworkCurrentPlan {instance.pk} deleted from cache.")
    instance.delete_from_cache()
    cache.delete(f"{instance.network_id}-plan")


post_save.connect(delete_from_cache, sender=NetworkCurrentPlan)


@peerbie_celery.app.task
def update_from_plan_from_stripe(plan_id, subscription, parsed_subscription):
    current_plan = NetworkCurrentPlan.objects.get(uid=plan_id)
    current_plan.number_of_seats = parsed_subscription.get("quantity")
    if parsed_subscription.get("trial_end", 0):
        current_plan.trial_end = datetime.fromtimestamp(
            parsed_subscription.get("trial_end", 0)
        )
    current_plan.trial_end = datetime.fromtimestamp(
        parsed_subscription.get("trial_end", 0)
    )
    current_plan.start_date = datetime.fromtimestamp(
        parsed_subscription.get("current_period_start")
    )
    current_plan.renewable_date = datetime.fromtimestamp(
        parsed_subscription.get("current_period_end")
    )
    current_plan.subscription_created_date = datetime.fromtimestamp(
        parsed_subscription.get("created")
    )
    current_plan.renewal_frequency = parsed_subscription.get("interval")
    if parsed_subscription.get("canceled_at"):
        current_plan.termination_request_date = datetime.fromtimestamp(
            parsed_subscription.get("canceled_at", 0)
        )
        current_plan.termination_date = datetime.fromtimestamp(
            parsed_subscription.get("cancel_at", 0)
        )
        current_plan.cancelled = parsed_subscription.get("cancel_at_period_end", False)
    if parsed_subscription.get("ended_at"):
        current_plan.termination_date = datetime.fromtimestamp(
            parsed_subscription.get("ended_at", 0)
        )

    # if subscription.get('plan', {}).get('active'):
    #     current_plan.termination_request_date = None
    current_plan.save()


class PaymentMethodManager(models.Manager):
    "Provides some helpers for managing the payment methods subclasses"

    def credit_cards(self):
        "Filters down to only credit cards"
        cc_ct = ContentType.objects.get_for_model(CreditCard)
        return self.filter(concrete_subclass_type=cc_ct)

    def active(self):
        "Only show active payment methods"
        return self.filter(state=PaymentMethod.States.ACTIVE.value)


class ActivePaymentMethodManager(PaymentMethodManager):
    "Only work with active payment methods"

    def get_query_set(self):
        "Remove inactive PaymentMethods from the base queryset"
        qs = super(ActivePaymentMethodManager, self).get_query_set()
        return qs.filter(state=PaymentMethod.States.ACTIVE.value)


class PaymentMethod(models.Model):
    "Stores information about a payment method"

    class States(CustomEnum):
        ACTIVE = 0
        DELETED = 1

    objects = PaymentMethodManager()
    active_objects = ActivePaymentMethodManager()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    default = models.BooleanField(default=False)
    user = models.ForeignKey(
        User, related_name="payment_methods", db_index=True, on_delete=models.CASCADE
    )
    state = models.IntegerField(
        choices=States.as_user_friendly(), default=States.ACTIVE.value
    )

    # @property
    # def associated(self):
    #     "Return all other active payment methods for this user"
    #     qs = PaymentMethod.objects.filter(user=self.user).exclude(uid=self.uid)
    #     return qs.filter(state=self.States.ACTIVE)

    # @property
    # def simplified(self):
    #     return self.concrete.simplified

    # @property
    # def summarized(self):
    #     return self.concrete.summarized

    class Meta:
        ordering = ("-default", "-created")

    #
    # Utility methods
    #
    # def make_default(self):
    #     "Makes this the default payment method for this user"
    #     # Make 'default' false for all other payment methods for this user
    #     self.associated.update(default=False)

    #     # Make this the default payment method
    #     self.default = True
    #     self.save()

    # def delete(self):
    #     "Mark as deleted and delete from Stripe"
    #     self.state = PaymentMethod.States.DELETED
    #     self.save()

    #     # If this was the default payment method, select the next one
    #     if self.default and self.associated.count():
    #         self.associated[0].make_default()

    # def save(self, *args, **kwargs):
    #     super(PaymentMethod, self).save(*args, **kwargs)


class BaseManager(models.Manager):
    def manager_only_method(self):
        return


class RewardAccountQuerySet(QuerySet):
    """Provides simple extra functionality"""

    def sum_amounts(self):
        "Returns the total of all credits `total_spent` field"
        result = self.aggregate(total=models.Sum("amount"))
        total = result.get("total", None)
        return total if total is not None else 0


class RewardAccount(models.Model):
    "A payment going out for an object that has Credit attached"

    class Meta:
        verbose_name = "Reward Account"
        verbose_name_plural = "Reward Accounts"

    objects = BaseManager.from_queryset(RewardAccountQuerySet)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(default=datetime.utcnow)
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    # Link directly to the merchant to facilitate grouping
    account = models.ForeignKey(
        Account, related_name="account_receivables", on_delete=models.CASCADE
    )
    account_receivable = models.ForeignKey(
        "AccountReceivable",
        related_name="account_receivables",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    # def __str__(self):
    #     return "$%.2f %s" % (self.amount, self.account)

    # def total_no_credit_based_transactions(self):
    #     return Reward.objects.filter(point_purchase_payment=self).values('purchase').distinct().count()

    # def save(self, *args, **kwargs):
    #     if not self.uid:
    #         self.uid = uuid.uuid4()
    #     super(RewardAccount, self).save(*args, **kwargs)


class AccountReceivable(models.Model):
    "Groups a bunch of VoucherPayment objects into a single transaction"

    class Meta:
        verbose_name = "Account Receivable"
        verbose_name_plural = "Account Receivables"

    class States(CustomEnum):
        UNSENT = 0
        SENT = 1
        CONFIRMED = 2

    class PaymentType(CustomEnum):
        VOUCHER_PAYMENT = 1
        CREDIT_REIMBURSEMENT = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(default=datetime.utcnow)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    account = models.ForeignKey(
        Account, related_name="account_receivable", on_delete=models.CASCADE
    )

    # Metadata
    state = models.IntegerField(
        choices=States.as_user_friendly(), default=States.UNSENT.value
    )
    check_number = models.CharField(max_length=100, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)

    # OneToSocial's fee
    fee_applied = models.DecimalField(max_digits=3, decimal_places=2, default=0)

    payment_type = models.PositiveSmallIntegerField(
        choices=PaymentType.as_user_friendly(), null=True, blank=True
    )

    # def set_total_and_apply_fee(self, total, fee=DEFAULT_FEE):
    #     "Sets the total value and applies fee"
    #     self.amount = total - (total * Decimal(fee))
    #     self.fee_applied = fee

    # def get_timeframe(self, payments):
    #     """Return time interval: credit used for redumption"""

    #     time_frame = ""
    #     if len(payments) > 1:
    #         date_from = payments[len(payments) - 1].created - timedelta(days=reward_account_interval)
    #         date_to = payments[0].created
    #     else:
    #         date_from = payments[0].created - timedelta(days=reward_account_interval)
    #         date_to = payments[0].created

    #     if date_from.month == date_to.month:
    #         time_frame += '%s-%s %s' % (date_from.day, date_to.day, date_from.strftime('%B %Y'))
    #     else:
    #         if date_from.year == date_to.year:
    #             time_frame += '%s %s-%s %s %s' % (date_from.day, date_from.strftime('%B'),
    #                                               date_to.day, date_to.strftime('%B'), date_to.strftime('%Y'))
    #         else:
    #             time_frame += '%s-%s' % (date_from.strftime('%d, %B %Y'), date_to.strftime('%d, %B %Y'))

    #     return time_frame

    # @property
    # def message_body(self):
    #     if self.payment_type == AccountReceivable.PaymentType.VOUCHER_PAYMENT:
    #         return 'Your check ($%.2f) is mailed to you for your "Buy Now" deals' % self.amount
    #     else:
    #         return 'Your check ($%.2f) is mailed to you for credit reimbursements' % self.amount

    # def create_inappnotifications(self):
    #     pass

    def __str__(self):
        return "$%.2f %s" % (self.amount, self.merchant.name)

    # def save(self, *args, **kwargs):
    #     if not self.uid:
    #         self.uid = uuid.uuid4()
    #     super(AccountReceivable, self).save(*args, **kwargs)

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(
    #         content_type=ContentType.objects.get_for_model(self), content_uid=self.pk).delete()
    #     super(AccountReceivable, self).delete(*args, **kwargs)


class ActiveCreditCardManager(models.Manager):
    "Only work with active payment methods"

    def get_query_set(self):
        "Remove inactive PaymentMethods from the base queryset"
        qs = super(ActiveCreditCardManager, self).get_query_set()
        return qs.filter(state=PaymentMethod.States.ACTIVE.value)


class CreditCard(PaymentMethod):
    """
    Stores the information for a credit card, and a link to it's Authorize.NET
    profile.
    """

    MONTHS = [(x, str(x)) for x in range(1, 12 + 1)]

    class Types(CustomEnum):
        VISA = "visa"
        MASTERCARD = "mastercard"
        AMERICAN_EXPRESS = "american-express"

    cardholder_name = models.CharField(max_length=100)
    number = models.CharField(max_length=4)
    type = models.CharField(max_length=20)
    expiration_month = models.PositiveSmallIntegerField(choices=MONTHS)
    expiration_year = models.PositiveIntegerField()
    postcode = models.CharField(max_length=20)
    stripe_customer_id = models.CharField(
        max_length=40, blank=True, null=True, default=""
    )

    # class Meta(PaymentMethod.Meta):
    #     pass

    #
    # Pseudo fields
    #
    _verification = None
    _full_number = None

    @property
    def verification(self):
        return self._verification

    @verification.setter
    def verification(self, value):
        self._verification = value

    @property
    def full_number(self):
        return self._full_number

    @full_number.setter
    def full_number(self, value):
        self._full_number = value
        self.number = self._full_number[-4:]

    # @property
    # def update_card(self):
    #     from processors import stripe
    #     stripe.update_card(self)

    #
    #
    # def delete(self):
    #     "Mark as deleted and delete from Stripe"
    #     from processors import stripe
    #     if self.stripe_customer_id:
    #         stripe.remove_card(self)
    #     super(CreditCard, self).delete()

    # def save(self, *args, **kwargs):
    #     if not self.uid:
    #         self.uid = uuid.uuid4()
    #     super(CreditCard, self).save(*args, **kwargs)
    #
    # Display and serialization
    #

    # @property
    # def simplified(self):
    #     summary = self.summarized
    #     summary.update({
    #         'cardHolderName': self.cardholder_name,
    #         'postcode': self.postcode
    #     })
    #     return summary

    # @property
    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'user': Profile.objects.get(user=self.user).summarized,
    #         'default': self.default,
    #         'type': 'credit_card',
    #         'number': self.number,
    #         'cardType': self.type,
    #         'expirationMonth': self.expiration_month,
    #         'expirationYear': self.expiration_year,
    #     }

    # def __str__(self):
    #     return "*%s" % self.number


#
# Signal handlers
#


# def make_default(sender, instance, created, raw, **kwargs):
#     "If this is the first payment method, mark as default"
#     logger = logging.getLogger('payments.paymentmethods.signals')
#     # Only execute the following if this is a new object and there are no
#     # other defaults
#     if not raw:
#         if (created and not instance.default) and (not instance.associated.count()):
#             logger.debug("Setting card %s as default for user %s", str(instance),
#                          instance.user.username)
#             instance.make_default()

# # FIXME: remember to add a signal handler for each PaymentMethod subclass!!!
# models.signals.post_save.connect(make_default, sender=CreditCard,
#                                  dispatch_uid='generic.models.credit_card_make_default')


# @receiver(models.signals.pre_save, sender=CreditCard, dispatch_uid='payments.models.add_to_stripe')
# def add_to_stripe(sender, instance, raw, using, **kwargs):
#     """
#     Add the credit card as a "Customer" on Stripe
#     """
#     from processors import stripe

#     # Only try to add on Stripe if not coming from a fixture
#     if instance.full_number and not (instance.uid or raw):
#         stripe.add_card(instance)


# @receiver(models.signals.pre_delete, sender=CreditCard, dispatch_uid='payments.models.remove_from_stripe')
# def remove_from_stripe(sender, instance, using, **kwargs):
#     """
#     Add the credit card as a "Customer" on Stripe
#     """
#     from processors import stripe

#     # Delete this card from stripe
#     if instance.stripe_customer_id:
#         stripe.remove_card(instance)


# class UserSubscriptionPlan(models.Model):
#     """Users current plan details."""
#
#     uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
#     created = models.DateTimeField(default=datetime.utcnow)
#     network = models.ForeignKey(
#         "networks.Network",
#         related_name="member_current_plan",
#         null=True,
#         blank=True,
#         on_delete=models.CASCADE,
#     )
#     user = models.ForeignKey(User, on_delete=models.CASCADE)
#     subscription_template = models.ForeignKey(
#         "network_settings.SubscriptionTemplate",
#         null=True,
#         blank=True,
#         related_name="user_subscription",
#         on_delete=models.CASCADE,
#     )
#     start_date = models.DateTimeField(null=True, blank=True, verbose_name="Start Date")
#     renewable_date = models.DateTimeField(
#         null=True, blank=True, verbose_name="Renew Date"
#     )
#     termination_request_date = models.DateTimeField(null=True, blank=True)
#     termination_date = models.DateTimeField(null=True, blank=True)
#     cancelled = models.BooleanField(default=False)
#     transactions = models.ManyToManyField(
#         Transaction, related_name="user_subscription", blank=True
#     )
#     stripe_subscription_id = models.CharField(max_length=240, null=True, blank=True)
#     trial_end = models.DateTimeField(null=True, blank=True, verbose_name="Trial End")
#     cancelled_stripe_subscription_id = models.CharField(
#         max_length=240, null=True, blank=True
#     )
#     subscription_created_date = models.DateTimeField(
#         null=True, blank=True, verbose_name="Subscription Created"
#     )
#
#     @property
#     def status(self):
#         today = datetime.now()
#         if not self.termination_date:
#             return "Paid"
#         if self.trial_end and self.trial_end > today:
#             return "On Trial"
#
#         if self.termination_date:
#             if self.termination_date < today:
#                 "Cancelled"
#
#         return "Expired"
#
#     def get_current_seats(self):
#         return 1
#
#     @staticmethod
#     def get_plan_if_multiple(subscription):
#         plan = {
#             "billing_cycle_anchor": subscription.get("billing_cycle_anchor", 0),
#             "current_period_start": subscription.get("current_period_start", 0),
#             "current_period_end": subscription.get("current_period_end", 0),
#             "created": subscription.get("created", 0),
#             "ended_at": subscription.get("ended_at", 0),
#             "start_date": subscription.get("start_date", 0),
#             "latest_invoice": subscription.get("latest_invoice"),
#             "quantity": subscription.get("quantity"),
#             "trial_end": subscription.get("trial_end", 0),
#             "trial_start": subscription.get("trial_start", 0),
#             "status": subscription.get("status"),
#         }
#
#         if subscription.get("canceled_at"):
#             plan.update(
#                 {
#                     "canceled_at": subscription.get("canceled_at", 0),
#                     "cancel_at": subscription.get("cancel_at", 0),
#                     "cancel_at_period_end": subscription.get(
#                         "cancel_at_period_end", False
#                     ),
#                 }
#             )
#         if subscription.get("items"):
#             for item in subscription.get("items"):
#                 plan_amount = plan.get("price", {}).get("unit_amount", 0)
#                 if plan_amount < item.get("price", {}).get("unit_amount", 0):
#                     plan.update(
#                         {
#                             "price": item.get("price", {}),
#                             "active": item.get("plan", {}).get("active"),
#                             "currency": item.get("plan", {}).get("currency"),
#                             "interval": item.get("plan", {}).get("interval"),
#                             "quantity": item.get("quantity"),
#                             "amount": item.get("plan", {}).get("amount"),
#                         }
#                     )
#         elif subscription.get("plan"):
#             plan.update(
#                 {
#                     "active": subscription.get("plan", {}).get("active"),
#                     "interval": subscription.get("plan", {}).get("interval"),
#                     # 'interval': subscription.get('plan', {}).get('interval'),
#                     "amount": subscription.get("plan", {}).get("amount"),
#                     "currency": subscription.get("plan", {}).get("currency"),
#                 }
#             )
#         return plan
#
#     def get_subscription(self, subscription_id=None):
#         if self.stripe_subscription_id or subscription_id:
#             stripe.api_key = settings.STRIPE_SECRET_KEY
#             subscription = stripe.Subscription.retrieve(
#                 self.stripe_subscription_id or subscription_id
#             )
#             self.update_from_stripe(self.get_plan_if_multiple(subscription))
#             return subscription
#
#     def extend_trial(self, trial_expiry_date):
#         stripe.Subscription.modify(
#             self.stripe_subscription_id, trial_end=trial_expiry_date
#         )
#         action_string = "Extend: Trial"
#         data = self.update_transaction(
#             Transaction.Action.EXTENDTRIAL.value,
#             self.get_subscription(),
#             subscription_template=self.subscription_template,
#             stripe_charge_id=None,
#             seats=0,
#             action_string=action_string,
#             payment_method_id=None,
#         )
#         return data
#
#     def get_stripe_subscription_item_id(self):
#         subscription = self.get_subscription()
#         if subscription:
#             return subscription.get("items").data[0].id
#
#     def update_yearly(self, payment_id):
#         subscription_template = self.subscription_template
#         subscription = self.get_subscription()
#         parsed_subscription = self.get_plan_if_multiple(subscription)
#         if not parsed_subscription.get("interval") == "year":
#             price_id = subscription_template.get_yearly_price_id()
#             seats = self.get_current_seats()
#             subscription = stripe.SubscriptionItem.modify(
#                 self.get_stripe_subscription_item_id(), price=price_id, quantity=seats
#             )
#             coupon_id = self.subscription_template.get_coupon(
#                 SubscriptionTemplate.RenewalFreequencies.to_slug(
#                     SubscriptionTemplate.RenewalFreequencies.YEARLY.value
#                 )
#             )
#             stripe.Subscription.modify(self.stripe_subscription_id, coupon=coupon_id)
#             action_string = "Interval: Annual"
#             data = self.update_transaction(
#                 Transaction.Action.CHANGEINTERVAL.value,
#                 self.get_subscription(),
#                 subscription_template=self.subscription_template,
#                 stripe_charge_id=price_id,
#                 seats=0,
#                 action_string=action_string,
#                 payment_method_id=payment_id,
#             )
#             response = {"transaction_id": data.get("transaction_id")}
#             response.update(self.get_subscription_summarized())
#             return response
#         return {"error": "Already on annual plan"}
#
#     def downgrade_monthly(self, payment_id):
#         subscription_template = self.subscription_template
#         subscription = self.get_subscription()
#         parsed_subscription = self.get_plan_if_multiple(subscription)
#         if not parsed_subscription.get("interval") == "month":
#             price_id = subscription_template.get_monthly_price_id()
#             seats = self.get_current_seats()
#             subscription = stripe.SubscriptionItem.modify(
#                 self.get_stripe_subscription_item_id(), price=price_id, quantity=seats
#             )
#             stripe.Subscription.delete_discount(self.stripe_subscription_id)
#             action_string = "Interval: Monthly"
#             data = self.update_transaction(
#                 Transaction.Action.CHANGEINTERVAL.value,
#                 self.get_subscription(),
#                 subscription_template=self.subscription_template,
#                 seats=0,
#                 stripe_charge_id=price_id,
#                 action_string=action_string,
#                 payment_method_id=payment_id,
#             )
#             response = {"transaction_id": data.get("transaction_id")}
#             response.update(self.get_subscription_summarized())
#             return response
#         return {"error": "Already on monthly plan"}
#
#
#
#     def change_subscription_plan(
#         self, subscription_template, subscription_period, payment_id, seats=None
#     ):
#         self.subscription_template = subscription_template
#         price_id = subscription_template.get_price_id(subscription_period)
#         trial_end = datetime.now() + timedelta(days=subscription_template.trial_period)
#         if (self.trial_end - datetime.now()) > timedelta(
#             days=subscription_template.trial_period
#         ):
#             trial_end = datetime.today() + timedelta(
#                 days=subscription_template.trial_period
#             )
#         if not seats:
#             seats = self.get_current_seats()
#         if subscription_template.fee_type == SubscriptionTemplate.FeeTypes.FIXED.value:
#             seats = 1
#
#         stripe.SubscriptionItem.modify(
#             self.get_stripe_subscription_item_id(), price=price_id, quantity=seats
#         )
#         if subscription_template.get_coupon(subscription_period):
#             stripe.Subscription.modify(
#                 self.stripe_subscription_id,
#                 coupon=subscription_template.get_coupon(subscription_period),
#             )
#         else:
#             try:
#                 stripe.Subscription.delete_discount(self.stripe_subscription_id)
#             except InvalidRequestError:
#                 pass
#
#         if trial_end < datetime.now():
#             trial_end = datetime.now() + timedelta(minutes=1)
#         stripe.Subscription.modify(self.stripe_subscription_id, trial_end=trial_end)
#         self.save()
#         action_string = "Plan: {0}".format(subscription_template.name)
#         data = self.update_transaction(
#             Transaction.Action.CHANGEPLAN.value,
#             self.get_subscription(),
#             subscription_template,
#             stripe_charge_id=price_id,
#             seats=0,
#             action_string=action_string,
#             payment_method_id=payment_id,
#         )
#         response = {"transaction_id": data.get("transaction_id")}
#         response.update(self.get_subscription_summarized())
#         return response
#
#     def update_transaction(
#         self,
#         action,
#         subscription,
#         subscription_template,
#         stripe_charge_id=None,
#         seats=None,
#         action_string="",
#         payment_method_id=None,
#     ):
#         # Create a transaction
#         stripe_subscription_id = subscription.get("id")
#         status = Transaction.MembershipStatus.Pending.value
#         state = Transaction.States.PROCESSING.value
#         total_amount = 0
#         parsed_subscription = self.get_plan_if_multiple(subscription)
#         self.update_from_stripe(parsed_subscription)
#         currency = None
#         if parsed_subscription:
#             if parsed_subscription.get("active"):
#                 status = Transaction.MembershipStatus.Active.value
#                 state = Transaction.States.OK.value
#                 self.number_of_seats = parsed_subscription.get("quantity")
#                 if parsed_subscription.get("trial_end", 0):
#                     self.trial_end = datetime.fromtimestamp(
#                         parsed_subscription.get("trial_end", 0)
#                     )
#                 self.start_date = datetime.fromtimestamp(
#                     parsed_subscription.get("current_period_start")
#                 )
#                 self.renewable_date = datetime.fromtimestamp(
#                     parsed_subscription.get("current_period_end")
#                 )
#                 self.save()
#             total_amount = parsed_subscription.get("amount", 0)
#             currency = parsed_subscription.get("currency")
#         start_date = parsed_subscription.get("current_period_start")
#         renewable_date = parsed_subscription.get("current_period_end")
#         # quantity = subscription.get('quantity')
#         from networks.models import Member
#
#         transaction_data = self.get_subscription_summarized(
#             payment_method_id=payment_method_id
#         )
#         member = Member.objects.filter(user=self.user, network=self.network).first()
#         transaction = Transaction.objects.create(
#             stripe_charge_id=stripe_charge_id,
#             stripe_subscription_id=stripe_subscription_id,
#             member=member,
#             status=status,
#             amount=total_amount * seats,
#             currency=Currency.objects.filter(symbol__iexact=currency).first(),
#             processed=datetime.now(),
#             number_of_seats=seats,
#             user=member.user,
#             state=state,
#             subscription_template=self.subscription_template,
#             network=member.network,
#             start_date=datetime.fromtimestamp(start_date),
#             renewable_date=datetime.fromtimestamp(renewable_date),
#             stripe_response_details=json.dumps(transaction_data),
#             action=action,
#             action_string=action_string,
#         )
#         if subscription_template:
#             self.subscription_template = subscription_template
#             transaction.subscription_template = subscription_template
#             transaction.save()
#         self.transactions.add(transaction)
#         self.save()
#         return {
#             "subscription": subscription,
#             "start_date": datetime.fromtimestamp(start_date),
#             "amount": total_amount * self.number_of_seats,
#             "transaction_id": transaction.uid,
#             "seats": self.number_of_seats,
#             "trial_end": (
#                 datetime.fromtimestamp(
#                     parsed_subscription.get("trial_end", datetime.today().toordinal())
#                 )
#                 - datetime.now()
#             ).days,
#             "trial_start": datetime.fromtimestamp(
#                 parsed_subscription.get("trial_start", 0)
#             ),
#         }
#
#     def get_invoice(self):
#         subscription = self.get_subscription()
#         if subscription:
#             invoice_id = subscription.get("latest_invoice")
#             try:
#                 invoice = stripe.Invoice.retrieve(invoice_id)
#                 return {
#                     "invoice_url": invoice.get("hosted_invoice_url"),
#                     "invoice_pdf": invoice.get("invoice_pdf"),
#                 }
#             except:
#                 return {}
#
#     def update_from_stripe(self, parsed_subscription):
#         self.number_of_seats = parsed_subscription.get("quantity")
#         if parsed_subscription.get("trial_end", 0):
#             self.trial_end = datetime.fromtimestamp(
#                 parsed_subscription.get("trial_end", 0)
#             )
#         self.start_date = datetime.fromtimestamp(
#             parsed_subscription.get("current_period_start")
#         )
#         self.subscription_created_date = datetime.fromtimestamp(
#             parsed_subscription.get("created")
#         )
#         self.renewable_date = datetime.fromtimestamp(
#             parsed_subscription.get("current_period_end")
#         )
#         if parsed_subscription.get("active"):
#             self.termination_request_date = None
#
#         if parsed_subscription.get("canceled_at"):
#             self.termination_request_date = datetime.fromtimestamp(
#                 parsed_subscription.get("canceled_at", 0)
#             )
#             self.termination_date = datetime.fromtimestamp(
#                 parsed_subscription.get("cancel_at", 0)
#             )
#             self.cancelled = parsed_subscription.get("cancel_at_period_end", False)
#         self.save()
#
#     def is_cancelled(self):
#         subscription = self.get_subscription(self.stripe_subscription_id)
#         if
#
#     def check_and_reactivate(self):
#         if self.stripe_subscription_id:
#             stripe.Subscription.modify(
#                 self.stripe_subscription_id, cancel_at_period_end=False
#             )
#
#     def delete_stripe_subscription(self):
#         """Delete a stripe subscription."""
#         if self.stripe_subscription_id:
#             # response = stripe.Subscription.delete(self.stripe_subscription_id)
#             response = stripe.Subscription.modify(
#                 self.stripe_subscription_id, cancel_at_period_end=True
#             )
#             data = self.get_subscription_summarized()
#             self.cancelled_stripe_subscription_id = self.stripe_subscription_id
#             self.stripe_subscription_id = None
#             self.termination_request_date = datetime.fromtimestamp(
#                 response.get("canceled_at", 0)
#             )
#             self.termination_date = datetime.fromtimestamp(response.get("cancel_at", 0))
#             self.cancelled = response.get("cancel_at_period_end", False)
#             self.save()
#             action_string = "Subscription: Cancelled"
#             transaction_data = self.update_transaction(
#                 Transaction.Action.CANCELLED.value,
#                 response,
#                 self.subscription_template,
#                 stripe_charge_id="",
#                 seats=0,
#                 action_string=action_string,
#                 payment_method_id=None,
#             )
#             data.update({"transaction_id": transaction_data.get("transaction_id")})
#             return data
#
#     def get_subscription_summarized(
#         self, update=False, subscription_id=None, payment_method_id=False
#     ):
#         subscription = self.get_subscription(subscription_id)
#         if subscription:
#             parsed_subscription = self.get_plan_if_multiple(subscription)
#             if update:
#                 update_from_plan_from_stripe.delay(
#                     self.uid, subscription, parsed_subscription
#                 )
#             number_of_seats = parsed_subscription.get("quantity")
#             trial_end = (
#                 datetime.fromtimestamp(
#                     parsed_subscription.get("trial_end", datetime.today().toordinal())
#                 )
#                 - datetime.now()
#             ).days
#             start_date = datetime.fromtimestamp(
#                 parsed_subscription.get("current_period_start")
#             )
#             renewable_date = datetime.fromtimestamp(
#                 parsed_subscription.get("current_period_end")
#             )
#             interval = parsed_subscription.get("interval")
#             amount = parsed_subscription.get("amount")
#             active = parsed_subscription.get("active")
#             next_bill = datetime.fromtimestamp(
#                 parsed_subscription.get("billing_cycle_anchor", 0)
#             )
#             data = {
#                 "number_of_seats": number_of_seats,
#                 "trial_end": trial_end,
#                 "start_date": str(start_date or ""),
#                 "renewable_date": str(renewable_date or ""),
#                 "discount": 0,
#                 "interval": interval,
#                 "amount": amount,
#                 "active": active,
#                 "next_bill": str(next_bill or ""),
#                 "status": parsed_subscription.get("status"),
#                 "subscription_plan": self.subscription_template.summarized,
#                 "user_data": self.user.profile.parse_stripe_data(),
#             }
#             total_amount = amount * number_of_seats
#             if payment_method_id:
#                 if payment_method_id == True:
#                     payment_method_id = None
#                 payment_method_data = self.user.profile.get_stripe_payment_method(
#                     payment_method_id
#                 )
#                 data.update({"card": payment_method_data.get("card")})
#             if subscription.get("discount"):
#                 discount = subscription.get("discount").get("coupon").get("percent_off")
#                 data["discount"] = discount
#                 total_amount = total_amount - total_amount * discount / 100
#             data["invoice"] = self.get_invoice()
#             data["total_amount"] = total_amount
#             return data
#
#     def manage_plan(self, subscription_template, subscription_period, payment_id=None):
#         actions = []
#         payment_id = payment_id or True
#         response = None
#         change_plan = subscription_template != self.subscription_template
#         self.check_and_reactivate()
#         if subscription_template and change_plan:
#             if subscription_period:
#                 response = Response(
#                     self.change_subscription_plan(
#                         subscription_template, subscription_period, payment_id
#                     )
#                 )
#
#                 actions.append("Subscription Plan Updated")
#         else:
#             # if seats_count and seats_count != 0:
#             #     if self.number_of_seats + seats_count > 0:
#             #
#             #         response = Response(self.update_subscription(seats_count, payment_id))
#             #         actions.append('Seat Count Updated')
#             #     else:
#             #         raise ErrorBadRequest(_('Total Seats must be higher than zero'))
#             if subscription_period and self.stripe_subscription_id and not change_plan:
#                 if (
#                     SubscriptionTemplate.RenewalFreequencies.from_slug(
#                         subscription_period
#                     )
#                     == SubscriptionTemplate.RenewalFreequencies.YEARLY.value
#                 ):
#                     response = Response(self.update_yearly(payment_id))
#                     if response.data.get("error"):
#                         actions.append(
#                             "Change Subscription Frequency Failed:"
#                             + response.data.get("error")
#                         )
#                     else:
#                         actions.append("Change Subscription Frequency to Yearly")
#
#                 elif (
#                     SubscriptionTemplate.RenewalFreequencies.from_slug(
#                         subscription_period
#                     )
#                     == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
#                 ):
#                     response = Response(self.downgrade_monthly(payment_id))
#                     if response.data.get("error"):
#                         actions.append(
#                             "Change Subscription Frequency Failed:"
#                             + response.data.get("error")
#                         )
#                     else:
#                         actions.append("Change Subscription Frequency to Monthly")
#         return actions, response


class CouponCode(models.Model):

    STRIPE = "stripe"
    APPSUMO = "appsumo"
    F6S = "f6s"
    CES = "ces"
    OTHER = "other"
    DISCOUNT = "discount"
    PACKAGE = "package"
    PAID = "paid"
    COUPON_TYPE_CHOICES = (
        (STRIPE, STRIPE),
        (APPSUMO, APPSUMO),
        (F6S, F6S),
        (CES, CES),
        (OTHER, OTHER),
    )
    COUPON_CATEGORY_CHOICES = ((DISCOUNT, DISCOUNT), (PACKAGE, PACKAGE))
    created = models.DateTimeField(default=datetime.utcnow)
    name = models.CharField(max_length=128, null=True)
    code = models.CharField(max_length=128, unique=True)
    network = models.ForeignKey(
        "networks.Network",
        related_name="coupon_codes",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    network_type = models.IntegerField(
        default=0,
        choices=[
            (settings.CONFIGURATIONS[i]["value"], i.title())
            for i in settings.CONFIGURATIONS.keys()
        ],
        verbose_name="Network Types",
    )
    country = models.ForeignKey(
        "geo.Country",
        related_name="country_coupons",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    expiry = models.DateTimeField(null=True, blank=True)
    stripe_coupon_code = models.CharField(max_length=240)
    active = models.BooleanField(default=True)
    is_global = models.BooleanField(default=False)
    coupon_type = models.CharField(
        choices=COUPON_TYPE_CHOICES, default=STRIPE, max_length=20
    )
    coupon_category = models.CharField(
        choices=COUPON_CATEGORY_CHOICES, default=DISCOUNT, max_length=20
    )
    subscription_template = models.ForeignKey(
        "network_settings.SubscriptionTemplate",
        related_name="coupon_package",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    seats = models.IntegerField(default=0)
    renewal_freequency = models.IntegerField(
        blank=True,
        null=True,
        choices=SubscriptionTemplate.RenewalFreequencies.as_user_friendly(),
    )
    payment_required = models.BooleanField(default=False)

    def get_percent_discount(self):
        stripe.api_key = settings.STRIPE_SECRET_KEY
        try:
            response = stripe.Coupon.retrieve(self.stripe_coupon_code)
            return response.get("percent_off")
        except:
            return 0

    def is_valid(self, network):
        if self.active:
            if not self.is_global:
                if network.network_type != self.network_type:
                    return False
                if self.country and network.country != self.country:
                    return False
                if self.network and self.network != network:
                    return False
                if self.expiry:
                    return self.expiry > datetime.now()
            return True
        return False

    def activate(self, user, payment_method_id=None):
        if self.active:
            if self.coupon_type in [self.F6S, self.CES]:
                if payment_method_id:
                    success, response = CouponRedeem.purchase_subscription(
                        user, self, payment_method_id
                    )
                    return success, response
            elif self.coupon_type == self.APPSUMO:
                self.active = False
                self.save()
                redeem = CouponRedeem.objects.create(
                    user=user,
                    coupon=self,
                    seats=10,
                    renewal_freequency=SubscriptionTemplate.RenewalFreequencies.LIFETIME.value,
                )
                return True, redeem

    def get_product_id(self):
        if self.payment_required and self.coupon_category == self.PACKAGE:
            if self.subscription_template and self.renewal_freequency in [
                SubscriptionTemplate.RenewalFreequencies.MONTHLY.value,
                SubscriptionTemplate.RenewalFreequencies.YEARLY.value,
            ]:
                if (
                    self.renewal_freequency
                    == SubscriptionTemplate.RenewalFreequencies.YEARLY.value
                ):
                    return self.subscription_template.get_yearly_price_id()
                elif (
                    self.renewal_freequency
                    == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
                ):
                    return self.subscription_template.get_monthly_price_id()

    def calculate_price(self):
        if self.payment_required and self.coupon_category == self.PACKAGE:
            if self.subscription_template and self.renewal_freequency in [
                SubscriptionTemplate.RenewalFreequencies.MONTHLY.value,
                SubscriptionTemplate.RenewalFreequencies.YEARLY.value,
            ]:
                amount = 0
                if (
                    self.renewal_freequency
                    == SubscriptionTemplate.RenewalFreequencies.YEARLY.value
                ):
                    amount = self.subscription_template.get_yearly_price_amount()
                elif (
                    self.renewal_freequency
                    == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
                ):
                    amount = self.subscription_template.get_monthly_price_amount()
                total_amount = amount * self.seats or 1
                return (
                    total_amount
                    - ((total_amount * self.get_percent_discount()) or 0) / 100
                )
            return 0

    def get_discount_code(self):
        if self.coupon_type == self.STRIPE or self.payment_required:
            return self.stripe_coupon_code

    @staticmethod
    def get_stripe_coupons():
        stripe.api_key = settings.STRIPE_SECRET_KEY
        response = stripe.Coupon.list()
        return [
            (coupon.get("id"), f"{coupon.get('percent_off')}% OFF")
            for coupon in response.get("data", [])
        ]

    @staticmethod
    def generate_coupon_code():
        return "".join(
            random.SystemRandom().choice(string.ascii_uppercase + string.digits)
            for _ in range(15)
        )

    def get_interval_string(self):
        try:
            return SubscriptionTemplate.RenewalFreequencies.YEARLY.to_slug(
                self.renewal_freequency
            )
        except KeyError:
            return None

    def __str__(self):
        return self.code


class CouponRedeem(models.Model):
    created = models.DateTimeField(default=datetime.utcnow)
    coupon = models.ForeignKey(CouponCode, on_delete=models.SET_NULL, null=True)
    subscription_template = models.ForeignKey(
        "network_settings.SubscriptionTemplate",
        related_name="coupon_redeemed",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    seats = models.IntegerField(default=1)
    renewal_freequency = models.IntegerField(
        default=0,
        blank=True,
        null=True,
        choices=SubscriptionTemplate.RenewalFreequencies.as_user_friendly(),
    )
    stripe_subscription_id = models.CharField(max_length=240, blank=True, null=True)
    network_plan = models.ForeignKey(
        NetworkCurrentPlan,
        related_name="coupon_redeemed",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="coupon_redeemed",
    )

    @staticmethod
    def purchase_subscription(user: User, coupon: CouponCode, payment_method_id: str):
        customer_id = user.profile.get_stripe_customer_id()
        subscription = False
        try:
            # Attach the payment method to the customer
            if payment_method_id:
                stripe.PaymentMethod.attach(
                    payment_method_id,
                    customer=customer_id,
                )
                # Set the default payment method on the customer
                stripe.Customer.modify(
                    customer_id,
                    invoice_settings={
                        "default_payment_method": payment_method_id,
                    },
                )

        except Exception as e:
            return False, f"{str(e)} info': 'attaching payment method failed"
        items = {"price": coupon.get_product_id(), "quantity": coupon.seats or 1}
        coupon_code = coupon.get_discount_code()
        try:
            subscription = stripe.Subscription.create(
                customer=customer_id,
                items=[items],
                expand=["latest_invoice.payment_intent"],
                coupon=coupon_code,
                cancel_at_period_end=False,
            )
        except Exception as e:
            return False, f"{str(e)} info': 'Creating subscription failed"
        if subscription:
            stripe_subscription_id = subscription.get("id")
            status = subscription.get("status")
            parsed_subscription = coupon.subscription_template.get_plan_if_multiple(
                subscription
            )
            if parsed_subscription:
                if parsed_subscription.get("active"):
                    status = Transaction.MembershipStatus.Active.value
                    state = Transaction.States.OK.value
                amount = parsed_subscription.get("amount", 0)
                currency = parsed_subscription.get("currency")
            start_date = parsed_subscription.get("current_period_start")
            renewable_date = parsed_subscription.get("current_period_end")
            action_string = "plan: {0} seats:{1} interval: {2}".format(
                coupon.name, coupon.seats, coupon.get_interval_string()
            )
            transaction = Transaction.objects.create(
                stripe_charge_id=stripe_subscription_id,
                stripe_subscription_id=stripe_subscription_id,
                member=None,
                status=status,
                amount=amount,
                currency=Currency.objects.filter(symbol__iexact=currency).first(),
                processed=datetime.now(),
                number_of_seats=coupon.seats,
                user=user,
                state=state,
                subscription_template=coupon.subscription_template,
                network=None,
                start_date=datetime.fromtimestamp(start_date),
                renewable_date=datetime.fromtimestamp(renewable_date),
                stripe_response_details=json.dumps(subscription),
                stripe_payment_method_id=payment_method_id,
                action=Transaction.Action.CREATESUBSCRIPTION.value,
                action_string=action_string,
            )
            if subscription.get("status") == "active":
                redeem = CouponRedeem.objects.create(
                    user=user,
                    coupon=coupon,
                    seats=coupon.seats,
                    subscription_template=coupon.subscription_template,
                    renewal_freequency=coupon.renewal_freequency,
                    stripe_subscription_id=stripe_subscription_id,
                )
                return True, redeem
            return (
                False,
                f"{subscription.get('status')} info': 'Creating subscription failed",
            )
        return False, "Creating subscription failed"


def create_payment_method(
    number="4242424242424242", exp_month=6, exp_year=2023, cvc=314
):
    stripe.api_key = settings.STRIPE_SECRET_KEY
    card_response = stripe.PaymentMethod.create(
        type="card",
        card={
            "number": number,
            "exp_month": exp_month,
            "exp_year": exp_year,
            "cvc": cvc,
        },
    )
    return card_response.id


def assign_services_to_network(sender, instance, *args, **kwargs):
    """Create enabled_services for new network as per plan."""
    logger.info(
        f"Updating services for network{instance.network} {instance.subscription_template}"
    )
    logger.info(f"{sender}, {instance}, {args}, {kwargs}")
    previous = NetworkCurrentPlan.objects.filter(uid=instance.uid).first()
    if previous and previous.subscription_template == instance.subscription_template:
        logger.info(
            f"SKIP Updating services for network{instance.network} {instance.subscription_template} no change in plan"
        )
        return False
    if (
        instance.network
        and instance.subscription_template
        and instance.subscription_template.enabled_services
    ):
        instance.assign_services_to_network()


pre_save.connect(
    assign_services_to_network,
    sender=NetworkCurrentPlan,
    dispatch_uid="assign_services_to_network",
)