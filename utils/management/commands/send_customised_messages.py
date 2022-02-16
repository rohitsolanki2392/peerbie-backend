# import datetime
import pika
import json
import sys
# from functools import reduce

# from django.urls import reverse
from django.conf import settings
# from django.db.models.functions import Now
from django.core.management.base import BaseCommand
from django.utils.translation import ugettext as _
from django.db.models import Q

from datetime import datetime, timedelta

# from utils.helpers import validate_assign_reward
# from utils.sql_helpers import ConvertToTimezone
# from utils.helpers import get_privacy_filtered_results
# from users.models import Profile
# from networks.models import Member, UserActivityLog
# from dateutil.relativedelta import relativedelta
from django.utils.log import getLogger

# from folders.models import ToDoList
# from generic.models import Comment
from issues.models import ToDo

logger = getLogger('custom_messages')


class Command(BaseCommand):

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""
        try:
            time_start = datetime.now()
            time_end = time_start + timedelta(minutes=10)
            queryset = ToDo.objects.filter(status=ToDo.Status.OPEN.value).filter(
                Q(estimated_time__range=[time_start, time_end]) |
                Q(start_time__range=[time_start, time_end]))
            if queryset.exists():
                for todo in queryset:
                    if todo.assignee:
                        user = todo.assignee
                    else:
                        user = todo.user
                    parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
                    connection = pika.BlockingConnection(parameters)

                    channel = connection.channel()
                    message = _("%(user)s, you have a task coming in 10 mins!" % {
                        "user": user.profile.get_full_name})
                    body = json.dumps({
                        "type": "custom-message", "message": message,
                        "userId": user.id,
                        "message2": "",
                        "slug": "upcoming-tasks",
                        "networkId": str(todo.network_id)})
                    channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
                    channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
                    connection.close()

            # for profile in Profile.objects.exclude(timezone__isnull=True).annotate(
            #         local_time=ConvertToTimezone(Now(), 'timezone')).filter(
            #         local_time__hour__gte=8).select_related('user').distinct():
            #     user = profile.user
            #     for member in Member.objects.filter(
            #             user=user, network__network_type=5).exclude(
            #             member_role__role__slug='external'):
            #         if member.network.week_days \
            #                 and datetime.date.today().weekday() not in member.network.week_days:
            #             continue

            #         start_day = UserActivityLog.objects.filter(
            #             user=user, network=member.network, start_time__date=profile.local_time.date()).exists()
            #         if ToDo.objects.filter(user=user, network=member.network, status=ToDo.Status.OPEN.value).exists() \
            #                 and not start_day:
            #             parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #             connection = pika.BlockingConnection(parameters)

            #             channel = connection.channel()
            #             message = _("Good Morning %(user)s! Forgot to start your day?" % {
            #                 "user": profile.get_full_name})
            #             body = json.dumps({
            #                 "type": "custom-message", "message": message,
            #                 "userId": user.id,
            #                 "message2": "",
            #                 "slug": "forgot-start-day",
            #                 "networkId": str(member.network_id)})
            #             channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #             channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #             connection.close()
            #         elif not start_day and not ToDo.objects.filter(
            #                 user=user, network=member.network,
            #                 status=ToDo.Status.OPEN.value).exists():
            #             # - No start day... no tasks
            #             print("- No start day... no tasks")
            #             parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #             connection = pika.BlockingConnection(parameters)
            #             channel = connection.channel()
            #             message = _("Good Morning %(user)s! Add some tasks?" % {"user": profile.get_full_name})
            #             body = json.dumps({
            #                 "type": "custom-message", "message": message,
            #                 "userId": user.id,
            #                 "message2": "",
            #                 "slug": "create-todo-tasks",
            #                 "networkId": str(member.network_id)})
            #             channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #             channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #             connection.close()

            #         elif start_day and ToDo.objects.filter(
            #                 user=user, network=member.network, status=ToDo.Status.OPEN.value).exists():
            #             # - tasks, start day taken...
            #             print("- tasks, start day taken...")

            #             queryset = ToDo.objects.filter(user=user, network=member.network, status=ToDo.Status.OPEN.value)
            #             created_date = datetime.date.today()
            #             end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
            #             start_of_month = created_date + relativedelta(day=1)

            #             filter_conditions = []
            #             weekday = created_date.weekday()
            #             start_delta = datetime.timedelta(days=weekday)
            #             start_of_week = created_date - start_delta
            #             end_of_week = start_of_week + datetime.timedelta(days=5)
            #             filter_conditions.append(
            #                 Q(created__date=created_date, repeat_cycle=ToDo.RepeatCycles.DAILY.value) |
            #                 Q(one_off__date=created_date, repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value) |
            #                 Q(open_date__range=[start_of_month, end_of_month],
            #                   repeat_cycle=ToDo.RepeatCycles.MONTHLY.value) |
            #                 Q(open_date__range=[start_of_week, end_of_week],
            #                   repeat_cycle=ToDo.RepeatCycles.WEEKLY.value))
            #             queryset = queryset.filter(
            #                 reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
            #             task_count = queryset.count()

            #             parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #             connection = pika.BlockingConnection(parameters)
            #             channel = connection.channel()
            #             message = _("Good Morning %(user)s! Great start :-)" % {"user": profile.get_full_name})
            #             if task_count:
            #                 message2 = _("%(user)s, you have %(count)s tasks today" % {
            #                     "user": profile.get_full_name,
            #                     "count": task_count})
            #             else:
            #                 message2 = ""
            #             body = json.dumps({
            #                 "type": "custom-message", "message": message,
            #                 "userId": user.id,
            #                 "message2": message2,
            #                 "slug": "start-day-done",
            #                 "networkId": str(member.network_id)})
            #             channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #             channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #             connection.close()
            #     # profile.save()

            # for profile in Profile.objects.exclude(timezone__isnull=True).annotate(
            #         local_time=ConvertToTimezone(Now(), 'timezone')).filter(
            #         local_time__hour__gte=14).select_related('user').distinct():
            #     user = profile.user
            #     for member in Member.objects.filter(
            #             user=user, network__network_type=5).exclude(
            #             member_role__role__slug='external'):
            #         if member.network.week_days and datetime.date.today().weekday() not in member.network.week_days:
            #             continue
            #         start_day = UserActivityLog.objects.filter(
            #             user=user, network=member.network, start_time__date=profile.local_time.date()).exists()
            #         end_day = UserActivityLog.objects.filter(
            #             user=user, network=member.network,
            #             start_time__date=profile.local_time.date(), end_time__isnull=False).exists()
            #         if start_day and not end_day:
            #             if not ToDo.objects.filter(user=user, network=member.network,
            #                                        closed_date__date=datetime.datetime.now().date()).exists():
            #                 # - No completed tasks...
            #                 print("Good Afternoon Semih! Forgot to complete tasks?")
            #                 parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #                 connection = pika.BlockingConnection(parameters)
            #                 channel = connection.channel()
            #                 message = _("Good Afternoon %(user)s! Forgot to complete tasks?" % {
            #                     "user": profile.get_full_name})
            #                 body = json.dumps({
            #                     "type": "custom-message", "message": message,
            #                     "userId": user.id,
            #                     "message2": "",
            #                     "slug": "pending-tasks-complete",
            #                     "networkId": str(member.network_id)})
            #                 channel.queue_declare(
            #                     queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #                 channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #                 connection.close()

            #             else:
            #                 queryset = ToDo.objects.filter(
            #                     user=user, network=member.network, status=ToDo.Status.OPEN.value)
            #                 created_date = datetime.date.today()
            #                 end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
            #                 start_of_month = created_date + relativedelta(day=1)

            #                 filter_conditions = []
            #                 weekday = created_date.weekday()
            #                 start_delta = datetime.timedelta(days=weekday)
            #                 start_of_week = created_date - start_delta
            #                 end_of_week = start_of_week + datetime.timedelta(days=5)
            #                 filter_conditions.append(
            #                     Q(created__date=created_date, repeat_cycle=ToDo.RepeatCycles.DAILY.value) |
            #                     Q(one_off__date=created_date, repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value) |
            #                     Q(open_date__range=[start_of_month, end_of_month],
            #                       repeat_cycle=ToDo.RepeatCycles.MONTHLY.value) |
            #                     Q(open_date__range=[start_of_week, end_of_week],
            #                       repeat_cycle=ToDo.RepeatCycles.WEEKLY.value))
            #                 queryset = queryset.filter(
            #                     reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
            #                 task_count = queryset.count()

            #                 print("Good Afternoon Semih! Going great so far!")
            #                 parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #                 connection = pika.BlockingConnection(parameters)
            #                 channel = connection.channel()
            #                 message = _("Good Afternoon %(user)s! Going great so far!" % {
            #                     "user": profile.get_full_name})
            #                 if task_count:
            #                     message2 = _("%(user)s, you have %(count)s tasks today" % {
            #                         "user": profile.get_full_name,
            #                         "count": task_count})
            #                 else:
            #                     message2 = ""
            #                 body = json.dumps({
            #                     "type": "custom-message", "message": message,
            #                     "userId": user.id,
            #                     "message2": message2,
            #                     "slug": "tasks-completed",
            #                     "networkId": str(member.network_id)})
            #                 channel.queue_declare(
            #                     queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #                 channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #                 connection.close()

            # for profile in Profile.objects.exclude(timezone__isnull=True).annotate(
            #         local_time=ConvertToTimezone(Now(), 'timezone')).filter(
            #         local_time__hour__gte=17).select_related('user').distinct():
            #     user = profile.user
            #     for member in Member.objects.filter(
            #             user=user, network__network_type=5).exclude(
            #             member_role__role__slug='external'):
            #         if member.network.week_days and datetime.date.today().weekday() not in member.network.week_days:
            #             continue
            #         start_day = UserActivityLog.objects.filter(
            #             user=user, network=member.network, start_time__date=profile.local_time.date()).exists()
            #         end_day = UserActivityLog.objects.filter(
            #             user=user, network=member.network,
            #             start_time__date=profile.local_time.date(), end_time__isnull=False).exists()
            #         queryset = ToDo.objects.filter(user=user, network=member.network)
            #         created_date = datetime.date.today()
            #         end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
            #         start_of_month = created_date + relativedelta(day=1)

            #         filter_conditions = []
            #         weekday = created_date.weekday()
            #         start_delta = datetime.timedelta(days=weekday)
            #         start_of_week = created_date - start_delta
            #         end_of_week = start_of_week + datetime.timedelta(days=5)
            #         filter_conditions.append(
            #             Q(created__date=created_date, repeat_cycle=ToDo.RepeatCycles.DAILY.value) |
            #             Q(one_off__date=created_date, repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value) |
            #             Q(open_date__range=[start_of_month, end_of_month],
            #               repeat_cycle=ToDo.RepeatCycles.MONTHLY.value) |
            #             Q(open_date__range=[start_of_week, end_of_week], repeat_cycle=ToDo.RepeatCycles.WEEKLY.value))
            #         queryset = queryset.filter(
            #             reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
            #         queryset = queryset.distinct()
            #         if not end_day:
            #             if queryset.exists() and not queryset.filter(status=ToDo.Status.OPEN.value).exists():
            #                 print ("Good Evening Semih! Forgot to End Day?")
            #                 parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #                 connection = pika.BlockingConnection(parameters)

            #                 channel = connection.channel()
            #                 message = _("Good Evening %(user)s! Forgot to End Day?" % {"user": profile.get_full_name})
            #                 body = json.dumps({
            #                     "type": "custom-message", "message": message,
            #                     "userId": user.id,
            #                     "message2": "",
            #                     "slug": "forgot-end-day",
            #                     "networkId": str(member.network_id)})
            #                 channel.queue_declare(
            #                     queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #                 channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #                 connection.close()

            #             elif queryset.exists() and queryset.filter(status=ToDo.Status.OPEN.value).exists():
            #                 print ("Good Evening Semih! Forgot to complete tasks?")
            #                 parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #                 connection = pika.BlockingConnection(parameters)

            #                 channel = connection.channel()
            #                 message = _("Good Evening %(user)s! Forgot to complete tasks?" % {
            #                     "user": profile.get_full_name})
            #                 body = json.dumps({
            #                     "type": "custom-message", "message": message,
            #                     "userId": user.id,
            #                     "message2": "",
            #                     "slug": "pending-tasks-complete",
            #                     "networkId": str(member.network_id)})
            #                 channel.queue_declare(
            #                     queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #                 channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #                 connection.close()
            #         else:
            #             if queryset.exists() and not queryset.filter(status=ToDo.Status.OPEN.value).exists():
            #                 print("Good Evening Semih! Great Job!")
            #                 parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #                 connection = pika.BlockingConnection(parameters)

            #                 channel = connection.channel()
            #                 message = _("Good Evening %(user)s! Great Job!" % {"user": profile.get_full_name})
            #                 body = json.dumps({
            #                     "type": "custom-message", "message": message,
            #                     "userId": user.id,
            #                     "message2": "",
            #                     "slug": "congrats-end-day",
            #                     "networkId": str(member.network_id)})
            #                 channel.queue_declare(
            #                     queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #                 channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #                 connection.close()
            #             elif queryset.exists() and queryset.filter(status=ToDo.Status.OPEN.value).exists():
            #                 print ("Good Evening Semih! Forgot to complete tasks?")
            #                 parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #                 connection = pika.BlockingConnection(parameters)

            #                 channel = connection.channel()
            #                 message = _("Good Evening %(user)s! Forgot to complete tasks?" % {
            #                     "user": profile.get_full_name})
            #                 body = json.dumps({
            #                     "type": "custom-message", "message": message,
            #                     "userId": user.id,
            #                     "message2": "",
            #                     "slug": "pending-tasks-complete",
            #                     "networkId": str(member.network_id)})
            #                 channel.queue_declare(
            #                     queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #                 channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #                 connection.close()

            # for profile in Profile.objects.exclude(timezone__isnull=True).annotate(
            #         local_time=ConvertToTimezone(Now(), 'timezone')).filter(
            #         local_time__hour__gte=19).select_related('user').distinct():
            #     user = profile.user
            #     for member in Member.objects.filter(
            #             user=user, network__network_type=5).exclude(
            #             member_role__role__slug='external'):
            #         start_day = UserActivityLog.objects.filter(
            #             user=user, network=member.network, start_time__date=profile.local_time.date()).exists()
            #         end_day = UserActivityLog.objects.filter(
            #             user=user, network=member.network,
            #             start_time__date=profile.local_time.date(), end_time__isnull=False).exists()

            #         queryset = ToDo.objects.filter(user=user, network=member.network)
            #         created_date = datetime.date.today() + datetime.timedelta(days=1)
            #         end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
            #         start_of_month = created_date + relativedelta(day=1)

            #         weekday = created_date.weekday()
            #         start_delta = datetime.timedelta(days=weekday)
            #         start_of_week = created_date - start_delta
            #         end_of_week = start_of_week + datetime.timedelta(days=5)
            #         filter_conditions.append(
            #             Q(created__date=created_date, repeat_cycle=ToDo.RepeatCycles.DAILY.value) |
            #             Q(one_off__date=created_date, repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value) |
            #             Q(open_date__range=[start_of_month, end_of_month],
            #               repeat_cycle=ToDo.RepeatCycles.MONTHLY.value) |
            #             Q(open_date__range=[start_of_week, end_of_week], repeat_cycle=ToDo.RepeatCycles.WEEKLY.value))
            #         queryset = queryset.filter(
            #             reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
            #         queryset = queryset.distinct()
            #         queryset = queryset.filter(status=ToDo.Status.OPEN.value)
            #         if not queryset.exists():
            #             print("Semih, add some tasks for tomorrow?")
            #             parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #             connection = pika.BlockingConnection(parameters)

            #             channel = connection.channel()
            #             message = _("%(user)s, add some tasks for tomorrow?" % {"user": profile.get_full_name})
            #             body = json.dumps({
            #                 "type": "custom-message", "message": message,
            #                 "userId": user.id,
            #                 "message2": "",
            #                 "slug": "create-todo-tasks",
            #                 "networkId": str(member.network_id)})
            #             channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #             channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #             connection.close()
            #         else:
            #             print("Semih, you have X tasks tomorrow!")
            #             parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
            #             connection = pika.BlockingConnection(parameters)

            #             channel = connection.channel()
            #             message = _("%(user)s, you have %(count)s tasks tomorrow!" % {
            #                 "user": profile.get_full_name,
            #                 "count": queryset.count()})
            #             message2 = _("%(user)s, good night!" % {"user": profile.get_full_name})
            #             body = json.dumps({
            #                 "type": "custom-message", "message": message,
            #                 "userId": user.id,
            #                 "message2": message2,
            #                 "slug": "tomorrow-tasks",
            #                 "networkId": str(member.network_id)})
            #             channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
            #             channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)
            #             connection.close()

            # for member in Member.objects.filter(network__network_type=5).exclude(
            #             member_role__role__slug='external'):
            # slug "Upcoming-tasks"
        except Exception as e:
            logger.error('Admin Command Error: %s', ' '.join(sys.argv), exc_info=sys.exc_info())
            # Raise the exception again so it gets logged in standard error also.
            raise e
