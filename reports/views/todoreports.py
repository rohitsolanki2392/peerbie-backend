# import base64
# import requests
# import json
# import ast
from datetime import datetime, timedelta
import dateutil.parser as dparser
from dateutil.relativedelta import relativedelta

# from django.conf import settings
from django.db.models import Avg, Count, F, Q, Sum, ExpressionWrapper, fields

# Case, Min, When, Max, OuterRef, Subquery, Prefetch, Exists
from django.db.models.functions import ExtractWeek, ExtractYear, ExtractMonth

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView
from api.exceptions import ErrorPermissions

# from users.models import Profile
# from rest_framework.permissions import AllowAny
# from datetime import datetime, timedelta

from reports.models import TodoReport
from networks.models import UserActivityLog
from issues.models import Issue, Product
from users.models import ActivityLog

# from utils.helpers import get_privacy_filtered_results


def convert(seconds):
    seconds = seconds % (24 * 3600)
    hour = seconds // 3600
    seconds %= 3600
    minutes = seconds // 60
    seconds %= 60

    return "%d.%02d" % (hour, minutes)


def nth_week_start_end(the_date, nth_week, week_day):
    temp = the_date.replace(day=1)
    adj = (week_day - temp.weekday()) % 7
    temp += timedelta(days=adj)
    temp += timedelta(weeks=nth_week - 1)
    return temp, temp + timedelta(days=5)


class ToDoReportView(BaseView):
    allowed_methods = ["get"]

    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        data = TodoReport.objects.using("reportdb").filter(
            todo_list__network_id=network_uid
        )

        f = request.GET.get("filter", None)
        end = None
        if request.GET.get("filter") == "1m":
            start = datetime.now() - timedelta(days=30)
            data = data.filter(day__gte=start)
        elif request.GET.get("filter") == "3m":
            start = datetime.now() - timedelta(days=90)
            data = data.filter(day__gte=start)
        elif request.GET.get("filter") == "6m":
            start = datetime.now() - timedelta(days=180)
            data = data.filter(day__gte=start)
        elif request.GET.get("filter") == "1y":
            start = datetime.now() - timedelta(days=365)
            data = data.filter(day__gte=start)
        elif request.GET.get("filter") == "7d":
            start = datetime.now() - timedelta(days=7)
            data = data.filter(day__gte=start)
        elif not request.GET.get("filter") == "all":
            start, end = request.GET.get("filter").split("|")
            data = data.filter(day__gte=start, day__lte=end)

        if request.GET.get("channel", None):
            data = data.filter(todo_list__channel_id=request.GET.get("channel"))

        if request.GET.get("todo_list", None):
            data = data.filter(todo_list_id=request.GET.get("todo_list"))

        if request.GET.get("user", None):
            data = data.filter(user_id=request.GET.get("user"))

        if request.GET.get("p") == "m":
            data = (
                data.annotate(year=ExtractYear("day"))
                .annotate(p=ExtractMonth("day"))
                .values("year", "p")
                .annotate(
                    ac=Sum("assignment_count"),
                    cc=Sum("completion_count"),
                    a1=Avg("avg_time_delay"),
                    a2=Avg("avg_duration"),
                )
                .order_by("day")
            )
        elif request.GET.get("p") == "w":
            data = (
                data.annotate(year=ExtractYear("day"))
                .annotate(p=ExtractWeek("day"))
                .values("year", "p")
                .annotate(
                    ac=Sum("assignment_count"),
                    cc=Sum("completion_count"),
                    a1=Avg("avg_time_delay"),
                    a2=Avg("avg_duration"),
                )
                .order_by("day")
            )

        else:
            data = (
                data.values("day")
                .annotate(
                    ac=Sum("assignment_count"),
                    cc=Sum("completion_count"),
                    a1=Avg("avg_time_delay"),
                    a2=Avg("avg_duration"),
                )
                .order_by("day")
            )

        days = []
        assignment_count = []
        completion_count = []
        avg_duration = []
        avg_time_delay = []
        if data.exists():
            if request.GET.get("p") == "m":
                min_data = data.first()
                max_data = data.last()

                current_date = dparser.parse(
                    "%s-%s-%s" % (min_data["year"], min_data["p"], "01")
                ).date()
                max_date = dparser.parse(
                    "%s-%s-%s" % (max_data["year"], max_data["p"], "01")
                ).date()
                while current_date <= max_date:
                    days.append(current_date)

                    f = False
                    for d in data:
                        if (d["year"] == current_date.year) and (
                            d["p"] == current_date.month
                        ):
                            assignment_count.append(d["ac"])
                            completion_count.append(d["cc"])
                            avg_duration.append(round(d["a2"], 2))
                            avg_time_delay.append(round(d["a1"], 2))
                            f = True
                            break
                    if not f:
                        assignment_count.append(0)
                        completion_count.append(0)
                        avg_duration.append(0)
                        avg_time_delay.append(0)

                    current_date = current_date + relativedelta(months=+1)

            elif request.GET.get("p") == "w":
                min_data = data.first()
                max_data = data.last()

                current_date = nth_week_start_end(
                    datetime(min_data["year"], 1, 1), min_data["p"], 0
                )[0].date()
                max_date = nth_week_start_end(
                    datetime(max_data["year"], 1, 1), max_data["p"], 6
                )[1].date()

                while current_date <= max_date:
                    days.append(current_date)

                    f = False
                    for d in data:
                        if (d["year"] == current_date.year) and (
                            d["p"] == current_date.isocalendar()[1]
                        ):
                            assignment_count.append(d["ac"])
                            completion_count.append(d["cc"])
                            avg_duration.append(round(d["a2"], 2))
                            avg_time_delay.append(round(d["a1"], 2))
                            f = True
                            break
                    if not f:
                        assignment_count.append(0)
                        completion_count.append(0)
                        avg_duration.append(0)
                        avg_time_delay.append(0)

                    current_date = current_date + timedelta(days=7)

            else:

                min_date = data.first()["day"]
                max_date = data.last()["day"]

                current_date = min_date
                while current_date <= max_date:
                    days.append(current_date)

                    f = False
                    for d in data:
                        if d["day"] == current_date:
                            assignment_count.append(d["ac"])
                            completion_count.append(d["cc"])
                            avg_duration.append(round(d["a2"], 2))
                            avg_time_delay.append(round(d["a1"], 2))
                            f = True
                            break
                    if not f:
                        assignment_count.append(0)
                        completion_count.append(0)
                        avg_duration.append(0)
                        avg_time_delay.append(0)

                    current_date = current_date + timedelta(days=1)

            return Response(
                {
                    "dataExists": True,
                    "days": days,
                    "assignmentCount": assignment_count,
                    "completionCount": completion_count,
                    "avgDuration": avg_duration,
                    "avgTimeDelay": avg_time_delay,
                },
                status=status.HTTP_200_OK,
            )

        else:
            if not end:
                end = datetime.now().date()
            start = start.date()
            while start <= end:
                days.append(start)
                if request.GET.get("p") == "m":
                    start = start + relativedelta(months=+1)
                elif request.GET.get("p") == "w":
                    start = start + timedelta(days=7)
                else:
                    start = start + timedelta(days=1)
                assignment_count.append(0)
                completion_count.append(0)
                avg_duration.append(0)
                avg_time_delay.append(0)
        return Response(
            {
                "dataExists": True,
                "days": days,
                "assignmentCount": assignment_count,
                "completionCount": completion_count,
                "avgDuration": avg_duration,
                "avgTimeDelay": avg_time_delay,
            },
            status=status.HTTP_200_OK,
        )


class TimeSheetReportView(BaseView):
    allowed_methods = ["get"]

    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        end = None
        data = ActivityLog.objects.filter(
            network_id=network_uid,
            member__user=self.user,
            activity_type=ActivityLog.ActivityType.END_DAY.value,
        )

        if request.GET.get("filter") == "1m":
            start = datetime.now() - timedelta(days=30)
            data = data.filter(created__gte=start)
        elif request.GET.get("filter") == "3m":
            start = datetime.now() - timedelta(days=90)
            data = data.filter(created__gte=start)
        elif request.GET.get("filter") == "6m":
            start = datetime.now() - timedelta(days=180)
            data = data.filter(created__gte=start)
        elif request.GET.get("filter") == "1y":
            start = datetime.now() - timedelta(days=365)
            data = data.filter(created__gte=start)
        elif request.GET.get("filter") == "7d":
            start = datetime.now() - timedelta(days=7)
            data = data.filter(created__gte=start)
        elif not request.GET.get("filter") == "all":
            start, end = request.GET.get("filter").split("|")
            data = data.filter(created__gte=start, created__lte=end)

        if request.GET.get("p") == "m":
            data = (
                data.annotate(year=ExtractYear("created__date"))
                .annotate(p=ExtractMonth("created__date"))
                .values("year", "p", "uid")
            )
        elif request.GET.get("p") == "w":
            data = (
                data.annotate(year=ExtractYear("created__date"))
                .annotate(p=ExtractWeek("created__date"))
                .values("year", "p", "uid")
            )
        else:
            data = data.values("created__date", "uid")

        data = data.order_by("created")

        avg_duration = []
        days = []
        if data.exists():
            if request.GET.get("p") == "m":
                min_data = data.first()
                max_data = data.last()

                current_date = dparser.parse(
                    "%s-%s-%s" % (min_data["year"], min_data["p"], "01")
                ).date()
                max_date = dparser.parse(
                    "%s-%s-%s" % (max_data["year"], max_data["p"], "01")
                ).date()
                while current_date <= max_date:
                    days.append(current_date)

                    f = False
                    for d in data:
                        if (d["year"] == current_date.year) and (
                            d["p"] == current_date.month
                        ):
                            log = ActivityLog.objects.get(uid=d["uid"])
                            avg_duration.append(log.workday_duration)
                            f = True
                            break
                    if not f:
                        avg_duration.append(0)

                    current_date = current_date + relativedelta(months=+1)

            elif request.GET.get("p") == "w":
                min_data = data.first()
                max_data = data.last()

                current_date = nth_week_start_end(
                    datetime(min_data["year"], 1, 1), min_data["p"], 0
                )[0].date()
                max_date = nth_week_start_end(
                    datetime(max_data["year"], 1, 1), max_data["p"], 6
                )[1].date()

                while current_date <= max_date:
                    days.append(current_date)

                    f = False
                    for d in data:
                        if (d["year"] == current_date.year) and (
                            d["p"] == current_date.isocalendar()[1]
                        ):
                            log = ActivityLog.objects.get(uid=d["uid"])
                            avg_duration.append(log.workday_duration)
                            f = True
                            break
                    if not f:
                        avg_duration.append(0)

                    current_date = current_date + timedelta(days=7)
            else:

                min_date = data.first()["created__date"]
                max_date = data.last()["created__date"]

                current_date = min_date
                while current_date <= max_date:
                    days.append(current_date)

                    f = False
                    for d in data:
                        if d["created__date"] == current_date:
                            log = ActivityLog.objects.get(uid=d["uid"])
                            avg_duration.append(log.workday_duration)
                            f = True
                            break
                    if not f:
                        avg_duration.append(0)

                    current_date = current_date + timedelta(days=1)

            return Response(
                {"dataExists": True, "days": days, "avgDuration": avg_duration},
                status=status.HTTP_200_OK,
            )

        else:
            # if not end:
            #     end = datetime.now().date()
            # start = dparser.parse(str(start)).date()
            # while start <= end:
            #     days.append(start)
            #     if request.GET.get('p') == 'm':
            #         start = start + relativedelta(months=+1)
            #     elif request.GET.get('p') == 'w':
            #         start = start + timedelta(days=7)
            #     else:
            #         start = start + timedelta(days=1)
            #     avg_duration.append(0)
            days = []
            avg_duration = []

        """data = UserActivityLog.objects.using('reportdb').filter(network_id=network_uid)
        end = None
        if request.GET.get('channel', None):
            data = data.filter(post__channel_id=request.GET.get('channel'))

        if request.GET.get('todo_list', None):
            data = data.filter(post__folder_id=request.GET.get('todo_list'))

        if request.GET.get('user', None):
            data = data.filter(user_id=request.GET.get('user'))

        duration = ExpressionWrapper(F('end_time') - F('start_time'), output_field=fields.DurationField())

        f = request.GET.get('filter', None)

        if request.GET.get('filter') == '1m':
            start = datetime.now() - timedelta(days=30)
            data = data.filter(end_time__date__gte=start)
        elif request.GET.get('filter') == '3m':
            start = datetime.now() - timedelta(days=90)
            data = data.filter(end_time__date__gte=start)
        elif request.GET.get('filter') == '6m':
            start = datetime.now() - timedelta(days=180)
            data = data.filter(end_time__date__gte=start)
        elif request.GET.get('filter') == '1y':
            start = datetime.now() - timedelta(days=365)
            data = data.filter(end_time__date__gte=start)
        elif request.GET.get('filter') == '7d':
            start = datetime.now() - timedelta(days=7)
            data = data.filter(end_time__date__gte=start)
        elif not request.GET.get('filter') == 'all':
            start, end = request.GET.get('filter').split('|')
            data = data.filter(end_time__date__gte=start, end_time__date__lte=end)

        data = data.annotate(duration=duration)

        if request.GET.get('p') == 'm':
            data = data.annotate(year=ExtractYear('end_time__date')).annotate(p=ExtractMonth('end_time__date')).values(
                'year', 'p').annotate(duration1=Avg('duration'))
        elif request.GET.get('p') == 'w':
            data = data.annotate(year=ExtractYear('end_time__date')).annotate(p=ExtractWeek('end_time__date')).values(
                'year', 'p').annotate(duration1=Avg('duration'))
        else:
            data = data.values('end_time__date').annotate(duration1=Avg('duration'))

        data = data.order_by('end_time')

        avg_duration = []
        days = []
        if data.exists():

            if request.GET.get('p') == 'm':
                min_data = data.first()
                max_data = data.last()

                current_date = dparser.parse('%s-%s-%s' % (min_data['year'], min_data['p'], '01')).date()
                max_date = dparser.parse('%s-%s-%s' % (max_data['year'], max_data['p'], '01')).date()
                while current_date <= max_date:
                    days.append(current_date)

                    f = False
                    for d in data:
                        if (d['year'] == current_date.year) and (d['p'] == current_date.month):
                            avg_duration.append(convert(d['duration1'].seconds))
                            f = True
                            break
                    if not f:
                        avg_duration.append(0)

                    current_date = current_date + relativedelta(months=+1)

            elif request.GET.get('p') == 'w':
                min_data = data.first()
                max_data = data.last()

                current_date = nth_week_start_end(datetime(min_data['year'], 1, 1), min_data['p'], 0)[0].date()
                max_date = nth_week_start_end(datetime(max_data['year'], 1, 1), max_data['p'], 6)[1].date()

                while current_date <= max_date:
                    days.append(current_date)

                    f = False
                    for d in data:
                        if (d['year'] == current_date.year) and (d['p'] == current_date.isocalendar()[1]):
                            avg_duration.append(convert(d['duration1'].seconds))
                            f = True
                            break
                    if not f:
                        avg_duration.append(0)

                    current_date = current_date + timedelta(days=7)
            else:

                min_date = data.first()['end_time__date']
                max_date = data.last()['end_time__date']

                current_date = min_date
                while current_date <= max_date:
                    days.append(current_date)

                    f = False
                    for d in data:
                        if d['end_time__date'] == current_date:
                            avg_duration.append(convert(d['duration1'].seconds))
                            f = True
                            break
                    if not f:
                        avg_duration.append(0)

                    current_date = current_date + timedelta(days=1)

            return Response({'dataExists': True, "days": days,
                             "avgDuration": avg_duration}, status=status.HTTP_200_OK)

        else:
            if not end:
                end = datetime.now().date()
            start = dparser.parse(str(start)).date()
            while start <= end:
                days.append(start)
                if request.GET.get('p') == 'm':
                    start = start + relativedelta(months=+1)
                elif request.GET.get('p') == 'w':
                    start = start + timedelta(days=7)
                else:
                    start = start + timedelta(days=1)
                avg_duration.append(0)"""
        return Response(
            {"dataExists": True, "days": days, "avgDuration": avg_duration},
            status=status.HTTP_200_OK,
        )


class IssueReportView(BaseView):
    allowed_methods = ["get"]

    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        issues = Issue.objects.using("reportdb").filter(network_id=network_uid)
        avg_dev_time = Avg("development_time", filter=Q(development_time__isnull=False))
        avg_estimate = Avg("estimate", filter=Q(estimate__isnull=False))

        if request.GET.get("channel", None):
            issues = issues.filter(channel_id=request.GET.get("channel"))

        if request.GET.get("product", None):
            issues = issues.filter(product_id=request.GET.get("product"))

        if request.GET.get("user", None):
            issues = issues.filter(user_id=request.GET.get("user"))

        if request.GET.get("assignee", None):
            issues = issues.filter(assignee_id=request.GET.get("assignee"))

        if request.GET.get("filter") == "1m":
            issues = issues.filter(
                created__date__gte=datetime.now() - timedelta(days=30)
            )
        elif request.GET.get("filter") == "3m":
            issues = issues.filter(
                created__date__gte=datetime.now() - timedelta(days=90)
            )
        elif request.GET.get("filter") == "6m":
            issues = issues.filter(
                created__date__gte=datetime.now() - timedelta(days=180)
            )
        elif request.GET.get("filter") == "1y":
            issues = issues.filter(
                created__date__gte=datetime.now() - timedelta(days=365)
            )
        elif request.GET.get("filter") == "7d":
            issues = issues.filter(
                created__date__gte=datetime.now() - timedelta(days=7)
            )
        elif not request.GET.get("filter") == "all":
            start, end = request.GET.get("filter").split("|")
            issues = issues.filter(created__date__gte=start, created__date__lte=end)

        product_counts = None
        if request.GET.get("per_product", False):
            products = Product.active_objects.filter(
                network_id=network_uid, visible_users__contains=[self.user.id]
            ).values("uid", "name")
            # products = get_privacy_filtered_results(
            #     Member.objects.filter(user=self.user, network_id=network_uid).first(), products, self.user)
            product_counts = {
                p["uid"]: {"name": p["name"], "data": []} for p in products
            }

            if request.GET.get("p") == "m":
                issues = (
                    issues.annotate(year=ExtractYear("created__date"))
                    .annotate(p=ExtractMonth("created__date"))
                    .values("year", "p", "product_id")
                    .annotate(issue_count=Count("uid"))
                )
            elif request.GET.get("p") == "w":
                issues = (
                    issues.annotate(year=ExtractYear("created__date"))
                    .annotate(p=ExtractWeek("created__date"))
                    .values("year", "p", "product_id")
                    .annotate(issue_count=Count("uid"))
                )
            else:
                issues = issues.values("created__date", "product_id").annotate(
                    issue_count=Count("uid")
                )
        else:
            if request.GET.get("p") == "m":
                issues = (
                    issues.annotate(year=ExtractYear("created__date"))
                    .annotate(p=ExtractMonth("created__date"))
                    .values("year", "p")
                    .annotate(avg_dev_time=avg_dev_time)
                    .annotate(avg_estimate=avg_estimate)
                    .annotate(issue_count=Count("uid"))
                )
            elif request.GET.get("p") == "w":
                issues = (
                    issues.annotate(year=ExtractYear("created__date"))
                    .annotate(p=ExtractWeek("created__date"))
                    .values("year", "p")
                    .annotate(avg_dev_time=avg_dev_time)
                    .annotate(avg_estimate=avg_estimate)
                    .annotate(issue_count=Count("uid"))
                )
            else:
                issues = (
                    issues.values("created__date")
                    .annotate(avg_dev_time=avg_dev_time)
                    .annotate(avg_estimate=avg_estimate)
                    .annotate(issue_count=Count("uid"))
                )

        avg_dev_time = []
        avg_estimate = []
        issue_count = []
        days = []
        sorted_issues = issues.order_by("created")
        if issues.exists():
            if request.GET.get("p") == "m":
                min_data = sorted_issues.first()
                max_data = sorted_issues.last()

                current_date = dparser.parse(
                    "%s-%s-%s" % (min_data["year"], min_data["p"], "01")
                ).date()
                max_date = dparser.parse(
                    "%s-%s-%s" % (max_data["year"], max_data["p"], "01")
                ).date()
                while current_date <= max_date:
                    days.append(current_date)
                    seen = False
                    if request.GET.get("per_product", False):
                        for issue in issues:
                            if (issue["year"] == current_date.year) and (
                                issue["p"] == current_date.month
                            ):
                                for prod_id in product_counts.keys():
                                    if prod_id == issue["product_id"]:
                                        product_counts[prod_id]["data"].append(
                                            issue["issue_count"]
                                        )
                                    else:
                                        product_counts[prod_id]["data"].append(0)
                                seen = True
                                break
                        if not seen:
                            for prod_id in product_counts.keys():
                                product_counts[prod_id]["data"].append(0)
                    else:
                        for issue in issues:
                            if (issue["year"] == current_date.year) and (
                                issue["p"] == current_date.month
                            ):
                                avg_dev_time.append(round(issue["avg_dev_time"], 2))
                                avg_estimate.append(round(issue["avg_estimate"], 2))
                                issue_count.append(issue["issue_count"])
                                seen = True
                                break
                        if not seen:
                            avg_dev_time.append(0.0)
                            avg_estimate.append(0.0)
                            issue_count.append(0)

                    current_date = current_date + relativedelta(months=+1)

            elif request.GET.get("p") == "w":
                min_data = sorted_issues.first()
                max_data = sorted_issues.last()

                current_date = nth_week_start_end(
                    datetime(min_data["year"], 1, 1), min_data["p"], 0
                )[0].date()
                max_date = nth_week_start_end(
                    datetime(max_data["year"], 1, 1), max_data["p"], 6
                )[1].date()

                while current_date <= max_date:
                    days.append(current_date)
                    week = current_date.isocalendar()[1]
                    seen = False
                    if request.GET.get("per_product", False):
                        for issue in issues:
                            if (issue["year"] == current_date.year) and (
                                issue["p"] == week
                            ):
                                for prod_id in product_counts.keys():
                                    if prod_id == issue["product_id"]:
                                        product_counts[prod_id]["data"].append(
                                            issue["issue_count"]
                                        )
                                    else:
                                        product_counts[prod_id]["data"].append(0)
                                seen = True
                                break
                        if not seen:
                            for prod_id in product_counts.keys():
                                product_counts[prod_id]["data"].append(0)
                    else:
                        for issue in issues:
                            if (issue["year"] == current_date.year) and (
                                issue["p"] == week
                            ):
                                avg_dev_time.append(round(issue["avg_dev_time"], 2))
                                avg_estimate.append(round(issue["avg_estimate"], 2))
                                issue_count.append(issue["issue_count"])

                                seen = True
                                break
                        if not seen:
                            avg_dev_time.append(0.0)
                            avg_estimate.append(0.0)
                            issue_count.append(0)

                    current_date = current_date + timedelta(days=7)
            else:
                min_date = sorted_issues.first()["created__date"]
                max_date = sorted_issues.last()["created__date"]

                current_date = min_date
                while current_date <= max_date:
                    days.append(current_date)

                    seen = False
                    if request.GET.get("per_product", False):
                        for issue in issues:
                            if issue["created__date"] == current_date:
                                for prod_id in product_counts.keys():
                                    if prod_id == issue["product_id"]:
                                        product_counts[prod_id]["data"].append(
                                            issue["issue_count"]
                                        )
                                    else:
                                        product_counts[prod_id]["data"].append(0)
                                seen = True
                                break
                        if not seen:
                            for prod_id in product_counts.keys():
                                product_counts[prod_id]["data"].append(0)
                    else:
                        for issue in issues:
                            if issue["created__date"] == current_date:
                                avg_dev_time.append(round(issue["avg_dev_time"], 2))
                                avg_estimate.append(round(issue["avg_estimate"], 2))
                                issue_count.append(issue["issue_count"])
                                seen = True
                                break
                        if not seen:
                            avg_dev_time.append(0)
                            avg_estimate.append(0)
                            issue_count.append(0)

                    current_date = current_date + timedelta(days=1)

            if request.GET.get("per_product", False):
                issue_count = list(product_counts.values())
                return Response(
                    {"dataExists": True, "days": days, "issueCount": issue_count},
                    status=status.HTTP_200_OK,
                )
            else:
                return Response(
                    {
                        "dataExists": True,
                        "days": days,
                        "avgDevTime": avg_dev_time,
                        "avgEstimate": avg_estimate,
                        "issueCount": issue_count,
                    },
                    status=status.HTTP_200_OK,
                )

        return Response({"dataExists": False}, status=status.HTTP_200_OK)