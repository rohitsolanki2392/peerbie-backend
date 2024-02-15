from datetime import datetime, timedelta
from django.core.management.base import BaseCommand
from django.db.models import Q
from folders.models import Folder
from issues.models import ToDo
import dateutil.parser as dparser
from dateutil import relativedelta
import csv
from reports.models import TodoReport


class Command(BaseCommand):
    help = "Create report of existing data."

    def add_arguments(self, parser):
        parser.add_argument("todo_list", nargs="+")

    def handle(self, *args, **options):

        # TodoReport.objects.all().delete()

        for folder in Folder.objects.filter(
            collection_type=Folder.CollectionTypes.TODOLIST.value,
            channel__network__state=1,
            uid="5c89fb06-bc5c-449b-94d3-f2e5f34af547",
        ):
            print(
                "Processing todolist : ", folder, "Total tasks : ", folder.todos.count()
            )
            start_date = dparser.parse("2020-05-25").date()
            end_date = datetime.now().date()
            print("Clearing report_dict!")
            report_dict = {}
            if folder.todos.exists():
                while start_date <= end_date:
                    # print ("current : ", start_date)

                    for todo in folder.todos.filter(
                        Q(
                            created__date__lte=start_date,
                            closed_date__date__gte=start_date,
                        )
                        | Q(
                            created__date__lte=start_date,
                            closed_date__date__isnull=True,
                        )
                    ).filter(assignee__isnull=False):

                        delay = None
                        duration = None
                        dev_time = None
                        if not todo.closed_date or (
                            todo.closed_date.date() >= start_date
                        ):
                            if todo.repeat_cycle == 1:
                                delay = "%s" % (start_date - todo.created.date()).days
                            elif todo.repeat_cycle == 2:
                                d1 = start_date - timedelta(days=start_date.weekday())
                                d2 = todo.created.date() - timedelta(
                                    days=todo.created.weekday()
                                )
                                delay = "%s" % (
                                    int(abs((d2 - d1).days) / 7)
                                    if abs((d2 - d1).days) > 7
                                    else 0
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
                            duration = (
                                todo.closed_date.date() - todo.open_date.date()
                            ).days
                            if todo.in_progress_date:
                                dev_time = (
                                    todo.closed_date.date()
                                    - todo.in_progress_date.date()
                                ).days

                        d = {
                            "todo_uid": todo.uid,
                            "todo_list": folder.name,
                            "assignee": todo.assignee if todo.assignee else None,
                            "created": todo.created,
                            "open_date": todo.open_date,
                            "one_off": todo.one_off,
                            "closed_date": todo.closed_date,
                            "repeat_cycle": ToDo.RepeatCycles.to_slug(
                                todo.repeat_cycle
                            ),
                            "project": todo.project if todo.project_id else None,
                            # 'product': todo.product.name if todo.product_id else None,
                            "channel": folder.channel if folder.channel_id else None,
                            "delay": delay,
                            "created_count": 0,
                            "closed_count": 0,
                            "duration": duration,
                            "dev_time": dev_time,
                        }

                        if not (start_date, todo.assignee, folder) in report_dict:
                            d.update(
                                {
                                    "created_count": folder.todos.filter(
                                        created__date=start_date, assignee=todo.assignee
                                    ).count(),
                                    "closed_count": folder.todos.filter(
                                        assignee=todo.assignee,
                                        closed_date__date=start_date,
                                    ).count(),
                                }
                            )
                            report_dict[(start_date, todo.assignee, folder)] = [d]
                        else:
                            report_dict[(start_date, todo.assignee, folder)].append(d)

                    start_date = start_date + timedelta(days=1)
                    # print ("new : ", start_date)
                    # print ("++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++")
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
