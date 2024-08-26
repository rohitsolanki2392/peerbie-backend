"""Module includes management command that calculates datacompleteness."""
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import datetime, timedelta
from django.contrib.auth.models import User
from django.db.models import Count
from networks.models import Network, Member
from networks.tasks import send_active_users_mail
from posts.models import Post
from django.core.mail import EmailMessage
from django.template.loader import get_template
from django.conf import settings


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
    DAILY_REPORT = 0
    WEEKLY_REPORT = 1
    MONTHLY_REPORT = 2

    help = """
        Send Circle Report.
        Use 0 for daily reports
        Use 1 for weekly reports
        Use 2 for monthly reports.
        """

    def add_arguments(self, parser):
        parser.add_argument("option", type=int)

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        date = datetime.now()
        start_filter = datetime(day=date.day, month=date.month, year=date.year)
        end_filter = datetime(day=date.day, month=date.month, year=date.year)

        yesterday = datetime.today() - timedelta(days=1)
        today = datetime(day=date.day, month=date.month, year=date.year)
        option = kwargs["option"]
        print("Selected option is {0}".format(option))
        option_string = ""
        subject = ""
        if option == self.DAILY_REPORT:
            option_string = "DAILY REPORT"
            subject = "PeerBie Daily Activity"
            print(option_string)
            start_filter = yesterday
            end_filter = today
            self.stdout.write(
                self.style.WARNING(start_filter.strftime("%d %B %Y, %H:%M:%S %p"))
            )
            self.stdout.write(
                self.style.WARNING(end_filter.strftime("%d %B %Y, %H:%M:%S %p"))
            )
        elif option == self.WEEKLY_REPORT:
            option_string = "WEEKLY REPORT"
            print(option_string)
            start_filter = start_filter - timedelta(days=8)
            end_filter = today
            self.stdout.write(
                self.style.WARNING(start_filter.strftime("%d %B %Y, %H:%M:%S %p"))
            )
            self.stdout.write(
                self.style.WARNING(end_filter.strftime("%d %B %Y, %H:%M:%S %p"))
            )
            subject = "Weekly Report {0} - {1} ".format(
                start_filter.strftime("%d %B %Y"), end_filter.strftime("%d %B %Y")
            )
        elif option == self.MONTHLY_REPORT:
            option_string = "MONTHLY REPORT"
            print(option_string)
            this_date = datetime.now()
            this_month_first_day = datetime(
                day=1, month=this_date.month, year=this_date.year
            )
            month_last_day = this_month_first_day - timedelta(days=1)
            end_filter = datetime(
                day=month_last_day.day,
                month=month_last_day.month,
                year=month_last_day.year,
            )
            start_filter = datetime(
                day=1, month=month_last_day.month, year=month_last_day.year
            )
            subject = "{0} Monthly Report".format(start_filter.strftime("%B %Y"))
            self.stdout.write(
                self.style.WARNING(start_filter.strftime("%d %B %Y, %H:%M:%S %p"))
            )
            self.stdout.write(
                self.style.WARNING(end_filter.strftime("%d %B %Y, %H:%M:%S %p"))
            )
        else:
            self.stdout.write(self.style.ERROR("Invalid Choice Selected"))
            self.stdout.write(self.style.WARNING(self.help))
            return
        self.stdout.write(
            self.style.SUCCESS(
                "Circle Reports: %s (%s - %s)"
                % (
                    option_string,
                    start_filter.strftime("%d %B %Y, %H:%M:%S %p"),
                    end_filter.strftime("%d %B %Y, %H:%M:%S %p"),
                )
            )
        )
        data = {}
        posts_qs = Post.objects.filter(
            created__gte=start_filter, created__lte=end_filter
        )

        yesterday_joined_membership_qs = Member.objects.filter(
            joined__gte=start_filter, joined__lte=end_filter
        )
        circle_posts = (
            posts_qs.values("network")
            .annotate(dcount=Count("network"))
            .order_by("-dcount")
        )
        active_users_list = Member.objects.filter(posts_last_seen__gte=start_filter)
        # active_users = User.objects.filter(last_login__gte=start_filter).count()
        total_users = User.objects.filter(is_active=True).count()
        users_added_yesterday = User.objects.filter(
            is_active=True, date_joined__gte=start_filter, date_joined__lte=end_filter
        ).count()
        circles_added_yesteday = Network.objects.filter(
            created__gte=start_filter, created__lte=end_filter
        )
        new_networks = "0"
        if circles_added_yesteday.exists():
            new_networks_list = []
            for new_network in circles_added_yesteday:
                new_network_member_count = Member.objects.filter(
                    network=new_network
                ).count()
                new_networks_list.append(
                    "{0} ({1})".format(new_network.name, new_network_member_count)
                )
            new_networks = ", ".join(new_networks_list)

        data.update(
            {
                "subject": subject,
                "new_users": users_added_yesterday,
                "active_users": active_users_list.count(),
                "total_users": total_users,
                "new_posts": posts_qs.count(),
                "new_memberships": yesterday_joined_membership_qs.count(),
                "total_memberships": Member.objects.filter(state=1).count(),
                "new_networks": new_networks,
                "total_newtorks": Network.objects.filter(verified=True).count(),
                "mosts_posts_network": "-",
                "most_membership_yesterday": "-",
                "most_membership_network": "-",
                "yesterday": start_filter.strftime("%d %B %Y, %H:%M:%S %p"),
                "today": end_filter.strftime("%d %B %Y, %H:%M:%S %p"),
            }
        )
        if circle_posts:
            data.update(
                {
                    "mosts_posts_network": Network.objects.get(
                        uid=circle_posts[0]["network"]
                    ).name
                }
            )
        yesterday_joined_members_counts = (
            yesterday_joined_membership_qs.values("network")
            .annotate(dcount=Count("network"))
            .order_by("-dcount")
        )
        if yesterday_joined_members_counts:
            data.update(
                {
                    "most_membership_yesterday": Network.objects.get(
                        uid=yesterday_joined_members_counts[0]["network"]
                    ).name
                }
            )
        all_time_membership_counts = (
            Member.objects.all()
            .values("network")
            .annotate(dcount=Count("network"))
            .order_by("-dcount")
        )
        if all_time_membership_counts:
            data.update(
                {
                    "most_membership_network": Network.objects.get(
                        uid=all_time_membership_counts[0]["network"]
                    ).name
                }
            )

        print(data)

        email_subject = data.get("subject")
        to_list = ["semih@peerbie.com ", "sales@peerbie.com"]
        send_active_users_mail(
            active_users_list,
            subject=email_subject,
            to_email=["semih@peerbie.com ", "sales@peerbie.com"],
            bcc=["peerbie@googlegroups.com"],
        )
        message = get_template("email/daily_report_email.html").render(data)
        msg = EmailMessage(email_subject, message, to=to_list, from_email=settings.DEFAULT_FROM_EMAIL)
        msg.content_subtype = "html"
        msg.send()
        # time = timezone.now().strftime('%Y-%m-%d:%T%p')