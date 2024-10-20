import datetime

# from django.db.models.functions import Now
from django.core.management.base import BaseCommand
from django.utils.translation import ugettext as _
from django.db.models import Q


from utils.helpers import validate_assign_reward

# from utils.sql_helpers import ConvertToTimezone
# from utils.helpers import get_privacy_filtered_results
# from users.models import Profile
from networks.models import Member, UserActivityLog

# from folders.models import ToDoList
from generic.models import Comment
from issues.models import ToDo, Issue
from posts.models import Post
from generic.serializers import CommentSerializer

from notifications.models import InAppNotificationType


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        """Handle that runs management command."""
        return
        # for member in (
        #     Member.objects.filter(
        #         network__network_type=5, state=Member.States.Active.value
        #     )
        #     .exclude(member_role__role__slug="external")
        #     .exclude(user__profile__timezone__isnull=True)
        # ):
        #     user = member.user
        #     profile = user.profile
        #     network = member.network
        #     if not member.is_working_day:
        #         continue
        #     member_time = member.member_localized_time
        #     if member_time.hour >= member.network_work_start_hour:
        #         member.check_send_forgot_start_day_notification()
        #         member.check_send_create_todo_tasks()
        #     elif member_time.hour >= member.network_work_end_hour:
        #         member.check_send_pending_tasks_complete_notification()
        #         member.check_send_congrats_end_day_notification()
        #     elif member_time.hour >= member.network_work_end_hour + 2:
        #         member.check_send_forgot_end_day()
        #     elif member_time.hour >= 23:
        #
        #         start_day = member.has_started_day
        #         end_day = member.has_ended_day
        #         if start_day and not end_day:
        #             comments = Comment.objects.filter(
        #                 network=network,
        #                 created__gte=datetime.datetime.now()
        #                 - datetime.timedelta(minutes=30),
        #             ).exists()
        #             posts = Post.objects.filter(
        #                 network=network,
        #                 created__gte=datetime.datetime.now()
        #                 - datetime.timedelta(minutes=30),
        #             ).exists()
        #             todos = ToDo.objects.filter(
        #                 network=network,
        #                 created__gte=datetime.datetime.now()
        #                 - datetime.timedelta(minutes=30),
        #             ).exists()
        #             closed_todos = ToDo.objects.filter(
        #                 network=network,
        #                 closed_date__gte=datetime.datetime.now()
        #                 - datetime.timedelta(minutes=30),
        #             ).exists()
        #             issues = Issue.objects.filter(
        #                 network=network,
        #                 created__gte=datetime.datetime.now()
        #                 - datetime.timedelta(minutes=30),
        #             ).exists()
        #             if not any([posts, todos, issues, comments, closed_todos]):
        #                 for user_log in UserActivityLog.objects.filter(
        #                     user=user,
        #                     network=member.network,
        #                     start_time__date=profile.local_time.date(),
        #                 ):
        #                     last_seen = user_log.start_time
        #                     last_comment = (
        #                         Comment.objects.filter(
        #                             network=network, created__date=datetime.date.today()
        #                         )
        #                         .order_by("-created")
        #                         .first()
        #                     )
        #                     if last_comment and last_comment.created > last_seen:
        #                         last_seen = last_comment.created
        #
        #                     last_post = (
        #                         Post.objects.filter(
        #                             network=network, created__date=datetime.date.today()
        #                         )
        #                         .order_by("-created")
        #                         .first()
        #                     )
        #                     if last_post and last_post.created > last_seen:
        #                         last_seen = last_post.created
        #
        #                     last_post = (
        #                         Post.objects.filter(
        #                             network=network, created__date=datetime.date.today()
        #                         )
        #                         .order_by("-created")
        #                         .first()
        #                     )
        #                     if last_post and last_post.created > last_seen:
        #                         last_seen = last_post.created
        #
        #                     last_todo = (
        #                         ToDo.objects.filter(
        #                             network=network, created__date=datetime.date.today()
        #                         )
        #                         .order_by("-created")
        #                         .first()
        #                     )
        #                     if last_todo and last_todo.created > last_seen:
        #                         last_seen = last_todo.created
        #
        #                     last_issue = (
        #                         Issue.objects.filter(
        #                             network=network, created__date=datetime.date.today()
        #                         )
        #                         .order_by("-created")
        #                         .first()
        #                     )
        #                     if last_issue and last_issue.created > last_seen:
        #                         last_seen = last_issue.created
        #
        #                     last_todo = (
        #                         ToDo.objects.filter(
        #                             network=network,
        #                             closed_date__date=datetime.date.today(),
        #                         )
        #                         .order_by("-closed_date")
        #                         .first()
        #                     )
        #                     if last_todo and last_todo.closed_date > last_seen:
        #                         last_seen = last_todo.closed_date
        #
        #                     post = user_log.post
        #                     user_log.end_time = last_seen
        #                     # user_log.tasks_uids = []
        #
        #                     time_diff = user_log.end_time - user_log.start_time
        #                     total_hours = time_diff.seconds // 3600
        #                     total_minutes = (time_diff.seconds // 60) % 60
        #                     if len(str(total_minutes)) == 1:
        #                         total_minutes = "0%s" % total_minutes
        #                     total_time = "%s.%s hours" % (total_hours, total_minutes)
        #                     if total_hours == 0:
        #                         total_time = "%s minutes" % total_minutes
        #                     comment_text = _(
        #                         "Good Bye! I worked for %(total_time)s today and I have completed following tasks:"
        #                     ) % {"total_time": total_time}
        #                     queryset = ToDo.all_objects.filter(
        #                         network=network, open_date__lte=datetime.now()
        #                     ).filter(Q(assignee=user) | Q(assignee__isnull=True))
        #                     queryset = queryset.filter(
        #                         Q(uid__in=user_log.tasks_uids)
        #                         | Q(closed_date__date=datetime.now().date())
        #                     )
        #                     for todo in queryset:
        #                         comment_text += "\n • %s" % todo.title
        #                     user_log.save()
        #                     inappnotification_type = InAppNotificationType.objects.get(
        #                         slug="end-day"
        #                     )
        #                     if (
        #                         network.notification_settings
        #                         != network.NotificationSettings.NONE.value
        #                     ):
        #                         user_log.create_inappnotifications(
        #                             inappnotification_type
        #                         )
        #                     if post:
        #                         comment = Comment(
        #                             text=comment_text,
        #                             user=member.user,
        #                             network=member.network,
        #                             content=post,
        #                             post=post,
        #                         )
        #                         member_id = member.uid if member else None
        #                         comment.save()
        #                         post.summarized[
        #                             "active_members"
        #                         ] = UserActivityLog.objects.filter(
        #                             post=post,
        #                             start_time__date=post.created.date(),
        #                             network=network,
        #                             end_time__isnull=True,
        #                         ).count()
        #                         post.summarized[
        #                             "total_members"
        #                         ] = UserActivityLog.objects.filter(
        #                             post=post,
        #                             start_time__date=post.created.date(),
        #                             network=network,
        #                         ).count()
        #                         post.summarized["last_comments"] = CommentSerializer(
        #                             instance=comment
        #                         ).data
        #                         post.summarized["comment_count"] = post.comments.count()
        #                         post.save()
        #                         validate_assign_reward.delay(
        #                             instance_id=comment.uid,
        #                             instance_type="Comment",
        #                             slug="start-end-day",
        #                             member_id=member_id,
        #                             user_id=member.user.id,
        #                             network_id=network.uid,
        #                         )