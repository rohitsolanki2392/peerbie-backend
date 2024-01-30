import re
import csv
import time, logging
from io import StringIO
from django.conf import settings
from django.core.management.base import BaseCommand
from django.core.mail import EmailMessage
from django.contrib.sites.models import Site
from datetime import datetime, timedelta
from django.db import connection
from decimal import Decimal
from devices.models import Device

ACCESS_LOG_FILE = getattr(settings, "ACCESS_LOG_FILE")
# thresold time in seconds
DEFAULT_REQUEST_TIME = getattr(settings, "DEFAULT_REQUEST_TIME")
DEFAULT_FROM_EMAIL = getattr(settings, "DEFAULT_FROM_EMAIL")
ACCESS_LOG_EMAIL_RECIPIENTS = getattr(settings, "ACCESS_LOG_EMAIL_RECIPIENTS")

logger = logging.getLogger("commands.access_log_parser")


class Command(BaseCommand):
    help = "Sending info about timedout requests"

    def handle(self, **options):

        format_pat = re.compile(
            r"(?P<host>[\d\.]+)\s"
            r"(?P<identity>\S*)\s"
            r"(?P<user>\S*)\s"
            r"\[(?P<time>.*?)\]\s"
            r'"(?P<request>.*?)"\s'
            r"(?P<status>\d+)\s"
            r"(?P<bytes>\S*)\s"
            r'"(?P<referer>.*?)"\s'
            r'"(?P<user_agent>.*?)"\s*'
            r"(?P<total_request_time>[\d\.]+)\s"
            # r"(?P<upstream_request_time>[\d\.]+)\s"
        )
        log_file = open(ACCESS_LOG_FILE, "r")
        total_requests = 0
        timed_out_count = 0
        error_count = 0
        date_string = time.strftime("%Y-%m-%d")

        csvfile = StringIO()
        csvwriter = csv.writer(csvfile)
        for line in (" ".join(l.split()) for l in log_file):
            match = format_pat.match(line)
            total_requests += 1
            if match:
                if int(match.groupdict()["status"]) == 504:
                    error_count += 1
                if (
                    float(match.groupdict()["total_request_time"])
                    > DEFAULT_REQUEST_TIME
                ):
                    result_dict = match.groupdict()
                    csvwriter.writerow(
                        [
                            result_dict["host"],
                            result_dict["time"],
                            result_dict["request"],
                            result_dict["total_request_time"],
                        ]
                    )
                    timed_out_count += 1

        if Site.objects.filter(domain__icontains="staging").exists():
            subject = "Staging: Total Requests: %d,  Timeouts: %d, Errors: %d" % (
                total_requests,
                timed_out_count,
                error_count,
            )
        else:
            subject = "Production: Total Requests: %d,  Timeouts: %d, Errors: %d" % (
                total_requests,
                timed_out_count,
                error_count,
            )
        body = subject + "  Threshold: %s sec" % DEFAULT_REQUEST_TIME
        email = EmailMessage(
            subject, body, DEFAULT_FROM_EMAIL, ACCESS_LOG_EMAIL_RECIPIENTS
        )
        if timed_out_count > 0:
            email.attach(date_string + "-log.csv", csvfile.getvalue(), "text/csv")
        email.send()
        logger.info(
            "%d requests greater than threshold time %ds is found out of %d total requests."
            % (timed_out_count, DEFAULT_REQUEST_TIME, total_requests)
        )
