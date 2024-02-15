from datetime import datetime, timedelta
import dateutil.parser as dparser
from dateutil.relativedelta import *

from rest_framework.response import Response
from rest_framework import status
from api.views import BaseView
from api.exceptions import ErrorBadRequest, ErrorPermissions
from payments.models import DailyPoints, WeeklyPoints, MonthlyPoints


class PointLadderReportView(BaseView):
    allowed_methods = ["get"]

    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        if request.GET.get("p") == "m":
            points = (
                MonthlyPoints.objects.using("reportdb")
                .filter(network_id=network_uid)
                .values("date__date", "monthly_points")
            )
        elif request.GET.get("p") == "w":
            points = (
                WeeklyPoints.objects.using("reportdb")
                .filter(network_id=network_uid)
                .values("date__date", "weekly_points")
            )
        else:
            points = (
                DailyPoints.objects.using("reportdb")
                .filter(network_id=network_uid)
                .values("date__date", "daily_points")
            )

        if request.GET.get("channel", None):
            points = points.filter(channel_id=request.GET.get("channel"))

        if request.GET.get("user", None):
            points = points.filter(user__id=request.GET.get("user"))

        if request.GET.get("filter") == "1m":
            points = points.filter(date__date__gte=datetime.now() - timedelta(days=30))
        elif request.GET.get("filter") == "3m":
            points = points.filter(date__date__gte=datetime.now() - timedelta(days=90))
        elif request.GET.get("filter") == "6m":
            points = points.filter(date__date__gte=datetime.now() - timedelta(days=180))
        elif request.GET.get("filter") == "1y":
            points = points.filter(date__date__gte=datetime.now() - timedelta(days=365))
        elif request.GET.get("filter") == "7d":
            points = points.filter(date__date__gte=datetime.now() - timedelta(days=7))
        elif not request.GET.get("filter") == "all":
            start, end = request.GET.get("filter").split("|")
            points = points.filter(date__date__gte=start, date__date__lte=end)

        points = points.order_by("date")

        if points.exists():
            min_date = points.first()["date__date"]
            max_date = points.last()["date__date"]
            point_list = []
            days = []
            current_date = min_date
            # max_date = dparser.parse('%s' %max_date).date()
            while current_date <= max_date:
                days.append(current_date)
                found = False
                for d in points:
                    if d["date__date"] == current_date:
                        for k in d.keys():
                            if not k == "date__date":
                                point_list.append(d[k])
                                found = True
                        break
                if not found:
                    point_list.append(0)

                if request.GET.get("p") == "m":
                    current_date = current_date + relativedelta(months=+1)
                elif request.GET.get("p") == "w":
                    current_date = current_date + timedelta(days=7)
                else:
                    current_date = current_date + timedelta(days=1)

            return Response(
                {"dataExists": True, "days": days, "points": point_list},
                status=status.HTTP_200_OK,
            )

        return Response({"dataExists": False}, status=status.HTTP_200_OK)
