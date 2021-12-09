"""Module includes management command that calculates datacompleteness."""

import socket
import sys
# import time

from django.core.management.base import BaseCommand
from django.db.models.signals import post_save
# from django.dispatch import Signal

from datetime import datetime
from issues.models import ToDo, update_todo_report


def get_lock(process_name):
    # Without holding a reference to our socket somewhere it gets garbage
    # collected when the function exits
    get_lock._lock_socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)

    try:
        # The null byte (\0) means the socket is created
        # in the abstract namespace instead of being created
        # on the file system itself.
        # Works only in Linux
        get_lock._lock_socket.bind('\0' + process_name)
        print (process_name + ' : I got the lock')
    except socket.error:
        print (process_name + ' : lock exists')
        sys.exit()


class Command(BaseCommand):
    """Command baseclass."""

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        get_lock('update_task_due_date')

        for todo in ToDo.objects.filter(due_time__isnull=True):
            if todo.repeat_cycle == ToDo.RepeatCycles.ONE_OFF.value:
                if todo.one_off and todo.one_off < datetime.now():
                    due_days = datetime.now() - todo.one_off
                else:
                    continue
            else:
                due_days = datetime.now() - todo.created
            if todo.repeat_cycle == ToDo.RepeatCycles.WEEKLY.value:
                due = due_days.days // 7
            elif todo.repeat_cycle == ToDo.RepeatCycles.MONTHLY.value:
                due = due_days.days // 30
            else:
                due = due_days.days
            todo.due_time = str(due)
            todo.status = todo.Status

            post_save.disconnect(update_todo_report, sender=ToDo, dispatch_uid='update_todo_report')
            todo.saved_from = 'update_task_due_date'
            todo.save()
            print (todo.uid, todo.due_time)
            post_save.connect(update_todo_report, sender=ToDo, dispatch_uid='update_todo_report')
