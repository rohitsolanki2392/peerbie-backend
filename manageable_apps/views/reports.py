from collections import Counter, defaultdict
from datetime import datetime, timedelta

# from django.conf import settings
from django.db.models import Avg, F, Sum, Min, Max

# Case, Min, When, Max, OuterRef, Subquery, Prefetch, Exists
from django.db.models import FloatField, F, Q
from django.db.models.functions import Cast

from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView, CustomLimitPagination
from api.exceptions import ErrorBadRequest, ErrorPermissions


from manageable_apps.forms import CFReportForm
from manageable_apps.models import CFReport, CustomApp, TableItem
from manageable_apps.serializers import CFReportSerializer
from networks.models import Member, Network


class CalculationMixin:

    def get_table_items(self, app_id, time_filter, assigned=False):
        # Get all table items for the app
        table_items = TableItem.objects.filter(app_id=app_id).exclude(archive=True)

        if assigned:
            table_items = table_items.filter(
                Q(action__assignedUser__username=assigned) | Q(user__isnull=False, user__profile__uid=assigned)
            )

        if time_filter == "td":
            table_items = table_items.filter(created__gte=datetime.now().date())
        elif time_filter == "yd":
            start = datetime.now() - timedelta(days=1)
            table_items = table_items.filter(created__gte=start.date(), created__lt=datetime.now().date())
        elif time_filter == "7d":
            start = datetime.now() - timedelta(days=7)
            table_items = table_items.filter(created__gte=start)
        elif time_filter == "1m":
            start = datetime.now() - timedelta(days=30)
            table_items = table_items.filter(created__gte=start)
        elif time_filter == "3m":
            start = datetime.now() - timedelta(days=90)
            table_items = table_items.filter(created__gte=start)
        elif time_filter == "6m":
            start = datetime.now() - timedelta(days=180)
            table_items = table_items.filter(created__gte=start)
        elif time_filter == "1y":
            start = datetime.now() - timedelta(days=365)
            table_items = table_items.filter(created__gte=start)

        # elif not request.GET.get("filter") == "all":
        #     start, end = request.GET.get("filter").split("|")
        #     data = data.filter(day__gte=start, day__lte=end)

        return table_items

    def calculate_duration(self, app_id, time_filter, operator, assigned):

        table_items = self.get_table_items(app_id, time_filter, assigned)

        # Initialize a dictionary to store state durations
        state_durations = defaultdict(list)

        for table_item in table_items:
            # Fetch historical records for each TableItem
            history = table_item.history.order_by("history_date")
            previous_state = None
            previous_date = None

            for record in history:
                if record.state:
                    current_state = record.state.get("state")
                    current_date = record.history_date

                    # If state has changed, record the duration
                    if previous_state is not None and current_state != previous_state:
                        duration = current_date - previous_date
                        duration = duration.total_seconds() / 3600

                        state_durations[previous_state].append(duration)

                    # Update the previous state and date
                    previous_state = current_state
                    previous_date = current_date

            # Handle the current state duration
            if previous_state is not None:
                current_duration = datetime.now() - previous_date
                current_duration = current_duration.total_seconds() / 3600

                state_durations[previous_state].append(current_duration)

        # Calculate aggregate statistics for each state
        state_statistics = {}
        for state, durations in state_durations.items():
            total_duration = sum(durations, 0)
            average_duration = total_duration / len(durations) if durations else 0
            data = {
                "sum": total_duration,
                "avg": average_duration,
                "min": min(durations) if durations else None,
                "max": max(durations) if durations else None,
            }

            state_statistics[state] = data.get(operator)

        return state_statistics

    def calculate_state_item_counts(self, app_id, time_filter, operator, assigned):

        # Get all TableItem objects for the given app
        table_items = self.get_table_items(app_id, time_filter, assigned)

        # Count the current state for each TableItem
        state_counts = Counter(item.state.get("state") for item in table_items)

        # Prepare statistics for counts across all states
        state_statistics = {}
        for state, count in state_counts.items():
            data = {
                "sum": count,
                "avg": count,  # Since this is per App, avg = total
                "min": count,  # For one App, min = count itself
                "max": count,  # For one App, max = count itself
            }
            state_statistics[state] = data.get(operator)

        return state_statistics

    def calculate_parameter_stats(self, app_id, time_filter, operator, key, assigned, app):

        # Filter TableItems for the given app
        table_items = self.get_table_items(app_id, time_filter, assigned)

        fields = []
        for action in app.actions:
            for field in action.fields:
                fields.append(field.get("name"))
        
        if key in fields:
            data = {'state_value': [], 'field_value': []}
            for item in table_items:
                data['state_value'].append(item.state.get("state"))
                for action in item.actions:
                    for field in action['fields']:
                        if field.get("name") == key:
                            data['field_value'].append(field.get("value"))
            grouped_statistics = {}
            for state, data_list in zip(data['state_value'], data['field_value']):
                grouped_statistics[state] = {'avg': sum(data_list) / len(data_list) if data_list else 0,
                                             'sum': sum(data_list),
                                             'min': min(data_list) if data_list else None,
                                             'max': max(data_list) if data_list else None}
            state_statistics = {}
            for state, stats in grouped_statistics.items():
                state_statistics[state] = stats.get(operator)
            
        else:
            # Annotate: Extract the state and the field's value dynamically
            annotated_items = table_items.annotate(
                state_value=F("state__state"),  # Assuming "state" is at root level
                field_value=Cast(F(f"data__{key}"), FloatField()),
            ).filter(
                field_value__isnull=False
            )  # Exclude rows without the desired field

            # Group by state and aggregate statistics
            grouped_statistics = annotated_items.values("state_value").annotate(
                sum=Sum("field_value"),
                avg=Avg("field_value"),
                min=Min("field_value"),
                max=Max("field_value"),
            )

            state_statistics = {}

            for data in grouped_statistics:
                state_statistics[data["state_value"]] = data.get(operator)

        return state_statistics


class CFPermissionMixin:
    def check_access(self, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        network = get_object_or_404(Network, pk=network_uid)
        app = get_object_or_404(CustomApp, pk=app_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        return network, app


class CFCustomReportListCreateView(BaseView, CFPermissionMixin):
    http_method_names = ["get", "post"]
    serializer_class = CFReportSerializer

    pagination_class = CustomLimitPagination

    def get(self, request, network_uid, app_uid):
        network, app = self.check_access(network_uid, app_uid)
        queryset = CFReport.objects.filter(app=app)
        return self.paginate(queryset)

    def post(self, request, network_uid, app_uid):
        network, app = self.check_access(network_uid, app_uid)

        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
            or app.user == self.user
        ):
            raise ErrorPermissions()

        self.data["app"] = app

        form = CFReportForm(self.data)

        if form.is_valid():
            report = form.save()
            serializer = CFReportSerializer(report)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        raise ErrorBadRequest(form.errors)


class CFCustomReportDetailView(BaseView, CFPermissionMixin):
    serializer_class = CFReportSerializer
    http_method_names = ["get", "put", "delete"]

    def get(self, request, network_uid, app_uid, report_uid):
        self.check_access(network_uid, app_uid)
        report = get_object_or_404(CFReport, pk=report_uid)
        serializer = self.serializer_class(report)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, app_uid, report_uid):

        network, app = self.check_access(network_uid, app_uid)

        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
            or app.user == self.user
        ):
            raise ErrorPermissions()

        report = get_object_or_404(CFReport, pk=report_uid)

        self.data["app"] = app

        form = CFReportForm(self.data, instance=report)

        if form.is_valid():
            report = form.save()
            serializer = CFReportSerializer(report)
            return Response(serializer.data, status=status.HTTP_200_OK)
        raise ErrorBadRequest(form.errors)

    def delete(self, request, network_uid, app_uid, report_uid):

        network, app = self.check_access(network_uid, app_uid)
        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
            or app.user == self.user
        ):
            raise ErrorPermissions()
        report = get_object_or_404(CFReport, pk=report_uid)
        report.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CFCustomReportView(BaseView, CalculationMixin, CFPermissionMixin):
    serializer_class = None
    http_method_names = ["get"]

    def get(self, request, network_uid, app_uid, report_uid=None):
        network, app = self.check_access(network_uid, app_uid)

        if report_uid:
            report = get_object_or_404(CFReport, pk=report_uid)
            parameter = report.parameter
            operator = dict(CFReport.OperatorType.as_user_friendly())[report.operator].lower()
            chart_type = dict(CFReport.ChartType.as_user_friendly())[report.chart_type].lower()
            default_filter = report.default_filter
            title = report.title
        else:
            parameter = self.data.get("parameter")
            operator = self.data.get("operator")
            chart_type = self.data.get("chart_type")
            default_filter = 'all'
            if not (parameter and operator):
                return Response({"errors": [
                    {"parameter": "This field is required"}, 
                    {"operator": "This field is required"}]}, status=status.HTTP_400_BAD_REQUEST)
            else:
                if operator not in [i[1].lower() for i in CFReport.OperatorType.as_user_friendly()]:
                    return Response({"errors": [
                    {"operator": "Invalid operator"}]}, status=status.HTTP_400_BAD_REQUEST)
            title = f"{operator.capitalize()} {parameter.capitalize()}"
        time_filter = self.data.get("filter", default_filter)
        assigned = self.data.get("assigned", None)

        if parameter == "duration":
            data = self.calculate_duration(app.uid, time_filter, operator, assigned)
        elif parameter == "count":
            data = self.calculate_state_item_counts(app.uid, time_filter, operator, assigned)
        else:
            try:
                data = self.calculate_parameter_stats(app.uid, time_filter, operator, parameter, assigned, app)
            except:
                return Response({"errors": [
                    {"parameter": "Invalid parameter"}]}, status=status.HTTP_400_BAD_REQUEST)

        res = {"data": data, "title": title, "chart_type": chart_type}
        return Response(res, status=status.HTTP_200_OK)
