import datetime
import pika
import json
from django.conf import settings
from django.db.models.functions import Now
from django.db.models import Sum, Q
from django.core.management.base import BaseCommand
from django.utils.translation import ugettext as _


from utils.helpers import validate_assign_reward
from utils.sql_helpers import ConvertToTimezone

# from utils.helpers import get_privacy_filtered_results
from users.models import Profile, ActivityLog
from networks.models import Member, UserActivityLog

# from folders.models import ToDoList
from generic.models import Comment
from issues.models import ToDo, Issue
from posts.models import Post
from generic.serializers import CommentSerializer

from notifications.models import InAppNotifications, InAppNotificationType


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        # Start the connection
        parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
        connection = pika.BlockingConnection(parameters)

        channel = connection.channel()
        channel.queue_declare(
            queue="socketio-queue", durable=True, exclusive=False, auto_delete=False
        )

        for profile in (
            Profile.objects.exclude(timezone__isnull=True)
            .annotate(local_time=ConvertToTimezone(Now(), "timezone"))
            .filter(
                local_time__hour__range=[9, 10],
                user__network_member__network__network_type=5,
                user__last_login__gte=datetime.datetime.now()
                - datetime.timedelta(days=60),
            )
            .select_related("user")
            .distinct()
        ):
            user = profile.user
            print("9-10", user)
            for member in Member.objects.filter(
                user=user, network__network_type=5
            ).exclude(member_role__role__slug="external"):
                if not member.is_working_day:
                    continue
                start_day = UserActivityLog.objects.filter(
                    user=user,
                    network=member.network_id,
                    start_time__date=profile.local_time.date(),
                ).exists()
                if (
                    ToDo.objects.filter(
                        user=user,
                        network=member.network_id,
                        status=ToDo.Status.OPEN.value,
                    ).exists()
                    and not start_day
                ):
                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="forgot-start-day"
                    )
                    if not InAppNotifications.objects.filter(
                        inappnotification_type=inappnotification_type,
                        user=user,
                        created__date=profile.local_time.date(),
                        network=member.network_id,
                    ).exists():
                        msg = InAppNotifications(
                            custom_privacy=[user.id],
                            inappnotification_type=inappnotification_type,
                            content=member,
                            user=user,
                            network_id=member.network_id,
                        )
                        msg.save()
                    print('Have you forgotten to take "Start-Day" action?')
                elif (
                    start_day
                    and not ToDo.objects.filter(
                        user=user,
                        network=member.network_id,
                        status=ToDo.Status.OPEN.value,
                    ).exists()
                ):
                    # todolists = ToDoList.objects.filter(network=member.network)
                    # todolists = get_privacy_filtered_results(member, todolists, member.user)
                    # if todolists:
                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="create-todo-tasks"
                    )
                    if not InAppNotifications.objects.filter(
                        inappnotification_type=inappnotification_type,
                        user=user,
                        created__date=profile.local_time.date(),
                        network=member.network_id,
                    ).exists():
                        msg = InAppNotifications(
                            custom_privacy=[user.id],
                            inappnotification_type=inappnotification_type,
                            content=member,
                            user=user,
                            network_id=member.network_id,
                        )
                        msg.save()
                    print("It's time to add some to-do tasks and get productive!")
            # profile.save()

        for profile in (
            Profile.objects.exclude(timezone__isnull=True)
            .annotate(local_time=ConvertToTimezone(Now(), "timezone"))
            .filter(
                local_time__hour__range=[19, 20],
                user__network_member__network__network_type=5,
                user__last_login__gte=datetime.datetime.now()
                - datetime.timedelta(days=60),
            )
            .select_related("user")
            .distinct()
        ):
            user = profile.user
            print("19-20", user)
            for member in Member.objects.filter(
                user=user, network__network_type=5
            ).exclude(member_role__role__slug="external"):
                if not member.is_working_day:
                    continue
                start_day = UserActivityLog.objects.filter(
                    user=user,
                    network=member.network_id,
                    start_time__date=profile.local_time.date(),
                ).exists()
                end_day = UserActivityLog.objects.filter(
                    user=user,
                    network=member.network_id,
                    start_time__date=profile.local_time.date(),
                    end_time__isnull=False,
                ).exists()
                if start_day and not end_day:
                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="forgot-end-day"
                    )
                    if not InAppNotifications.objects.filter(
                        inappnotification_type=inappnotification_type,
                        user=user,
                        created__date=profile.local_time.date(),
                        network=member.network_id,
                    ).exists():
                        msg = InAppNotifications(
                            custom_privacy=[user.id],
                            inappnotification_type=inappnotification_type,
                            content=member,
                            user=user,
                            network_id=member.network_id,
                        )
                        msg.save()
                    print('Have you forgotten to take "End-Day" action?')
            # profile.save()

        for profile in (
            Profile.objects.exclude(timezone__isnull=True)
            .annotate(local_time=ConvertToTimezone(Now(), "timezone"))
            .filter(
                local_time__hour__range=[17, 19],
                user__network_member__network__network_type=5,
                user__last_login__gte=datetime.datetime.now()
                - datetime.timedelta(days=60),
            )
            .select_related("user")
            .distinct()
        ):
            user = profile.user
            print("17-19", user)
            for member in Member.objects.filter(
                user=user, network__network_type=5
            ).exclude(member_role__role__slug="external"):
                if not member.is_working_day:
                    continue
                start_day = UserActivityLog.objects.filter(
                    user=user,
                    network=member.network_id,
                    start_time__date=profile.local_time.date(),
                ).exists()
                if start_day:
                    if not ToDo.objects.filter(
                        user=user,
                        network=member.network_id,
                        closed_date__date=datetime.datetime.now().date(),
                    ).exists():
                        inappnotification_type = InAppNotificationType.objects.get(
                            slug="pending-tasks-complete"
                        )
                        if not InAppNotifications.objects.filter(
                            inappnotification_type=inappnotification_type,
                            user=user,
                            created__date=profile.local_time.date(),
                            network=member.network_id,
                        ).exists():
                            msg = InAppNotifications(
                                custom_privacy=[user.id],
                                inappnotification_type=inappnotification_type,
                                content=member,
                                user=user,
                                network_id=member.network_id,
                            )
                            msg.save()
                        print("You have pending tasks to complete today")
                    elif ToDo.objects.filter(
                        user=user,
                        network=member.network_id,
                        closed_date__date=datetime.datetime.now().date(),
                    ).exists():
                        inappnotification_type = InAppNotificationType.objects.get(
                            slug="congrats-end-day"
                        )
                        if not InAppNotifications.objects.filter(
                            inappnotification_type=inappnotification_type,
                            user=user,
                            created__date=profile.local_time.date(),
                            network=member.network_id,
                        ).exists():
                            msg = InAppNotifications(
                                custom_privacy=[user.id],
                                inappnotification_type=inappnotification_type,
                                content=member,
                                user=user,
                                network_id=member.network_id,
                            )
                            msg.save()
                        validate_assign_reward.delay(
                            instance_id=member.uid,
                            instance_type="Member",
                            slug="congrats-end-day",
                            member_id=member.uid,
                            user_id=user.id,
                            network_id=member.network_id,
                        )
                        print("Good Job! You've achieved plenty today :)")
            # profile.save()

        for profile in (
            Profile.objects.exclude(timezone__isnull=True)
            .annotate(local_time=ConvertToTimezone(Now(), "timezone"))
            .filter(
                local_time__hour__gte=23,
                user__network_member__network__network_type=5,
                user__last_login__gte=datetime.datetime.now()
                - datetime.timedelta(days=60),
            )
            .select_related("user")
            .distinct()
        ):
            user = profile.user
            print("23", user)
            for member in (
                Member.objects.filter(user=user, network__network_type=5)
                .exclude(member_role__role__slug="external")
                .select_related("network")
            ):
                network = member.network
                if not member.is_working_day:
                    continue
                start_day = UserActivityLog.objects.filter(
                    user=user,
                    network=network,
                    start_time__date=profile.local_time.date(),
                ).exists()
                end_day = UserActivityLog.objects.filter(
                    user=user,
                    network=network,
                    start_time__date=profile.local_time.date(),
                    end_time__isnull=False,
                ).exists()
                if start_day and not end_day:
                    e = datetime.datetime.now() - datetime.timedelta(minutes=30)
                    comments = Comment.objects.filter(
                        user=user, network=network, created__gte=e
                    ).exists()
                    posts = Post.objects.filter(
                        author=user, network=network, created__gte=e
                    ).exists()
                    todos = ToDo.objects.filter(
                        user=user, network=network, created__gte=e
                    ).exists()
                    closed_todos = ToDo.objects.filter(
                        user=user, network=network, closed_date__gte=e
                    ).exists()
                    issues = Issue.objects.filter(
                        user=user, network=network, created__gte=e
                    ).exists()
                    if not any([posts, todos, issues, comments, closed_todos]):
                        tasks_uids = []
                        total_time = None
                        last_comment = (
                            Comment.objects.filter(
                                user=user,
                                network=network,
                                created__date=datetime.date.today(),
                            )
                            .order_by("-created")
                            .first()
                        )
                        last_post = (
                            Post.objects.filter(
                                author=user,
                                network=network,
                                created__date=datetime.date.today(),
                            )
                            .order_by("-created")
                            .first()
                        )

                        last_todo = (
                            ToDo.objects.filter(
                                user=user,
                                network=network,
                                created__date=datetime.date.today(),
                            )
                            .order_by("-created")
                            .first()
                        )

                        last_issue = (
                            Issue.objects.filter(
                                user=user,
                                network=network,
                                created__date=datetime.date.today(),
                            )
                            .order_by("-created")
                            .first()
                        )
                        last_todo = (
                            ToDo.objects.filter(
                                user=user,
                                network=network,
                                closed_date__date=datetime.date.today(),
                            )
                            .order_by("-closed_date")
                            .first()
                        )
                        for user_log in UserActivityLog.objects.filter(
                            user=user,
                            network=network,
                            start_time__date=profile.local_time.date(),
                            end_time__isnull=True,
                        ).select_related("post", "post__folder"):
                            last_seen = user_log.start_time

                            if last_comment and last_comment.created > last_seen:
                                last_seen = last_comment.created

                            if last_post and last_post.created > last_seen:
                                last_seen = last_post.created

                            if last_todo and last_todo.created > last_seen:
                                last_seen = last_todo.created

                            if last_issue and last_issue.created > last_seen:
                                last_seen = last_issue.created

                            if last_todo and last_todo.closed_date > last_seen:
                                last_seen = last_todo.closed_date

                            post = user_log.post
                            user_log.end_time = last_seen
                            # user_log.tasks_uids = []

                            time_diff = user_log.end_time - user_log.start_time
                            total_hours = time_diff.seconds // 3600
                            total_minutes = (time_diff.seconds // 60) % 60
                            if len(str(total_minutes)) == 1:
                                total_minutes = "0%s" % total_minutes
                            total_time = "%s.%s hours" % (total_hours, total_minutes)
                            if total_hours == 0:
                                total_time = "%s minutes" % total_minutes

                            comment_text = _(
                                "Good Bye! I worked for %(total_time)s today and I have completed following tasks:"
                            ) % {"total_time": total_time}
                            todo_uids = user_log.tasks_uids
                            if post and post.folder_id:
                                todo_uids.extend(
                                    ToDo.objects.filter(
                                        user=user,
                                        folder=post.folder,
                                        status=ToDo.Status.CLOSED.value,
                                        closed_date=datetime.date.today(),
                                    )
                                )
                            for todo in ToDo.objects.filter(uid__in=todo_uids).only(
                                "uid", "title"
                            ):
                                comment_text += "\n • %s" % todo.title
                                tasks_uids.append(todo.uid)
                            user_log.save()
                            inappnotification_type = InAppNotificationType.objects.get(
                                slug="end-day"
                            )
                            if (
                                network.notification_settings
                                != network.NotificationSettings.NONE.value
                            ):
                                user_log.create_inappnotifications(
                                    inappnotification_type
                                )
                            if post:
                                comment = Comment(
                                    text=comment_text,
                                    user=user,
                                    network=network,
                                    content=post,
                                    post=post,
                                )
                                member_id = member.uid if member else None
                                comment.save()
                                post.summarized[
                                    "active_members"
                                ] = UserActivityLog.objects.filter(
                                    post=post,
                                    start_time__date=post.created.date(),
                                    network=network,
                                    end_time__isnull=True,
                                ).count()
                                post.summarized[
                                    "total_members"
                                ] = UserActivityLog.objects.filter(
                                    post=post,
                                    start_time__date=post.created.date(),
                                    network=network,
                                ).count()
                                post.summarized["last_comments"] = CommentSerializer(
                                    instance=comment
                                ).data
                                post.summarized["comment_count"] = post.comments.count()
                                post.update_related_counts
                                post.save()
                                post.delete_from_cache()
                                if post.folder_id:
                                    post.folder.delete_from_cache()
                                validate_assign_reward.delay(
                                    instance_id=comment.uid,
                                    instance_type="Comment",
                                    slug="start-end-day",
                                    member_id=member_id,
                                    user_id=user.id,
                                    network_id=network.uid,
                                )

                            body = json.dumps(
                                {
                                    "type": "end-day",
                                    "memberId": str(member.uid),
                                    "networkId": str(network.uid),
                                }
                            )

                            channel.basic_publish(
                                exchange="", routing_key="socketio-queue", body=body
                            )

                        if total_time:
                            type_slug = "end_day"

                            queryset = ToDo.objects.filter(
                                network=member.network,
                                status=ToDo.Status.CLOSED.value,
                                closed_date__date=datetime.date.today(),
                            ).filter(
                                Q(user=member.user) | Q(assignee=member.user)
                            ).exclude(
                                ~Q(assignee=member.user) & Q(assignee__isnull=False)
                            ) | ToDo.all_objects.filter(
                                uid__in=tasks_uids
                            )

                            task_hours = queryset.aggregate(Sum("elapsed_time"))[
                                "elapsed_time__sum"
                            ]
                            log_text = _(
                                "%(total_tasks)s tasks--Day: %(total_time)s--Tasks: %(task_hours)s hours"
                            ) % {
                                "total_tasks": len(tasks_uids),
                                "total_time": total_time,
                                "task_hours": "{:0.2f}".format(task_hours)
                                if task_hours
                                else "0",
                            }
                            ActivityLog.create(
                                member, tasks_uids, type_slug=type_slug, text=log_text
                            )

        connection.close()
