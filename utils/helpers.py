import copy
import logging
from functools import reduce

import itertools

from datetime import datetime, timedelta, date

from celery import group
from django.apps import apps

import peerbie.celery as peerbie_celery
from dateutil import parser

# import dateutil.parser as dparser
from collections import OrderedDict
from uuid import UUID

from django.conf import settings
from django.contrib.auth.models import User
from django.utils.translation import ugettext as _

from django.urls import reverse
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.contrib.contenttypes.models import ContentType
from django.db.models.expressions import F
from django.utils import translation

# from django_extensions import logging
# from generic.models import Like, Comment
from networks.models import ChannelMember, Channel, Member
from rest_framework_simplejwt.tokens import RefreshToken
from folders.models import FolderContentsQuerySet
from geo.models import Address, GeoDataSource, City
from folders.models import Folder, ToDoList
from posts.models import Post
from issues.models import Issue, Customer, Project, Product, ToDo

from api.exceptions import ErrorPermissions, ErrorBadRequest

from network_settings.models import MemberRole, GROUP_ROLES, FIELD_NAME_MAP

from mailchimp_marketing import Client


logger = logging.getLogger("helpers")


def admin_url_for_object(object, wrap_in_tag=False):
    """
    Returns the Admin URL for editing any Django object
    """

    url = reverse(
        "admin:%s_%s_change" % (object._meta.app_label, object._meta.model_name),
        args=[object.pk],
    )

    # If the user wants the object wrapped in a link tag
    if wrap_in_tag:
        result = '<a href="%s">%s</a>' % (url, object.__unicode__())
    else:
        result = url

    return result


def get_privacy_filtered_results(member, queryset, user, channel_uid=None, archived=False):
    if member:
        network = member.network_id
        if isinstance(queryset, FolderContentsQuerySet):
            queryset = queryset.filter(folder__network_id=network)
        else:
            queryset = queryset.filter(network_id=network)

        if channel_uid:
            if archived:
                channel = get_object_or_404(Channel.archived_objects.only("uid"), uid=channel_uid)
            else:
                channel = get_object_or_404(Channel.objects.only("uid"), uid=channel_uid)
            if not channel.access == Channel.AccessTypes.Open.value:
                if not ChannelMember.objects.filter(
                    channel=channel,
                    member__user=member.user,
                    state=ChannelMember.States.Active.value,
                ).exists():
                    raise ErrorPermissions()
            queryset = queryset.filter(channel=channel)
        else:
            if ChannelMember.objects.filter(
                channel__network_id=network,
                member__user=member.user,
                state=ChannelMember.States.Active.value,
            ).exists():
                channel_uids = ChannelMember.objects.filter(
                    channel__network_id=network,
                    member__user=member.user,
                    state=ChannelMember.States.Active.value,
                ).values_list("channel_id", flat=True)
                queryset = queryset.filter(Q(channel__isnull=True) | Q(channel_id__in=channel_uids))
            else:
                if member.role and member.role.slug != "external":
                    queryset = queryset.filter(channel__isnull=True)

        if member.content_privacy_conditions:
            if member.role and member.role.slug == "external":
                queryset = queryset.filter(
                    Q(
                        content_privacy__isnull=True,
                        custom_privacy__isnull=True,
                        channel__isnull=False,
                    )
                    | member.content_privacy_conditions
                    | Q(custom_privacy__icontains=member.user.id)
                )
                return queryset
            else:
                queryset = queryset.filter(
                    Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                    | member.content_privacy_conditions
                    | Q(custom_privacy__icontains=member.user.id)
                )
    else:
        queryset = queryset.filter(
            Q(content_privacy__isnull=True, custom_privacy__isnull=True)
            | Q(custom_privacy__icontains=user.id)
            | Q(user=user)
        )
    return queryset


def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)

    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
        "expires": str((datetime.now() + refresh.access_token.lifetime).strftime("%Y-%m-%d %H:%M:00+0000")),
    }


def validate_uuid4(uuid_string):
    try:
        UUID(uuid_string, version=4)
    except ValueError:
        return False
    except TypeError:
        return False
    return True


def update_role_details(member, role, data):
    # Save related contents here..
    lang = data.get("l", None)
    if lang:
        translation.activate(lang)
    user = member.user
    network = member.network
    if member.member_role:
        member_role = member.member_role
    else:
        member_role = MemberRole(role=role, content=member)
        member_role.save()

    result = copy.deepcopy(GROUP_ROLES.get(role.slug, {}))
    for item in result:
        if not result[item]["simple"]:
            continue
        if data.get(result[item]["key"]):
            try:
                converted_val = parser.parse(data.get(result[item]["key"])).date()
            except:
                converted_val = data.get(result[item]["key"])
            if result[item]["model"] == "Member":
                contents = [member]
            else:
                content_type = ContentType.objects.get(model=result[item]["model"].lower())
                if result[item]["model"] in ["Work", "Education"]:
                    contents = content_type.get_all_objects_for_this_type(user=user, current=True, network=network)
                elif result[item]["model"] == "Account":
                    contents = content_type.get_all_objects_for_this_type(admin=user, network=network)
                else:
                    contents = content_type.get_all_objects_for_this_type(user=user, network=network)
            if contents:
                content = contents[0]
            else:
                content = content_type.model_class()()
                content.user = user
                content.network = network
                if result[item]["model"] == "Account":
                    content.admin = user

            if result[item]["field"] in FIELD_NAME_MAP:
                field_dict = FIELD_NAME_MAP[result[item]["field"]]
                if field_dict["level"] == 1:
                    if (
                        content._meta.get_field(field_dict["related_field"])
                        .related_model.objects.filter(pk=data.get(result[item]["key"]))
                        .exists()
                    ):
                        first_related_obj = content._meta.get_field(
                            field_dict["related_field"]
                        ).related_model.objects.filter(pk=converted_val)[0]
                    else:
                        if not getattr(content, field_dict["related_field"], None):
                            if content._meta.get_field(field_dict["related_field"]).related_model.__name__ == "City":
                                if (
                                    content._meta.get_field(field_dict["related_field"])
                                    .related_model.objects.filter(uid=data.get(result[item]["key"]))
                                    .exists()
                                ):
                                    first_related_obj = content._meta.get_field(
                                        field_dict["related_field"]
                                    ).related_model.objects.get(uid=data.get(result[item]["key"]))
                                else:
                                    first_related_obj = None
                            else:
                                if not validate_uuid4(converted_val):
                                    first_related_obj = content._meta.get_field(
                                        field_dict["related_field"]
                                    ).related_model()
                                    setattr(
                                        first_related_obj,
                                        field_dict["field"],
                                        converted_val,
                                    )
                                    first_related_obj.save()
                                else:
                                    first_related_obj = (
                                        content._meta.get_field(field_dict["related_field"])
                                        .related_model.objects.get(uid=data.get(result[item]["key"]))
                                        .first()
                                    )
                        else:
                            first_related_obj = getattr(content, field_dict["related_field"], None)

                    if first_related_obj:
                        if not getattr(first_related_obj, field_dict["field"], None):
                            setattr(first_related_obj, field_dict["field"], converted_val)
                            first_related_obj.save()
                        setattr(content, field_dict["related_field"], first_related_obj)
                elif field_dict["level"] == 2:
                    # import ipdb; ipdb.set_trace()
                    if not getattr(content, field_dict["related_field"], None):
                        first_related_obj = content._meta.get_field(field_dict["related_field"]).related_model()
                    else:
                        first_related_obj = getattr(content, field_dict["related_field"], None)

                    if first_related_obj._meta.get_field(field_dict["field"]).related_model:
                        if getattr(first_related_obj, field_dict["field"], None):
                            second_related_obj = getattr(first_related_obj, field_dict["field"], None)
                        else:
                            try:
                                second_related_obj = (
                                    first_related_obj._meta.get_field(field_dict["field"])
                                    .related_model.objects.filter(name__icontains=converted_val)
                                    .first()
                                )
                            except:
                                if not validate_uuid4(converted_val):
                                    second_related_obj = first_related_obj._meta.get_field(
                                        field_dict["field"]
                                    ).related_model()
                                    setattr(
                                        second_related_obj,
                                        field_dict["name"],
                                        converted_val,
                                    )
                                    if isinstance(second_related_obj, Address):
                                        if not second_related_obj.source_id:
                                            second_related_obj.source = GeoDataSource.objects.get(code="system")
                                        if not second_related_obj.city_id:
                                            if member.network.network_type == 3 and not member.network.city:
                                                Member.objects.filter(
                                                    network=member.network,
                                                    user=member.user,
                                                ).delete()
                                                raise ErrorBadRequest(
                                                    _(
                                                        "Invalid Request, \
                                                        network doesn't have city with it."
                                                    )
                                                )
                                            if member.network.city:
                                                second_related_obj.city = member.network.city
                                    second_related_obj.save()
                                else:
                                    setattr(
                                        second_related_obj,
                                        field_dict["name"],
                                        data.get(result[item]["key"]),
                                    )
                        if second_related_obj and not getattr(second_related_obj, field_dict["name"], None):
                            setattr(second_related_obj, field_dict["name"], converted_val)
                            second_related_obj.save()
                        if field_dict["field"] == "city" and isinstance(second_related_obj, City):
                            first_related_obj.city = second_related_obj
                        else:
                            setattr(
                                first_related_obj,
                                field_dict["field"],
                                second_related_obj,
                            )
                    else:
                        if not validate_uuid4(converted_val):
                            setattr(first_related_obj, field_dict["field"], converted_val)
                    if isinstance(first_related_obj, Address):
                        if not first_related_obj.source_id:
                            first_related_obj.source = GeoDataSource.objects.get(code="system")
                    first_related_obj.save()
                    setattr(content, field_dict["related_field"], first_related_obj)

                elif field_dict["level"] == 3:
                    # import ipdb; ipdb.set_trace()
                    if not getattr(content, field_dict["related_field"], None):
                        first_related_obj = content._meta.get_field(field_dict["related_field"]).related_model()
                    else:
                        first_related_obj = getattr(content, field_dict["related_field"])
                    if first_related_obj._meta.get_field(field_dict["field"]).related_model:
                        if not getattr(first_related_obj, field_dict["field"], None):
                            second_related_obj = first_related_obj._meta.get_field(field_dict["field"]).related_model()
                        else:
                            second_related_obj = getattr(first_related_obj, field_dict["field"])
                        if second_related_obj._meta.get_field(field_dict["name"]).related_model:
                            if (
                                second_related_obj._meta.get_field(field_dict["name"])
                                .related_model.objects.filter(uid=converted_val)
                                .exists()
                            ):
                                obj = second_related_obj._meta.get_field(field_dict["name"]).related_model.objects.get(
                                    uid=converted_val
                                )
                                setattr(second_related_obj, field_dict["name"], obj)
                            else:
                                pass
                        else:
                            setattr(
                                second_related_obj,
                                field_dict["name"],
                                data.get(result[item]["key"]),
                            )

                        if isinstance(second_related_obj, Address):
                            if not second_related_obj.source_id:
                                second_related_obj.source = GeoDataSource.objects.get(code="system")
                        second_related_obj.save()
                        setattr(first_related_obj, field_dict["field"], second_related_obj)
                    else:
                        if not validate_uuid4(converted_val):
                            setattr(
                                first_related_obj,
                                field_dict["related_field"],
                                converted_val,
                            )
                    first_related_obj.save()
                    setattr(content, field_dict["related_field"], first_related_obj)

            else:
                if result[item]["field"] in ["start", "end"] and result[item]["type"] == "year":
                    date_formated = str(data.get(result[item]["key"]))
                    value = parser.parse(date_formated, fuzzy=True, tzinfos=["UTC"])
                elif result[item]["field"] in ["kid_age"] and result[item]["type"] == "month_year":
                    date_formated = str(data.get(result[item]["key"]))
                    value = parser.parse(date_formated, fuzzy=True, tzinfos=["UTC"])
                else:
                    value = data.get(result[item]["key"])
                    if result[item]["field"] == "gender":
                        if value.lower() in ["male", "m"]:
                            value = "m"
                        else:
                            value = "f"
                setattr(content, result[item]["field"], value)
            content.save()

            # if not member_role.content:
            member_role.content = content
            member_role.role = role
            member_role.save()
            member.member_role = member_role
            role_details = OrderedDict()
            role_details["role"] = role.slug
            for item in member.member_role.role.summarized_for_user(member.user, member)["fields"]:
                value = item["value"]
                if isinstance(value, datetime):
                    value = value.year if value else None
                try:
                    value = str(value)
                except:
                    pass
                role_details[item["key"]] = value
            member.role_details = role_details
            member.save()
            member.network.delete_from_cache()
    if lang:
        translation.deactivate()
    return member


@peerbie_celery.app.task()
def validate_assign_reward(instance_id, instance_type, network_id, user_id, slug=None, member_id=None):
    from payments.models import RewardTrigger, Reward
    from generic.models import Comment, Invite, Like
    from issues.models import Issue, ToDo
    from networks.models import Network

    try:
        instance = None
        if instance_type == "Comment":
            instance = Comment.objects.filter(uid=instance_id).first()
        elif instance_type == "Like":
            instance = Like.objects.filter(uid=instance_id).first()
        elif instance_type == "Invite":
            instance = Invite.objects.filter(uid=instance_id).first()
        elif instance_type == "Post":
            instance = Post.objects.filter(uid=instance_id).first()
        elif instance_type == "Issue":
            instance = Issue.objects.filter(uid=instance_id).first()
        elif instance_type == "Member":
            instance = Member.objects.filter(uid=instance_id).first()
        elif instance_type == "ToDo":
            instance = ToDo.objects.filter(uid=instance_id).first()
            if not instance:
                instance = ToDo.sub_tasks.filter(uid=instance_id).first()
        network = Network.objects.get(uid=network_id)
        user = User.objects.get(id=user_id)
        member = Member.objects.filter(uid=member_id).first()
        # try:
        #     if not isinstance(instance, Member):
        #         visible_members = get_privacy_filtered_member(instance)
        #         if not visible_members:
        #             print("no person to view")
        #             return
        #         if not visible_members or visible_members.count() == 1:
        #             print("single person cp")
        #             return
        # except:
        #     cp = getattr(instance, "custom_privacy", []) if instance else None
        #     if isinstance(cp, list) and len(cp) == 1:
        #         if cp[0] == int(user_id):
        #             print("custom privacy with myself")
        #             return
        #         elif len(cp) == 1:
        #             print("single person cp")
        #             return

        if network and network.points_earning:
            if not member:
                member = Member.objects.filter(network=network, user=user).first()
            credit = None
            extra_rewards = 0
            if slug == "zoom-event":
                reward_trigger = network.reward_trigger.filter(slug=slug).first()
                if not reward_trigger:
                    return
                credit = Reward.assign_to_user(
                    user=user,
                    context=RewardTrigger.Contexts.NETWORK.value,
                    reward_trigger=reward_trigger,
                    network=network,
                    member=member,
                    extra_points=extra_rewards,
                )

            elif slug in ["start-end-day", "add-todo", "add-issue", "congrats-end-day"]:
                reward_trigger = network.reward_trigger.filter(slug=slug).first()
                if not reward_trigger:
                    return
                credit = Reward.assign_to_user(
                    user=user,
                    context=RewardTrigger.Contexts.NETWORK.value,
                    reward_trigger=reward_trigger,
                    network=network,
                    instance=instance,
                    condition_table=instance,
                    member=member,
                    extra_points=extra_rewards,
                )
            elif slug == "closed-issue":
                reward_trigger = network.reward_trigger.filter(slug=slug).first()
                if not reward_trigger:
                    return
                if reward_trigger.quick_action:
                    if instance.elapsed_time < instance.estimate:
                        extra_rewards = reward_trigger.quick_action_points
                credit = Reward.assign_to_user(
                    user=user,
                    context=RewardTrigger.Contexts.NETWORK.value,
                    reward_trigger=reward_trigger,
                    network=network,
                    instance=instance,
                    condition_table=instance,
                    member=member,
                    extra_points=extra_rewards,
                )

            elif slug == "closed-todo":
                reward_trigger = network.reward_trigger.filter(slug=slug).first()
                if not reward_trigger:
                    return
                if reward_trigger.quick_action:
                    if instance.repeat_cycle == ToDo.RepeatCycles.DAILY.value:
                        if instance.closed_date.date() <= instance.created.date():
                            extra_rewards = reward_trigger.quick_action_points
                    if instance.repeat_cycle == ToDo.RepeatCycles.MONTHLY.value:
                        if instance.closed_date.date() <= (instance.created.date() + timedelta(days=30)):
                            extra_rewards = reward_trigger.quick_action_points
                    if instance.repeat_cycle == ToDo.RepeatCycles.WEEKLY.value:
                        if instance.closed_date.date() <= (instance.created.date() + timedelta(days=5)):
                            extra_rewards = reward_trigger.quick_action_points
                credit = Reward.assign_to_user(
                    user=user,
                    context=RewardTrigger.Contexts.NETWORK.value,
                    reward_trigger=reward_trigger,
                    network=network,
                    instance=instance,
                    condition_table=instance,
                    member=member,
                    extra_points=extra_rewards,
                )
            elif isinstance(instance, Comment):
                slug = "comment" if not slug else slug
                if getattr(instance, "auto_generated", False):
                    return
                if "comment" in slug:
                    slug = "comment"
                reward_trigger = network.reward_trigger.filter(slug=slug).first()
                if reward_trigger:
                    if reward_trigger.quick_action:
                        if instance.parent:  # comment is reply
                            if instance.created - instance.parent.created < timedelta(
                                minutes=reward_trigger.quick_action_time_minutes
                            ):
                                extra_rewards = reward_trigger.quick_action_points
                        else:
                            if instance.created - instance.content.created < timedelta(
                                minutes=reward_trigger.quick_action_time_minutes
                            ):
                                extra_rewards = reward_trigger.quick_action_points

                    credit = Reward.assign_to_user(
                        user=user,
                        context=RewardTrigger.Contexts.NETWORK.value,
                        reward_trigger=reward_trigger,
                        network=network,
                        instance=instance,
                        condition_table=instance,
                        member=member,
                        extra_points=extra_rewards,
                    )
            elif isinstance(instance, Invite):
                slug = "invite" if not slug else slug
                reward_trigger = network.reward_trigger.filter(trigger=slug).first()
                if reward_trigger:
                    credit = Reward.assign_to_user(
                        user=user,
                        reward_trigger=reward_trigger,
                        network=network,
                        member=member,
                        context=RewardTrigger.Contexts.NETWORK.value,
                        condition_table=instance,
                    )
            elif isinstance(instance, Like):
                slug = "like" if not slug else slug
                if slug == "post-like":
                    slug = "like"
                reward_trigger = network.reward_trigger.filter(trigger=slug).first()
                if reward_trigger:
                    extra_rewards = 0
                    if reward_trigger.quick_action:
                        if instance.created - instance.content.created < timedelta(
                            minutes=reward_trigger.quick_action_time_minutes
                        ):
                            extra_rewards = reward_trigger.quick_action_points
                    credit = Reward.assign_to_user(
                        user=user,
                        reward_trigger=reward_trigger,
                        network=network,
                        member=member,
                        context=RewardTrigger.Contexts.NETWORK.value,
                        condition_table=instance,
                        extra_points=extra_rewards,
                    )
            elif isinstance(instance, Post):
                slug = "post-create" if not slug else slug
                reward_trigger = network.reward_trigger.filter(trigger=slug).first()
                if reward_trigger:
                    extra_rewards = 0
                    if reward_trigger.quick_action:
                        if instance.created - instance.content.created < timedelta(
                            minutes=reward_trigger.quick_action_time_minutes
                        ):
                            extra_rewards = reward_trigger.quick_action_points
                    credit = Reward.assign_to_user(
                        user=user,
                        reward_trigger=reward_trigger,
                        network=network,
                        member=member,
                        context=RewardTrigger.Contexts.NETWORK.value,
                        condition_table=instance,
                        extra_points=extra_rewards,
                    )
            return credit
    except Exception as e:
        # logger = logging.getLogger('commands')
        logger.error(e)
    # else:
    #     if RewardTrigger.objects.filter(slug=slug,
    #                                     context=RewardTrigger.Contexts.SYSTEM.value).exists():
    #         reward_trigger = RewardTrigger.objects.filter(
    #             slug=slug, context=RewardTrigger.Contexts.SYSTEM.value).first()
    #         from payments.models import Reward
    #         credit = Reward.assign_to_user(user=self.user, reward_trigger=reward_trigger,
    #                                        condition_table=obj, network=network, instance=obj)


def populate_from_rewards():
    from payments.models import (
        DailyPoints,
        WeeklyPoints,
        MonthlyPoints,
        PointTotal,
        Reward,
    )

    DailyPoints.objects.all().delete()
    WeeklyPoints.objects.all().delete()
    MonthlyPoints.objects.all().delete()
    PointTotal.objects.all().delete()
    rewards = Reward.objects.filter(network__isnull=False).order_by("created")
    for reward in rewards:
        try:
            int(reward.reward_value)
        except:
            continue
        daily_date = date(day=reward.created.day, month=reward.created.month, year=reward.created.year)
        week_date = WeeklyPoints.get_week_starting_day(reward.created.date())
        month_date = MonthlyPoints.get_month_starting_day(reward.created)
        user = reward.user
        member = reward.member
        network = reward.network
        daily_points, created = DailyPoints.objects.get_or_create(
            user=user, member=member, network=network, date=daily_date
        )
        weekly_points, created_weekly = WeeklyPoints.objects.get_or_create(
            user=user, member=member, network=network, date=week_date
        )
        monthly_points, created_monthly = MonthlyPoints.objects.get_or_create(
            user=user, member=member, network=network, date=month_date
        )
        point_total, created_total = PointTotal.objects.get_or_create(user=user, network=network)
        if created_monthly:
            previous_monthly_points = (
                MonthlyPoints.objects.filter(user=user, member=member, network=network)
                .exclude(date=month_date)
                .order_by("-date")
                .first()
            )

            monthly_points.starting_points = previous_monthly_points.total_point if previous_monthly_points else 0
        if created_weekly:
            # previous_weekday = WeeklyPoints.get_week_starting_day(week_date-timedelta(days=1))
            previous_weekly_points = (
                WeeklyPoints.objects.filter(user=user, member=member, network=network)
                .exclude(date=week_date)
                .order_by("-date")
                .first()
            )

            weekly_points.starting_points = previous_weekly_points.total_point if previous_weekly_points else 0
        if created:
            previous_points = (
                DailyPoints.objects.filter(user=user, member=member, network=network)
                .exclude(date=daily_date)
                .order_by("-created")
                .first()
            )

            daily_points.starting_points = previous_points.total_point if previous_points else 0

        daily_points.daily_points += int(reward.reward_value)
        weekly_points.weekly_points += int(reward.reward_value)
        monthly_points.monthly_points += int(reward.reward_value)
        point_total.total += int(reward.reward_value)
        weekly_points.save()
        daily_points.save()
        monthly_points.save()
        point_total.save()


@peerbie_celery.app.task()
def remove_reward(instance_id, instance_type):
    if instance_type == "issue":
        from issues.models import Issue
        from payments.models import Reward

        issue = Issue.objects.filter(uid=instance_id).first()
        Reward.remove_reward(issue.uid, Issue)


def get_privacy_settings_filtered_results(member, queryset, key="calendar"):
    non_privacy_members = queryset.filter(privacy_settings__isnull=True)
    managers = queryset.filter(privacy_settings__icontains="manager", manager=member)
    if member.privacy_settings:
        privacy_filtered_members = queryset.filter(member.privacy_settings_conditions(key=key))

        return non_privacy_members | managers | privacy_filtered_members
    return non_privacy_members | managers


def get_privacy_filtered_member(content, archived=False):

    if content:
        network = content.network
        if getattr(content, "folder", None) and not content.folder.visible:
            return Member.objects.filter(uid=None)
        # # print(network)
        # queryset = Member.objects.filter(network=network, state=Member.States.Active.value)
        queryset = Member.objects.filter(network=network)
        if content.channel_id and Channel.objects.filter(uid=content.channel_id).exists():
            channel_member_uids = ChannelMember.objects.filter(channel=content.channel).values_list(
                "member_id", flat=True
            )
            queryset = queryset.filter(uid__in=channel_member_uids)

        if isinstance(content, Folder):
            if not content.visible and not content.collaboration:
                return Member.objects.filter(uid=None)
        if content.custom_privacy:
            return queryset.filter(user_id__in=content.custom_privacy)
        if content.content_privacy:
            values = []
            for i in range(len(content.content_privacy)):
                for j in map(dict, itertools.combinations(content.content_privacy.items(), i + 1)):
                    values.append(j)
            query = reduce(lambda q, value: q | Q(role_details__contains=value), values, Q())
            return queryset.filter(query)
        if content.channel:
            channel_member_uids = ChannelMember.objects.filter(channel=content.channel).values_list(
                "member_id", flat=True
            )
            return queryset.filter(uid__in=channel_member_uids)
        return queryset.exclude(member_role__role__slug="external")
    return Member.objects.filter(uid=None)


def get_last_monday():
    now = datetime.now()
    monday = now - timedelta(days=now.weekday())
    return monday


def update_visible_users(content):
    if hasattr(content, "visible_users"):
        content.visible_users = []
        user_ids = get_privacy_filtered_member(content).values_list("user_id", flat=True)
        user_ids = list(user_ids)
        user_ids.append(content.user.id)
        content.visible_users = user_ids

#
# @peerbie_celery.app.task
# def update_visible_users_with_member_creation(member_uid, channel_uid):
#     from manageable_apps.models import CustomApp
#
#     member = Member.objects.get(uid=member_uid)
#     network = member.network
#     posts = network.posts_network.exclude(visible_users=[member.user_id])
#     posts = get_privacy_filtered_results(member, posts, member.user, channel_uid)
#
#     post_list = []
#     for content in posts:
#         user_ids = get_privacy_filtered_member(content).values_list("user_id", flat=True)
#         content.visible_users = list(user_ids)
#         # content.save()
#         post_list.append(content)
#     Post.objects.bulk_update(post_list, ["visible_users"], batch_size=500)
#     # posts.update(modified=F("created"))
#
#     folders = Folder.objects.filter(network=network).exclude(visible_users=[member.user_id])
#     folders = get_privacy_filtered_results(member, folders, member.user, channel_uid)
#     folder_list = []
#     for content in folders:
#         user_ids = get_privacy_filtered_member(content).values_list("user_id", flat=True)
#         content.visible_users = list(user_ids)
#         # content.save()
#         folder_list.append(content)
#     Folder.objects.bulk_update(folder_list, ["visible_users"], batch_size=500)
#
#     todolists = ToDoList.objects.filter(network=network).exclude(visible_users=[member.user_id])
#     todolists = get_privacy_filtered_results(member, todolists, member.user, channel_uid)
#     todo_list = []
#     for content in todolists:
#         user_ids = get_privacy_filtered_member(content).values_list("user_id", flat=True)
#         content.visible_users = list(user_ids)
#         # content.save()
#         todo_list.append(content)
#     ToDoList.objects.bulk_update(todo_list, ["visible_users"], batch_size=500)
#
#     issues = network.network_issue.exclude(visible_users=[member.user_id])
#     issues = get_privacy_filtered_results(member, issues, member.user, channel_uid)
#     issue_list = []
#     for content in issues:
#         user_ids = get_privacy_filtered_member(content).values_list("user_id", flat=True)
#         content.visible_users = list(user_ids)
#         # content.save()
#         issue_list.append(content)
#     Issue.objects.bulk_update(issue_list, ["visible_users"], batch_size=500)
#
#     products = network.network_products.exclude(visible_users=[member.user_id])
#     products = get_privacy_filtered_results(member, products, member.user, channel_uid)
#     product_list = []
#     for content in products:
#         user_ids = get_privacy_filtered_member(content).values_list("user_id", flat=True)
#         content.visible_users = list(user_ids)
#         # content.save()
#         product_list.append(content)
#     Product.objects.bulk_update(product_list, ["visible_users"], batch_size=500)
#
#     projects = network.network_project.exclude(visible_users=[member.user_id])
#     projects = get_privacy_filtered_results(member, projects, member.user, channel_uid)
#     project_list = []
#     for content in projects:
#         user_ids = get_privacy_filtered_member(content).values_list("user_id", flat=True)
#         content.visible_users = list(user_ids)
#         # content.save()
#         project_list.append(content)
#
#     Project.objects.bulk_update(project_list, ["visible_users"], batch_size=500)
#
#     todos = network.network_todo.exclude(visible_users=[member.user_id])
#     todos = get_privacy_filtered_results(member, todos, member.user, channel_uid)
#     todo_list = []
#     for content in todos:
#         user_ids = get_privacy_filtered_member(content).values_list("user_id", flat=True)
#         content.visible_users = list(user_ids)
#         # content.save()
#         todo_list.append(content)
#     ToDo.objects.bulk_update(todo_list, ["visible_users"], batch_size=500)
#
#     customers = network.network_customer.exclude(visible_users=[member.user_id])
#     customers = get_privacy_filtered_results(member, customers, member.user, channel_uid)
#     customer_list = []
#     for content in customers:
#         user_ids = get_privacy_filtered_member(content).values_list("user_id", flat=True)
#         content.visible_users = list(user_ids)
#         # content.save()
#         customer_list.append(content)
#
#     Customer.objects.bulk_update(customer_list, ["visible_users"], batch_size=500)
#
#     apps = network.custom_customapp.exclude(visible_users=[member.user_id])
#     apps = get_privacy_filtered_results(member, apps, member.user, channel_uid)
#     app_list = []
#     for content in apps:
#         user_ids = get_privacy_filtered_member(content).values_list("user_id", flat=True)
#         content.visible_users = list(user_ids)
#         # content.save()
#         app_list.append(content)
#
#     CustomApp.objects.bulk_update(app_list, ["visible_users"], batch_size=500)
#


@peerbie_celery.app.task
def update_visible_users_with_member_creation(member_uid, channel_uid):
    task_group = group([
        update_visible_users_for_model.si(member_uid, channel_uid, 'posts', 'Post'),
        update_visible_users_for_model.si(member_uid, channel_uid, 'folders', 'Folder'),
        update_visible_users_for_model.si(member_uid, channel_uid, 'folders', 'ToDoList'),
        update_visible_users_for_model.si(member_uid, channel_uid, 'issues', 'Issue'),
        update_visible_users_for_model.si(member_uid, channel_uid, 'issues', 'Product'),
        update_visible_users_for_model.si(member_uid, channel_uid, 'issues', 'Project'),
        update_visible_users_for_model.si(member_uid, channel_uid, 'issues', 'ToDo'),
        update_visible_users_for_model.si(member_uid, channel_uid, 'issues',  'Customer'),
        update_visible_users_for_model.si(member_uid, channel_uid, 'manageable_apps', 'CustomApp'),
    ])

    # Execute all tasks concurrently.
    task_group.apply_async()

@peerbie_celery.app.task
def update_visible_users_for_model(member_uid, channel_uid, class_name, model_name):
    member = Member.objects.get(uid=member_uid)
    network = member.network
    model = apps.get_model(class_name, model_name)

    queryset = model.objects.filter(network=network).exclude(visible_users=[member.user_id])
    queryset = get_privacy_filtered_results(member, queryset, member.user, channel_uid)

    contents = list(queryset)
    content_ids = [content.id for content in contents]

    privacy_data = bulk_privacy_filtered_members(content_ids)

    updated_content = []
    for content in contents:
        content.visible_users = privacy_data.get(content.id, [])
        updated_content.append(content)

    model.objects.bulk_update(updated_content, ['visible_users'], batch_size=1000)


def get_datetime_from_ts(ts):
    return datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S+0000")


def call_mailchimp(data):
    """Add new users to mailchimp subscription
    Resuest body Eg:
    {
        "email_address": "user@example.com",
        "status": "subscribed",
        "merge_fields": {
            "FNAME": "John",
            "LNAME": "Doe",
            # "WORKSPACE": "Peerbie Workspace",
            # "TITLE": "Developer",
            # "DEPT": "IT",
            # "ULEVEL": "Member"
        }
    }


    """
    try:
        mailchimp = Client()
        mailchimp.set_config({"api_key": settings.MAILCHIMP_API_KEY, "server": "us20"})
        list_id = "4e922a7a1c"
        response = mailchimp.lists.add_list_member(list_id, data)
        print(response.text)
    except Exception as e:
        print("Error calling mailchip : ", e)

# try:
#     print("Calling mailchimp >>>>", data)
#     mailchimp = Client()
#     mailchimp.set_config({"api_key": settings.MAILCHIMP_API_KEY, "server": "us20"})
#     list_id = "4e922a7a1c"
#     response = mailchimp.lists.add_list_member(list_id, data)
#     print(response)
#     print("User Added to Mailchimp")
# except Exception as e:
#     print("Error calling mailchip : ", e)