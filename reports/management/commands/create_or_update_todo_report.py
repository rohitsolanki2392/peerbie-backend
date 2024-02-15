import dateutil.parser as dparser
from dateutil import relativedelta
from datetime import datetime, timedelta
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.conf import settings
from django.contrib.auth.models import User

from folders.models import Folder
from issues.models import ToDo
from reports.models import TodoReport

import json
import pika
import socket
import sys

# import time

import logging

logger = logging.getLogger("reports")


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
        print("I got the lock")
    except socket.error:
        print("lock exists")
        sys.exit()


class Command(BaseCommand):
    help = "Create or update todo report"

    def handle(self, *args, **options):

        get_lock("report_update")

        parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
        connection = pika.BlockingConnection(parameters)

        channel = connection.channel()
        method_frame, header_frame, body = channel.basic_get("todo-reports")

        proccessed = []

        while body:
            data = json.loads(body)
            try:
                folder = Folder.objects.using("reportdb").get(uid=data["folder_uid"])
                assignee = User.objects.using("reportdb").get(id=data["user_id"])
            except:
                folder = None
                assignee = None

            logger.info("Processing Report of: %s" % assignee)

            channel.basic_ack(method_frame.delivery_tag)
            method_frame, header_frame, body = channel.basic_get("todo-reports")

            if folder and assignee and not (folder.uid, assignee.id) in proccessed:
                self.get_reports(folder, assignee, data["date"])
                proccessed.append((folder.uid, assignee.id))

        channel.close()
        connection.close()

    def get_reports(self, folder, assignee, start_date):

        logger.info("get_reports %s - %s" % (assignee, folder))

        start_date = dparser.parse(start_date).date()

        report_dict = {}
        for todo in (
            ToDo.objects.using("reportdb")
            .filter(
                Q(closed_date__date__gte=start_date) | Q(created__date__gte=start_date)
            )
            .filter(folder=folder, assignee=assignee)
        ):

            delay = None
            duration = None
            dev_time = None
            dt = datetime.combine(start_date, datetime.min.time())
            if not todo.closed_date or (todo.closed_date >= dt):
                if todo.repeat_cycle == 1:
                    delay = "%s" % (start_date - todo.created.date()).days
                elif todo.repeat_cycle == 2:
                    d1 = start_date - timedelta(days=start_date.weekday())
                    d2 = todo.created.date() - timedelta(days=todo.created.weekday())
                    delay = "%s" % (
                        int(abs((d2 - d1).days) / 7) if abs((d2 - d1).days) > 7 else 0
                    )
                elif todo.repeat_cycle == 3:
                    d1 = start_date.replace(day=1)
                    d2 = todo.created.replace(day=1).date()
                    delay = abs(relativedelta.relativedelta(d2, d1).days)
                elif (
                    todo.repeat_cycle == 4
                    and todo.one_off
                    and (todo.one_off.date() <= start_date)
                ):
                    d1 = todo.created.date()
                    d2 = todo.one_off.date()
                    delay = abs(relativedelta.relativedelta(d2, d1).days)

            if todo.closed_date:
                duration = round(todo.estimate)
                dev_time = round(todo.elapsed_time)

            d = {
                "project": todo.project if todo.project_id else None,
                # 'product': todo.product.name if todo.product_id else None,
                "channel": todo.folder.channel if todo.folder.channel_id else None,
                "delay": delay,
                "created_count": 0,
                "closed_count": 0,
                "duration": duration,
                "dev_time": dev_time,
            }

            if not (start_date, todo.assignee, todo.folder) in report_dict:
                d.update(
                    {
                        "created_count": ToDo.objects.using("reportdb")
                        .filter(
                            folder=todo.folder,
                            created__date=start_date,
                            assignee=todo.assignee,
                        )
                        .count(),
                        "closed_count": ToDo.objects.using("reportdb")
                        .filter(
                            folder=folder,
                            assignee=todo.assignee,
                            closed_date__date=start_date,
                        )
                        .count(),
                    }
                )
                report_dict[(start_date, todo.assignee, todo.folder)] = [d]
            else:
                d.update(
                    {
                        "created_count": ToDo.objects.using("reportdb")
                        .filter(
                            folder=todo.folder,
                            created__date=start_date,
                            assignee=todo.assignee,
                        )
                        .count(),
                        "closed_count": ToDo.objects.using("reportdb")
                        .filter(
                            folder=folder,
                            assignee=todo.assignee,
                            closed_date__date=start_date,
                        )
                        .count(),
                    }
                )
                report_dict[(start_date, todo.assignee, todo.folder)].append(d)

        self.create_or_update_report(report_dict)

    def create_or_update_report(self, report_dict):

        for i, j in report_dict.items():

            try:
                delay = sum([float(p["delay"]) for p in j if p["delay"]]) / float(
                    len([float(p["delay"]) for p in j if p["delay"]])
                )
            except Exception as e:
                print(e, "Delay")
                delay = 0

            try:
                duration = sum(
                    [float(p["duration"]) for p in j if p["duration"]]
                ) / float(len([float(p["duration"]) for p in j if p["duration"]]))
            except Exception as e:
                print(e, "duration")
                duration = 0

            try:
                dev_time = sum(
                    [float(p["dev_time"]) for p in j if p["dev_time"]]
                ) / float(len([float(p["dev_time"]) for p in j if p["dev_time"]]))
            except Exception as e:
                print(e, "dev_time")
                dev_time = 0

            print(
                i,
                ":",
                round(delay, 2),
                round(duration, 2),
                round(dev_time, 2),
                j[0]["created_count"],
                j[0]["closed_count"],
            )

            obj, created = TodoReport.objects.get_or_create(
                day=i[0], user=i[1], todo_list=i[2]
            )
            print(obj, j[0])

            obj.channel = j[0]["channel"]
            obj.project = j[0]["project"]
            obj.completion_count = j[0]["closed_count"]
            obj.assignment_count = j[0]["created_count"]
            obj.avg_time_delay = round(delay, 2)
            obj.avg_duration = round(duration, 2)
            obj.avg_dev_time = round(dev_time, 2)
            obj.save()
            print(
                "================================================================================\n"
            )
