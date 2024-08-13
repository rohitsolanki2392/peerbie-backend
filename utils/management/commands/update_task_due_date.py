"""Module includes management command that calculates datacompleteness."""

import socket
import sys

# import time

from django.core.management.base import BaseCommand
from django.db.models.signals import post_save

# from django.dispatch import Signal

from datetime import datetime, timedelta
from issues.models import ToDo, update_todo_report_and_counts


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

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        get_lock("update_task_due_date")

        todos = []
        for todo in ToDo.objects.filter(
            status=ToDo.Status.OPEN.value,
            created__gte=datetime.now() - timedelta(days=100),
        ):
            todo.update_due_time

            # post_save.disconnect(
            #     update_todo_report_and_counts,
            #     sender=ToDo,
            #     dispatch_uid="update_todo_report_and_counts",
            # )
            todo.saved_from = "update_task_due_date"
            todos.append(todo)
            # todo.save()
            # print(todo.uid, todo.due_time)
            # post_save.connect(
            #     update_todo_report_and_counts,
            #     sender=ToDo,
            #     dispatch_uid="update_todo_report_and_counts",
            # )

        ToDo.objects.bulk_update(todos, ["due_time", "saved_from"], batch_size=100)
