from rest_framework import serializers
from datetime import date
from django.db.models import Sum

from issues.models import Issue, Product, Project, ToDo
from users.serializers import UserSerializer
from django.contrib.contenttypes.models import ContentType

from django.db.models import Q
from generic.models import Section, SectionAttachments
# from generic.serializers import CommentSerializer, LikeSerializer
# from users.models import get_user_full_name
# from posts.models import Post
# from posts.serializers import ChoiceSerializer
from utils.cache.utils import cached
from api.serializers import BaseSerializer, BaseModelSerializer
# from utils.helpers import get_privacy_filtered_results
from folders.models import ToDoList


class ProductBaseSerializer(serializers.ModelSerializer):

    class Meta:
        model = Product
        fields = ('name', 'slug')


class ProjectBaseSerializer(serializers.ModelSerializer):

    class Meta:
        model = Project
        fields = ('name', 'slug')


class ProductSerializer(serializers.ModelSerializer, BaseSerializer):

    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    user = serializers.SerializerMethodField()
    channel = serializers.JSONField(source='get_channel')
    total_count = serializers.SerializerMethodField()

    class Meta:
        """Defining serializer meta data."""

        model = Product
        fields = "__all__"

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.user, network=self.network or obj.network, user=obj.user).data

    def get_total_count(self, obj):
        issues = Issue.objects.filter(product=obj, network_id=obj.network_id)
        if self.user:
            issues = issues.filter(visible_users__id=self.user.id)
        return issues.count()


class ProjectSerializer(serializers.ModelSerializer, BaseSerializer):

    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    user = serializers.SerializerMethodField()
    channel = serializers.SerializerMethodField()
    open_count = serializers.SerializerMethodField()
    channel = serializers.JSONField(source='get_channel')
    total_count = serializers.SerializerMethodField()
    section_count = serializers.SerializerMethodField()
    total_estimate_time = serializers.SerializerMethodField()
    total_elapsed_time = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    outcome_counts = serializers.SerializerMethodField()

    class Meta:
        """Defining serializer meta data."""

        model = Project
        fields = "__all__"

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.user, network=self.network or obj.network, user=obj.user).data

    @cached
    def get_status(self, obj):
        return obj.Status.to_slug(obj.status)

    # @cached
    def todos(self, obj):
        todos = ToDo.objects.filter(project=obj, network_id=obj.network_id)
        sections = Section.objects.filter(project=obj)
        todo_uids = SectionAttachments.objects.filter(
            section__in=sections, todo_id__isnull=False).values_list('todo_id', flat=True)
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

            todolists = todolists.filter(network_id=obj.network_id, visible_users__id=self.user.id)
            queryset = todos.filter(folder__in=todolists, visible_users__id=self.user.id)
            queryset = queryset | section_todos.filter(visible_users__id=self.user.id)
            queryset = queryset.annotate_for_user(self.user)

            return queryset
        queryset = todos | section_todos

        return queryset.filter(Q(content_privacy__isnull=True, custom_privacy__isnull=True, channel__isnull=True))

    @cached
    def get_total_count(self, obj):
        return self.todos(obj).count()

    def get_total_estimate_time(self, obj):
        return self.todos(obj).aggregate(Sum('estimate'))['estimate__sum']

    def get_total_elapsed_time(self, obj):
        return self.todos(obj).aggregate(Sum('elapsed_time'))['elapsed_time__sum']

    # @cached
    def get_section_count(self, obj):
        return Section.objects.filter(project=obj).count()

    @cached
    def get_open_count(self, obj):
        return self.todos(obj).filter(status=Issue.Status.OPEN.value).count()

    @cached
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
        data.update({
            'my_relations': obj.my_relations,
            'comment_count': obj.comments.count(),
        })
        return data

    @cached
    def _simplified(self, obj):
        return {
            'uid': obj.uid,
            'description': obj.get_description,
            'title': obj.title,
            'created': obj.created,
            'privacy': obj.privacy,
            'content_privacy': obj.content_privacy,
            'custom_privacy': obj.formatted_custom_privacy,
            'mentioned_users': self.get_mentioned_users(obj),
            'hashtags': obj.hashtags,
            'type': obj.type_label,
            'attachment_details': obj.attachment_details,
            'status': obj.status_label,
            'closed_date': obj.closed_date,
            'share_url': obj.share_url,
            'assigned_user': obj.assigned_user,
            'author': obj.author,
            'channel': obj.get_channel,
            'priority': obj.priority_label,
            'last_comments': obj.last_comments,
            'last_likes': obj.last_likes,
            'product': obj.get_product,
            'likes_count': obj.likes_count,
            'project': obj.get_project
        }

    @cached
    def get_mentioned_users(self, obj):
        if obj.mentioned_users.exists():
            users = UserSerializer(
                obj.mentioned_users.all(), many=True, network=obj.network).data
            return users
        return None

# class BaseIssueSerializer(serializers.ModelSerializer, BaseSerializer):

#     description = serializers.CharField(source='get_description')
#     comment_count = serializers.CharField(source='comments.count')
#     mentioned_users = serializers.SerializerMethodField()
#     channel = serializers.JSONField(source='get_channel')
#     # last_comments = serializers.SerializerMethodField()
#     # last_likes = serializers.SerializerMethodField()
#     custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
#     type = serializers.CharField(source='type_label')
#     status = serializers.CharField(source='status_label')
#     priority = serializers.CharField(source='priority_label')
#     project = serializers.JSONField(source='get_project')
#     product = serializers.JSONField(source='get_product')

#     class Meta:
#         model = Issue
#         fields = ('uid', 'description', 'title', 'created', 'privacy',
#                   'comment_count', 'content_privacy', 'custom_privacy',
#                   'mentioned_users', 'hashtags', 'type', 'attachment_details',
#                   'status', 'closed_date', 'share_url', 'assigned_user',
#                   'author', 'channel', 'priority', 'my_relations',
#                   'last_comments', 'last_likes', 'product', 'likes_count', 'project')

#     @cached
#     def get_mentioned_users(self, obj):
#         if obj.mentioned_users.exists():
#             users = UserSerializer(obj.mentioned_users.all(), many=True, property='simplified').data
#             return users
#         return None

#     # def get_last_comments(self, obj):
#     #     if obj.comments.exists():
#     #         comment = obj.comments.select_related('user').first()  # Comment.summary_for_user(self, user)
#     #         return CommentSerializer(instance=comment, network=obj.network).data
#     #     return None

#     # def get_last_likes(self, obj):
#     #     like = obj.likes.select_related('user').first()
#     #     if like:
#     #         return [LikeSerializer(instance=like).data]
#     #     return None


class IssueSerializer(BaseIssueSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({
            'my_relations': obj.my_relations,
            'development_time': obj.development_time,
            'elapsed_time': obj.elapsed_time,
            'number_of_opens': obj.number_of_opens,
            'estimate': obj.estimate,
            'open_date': obj.open_date,
            'in_progress_date': obj.in_progress_date,
            'fix_date': obj.fix_date,
            'version_number': obj.version_number,
            'customer': obj.get_customer,
            'comment_count': obj.comments.count(),
        })
        return data

    # class Meta(BaseIssueSerializer.Meta):
    #     fields = BaseIssueSerializer.Meta.fields + (
    #         'development_time', 'elapsed_time', 'number_of_opens',
    #         'estimate', 'open_date', 'in_progress_date', 'fix_date', 'version_number', 'customer')


class ToDoSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({
            'estimate': obj.estimate,
            'elapsed_time': obj.elapsed_time,
            'order': obj.order,
            'my_relations': obj.my_relations,
            'section_count': Section.objects.filter(todo=obj).count(),
            'closed_sub_tasks': ToDo.sub_tasks.filter(
                content_uid=obj.uid,
                content_type=ContentType.objects.get_for_model(obj),
                status=ToDo.Status.CLOSED.value).count(),
            'total_sub_tasks': ToDo.sub_tasks.filter(
                content_uid=obj.uid,
                content_type=ContentType.objects.get_for_model(obj)).count(),
            'closed_sub_tasks_uids': self.get_closed_subtasks(obj),
        })
        return data

    def get_closed_subtasks(self, obj):
        if not self.user:
            return []
        today = date.today()
        return list(ToDo.sub_tasks.filter(
            parent_id=obj.uid, closed_date__date=today, folder=obj.folder,
            status=ToDo.Status.CLOSED.value).filter(
            Q(user=self.user) | Q(assignee=self.user)).exclude(
            ~Q(assignee=self.user) & Q(assignee__isnull=False)
        ).values_list('uid', flat=True))

    @cached
    def _simplified(self, obj):
        return {'uid': obj.uid,
                'created': obj.created,
                'mentioned_users': self.get_mentioned_users(obj),
                'hashtags': obj.hashtags,
                'type': obj.type_label,
                'attachment_details': obj.attachment_details,
                'status': obj.status_label,
                'closed_date': obj.closed_date,
                'share_url': obj.share_url,
                'assigned_user': obj.assigned_user,
                'author': obj.author,
                'priority': obj.priority_label,
                # 'channel': obj.get_channel,
                'description': obj.get_description, 'title': obj.title,
                'privacy': obj.privacy,
                'content_privacy': obj.content_privacy,
                'custom_privacy': obj.formatted_custom_privacy,
                # 'last_comments': obj.last_comments,
                # 'last_likes': obj.last_likes,
                # 'product': obj.get_product,
                # 'likes_count': obj.likes_count,
                'repeat_cycle': obj.repeat_cycle_slug,
                'one_off': obj.one_off,
                'related_content': obj.related_content,
                'due_time': obj.get_due_time,
                'post_uid': obj.post_uid,
                'folder_details': obj.folder_details,
                # 'number_of_opens': obj.number_of_opens,
                'estimated_time': obj.estimated_time,
                'start_time': obj.start_time,
                'repeat_freequency': obj.repeat_freequency_slug,
                'project': obj.get_project,
                'outcome': ToDo.OutcomeTypes.to_slug(obj.outcome)}

    @cached
    def get_mentioned_users(self, obj):
        if obj.mentioned_users.exists():
            users = UserSerializer(
                obj.mentioned_users.all(), many=True,
                network=obj.network).data
            return users
        return None

#
# class ToDoSerializer(serializers.ModelSerializer):
#
#     repeat_cycle = serializers.CharField(source='repeat_cycle_slug')
#     repeat_freequency = serializers.CharField(source='repeat_freequency_slug')
#     description = serializers.CharField(source='get_description')
#     comment_count = serializers.CharField(source='comments.count')
#     mentioned_users = serializers.SerializerMethodField()
#     channel = serializers.JSONField(source='get_channel')
#     # last_comments = serializers.SerializerMethodField()
#     # last_likes = serializers.SerializerMethodField()
#     custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
#     type = serializers.CharField(source='type_label')
#     status = serializers.CharField(source='status_label')
#     priority = serializers.CharField(source='priority_label')
#     project = serializers.JSONField(source='get_project')
#     product = serializers.JSONField(source='get_product')
#
#     class Meta:
#         model = Issue
#         fields = ('uid', 'description', 'title', 'created', 'privacy',
#                   'comment_count', 'content_privacy', 'custom_privacy',
#                   'mentioned_users', 'hashtags', 'type', 'attachment_details',
#                   'status', 'closed_date', 'share_url', 'assigned_user',
#                   'author', 'channel', 'priority', 'my_relations',
#                   'last_comments', 'last_likes', 'product', 'likes_count',
#                   'repeat_cycle', 'one_off', 'related_content',
#                   'due_time', 'post_uid', 'folder_details', 'number_of_opens', 'estimated_time',
#                   'repeat_freequency', 'project')
#
#     @cached
#     def get_mentioned_users(self, obj):
#         # is_exists = obj.mentioned_users.exists()
#         # if obj.network_id and is_exists:
#         #     return UserSerializer(obj.mentioned_users.all(), network=obj.network, many=True).data
#         # elif is_exists:
#         #     return UserSerializer(obj.mentioned_users.all(), many=True).data
#         # else:
#         #     return None
#         users = UserSerializer(obj.mentioned_users.all(), property='simplified').data
#         if users:
#             return users
#         return None


class CustomerSerializer(BaseModelSerializer):

    @cached
    def _simplified(self, obj):
        return {
            'uid': obj.uid,
            'description': obj.get_description,
            'title': obj.title,
            'created': obj.created,
            'privacy': obj.privacy,
            'content_privacy': obj.content_privacy,
            'custom_privacy': obj.formatted_custom_privacy,
            'mentioned_users': self.get_mentioned_users(obj),
            'hashtags': obj.hashtags,
            'attachment_details': obj.attachment_details,
            'status': obj.status_label,
            'closed_date': obj.closed_date,
            'share_url': obj.share_url,
            'assigned_user': obj.assigned_user,
            'author': obj.author,
            'channel': obj.get_channel,
            'last_comments': obj.last_comments,
            'last_likes': obj.last_likes,
            'products': obj.get_products,
            'likes_count': obj.likes_count,
            'priority': obj.priority_label,
            'type': 'customer'

        }

    @cached
    def get_mentioned_users(self, obj):
        if obj.mentioned_users.exists():
            users = UserSerializer(
                obj.mentioned_users.all(), many=True, network=obj.network).data
            return users
        return None

    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update({
            'my_relations': obj.my_relations,
            'comment_count': obj.comments.count(),
            'deal_size': obj.deal_size,
            'currency': obj.currency_id,
            'deal_type': obj.deal_type_slug,
            'sales_channel': obj.sales_channel_slug,
            'customer_type': obj.customer_type_slug,
            'address': obj.address_serialized_data,
            'development_time': obj.development_time,
            'elapsed_time': obj.elapsed_time,
            'closed_date': obj.closed_date,
            # 'number_of_opens': obj.number_of_opens,
            # 'estimate': obj.estimate,
            'open_date': obj.open_date,
            'in_progress_date': obj.in_progress_date,
            'fix_date': obj.fix_date,
            # 'version_number': obj.version_number
        })
        return data
