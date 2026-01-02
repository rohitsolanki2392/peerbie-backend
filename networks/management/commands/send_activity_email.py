"""Module includes management command that send activity reminder for user."""
import logging

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import datetime, timedelta
from django.contrib.auth.models import User
from django.db.models import Count, Q

from geo.models import Country
from issues.models import Issue, ToDo
from networks.models import Network, Member
from posts.models import Post
from django.core.mail import EmailMessage, send_mail
from django.template.loader import get_template
from generic.models import Invite

from users.models import Profile


class Command(BaseCommand):
    """Command baseclass."""

    # 0 5 1 * * At 05:00 on day-of-month 1..
    # 0 5 * * 0 At 00:00 on At 05:00 on Sunday.
    # 0 5 * * * At 05:00.
    """ 
        0 5 * * * /home/peerbie/.venv/backend/bin/python2.7 /home/peerbie/backend/manage.py  send_activity_email
        
        General Conditions:
            a) Enterprise customers (networks)
            b) Turkish users 
            
            CONDITIONS:
            1) a) Signed up. b) Today.  c) Network NOT selected 
            2) a) Zoom account NOT connected 
            3) a) joined a network b) ONLY himself in the network 
            4) a) has a network b) have not been ACTIVE last 3 days 
            5) Same as 4….. You can ignore it now….  
            6) a) has a network b) has NOT created a single issue at all 
            7) a) has a network  b) Has NOT created a single To-DO at all 
    """

    help = """
        Send Activity Status Email for new users.
        """
    # CREATE_NETWORK = 1
    # ADD_ZOOM = 2
    # ADD_MEMBERS = 3
    # NOT_LOGGED_3_DAYS = 4
    # NOT_LOGGED_3_DAYS_2 = 5
    # NO_ISSUE = 6
    # NO_TODO = 7
    # EMAIL_CONDITIONS = [
    #     Profile.ActivityEmailStatuses.NO_NETWORK,
    #     Profile.ActivityEmailStatuses.NO_ZOOM,
    #     Profile.ActivityEmailStatuses.NO_MEMBERS,
    #     Profile.ActivityEmailStatuses.NOT_ACTIVE,
    #     # Profile.ActivityEmailStatuses.NO_ ,
    #     Profile.ActivityEmailStatuses.NO_ISSUES,
    #     Profile.ActivityEmailStatuses.NO_TODO
    # ]

    def send_onboard_emails(self):

        #  7) a) has a network  b) Has NOT created a single To-DO at all
        logger = logging.getLogger("main")
        actions = "Promo Emails Sending Started {0}".format(
            timezone.now().strftime("%d %B %Y, %H:%M:%S %p")
        )
        print("Promo Emails Sending Started")
        logger.debug("Promo Emails Sending Started")
        two_days = timezone.now() - timedelta(days=2)

        four_days = timezone.now() - timedelta(days=4)
        all_users = (
            User.objects.filter(email__gt="", is_active=True)
            .exclude(profile__isnull=True)
            .exclude(profile__unsubscribe_mails=True)
        )
        all_users = all_users.filter(date_joined__gte=two_days).select_related(
            "profile"
        )
        invite_users = all_users.filter(date_joined__gte=four_days)

        users_with__todo_ids = (
            ToDo.objects.filter(user__in=all_users)
            .values_list("user_id", flat=True)
            .distinct()
        )
        users_without_todo = all_users.exclude(id__in=users_with__todo_ids)
        print(
            "Promo Emails For users without ToDo {0}".format(users_without_todo.count())
        )
        actions += "\nPromo Emails For users without ToDo {0}".format(
            users_without_todo.count()
        )
        logger.debug(
            "Promo Emails For users without ToDo {0}".format(users_without_todo.count())
        )
        for user in users_without_todo:
            profile = user.profile
            if profile.selected_promo_already_sent(7):
                continue
            if user.email and Member.objects.filter(user=user).exists():
                member = Member.objects.filter(user=user).only("network_id").first()
                from users.tasks import send_onboard_activity_email

                context = {
                    "title": "Create your own tasks and stay productive!",
                    "body1": "Hello, we noticed that you are logged in and not created any tasks to any network.",
                    "body2": "You can now create your own tasks and stay productive.",
                    "button_text": "Create Tasks Now!",
                    "button_url": "https://mywork.peerbie.com/%s?createtask=true"
                    % str(member.network_id),
                }

                send_count = send_onboard_activity_email(
                    content={
                        "subject": "Create your First Task",
                        "email": user.email,
                        "message": get_template("email/onboard_email.html").render(
                            context
                        ),
                    },
                    email=user.email,
                )

                if send_count > 0:
                    print(f"Mail-1 send to {user.email}")
                    logger.debug(f"Mail-1 send to {user.email}")

            profile.last_sent_activity_mail = (
                profile.ActivityEmailStatuses.N0_TODO_CREATED.value
            )
            profile.save()

        users_with_invites_ids = (
            Invite.objects.filter(invited_user__in=invite_users)
            .values_list("user_id", flat=True)
            .distinct()
        )
        users_without_invites = invite_users.exclude(id__in=users_with_invites_ids)

        for user in users_without_invites:
            profile = user.profile
            if profile.selected_promo_already_sent(8):
                continue
            if user.email and Member.objects.filter(user=user).exists():
                member = (
                    Member.objects.filter(user=user)
                    .values("network__share_url")
                    .first()
                )
                from users.tasks import send_onboard_activity_email

                context = {
                    "title": "Invite your friends to PeerBie!",
                    "body1": "Hello, we noticed that you are logged in and not invited any users to network.",
                    "body2": "You can now invite your friends and stay productive.",
                    "button_text": "Invite your friends now!",
                    "button_url": member["network__share_url"],
                }

                send_count = send_onboard_activity_email(
                    content={
                        "subject": "Create your First Task",
                        "email": user.email,
                        "message": get_template("email/onboard_email.html").render(
                            context
                        ),
                    },
                    email=user.email,
                )

                if send_count > 0:
                    print(f"Mail-2 send to {user.email}")
                    logger.debug(f"Mail-2 send to {user.email}")

            profile.last_sent_activity_mail = (
                profile.ActivityEmailStatuses.NO_INVITE.value
            )
            profile.save()

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""
        logger = logging.getLogger("main")
        start_time = timezone.now()
        print(f"Promo Emails Sending Started on {start_time}")
        self.send_onboard_emails()
        actions = "Promo Emails Sending Started {0}".format(
            timezone.now().strftime("%d %B %Y, %H:%M:%S %p")
        )
        print("Promo Emails Sending Started")
        logger.debug("Promo Emails Sending Started")
        last_week = timezone.now() - timedelta(days=10)
        email_sent_users_list = []
        all_users = (
            User.objects.filter(email__gt="", is_active=True)
            .exclude(profile__isnull=True)
            .exclude(profile__unsubscribe_mails=True)
            .select_related("profile")
        )
        all_users = all_users.filter(date_joined__gte=last_week)

        # Condition 1 - Users without network:
        users_without_network = all_users.filter(network_member__isnull=True)
        print(
            "Promo Emails For users without Network {0}".format(
                users_without_network.count()
            )
        )
        logger.debug(
            "Promo Emails For users without Network {0}".format(
                users_without_network.count()
            )
        )
        actions += "\nPromo Emails For users without Network {0}".format(
            users_without_network.count()
        )
        for user in users_without_network:
            if (
                user.email in email_sent_users_list
                or user.profile.selected_promo_already_sent(0)
            ):
                continue
            email_sent_users_list.append(user.email)
            user.profile.send_promotion_email(0)
        # Condition 2 Zoom account not connected
        users_without_zoom = all_users.filter(
            profile__zoom_user_id__isnull=True
        ).exclude(id__in=users_without_network.values_list("id", flat=True))

        print(
            "Promo Emails For users without Zoom {0}".format(users_without_zoom.count())
        )
        actions += "\nPromo Emails For users without Zoom {0}".format(
            users_without_zoom.count()
        )
        logger.debug(
            "Promo Emails For users without Zoom {0}".format(users_without_zoom.count())
        )
        for user in users_without_zoom:
            if (
                user.email in email_sent_users_list
                or user.profile.selected_promo_already_sent(1)
            ):
                continue

            email_sent_users_list.append(user.email)
            user.profile.send_promotion_email(1)
        # Condition 3  a) joined a network b) ONLY himself in the network
        # User.objects.annotate(networks=ArrayAgg('network_member__network__uid')).values('networks', 'id')
        single_member_users = all_users.annotate(
            member_count=Count("network_member__network__member_network")
        ).filter(member_count=1)
        print(
            "Promo Emails For users With network without members {0}".format(
                single_member_users.count()
            )
        )
        actions += "\nPromo Emails For users With network without members {0}".format(
            single_member_users.count()
        )
        logger.debug(
            "Promo Emails For users With network without members {0}".format(
                single_member_users.count()
            )
        )
        for user in single_member_users:
            if (
                user.email in email_sent_users_list
                or user.profile.selected_promo_already_sent(2)
            ):
                continue
            email_sent_users_list.append(user.email)
            user.profile.send_promotion_email(2)

        # 4) a) has a network b) have not been ACTIVE last 3 days
        day_filter = timezone.now() - timedelta(days=3)
        inactive_users = all_users.annotate(
            member_count=Count("network_member")
        ).filter(member_count__gte=1, last_login__lte=day_filter)
        print("Promo Emails For Inactive users {0}".format(inactive_users.count()))
        actions += "\nPromo Emails For Inactive users {0}".format(
            inactive_users.count()
        )
        logger.debug(
            "Promo Emails For Inactive users {0}".format(inactive_users.count())
        )
        for user in inactive_users:
            if (
                user.email in email_sent_users_list
                or user.profile.selected_promo_already_sent(3)
            ):
                continue
            email_sent_users_list.append(user.email)
            user.profile.send_promotion_email(3)
        # 5) Same as 4….. You can ignore it now….
        # 6) a) has a network b) has NOT created a single issue at all
        users_with_network_no_issue_ids = (
            Network.objects.exclude(
                pk__in=Issue.objects.exclude(network__isnull=True).values_list(
                    "network_id", flat=True
                )
            )
            .values_list("admin", flat=True)
            .distinct()
        )
        users_with_network_no_issue = all_users.filter(
            id__in=users_with_network_no_issue_ids
        )
        print(
            "Promo Emails For users without Issue {0}".format(
                users_with_network_no_issue.count()
            )
        )
        actions += "\nPromo Emails For users without Issue {0}".format(
            users_with_network_no_issue.count()
        )
        logger.debug(
            "Promo Emails For users without Issue {0}".format(
                users_with_network_no_issue.count()
            )
        )
        for user in users_with_network_no_issue:
            if (
                user.email in email_sent_users_list
                or user.profile.selected_promo_already_sent(4)
            ):
                continue
            email_sent_users_list.append(user.email)
            user.profile.send_promotion_email(4)

        #  7) a) has a network  b) Has NOT created a single To-DO at all
        users_with_network_no_todo_ids = (
            Network.objects.exclude(
                pk__in=ToDo.objects.exclude(network__isnull=True).values_list(
                    "network_id", flat=True
                )
            )
            .values_list("admin", flat=True)
            .distinct()
        )
        users_without_todo = all_users.filter(id__in=users_with_network_no_todo_ids)
        print(
            "Promo Emails For users without ToDo {0}".format(users_without_todo.count())
        )
        actions += "\nPromo Emails For users without ToDo {0}".format(
            users_without_todo.count()
        )
        logger.debug(
            "Promo Emails For users without ToDo {0}".format(users_without_todo.count())
        )
        for user in users_without_todo:
            if (
                user.email in email_sent_users_list
                or user.profile.selected_promo_already_sent(5)
            ):
                continue
            email_sent_users_list.append(user.email)
            user.profile.send_promotion_email(5)

        print("Promo Emails Sending Complete")
        end_time = timezone.now()
        print(f"Promo Emails Sending Completed on {end_time}")
        actions += "\nPromo Emails Sending Complete"
        logger.debug("Promo Emails Sending Complete")
        send_mail(
            "Promo emails report {0}".format(timezone.now().strftime("%d %B %Y")),
            actions,
            settings.DEFAULT_FROM_EMAIL,
            ["sudheerkdty@gmail.com"],
            fail_silently=True,
        )
        # self.send_onboard_emails()