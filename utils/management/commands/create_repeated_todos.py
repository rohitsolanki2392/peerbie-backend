"""Module includes management command that calculates datacompleteness."""
import logging

from django.core.management.base import BaseCommand
from datetime import datetime, timedelta
from issues.models import ToDo
from django.contrib.contenttypes.models import ContentType
from generic.models import Reminder

import socket
import sys

# import time

logger = logging.getLogger("commands")


def get_lock(process_name):
    # Without holding a reference to our socket somewhere it gets garbage
    # collected when the function exits
    get_lock._lock_socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)

    try:
        # The null byte (\0) means the socket is created
        # in the abstract namespace instead of being created
        # on the file system itself.
        # Works only in Linux
        get_lock._lock_socket.bind("\0" + process_name)
        print(process_name + " : I got the lock")
    except socket.error:
        print(process_name + " : lock exists")
        sys.exit()


class Command(BaseCommand):
    """Command baseclass."""

    # 0 5 1 * * At 05:00 on day-of-month 1..
    # 0 5 * * 0 At 00:00 on At 05:00 on Sunday.
    # 0 5 * * * At 05:00.
    """
        0 5 * * * /home/peerbie/.venv/backend/bin/python2.7 /home/peerbie/backend/manage.py  send_circle_report 0
        0 5 * * 1 /home/peerbie/.venv/backend/bin/python2.7 /home/peerbie/backend/manage.py  send_circle_report 1
        0 5 1 * * /home/peerbie/.venv/backend/bin/python2.7 /home/peerbie/backend/manage.py  send_circle_report 2
    """

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""
        from networks.models import Member

        get_lock("create_repeated_todos")

        for todo in ToDo.objects.filter(
            repeat_freequency__in=[
                ToDo.RepeatFreequency.DAILY.value,
                ToDo.RepeatFreequency.WEEKLY.value,
                ToDo.RepeatFreequency.MONTHLY.value,
                ToDo.RepeatFreequency.YEARLY.value,
            ],
            already_repeated=False,
            repeat_time__isnull=False,
            repeat_time__lt=datetime.now(),
        ):

            member = Member.objects.filter(
                network=todo.network_id, user=todo.user_id
            ).first()
            if member and not member.is_working_day:
                todo.repeat_time = todo.repeat_time + timedelta(days=1)
                todo.save()
                continue

            try:
                todo.repeat_time = None
                todo.already_repeated = True
                todo.save()
                todo.set_one_off
                if not ToDo.objects.filter(
                    project=todo.project_id,
                    title=todo.title,
                    user=todo.user,
                    repeat_time__date=todo.repeat_time.date(),
                ):

                    old_uid = todo.uid
                    todo.pk = None
                    todo.reset
                    todo.number_of_opens += 1
                    todo.save()
                    todo.saved_from = "create_repeated_todos/ln:65"
                    todo.save()
                    todo.delete_from_cache()
                    for sub_task in ToDo.sub_tasks.filter(
                        visible_users__contains=[todo.user_id],
                        content_type=ContentType.objects.get_for_model(todo),
                        content_uid=old_uid,
                    ):
                        sub_task.closed_date = None
                        sub_task.created = (
                            sub_task.open_date
                        ) = sub_task.modified = datetime.now()
                        sub_task.status = ToDo.Status.OPEN.value
                        sub_task.repeat_time = None
                        sub_task.pk = None
                        sub_task.content = todo
                        sub_task.save()
                    for reminder in Reminder.objects.filter(content_uid=old_uid):
                        reminder.pk = None
                        reminder.end = False
                        reminder.content = todo
                        reminder.reminder_at = reminder.reminder_at.replace(
                            day=datetime.now().day,
                            month=datetime.now().month,
                            year=datetime.now().year,
                        )
                        reminder.save()

            except Exception as e:
                print(e)
                logger.exception(e)
                pass