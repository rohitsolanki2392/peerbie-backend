from rest_framework import serializers
from datetime import date
import pytz
from django.utils import timezone
from django.db.models import Sum

from issues.models import Issue, ToDo
from users.serializers import UserSerializer
from django.contrib.contenttypes.models import ContentType

from django.db.models import Q
from generic.models import Section, SectionAttachments
from utils.cache.utils import cached
from api.serializers import BaseModelSerializer
from folders.models import ToDoList


class ProductBaseSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {"name": obj.name, "slug": obj.slug}
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class ProjectBaseSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {"name": obj.name, "slug": obj.slug}
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class ProductSerializer(BaseModelSerializer):
    @cached(timeout=600, version=2)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "custom_privacy": obj.formatted_custom_privacy,
            "user": self.get_user(obj),
            "name": obj.name,
            "slug": obj.slug,
            "channel": obj.get_channel,
            "total_count": self.get_total_count(obj),
            "created": obj.created,
            "content_privacy": obj.content_privacy,
            "archived": obj.archived,
            "bar_indicator": obj.bar_indicator,
            "arrow_indicator": obj.arrow_indicator,
            "network": obj.network_id,
        }
        return data

    @cached(timeout=600, version=2)
    def _simplified(self, obj):
        return self._summarized(obj)

    def get_user(self, obj):
        return UserSerializer(
            obj.user, network=self.network or obj.network, user=obj.user
        ).data

    def get_total_count(self, obj):
        issues = Issue.objects.filter(product=obj, network_id=obj.network_id)
        if self.user:
            issues = issues.filter(visible_users__contains=[self.user.id])
        return issues.count()


class ProjectSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def base_data(self, obj):
        return {
            "uid": str(obj.uid),
            "custom_privacy": obj.formatted_custom_privacy,
            "user": self.get_user(obj),
            "name": obj.name,
            "slug": obj.slug,
            "channel": obj.get_channel,
            "status": self.get_status(obj),
            "created": str(obj.created),
            "content_privacy": obj.content_privacy,
            "start_date": str(obj.start_date),
            "end_date": str(obj.end_date),
            "archived": obj.archived,
            "network": str(obj.network_id),

            "totalBudget": obj.total_budget,
            "currentSpending": obj.current_spending,
            "currencySymbol": obj.currency_symbol,
            "estimatedBudget": obj.estimated_budget,
            "description": obj.description,
            "ai_estimate_time": obj.ai_estimate_time,
        }

    @cached(timeout=600, version=2)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "custom_privacy": obj.formatted_custom_privacy,
            "user": self.get_user(obj),
            "name": obj.name,
            "slug": obj.slug,
            "channel": obj.get_channel,
            "open_count": obj.open_count,
            "total_count": obj.total_count,
            "section_count": obj.section_count,
            "total_estimate_time": obj.total_estimate_time,
            "total_elapsed_time": obj.total_elapsed_time,
            "status": self.get_status(obj),
            "outcome_counts": obj.outcome_counts,
            "created": obj.created,
            "content_privacy": obj.content_privacy,
            "start_date": obj.start_date,
            "end_date": obj.end_date,
            "archived": obj.archived,
            "email_last_sent": obj.email_last_sent,
            "email_notifications": obj.email_notifications,
            "network": obj.network_id,

            "totalBudget": obj.total_budget,
            "currentSpending": obj.current_spending,
            "currencySymbol": obj.currency_symbol,
            "estimatedBudget": obj.estimated_budget,
            "description": obj.description,
            "ai_estimate_time": obj.ai_estimate_time,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    def get_user(self, obj):
        return UserSerializer(
            obj.user, network=self.network or obj.network, user=obj.user
        ).data

    def get_status(self, obj):
        return obj.Status.to_slug(obj.status)

    # @cached
    def todos(self, obj):
        todos = ToDo.objects.filter(project=obj, network_id=obj.network_id)
        sections = Section.objects.filter(project=obj)
        todo_uids = SectionAttachments.objects.filter(
            section__in=sections, todo_id__isnull=False
        ).values_list("todo_id", flat=True)
        section_todos = ToDo.objects.filter(uid__in=todo_uids)
        if self.user:
            # if not self.member:
            #     member = self.user.network_member.filter(network_id=obj.network_id).first()
            # else:
            #     member = self.member

            # if member:

            if obj.archived:
                todolists = ToDoList.archived_objects
            else:
                todolists = ToDoList.active_objects

            todolists = todolists.filter(
                network_id=obj.network_id, visible_users__contains=[self.user.id]
            )
            queryset = todos.filter(
                folder__in=todolists, visible_users__contains=[self.user.id]
            )
            queryset = queryset | section_todos.filter(visible_users__contains=[self.user.id])
            queryset = queryset.annotate_for_user(self.user)

            return queryset
        queryset = todos | section_todos

        return queryset.filter(
            Q(
                content_privacy__isnull=True,
                custom_privacy__isnull=True,
                channel__isnull=True,
            )
        )

    def get_total_count(self, obj):
        return self.todos(obj).count()

    def get_total_estimate_time(self, obj):
        return self.todos(obj).aggregate(Sum("estimate"))["estimate__sum"]

    def get_total_elapsed_time(self, obj):
        return self.todos(obj).aggregate(Sum("elapsed_time"))["elapsed_time__sum"]

    # @cached
    def get_section_count(self, obj):
        return Section.objects.filter(project=obj).count()

    def get_open_count(self, obj):
        return self.todos(obj).filter(status=Issue.Status.OPEN.value).count()

    def get_outcome_counts(self, obj):
        todos = self.todos(obj)
        return {
            "happy": todos.filter(outcome=ToDo.OutcomeTypes.HAPPY.value).count(),
            "sad": todos.filter(outcome=ToDo.OutcomeTypes.SAD.value).count(),
            "neutral": todos.filter(outcome=ToDo.OutcomeTypes.NEUTRAL.value).count(),
        }


class BaseIssueSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update(
            {
                "my_relations": obj.my_relations,
                "comment_count": obj.comments.count(),
            }
        )
        return data

    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "description": obj.get_description,
            "title": obj.title,
            "created": obj.created,
            "privacy": obj.privacy,
            "content_privacy": obj.content_privacy,
            "custom_privacy": obj.formatted_custom_privacy,
            "mentioned_users": self.get_mentioned_users(obj),
            "hashtags": obj.hashtags,
            "type": obj.type_label,
            "attachment_details": obj.attachment_details,
            "status": obj.status_label,
            "closed_date": obj.closed_date,
            "share_url": obj.share_url,
            "assigned_user": obj.assigned_user,
            "author": obj.author,
            "channel": obj.get_channel,
            "priority": obj.priority_label,
            "last_comments": obj.last_comments,
            "last_likes": obj.last_likes,
            "product": obj.get_product,
            "likes_count": obj.likes_count,
            "project": obj.get_project,
        }

    def get_mentioned_users(self, obj):
        if obj.mentioned_users.exists():
            users = UserSerializer(
                obj.mentioned_users.all(), many=True, network=obj.network
            ).data
            return users
        return None


class IssueSerializer(BaseIssueSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update(
            {
                "my_relations": obj.my_relations,
                "development_time": obj.development_time,
                "elapsed_time": obj.elapsed_time,
                "number_of_opens": obj.number_of_opens,
                "estimate": obj.estimate,
                "open_date": obj.open_date,
                "in_progress_date": obj.in_progress_date,
                "fix_date": obj.fix_date,
                "version_number": obj.version_number,
                "customer": obj.get_customer,
                "comment_count": obj.comments.count(),
            }
        )
        return data


class ToDoSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update(
            {
                "estimate": obj.estimate,
                "elapsed_time": obj.elapsed_time,
                "order": obj.order,
                "my_relations": obj.my_relations,
                "section_count": Section.objects.filter(todo=obj).count(),
                "closed_sub_tasks": ToDo.sub_tasks.filter(
                    content_uid=obj.uid,
                    content_type=ContentType.objects.get_for_model(obj),
                    status=ToDo.Status.CLOSED.value,
                ).count(),
                "total_sub_tasks": ToDo.sub_tasks.filter(
                    content_uid=obj.uid,
                    content_type=ContentType.objects.get_for_model(obj),
                ).count(),
                "closed_sub_tasks_uids": self.get_closed_subtasks(obj),
                "post_uid": obj.post_uid,
                "assigned_user": self.assigned_user(obj),
            }
        )
        return data

    def get_closed_subtasks(self, obj):
        if not self.user:
            return []
        
        user_today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                user_today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

        return list(
            ToDo.sub_tasks.filter(
                parent_id=obj.uid,
                closed_date__date=user_today,
                folder=obj.folder,
                status=ToDo.Status.CLOSED.value,
            )
            .filter(Q(user=self.user) | Q(assignee=self.user))
            .exclude(~Q(assignee=self.user) & Q(assignee__isnull=False))
            .values_list("uid", flat=True)
        )

    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "created": obj.created,
            "mentioned_users": self.get_mentioned_users(obj),
            "hashtags": obj.hashtags,
            "type": obj.type_label,
            "attachment_details": obj.attachment_details,
            "status": obj.status_label,
            "closed_date": obj.closed_date,
            "share_url": obj.share_url,
            "author": obj.author,
            "priority": obj.priority_label,
            # 'channel': obj.get_channel,
            "description": obj.get_description,
            "title": obj.title,
            "privacy": obj.privacy,
            "content_privacy": obj.content_privacy,
            "custom_privacy": obj.formatted_custom_privacy,
            # 'last_comments': obj.last_comments,
            # 'last_likes': obj.last_likes,
            # 'product': obj.get_product,
            # 'likes_count': obj.likes_count,
            "repeat_cycle": obj.repeat_cycle_slug,
            "one_off": obj.one_off,
            "related_content": obj.related_content,
            "due_time": obj.get_due_time,
            "folder_details": obj.folder_details,
            # 'number_of_opens': obj.number_of_opens,
            "estimated_time": obj.estimated_time,
            "start_time": obj.start_time,
            "repeat_freequency": obj.repeat_freequency_slug,
            "project": obj.get_project,
            "outcome": ToDo.OutcomeTypes.to_slug(obj.outcome),
            "ai_estimate_time": obj.ai_estimate_time
        }

    def get_mentioned_users(self, obj):
        if obj.mentioned_users.exists():
            users = UserSerializer(
                obj.mentioned_users.all(), many=True, network=obj.network
            ).data
            return users
        return None

    def assigned_user(self, obj):
        if obj.assignee:
            return UserSerializer(obj.assignee, network=obj.network).data
        return None


class CustomerSerializer(BaseModelSerializer):
    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "description": obj.get_description,
            "title": obj.title,
            "created": obj.created,
            "privacy": obj.privacy,
            "content_privacy": obj.content_privacy,
            "custom_privacy": obj.formatted_custom_privacy,
            "mentioned_users": self.get_mentioned_users(obj),
            "hashtags": obj.hashtags,
            "attachment_details": obj.attachment_details,
            "status": obj.status_label,
            "closed_date": obj.closed_date,
            "share_url": obj.share_url,
            "assigned_user": obj.assigned_user,
            "author": obj.author,
            "channel": obj.get_channel,
            "last_comments": obj.last_comments,
            "last_likes": obj.last_likes,
            "products": obj.get_products,
            "likes_count": obj.likes_count,
            "priority": obj.priority_label,
            "type": "customer",
        }

    def get_mentioned_users(self, obj):
        if obj.mentioned_users.exists():
            users = UserSerializer(
                obj.mentioned_users.all(), many=True, network=obj.network
            ).data
            return users
        return None

    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update(
            {
                "my_relations": obj.my_relations,
                "comment_count": obj.comments.count(),
                "deal_size": obj.deal_size,
                "currency": obj.currency_id,
                "deal_type": obj.deal_type_slug,
                "sales_channel": obj.sales_channel_slug,
                "customer_type": obj.customer_type_slug,
                "address": obj.address_serialized_data,
                "development_time": obj.development_time,
                "elapsed_time": obj.elapsed_time,
                "closed_date": obj.closed_date,
                # 'number_of_opens': obj.number_of_opens,
                # 'estimate': obj.estimate,
                "open_date": obj.open_date,
                "in_progress_date": obj.in_progress_date,
                "fix_date": obj.fix_date,
                # 'version_number': obj.version_number
            }
        )
        return data