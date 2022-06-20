from rest_framework import serializers
from datetime import timedelta
from django.utils.translation import ugettext as _
from django.contrib.contenttypes.models import ContentType
from django.db.models import Sum

from generic.serializers import CommentSerializer
# from hashtags.serializers import HashTagSerializer
from posts.models import Category, Post, Vote, Choice, PostAttachment
from folders.models import FolderContents, Folder
from issues.models import Issue, ToDo
from generic.models import Welcome, Reminder, Like
from utils.cache.utils import cached
from utils.datastructures import formatted_privacy_settings
from network_settings.models import Role, Department
from geo.models import City
from users.models import get_user_full_name
from networks.models import UserActivityLog
from api.serializers import BaseSerializer, BaseModelSerializer


class CategorySerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {'serviceCategory': obj.service_category,
                'name': obj.name,
                'slug': obj.slug,
                }

# class CategorySerializer(serializers.ModelSerializer, BaseSerializer):

#     serviceCategory = serializers.BooleanField(source='service_category')

#     class Meta:
#         """Defining serializer meta data."""

#         model = Category
#         fields = ('serviceCategory', 'name', 'slug')


class ChoiceSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    # @cached
    def _simplified(self, obj):
        return {'uid': obj.uid,
                'choice': obj.choice,
                'votes': obj.votes,
                'order': obj.order,
                'percentage': self.get_percentage(obj)
                }

    def get_percentage(self, obj):
        if obj.votes:
            sum_of_votes = obj.post.choices.aggregate(sum_votes=Sum('votes'))['sum_votes']
            return (float(obj.votes) / float(sum_of_votes)) * 100
        return 0


# class ChoiceSerializer(serializers.ModelSerializer, BaseSerializer):
#
#     percentage = serializers.SerializerMethodField()
#
#     class Meta:
#         model = Choice
#         fields = ['uid', 'choice', 'votes', 'order', 'percentage']
#
#     def get_percentage(self, obj):
#         if obj.votes:
#             sum_of_votes = obj.post.choices.aggregate(sum_votes=Sum('votes'))['sum_votes']
#             return (float(obj.votes) / float(sum_of_votes)) * 100
#         return 0


# class VoteSerializer(serializers.ModelSerializer, BaseSerializer):

#     choice = ChoiceSerializer()

#     class Meta:
#         model = Vote
#         fields = "__all__"


class VoteSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {'uid': obj.uid,
                'user': obj.user_id,
                'created': obj.created,
                'choice': ChoiceSerializer(obj.choice).data
                }


class PostSerializer(BaseModelSerializer):

    def _summarized(self, obj):

        data = {
            'my_relations': self.get_my_relations(obj),
            'new_post': self.check_new_post(obj),
        }

        data.update(obj.get_serialized_data)
        # data.update(self.get_members_info(obj))
        data.update(self.generic_info(obj))
        if 'attachment_details' not in data:
            data['attachment_details'] = obj.attachment_details
        return data

    @cached(timeout=1800)
    def generic_info(self, obj):
        data = obj.get_serialized_data
        data['created'] = obj.created
        data['starts'] = obj.starts
        data['ends'] = obj.ends
        data['welcome_count'] = None
        if self.get_welcome_count(obj):
            data['welcome_count'] = self.get_welcome_count(obj)
        data['votes_formatted'] = self.get_votes_formatted(obj)
        data['likes_count'] = self.get_likes_count(obj)
        data['state'] = obj.States.to_slug(obj.state)
        data['view_count'] = obj.visited_users.all().count()
        return data

    @cached
    def _simplified(self, obj):
        return {
            'uid': obj.uid,
            'author': obj.get_author,
            'network': obj.network_id,
            'channel': obj.channel.simplified if obj.channel_id else None,
            'share_url': obj.share_url,
            'title': obj.title,
            'body': obj.body,
            'custom_privacy': obj.formatted_custom_privacy,
            'content_privacy': obj.content_privacy,
            'created': obj.created
        }

    def check_new_post(self, obj):
        if self.member and self.member.posts_last_seen and self.member.posts_last_seen < obj.modified:
            return True
        return False
        # return True if getattr(obj, 'posts_last_seen', False) else False

    def get_welcome_count(self, obj):
        if obj.welcome_post:
            if obj.attachments.filter(type=PostAttachment.AttachmentTypes.MEMBER.value).exists():

                if Welcome.objects.filter(
                    user=self.user, content_uid__in=obj.attachments.filter(
                        type=PostAttachment.AttachmentTypes.MEMBER.value).values_list(
                        'member_id')).values('uid').first():
                    setattr(obj, 'rel_welcome', Welcome.objects.filter(
                        user=self.user, content_uid__in=obj.attachments.filter(
                            type=PostAttachment.AttachmentTypes.MEMBER.value).values_list(
                            'member_id')).values('uid').first()['uid'])

                content = obj.attachments.filter(
                    type=PostAttachment.AttachmentTypes.MEMBER.value).select_related('member').only(
                    'member__uid').first()
                member = content.member
                rel_welcome = getattr(obj, 'rel_welcome', None)
                if rel_welcome:
                    welcome = Welcome.for_content(member).exclude(uid=rel_welcome).select_related('user').only(
                        'user__username', 'user__first_name', 'user__last_name').first()
                    if welcome:
                        return {'user': get_user_full_name(welcome.user), 'count': Welcome.for_content(member).count()}
                return {'count': Welcome.for_content(member).count()}
        return None

    def get_my_relations(self, obj):
        d = self.get_vote_and_choice(obj)
        if d:
            setattr(obj, 'rel_vote', d['vote'])
            setattr(obj, 'rel_choice', d['choice'])
        setattr(obj, 'rel_reminder', self.get_reminder(obj))
        setattr(obj, 'rel_like', self.get_like(obj))

        return {
            'rsvp': getattr(obj, 'rel_rsvp', None),
            'like': getattr(obj, 'rel_like', None),
            'flagged': getattr(obj, 'rel_flagged', None),
            'attending': getattr(obj, 'rel_rsvp_attend', None),
            'welcome': getattr(obj, 'rel_welcome', None),
            'vote': getattr(obj, 'rel_vote', None),
            'choice': getattr(obj, 'rel_choice', None),
            'muted': getattr(obj, 'rel_muted', None),
            'reminder': getattr(obj, 'rel_reminder', None)
        }

    def get_vote_and_choice(self, obj):
        if obj.type == Post.Types.QUESTION.value:
            data = Vote.objects.filter(user=self.user, choice__post=obj).values('uid', 'choice_id').first()
            if data:
                return {
                    'vote': data['uid'], 'choice': data['choice_id']
                }
        return None

    def get_like(self, obj):
        if Like.objects.filter(user=self.user, post=obj).values('uid').first():
            return Like.objects.filter(user=self.user, post=obj).values('uid').first()['uid']
        return None

    def get_reminder(self, obj):
        if Reminder.for_content(obj).filter(user=self.user).exists():
            return Reminder.for_content(obj).filter(user=self.user).values('uid').first()['uid']
        return None

    def get_likes_count(self, obj):
        if not obj.likes.count():
            return {'count': 0}
        rel_like = getattr(obj, 'rel_like', None)
        if rel_like:
            like = obj.likes.exclude(uid=rel_like).select_related('user').only(
                'user__username', 'user__first_name', 'user__last_name').first()
            if like:
                return {'user': get_user_full_name(like.user), 'count': obj.likes.count()}
        else:
            like = obj.likes.select_related('user').only(
                'user__username', 'user__first_name', 'user__last_name').first()
            if like:
                return {'user': get_user_full_name(like.user), 'count': obj.likes.count()}
        return {'count': obj.likes.count()}

    @cached
    def get_votes_formatted(self, obj):
        if obj.type == Post.Types.QUESTION.value:
            votes = obj.choices.aggregate(sum_votes=Sum('votes'))['sum_votes']
            if votes == 1:
                formatted_value = _('%s Vote') % votes
            else:
                formatted_value = _('%s Votes') % votes
            if obj.content_privacy:
                content_privacy = obj.content_privacy
                if content_privacy.get('role'):
                    role = content_privacy.get('role')
                    if Role.objects.filter(slug=role).exists():
                        role = Role.objects.filter(slug=role).values('name').first()['name']
                    else:
                        role = role.title()
                    formatted_value += _(' - Open to %s') % role
                elif content_privacy.get('department'):
                    department = Department.objects.filter(
                        uid=content_privacy.get('department')).values('name').first()['name'] \
                        if Department.objects.filter(
                        uid=content_privacy.get('department')).exists() else None
                    formatted_value += _(' - Open to %s') % department
                elif content_privacy.get('classmates'):
                    year, *department = content_privacy.get('classmates').split('-')
                    department = '-'.join(department)
                    department = Department.objects.filter(
                        uid=department).values('name').first()['name'] if Department.objects.filter(
                        uid=department).exists() else None
                    year_department = '%s-%s' % (year, department)
                    formatted_value += _(' - Open to %s') % year_department
                elif content_privacy.get('location'):
                    location_uid = content_privacy.get('location')
                    location = City.objects.filter(
                        uid=location_uid).values('name').first()['name'] if City.objects.filter(
                        uid=location_uid).exists() else None
                    formatted_value += _(' - Open to %s') % location
            elif obj.channel_id:
                formatted_value = _('%(vote)s Votes - Open to %(channel)s') % {
                    'vote': votes, 'channel': obj.channel.name}
            else:
                if obj.custom_privacy:
                    formatted_value = _('%s Votes - Open to you') % votes
                else:
                    formatted_value = _('%s Votes - Open to everyone') % votes
            return formatted_value
        return None

    # def get_price(self, obj):
    #     return {
    #         'sellPrice': float(obj.price_high) if obj.price_high else 0,
    #         'fixed': obj.fixed_price
    #     }

    # @cached(timeout=43200)
    # def get_members_info(self, obj):
    #     return {
    #         'active_members': self.get_active_members(obj),
    #         'total_members': self.get_total_members(obj)
    #     }

    # def get_privacy(self, obj):
    #     return formatted_privacy_settings(obj)

    # def get_hashtags(self, obj):
    #     from hashtags.serializers import HashTagSerializer
    #     return HashTagSerializer(obj.tags.all(), many=True, read_only=True).data

    # def get_total_vote_count(self, obj):
    #     if obj.choices.exists():
    #         return obj.choices.aggregate(sum_votes=Sum('votes'))['sum_votes']
    #     return 0

    # def get_rsvp_count(self, obj):
    #     if obj.type == Post.Types.EVENT.value:
    #         return obj.rsvps.count()
    #     return 0

    # @cached
    # def get_rsvp_no_count(self, obj):
    #     if obj.type == Post.Types.EVENT.value:
    #         return obj.rsvps.filter(attending=0).count()
    #     return 0

    # @cached
    # def get_rsvp_maybe_count(self, obj):
    #     if obj.type == Post.Types.EVENT.value:
    #         return obj.rsvps.filter(attending=2).count()
    #     return 0

    # @cached
    # def get_rsvp_yes_count(self, obj):
    #     if obj.type == Post.Types.EVENT.value:
    #         return obj.rsvps.filter(attending=1).count()
    #     return 0

    # @cached
    # def get_last_comments(self, obj):
    #     if obj.last_comment_id:
    #         return CommentSerializer(instance=obj.last_comment).data
    #     return None

    # def get_post_type(self, obj):
    #     return obj.Types.to_slug(obj.type)

    # @cached
    # def get_todolist(self, obj):
    #     if obj.folder_id:
    #         todo_uids = FolderContents.objects.filter(
    #             folder_id=obj.folder,
    #             content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
    #         todos = ToDo.objects.filter(uid__in=todo_uids)
    #         summarized = {
    #             'repeat_cycle': Folder.RepeatCycles.to_slug(obj.folder.repeat_cycle)
    #             if obj.folder.repeat_cycle else None,
    #             'name': obj.folder.name,
    #             'uid': obj.folder_id,
    #             'openTodos': todos.filter(status=Issue.Status.OPEN.value).count(),
    #             # 'closedTodos': todos.filter(status=Issue.Status.CLOSED.value).count(),
    #             'one_off': obj.folder.one_off if obj.folder.repeat_cycle == Folder.RepeatCycles.ONE_OFF.value else None
    #         }
    #         if obj.folder.repeat_cycle == Folder.RepeatCycles.DAILY.value:
    #             end = obj.created
    #             summarized['closedTodos'] = todos.filter(
    #                 status=Issue.Status.CLOSED.value, closed_date__date=end.date()).count()
    #         elif obj.folder.repeat_cycle == Folder.RepeatCycles.WEEKLY.value:
    #             end = obj.created + timedelta(days=5)
    #             summarized['closedTodos'] = todos.filter(
    #                 status=Issue.Status.CLOSED.value, closed_date__date__range=[obj.created.date(), end.date()]).count()
    #         elif obj.folder.repeat_cycle == Folder.RepeatCycles.MONTHLY.value:
    #             end = obj.created + timedelta(days=30)
    #             summarized['closedTodos'] = todos.filter(
    #                 status=Issue.Status.CLOSED.value, closed_date__date__range=[obj.created.date(), end.date()]).count()
    #         else:
    #             summarized['closedTodos'] = todos.filter(status=Issue.Status.CLOSED.value).count()
    #         summarized['totalCount'] = summarized['closedTodos'] + \
    #             summarized['openTodos']
    #         return summarized
    #     return None

    # @cached
    # def get_choices(self, obj):
    #     if obj.choices.exists():
    #         return ChoiceSerializer(obj.choices.all(), many=True).data
    #     return None

    # @cached
    # def get_location_name(self, obj):
    #     if obj.city_id:
    #         return obj.city.name
    #     if obj.venue_name:
    #         return obj.venue_name
    #     if obj.attachments.filter(type=PostAttachment.AttachmentTypes.LOCATION.value, location__isnull=False).exists():
    #         return obj.attachments.filter(
    #             type=PostAttachment.AttachmentTypes.LOCATION.value,
    #             location__isnull=False).values('location__name').first()['location__name']
    #     return None