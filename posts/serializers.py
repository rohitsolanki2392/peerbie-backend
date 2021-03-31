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
from generic.models import Welcome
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

    @cached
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
        data = self.cacheable_data(obj)

        data.update({
              'comment_count': obj.comments.count(),
              'welcome_count': self.get_welcome_count(obj),
              'my_relations': self.get_my_relations(obj),
              'total_vote_count': self.get_total_vote_count(obj),
              'rsvp_count': self.get_rsvp_count(obj),
              'rsvp_maybe_count':self.get_rsvp_maybe_count(obj),
              'rsvp_no_count': self.get_rsvp_no_count(obj),
              'rsvp_yes_count': self.get_rsvp_yes_count(obj),
              'last_comments': self.get_last_comments(obj),
            })

        return data

    @cached
    def cacheable_data(self, obj):
        from users.serializers import UserSerializer
        return {'uid': obj.uid,
                'author': obj.get_author,
                'network': obj.network_id,
                'body': obj.body,
                'commentable': obj.commentable,
                'condition': Post.ConditionType.to_slug(obj.condition),
                'created': obj.created,
                'custom_privacy': obj.formatted_custom_privacy,
                'duration': obj.duration,
                'ends': obj.ends,
                'join_url': obj.join_url,
                'meeting_id': obj.meeting_id,
                'meeting_password': obj.meeting_password,
                'meeting_status': obj.meeting_status,
                'mentioned_users': UserSerializer(obj.mentioned_users.select_related('profile'
                                                                                     ).prefetch_related(
                    'profile__images').all(), many=True, property='simplified').data,
                'pinned_post': obj.get_pinned_post,
                'rating': obj.rating,
                # # 'recurrence',
                'share_url': obj.share_url,
                'shareable': obj.shareable,
                'show_results': obj.show_results,
                'start_url': obj.start_url,
                'starts': obj.starts,
                'state': obj.state,
                'title': obj.title,
                'hashtags': self.get_hashtags(obj),
                'new_post': self.check_new_post(obj),
                'price': self.get_price(obj),
                'channel': obj.channel.simplified if obj.channel_id else None,
                'privacy': self.get_privacy(obj),
                'likes_count': self.get_likes_count(obj),
                'attachment_details': obj.attachment_details,
                'content_privacy': obj.content_privacy,
                'type': obj.category.slug,
                'post_type': self.get_post_type(obj),
                'todolist': self.get_todolist(obj),
                'choices': self.get_choices(obj),

                # # # needs optimisation
                'location_name': self.get_location_name(obj),
                'votes_formatted': self.get_votes_formatted(obj),
                # 'image',
                'active_members': self.get_active_members(obj),
                'total_members': self.get_total_members(obj)
                }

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

    def get_privacy(self, obj):
        return formatted_privacy_settings(obj)

    def get_hashtags(self, obj):
        from hashtags.serializers import HashTagSerializer
        return HashTagSerializer(obj.tags.all(), many=True, read_only=True).data

    def check_new_post(self, obj):
        return True if getattr(obj, 'posts_last_seen', False) else False    
          
    def get_price(self, obj):
        return {
            'sellPrice': float(obj.price_high) if obj.price_high else 0,
            'fixed': obj.fixed_price
        }  

    def get_welcome_count(self, obj):
        if obj.welcome_post:
            if obj.attachments.filter(type=PostAttachment.AttachmentTypes.MEMBER.value).exists():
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

    def get_total_vote_count(self, obj):
        if obj.choices.exists():
            return obj.choices.aggregate(sum_votes=Sum('votes'))['sum_votes']
        return 0

    def get_likes_count(self, obj):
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

    def get_rsvp_count(self, obj):
        if obj.type == Post.Types.EVENT.value:
            return obj.rsvps.count()
        return 0

    # @cached
    def get_rsvp_no_count(self, obj):
        if obj.type == Post.Types.EVENT.value:
            return obj.rsvps.filter(attending=0).count()
        return 0

    # @cached
    def get_rsvp_maybe_count(self, obj):
        if obj.type == Post.Types.EVENT.value:
            return obj.rsvps.filter(attending=2).count()
        return 0

    # @cached
    def get_rsvp_yes_count(self, obj):
        if obj.type == Post.Types.EVENT.value:
            return obj.rsvps.filter(attending=1).count()
        return 0

    @cached
    def get_last_comments(self, obj):
        if obj.last_comment_id:
            return CommentSerializer(instance=obj.last_comment).data
        return None

    def get_post_type(self, obj):
        return obj.Types.to_slug(obj.type)

    @cached
    def get_todolist(self, obj):
        if obj.folder_id:
            todo_uids = FolderContents.objects.filter(
                folder_id=obj.folder,
                content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
            todos = ToDo.objects.filter(uid__in=todo_uids)
            summarized = {
                'repeat_cycle': Folder.RepeatCycles.to_slug(obj.folder.repeat_cycle)
                if obj.folder.repeat_cycle else None,
                'name': obj.folder.name,
                'uid': obj.folder_id,
                'openTodos': todos.filter(status=Issue.Status.OPEN.value).count(),
                # 'closedTodos': todos.filter(status=Issue.Status.CLOSED.value).count(),
                'one_off': obj.folder.one_off if obj.folder.repeat_cycle == Folder.RepeatCycles.ONE_OFF.value else None
            }
            if obj.folder.repeat_cycle == Folder.RepeatCycles.DAILY.value:
                end = obj.created
                summarized['closedTodos'] = todos.filter(
                    status=Issue.Status.CLOSED.value, closed_date__date=end.date()).count()
            elif obj.folder.repeat_cycle == Folder.RepeatCycles.WEEKLY.value:
                end = obj.created + timedelta(days=5)
                summarized['closedTodos'] = todos.filter(
                    status=Issue.Status.CLOSED.value, closed_date__date__range=[obj.created.date(), end.date()]).count()
            elif obj.folder.repeat_cycle == Folder.RepeatCycles.MONTHLY.value:
                end = obj.created + timedelta(days=30)
                summarized['closedTodos'] = todos.filter(
                    status=Issue.Status.CLOSED.value, closed_date__date__range=[obj.created.date(), end.date()]).count()
            else:
                summarized['closedTodos'] = todos.filter(status=Issue.Status.CLOSED.value).count()
            summarized['totalCount'] = summarized['closedTodos'] + \
                summarized['openTodos']
            return summarized
        return None

    @cached
    def get_choices(self, obj):
        if obj.type == Post.Types.QUESTION.value:
            return ChoiceSerializer(obj.choices.all(), many=True).data
        return None

    @cached
    def get_location_name(self, obj):
        if obj.city_id:
            return obj.city.name
        if obj.venue_name:
            return obj.venue_name
        if obj.attachments.filter(type=PostAttachment.AttachmentTypes.LOCATION.value, location__isnull=False).exists():
            return obj.attachments.filter(
                type=PostAttachment.AttachmentTypes.LOCATION.value,
                location__isnull=False).values('location__name').first()['location__name']
        return None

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

    @cached
    def get_active_members(self, obj):
        return UserActivityLog.objects.filter(
            post=obj, start_time__date=obj.created.date(),
            network=obj.network, end_time__isnull=True).count()

    @cached
    def get_total_members(self, obj):
        return UserActivityLog.objects.filter(
            post=obj, start_time__date=obj.created.date(), network=obj.network).count()

# class PostSerializer(serializers.ModelSerializer, BaseSerializer):
#     author = serializers.JSONField(source='get_author')
#     comment_count = serializers.SerializerMethodField()
#     hashtags = serializers.SerializerMethodField()
#     new_post = serializers.SerializerMethodField(method_name='check_new_post', read_only=True)
#     price = serializers.SerializerMethodField()
#     post_type = serializers.SerializerMethodField()
#     condition = serializers.SerializerMethodField()
#     state = serializers.SerializerMethodField()
#     type = serializers.CharField(source='category.slug')
#     total_vote_count = serializers.SerializerMethodField()
#     my_relations = serializers.SerializerMethodField()
#     last_comments = serializers.SerializerMethodField()
#     likes_count = serializers.SerializerMethodField()
#     welcome_count = serializers.SerializerMethodField()
#     todolist = serializers.SerializerMethodField()
#     choices = serializers.SerializerMethodField()
#     votes_formatted = serializers.SerializerMethodField()
#     custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
#     title = serializers.CharField(source='title_with_category')
#     location_name = serializers.SerializerMethodField()
#     privacy = serializers.SerializerMethodField()
#     rsvp_count = serializers.SerializerMethodField()
#     rsvp_maybe_count = serializers.SerializerMethodField()
#     rsvp_no_count = serializers.SerializerMethodField()
#     rsvp_yes_count = serializers.SerializerMethodField()
#     # welcome_post = serializers.SerializerMethodField()
#     channel = serializers.SerializerMethodField()
#     choices = ChoiceSerializer(many=True)
#     mentioned_users = serializers.SerializerMethodField()
#     # image = serializers.SerializerMethodField()
#     active_members = serializers.SerializerMethodField()
#     total_members = serializers.SerializerMethodField()
#     pinned_post = serializers.BooleanField(source='get_pinned_post')

#     class Meta:
#         model = Post
#         fields = ('uid',
#                   'author',
#                   'network',
#                   'comment_count',
#                   'body',
#                   'commentable',
#                   'condition',
#                   'created',
#                   'custom_privacy',
#                   'duration',
#                   'ends',
#                   'join_url',
#                   'meeting_id',
#                   'meeting_password',
#                   'meeting_status',
#                   'mentioned_users',
#                   'pinned_post',
#                   'rating',
#                   # # 'recurrence',
#                   'share_url',
#                   'shareable',
#                   'show_results',
#                   'start_url',
#                   'starts',
#                   'state',
#                   'title',
#                   'hashtags',
#                   'new_post',
#                   'price',
#                   'channel',
#                   'welcome_post',
#                   'my_relations',
#                   'privacy',
#                   'total_vote_count',
#                   'likes_count',
#                   'rsvp_count',
#                   'rsvp_maybe_count',
#                   'rsvp_no_count',
#                   'rsvp_yes_count',
#                   # # 'url',
#                   'attachment_details',
#                   'last_comments',
#                   'content_privacy',
#                   'type',
#                   'post_type',
#                   'todolist',
#                   'choices',

#                   # # # needs optimisation
#                   'welcome_count',
#                   'location_name',
#                   'votes_formatted',
#                   # 'image',
#                   'active_members',
#                   'total_members'
#                   )

#     def check_new_post(self, obj):
#         return True if getattr(obj, 'posts_last_seen', False) else False

#     # @cached
#     def get_rsvp_count(self, obj):
#         if obj.type == Post.Types.EVENT.value:
#             return obj.rsvps.count()
#         return 0

#     @cached
#     def get_channel(self, obj):
#         if obj.channel_id:
#             return obj.channel.simplified
#         return None

#     @cached
#     def get_total_members(self, obj):
#         return UserActivityLog.objects.filter(
#             post=obj, start_time__date=obj.created.date(), network=obj.network).count()

#     @cached
#     def get_active_members(self, obj):
#         return UserActivityLog.objects.filter(
#             post=obj, start_time__date=obj.created.date(),
#             network=obj.network, end_time__isnull=True).count()

#     @cached
#     def get_privacy(self, obj):
#         return formatted_privacy_settings(obj)

#     # @cached
#     def get_total_vote_count(self, obj):
#         if obj.choices.exists():
#             return obj.choices.aggregate(sum_votes=Sum('votes'))['sum_votes']
#         return 0

#     # @cached
#     def get_rsvp_yes_count(self, obj):
#         if obj.type == Post.Types.EVENT.value:
#             return obj.rsvps.filter(attending=1).count()
#         return 0

#     # @cached
#     def get_rsvp_no_count(self, obj):
#         if obj.type == Post.Types.EVENT.value:
#             return obj.rsvps.filter(attending=0).count()
#         return 0

#     # @cached
#     def get_rsvp_maybe_count(self, obj):
#         if obj.type == Post.Types.EVENT.value:
#             return obj.rsvps.filter(attending=2).count()
#         return 0

#     # @cached
#     # def get_image(self, obj):
#     #     if obj.upload_id:
#     #         return obj.upload.serialized_data
#     #     return None

#     # @cached
#     def get_votes_formatted(self, obj):
#         if obj.type == Post.Types.QUESTION.value:
#             votes = obj.choices.aggregate(sum_votes=Sum('votes'))['sum_votes']
#             if votes == 1:
#                 formatted_value = _('%s Vote') % votes
#             else:
#                 formatted_value = _('%s Votes') % votes
#             if obj.content_privacy:
#                 content_privacy = obj.content_privacy
#                 if content_privacy.get('role'):
#                     role = content_privacy.get('role')
#                     if Role.objects.filter(slug=role).exists():
#                         role = Role.objects.filter(slug=role).values('name').first()['name']
#                     else:
#                         role = role.title()
#                     formatted_value += _(' - Open to %s') % role
#                 elif content_privacy.get('department'):
#                     department = Department.objects.filter(
#                         uid=content_privacy.get('department')).values('name').first()['name'] \
#                         if Department.objects.filter(
#                         uid=content_privacy.get('department')).exists() else None
#                     formatted_value += _(' - Open to %s') % department
#                 elif content_privacy.get('classmates'):
#                     year, *department = content_privacy.get('classmates').split('-')
#                     department = '-'.join(department)
#                     department = Department.objects.filter(
#                         uid=department).values('name').first()['name'] if Department.objects.filter(
#                         uid=department).exists() else None
#                     year_department = '%s-%s' % (year, department)
#                     formatted_value += _(' - Open to %s') % year_department
#                 elif content_privacy.get('location'):
#                     location_uid = content_privacy.get('location')
#                     location = City.objects.filter(
#                         uid=location_uid).values('name').first()['name'] if City.objects.filter(
#                         uid=location_uid).exists() else None
#                     formatted_value += _(' - Open to %s') % location
#             elif obj.channel_id:
#                 formatted_value = _('%(vote)s Votes - Open to %(channel)s') % {
#                     'vote': votes, 'channel': obj.channel.name}
#             else:
#                 if obj.custom_privacy:
#                     formatted_value = _('%s Votes - Open to you') % votes
#                 else:
#                     formatted_value = _('%s Votes - Open to everyone') % votes
#             return formatted_value
#         return None

#     @cached
#     def get_location_name(self, obj):
#         if obj.city_id:
#             return obj.city.name
#         if obj.venue_name:
#             return obj.venue_name
#         if obj.attachments.filter(type=PostAttachment.AttachmentTypes.LOCATION.value, location__isnull=False).exists():
#             return obj.attachments.filter(
#                 type=PostAttachment.AttachmentTypes.LOCATION.value,
#                 location__isnull=False).values('location__name').first()['location__name']
#         return None

#     @cached
#     def get_price(self, obj):
#         return {
#             'sellPrice': float(obj.price_high) if obj.price_high else 0,
#             'fixed': obj.fixed_price
#         }

#     @cached
#     def get_condition(self, obj):
#         return Post.ConditionType.to_slug(obj.condition)

#     @cached
#     def get_state(self, obj):
#         return Post.States.to_slug(obj.state)

#     # @cached
#     def get_comment_count(self, obj):
#         return obj.comments.count()

#     def get_my_relations(self, obj):
#         return {
#             'rsvp': getattr(obj, 'rel_rsvp', None),
#             'like': getattr(obj, 'rel_like', None),
#             'flagged': getattr(obj, 'rel_flagged', None),
#             'attending': getattr(obj, 'rel_rsvp_attend', None),
#             'welcome': getattr(obj, 'rel_welcome', None),
#             'vote': getattr(obj, 'rel_vote', None),
#             'choice': getattr(obj, 'rel_choice', None),
#             'muted': getattr(obj, 'rel_muted', None),
#             'reminder': getattr(obj, 'rel_reminder', None)
#         }

#     @cached
#     def get_last_comments(self, obj):
#         if obj.last_comment_id:
#             return CommentSerializer(instance=obj.last_comment, read_only=True).data
#         return None

#     # @cached
#     # def get_choices(self, obj):
#     #     if obj.type == Post.Types.QUESTION.value:
#     #         return ChoiceSerializer(obj.choices.all(), many=True)
#     #     return None

#     # def get_last_likes(self, obj):
#     #     like = obj.likes.first()
#     #     return LikeSerializer(instance=like).data

#     @cached
#     def get_likes_count(self, obj):
#         rel_like = getattr(obj, 'rel_like', None)
#         if rel_like:
#             like = obj.likes.exclude(uid=rel_like).select_related('user').only(
#                 'user__username', 'user__first_name', 'user__last_name').first()
#             if like:
#                 return {'user': get_user_full_name(like.user), 'count': obj.likes.count()}
#         else:
#             like = obj.likes.select_related('user').only(
#                 'user__username', 'user__first_name', 'user__last_name').first()
#             if like:
#                 return {'user': get_user_full_name(like.user), 'count': obj.likes.count()}
#         return {'count': obj.likes.count()}

#     # @cached
#     def get_welcome_count(self, obj):
#         if obj.welcome_post:
#             if obj.attachments.filter(type=PostAttachment.AttachmentTypes.MEMBER.value).exists():
#                 content = obj.attachments.filter(
#                     type=PostAttachment.AttachmentTypes.MEMBER.value).select_related('member').only(
#                     'member__uid').first()
#                 member = content.member
#                 rel_welcome = getattr(obj, 'rel_welcome', None)
#                 if rel_welcome:
#                     welcome = Welcome.for_content(member).exclude(uid=rel_welcome).select_related('user').only(
#                         'user__username', 'user__first_name', 'user__last_name').first()
#                     if welcome:
#                         return {'user': get_user_full_name(welcome.user), 'count': Welcome.for_content(member).count()}
#                 return {'count': Welcome.for_content(member).count()}
#         return None

#     @cached
#     def get_post_type(self, obj):
#         return obj.Types.to_slug(obj.type)

#     @cached
#     def get_todolist(self, obj):
#         summarized = {}
#         if obj.folder_id:
#             todo_uids = FolderContents.objects.filter(
#                 folder_id=obj.folder,
#                 content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
#             todos = ToDo.objects.filter(uid__in=todo_uids)
#             summarized = {
#                 'repeat_cycle': Folder.RepeatCycles.to_slug(obj.folder.repeat_cycle)
#                 if obj.folder.repeat_cycle else None,
#                 'name': obj.folder.name,
#                 'uid': obj.folder_id,
#                 'openTodos': todos.filter(status=Issue.Status.OPEN.value).count(),
#                 'closedTodos': todos.filter(status=Issue.Status.CLOSED.value).count(),
#                 'one_off': obj.folder.one_off if obj.folder.repeat_cycle == Folder.RepeatCycles.ONE_OFF.value else None
#             }
#             if obj.folder.repeat_cycle == Folder.RepeatCycles.DAILY.value:
#                 end = obj.created
#                 summarized['closedTodos'] = todos.filter(
#                     status=Issue.Status.CLOSED.value, closed_date__date=end.date()).count()
#             elif obj.folder.repeat_cycle == Folder.RepeatCycles.WEEKLY.value:
#                 end = obj.created + timedelta(days=5)
#                 summarized['closedTodos'] = todos.filter(
#                     status=Issue.Status.CLOSED.value, closed_date__date__range=[obj.created.date(), end.date()]).count()
#             elif obj.folder.repeat_cycle == Folder.RepeatCycles.MONTHLY.value:
#                 end = obj.created + timedelta(days=30)
#                 summarized['closedTodos'] = todos.filter(
#                     status=Issue.Status.CLOSED.value, closed_date__date__range=[obj.created.date(), end.date()]).count()
#             summarized['totalCount'] = summarized['closedTodos'] + \
#                 summarized['openTodos']
#             return summarized
#         return None

#     # @cached
#     # def get_author(self, obj):
#     #     from users.serializers import UserSerializer
#     #     # from networks.models import Network
#     #     # network = Network.objects.filter(uid=obj.network_id).only('uid', 'name').first()
#     #     return UserSerializer.get_serialized_user(obj.author, network=obj.network, user=obj.author)
#     #     # return UserSerializer(instance=obj.author, network=obj.network, user=obj.author, read_only=True).data

#     @cached
#     def get_mentioned_users(self, obj):
#         from users.serializers import UserSerializer, SimplifiedUserSerializer
#         return [SimplifiedUserSerializer.get_serialized_user(user) for user in obj.mentioned_users.select_related('profile').prefetch_related(
#                     'profile__images').all()]
#         # return UserSerializer(
#         #     obj.mentioned_users.all().select_related('profile').prefetch_related('profile__images'),
#         #     many=True, network=obj.network or obj.network, read_only=True).data

#     @cached
#     def get_hashtags(self, obj):
#         from hashtags.serializers import HashTagSerializer
#         return HashTagSerializer(obj.tags.all(), many=True, read_only=True).data
