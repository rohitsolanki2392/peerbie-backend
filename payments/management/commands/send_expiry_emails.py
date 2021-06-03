"""Module includes management command that calculates expiring subscriptions."""
from django.core.management.base import BaseCommand
from datetime import datetime, timedelta
from networks.models import Member
from payments.models import NetworkCurrentPlan
from django.core.mail import send_mail

from users.tasks import payment_reminder_email


class Command(BaseCommand):
    """Command baseclass."""
    # 0 5 1 * * At 05:00 on day-of-month 1..
    # 0 5 * * 0 At 00:00 on At 05:00 on Sunday.
    # 0 5 * * * At 05:00.
    """ 
        0 5 * * * /home/peerbie/.venv/backend/bin/python2.7 /home/peerbie/backend/manage.py  send_circle_report 0
    """

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        date = datetime.now()

        subject_string = 'These networks are expiring in 3 days.'
        subject = ''
        self.stdout.write(self.style.WARNING(date.strftime("%d %B %Y, %H:%M:%S %p")))
        expired = []
        for plan in NetworkCurrentPlan.objects.all():
            subscription = plan.get_subscription()
            if subscription:
                parsed_subscription = plan.get_plan_if_multiple(subscription)
                plan.update_from_stripe(subscription, parsed_subscription)
                if subscription and subscription.get('trail_end'):
                    diff_trial = date.today() - date.fromtimestamp(subscription.get('trail_end'))
                    diff_bill = date.today() - datetime.fromtimestamp(subscription.get('current_period_end'))
                    if diff_trial == timedelta(days=-3) or diff_bill == timedelta(days=-3):
                        expired.append(plan)
                        email = plan.user.email
                        if not email:
                            admin = plan.network.admin
                            if not (admin and admin.email):
                                admin = Member.objects.filter(
                                    network_id=plan.network.uid,
                                    type=Member.Types.Admin.value
                                ).exclude(user__email__isnull=True).first()

                            email = admin.email
                        subject_string += "\n {0} - {1}".format(plan.network.name, email)
                        if email:
                            payment_reminder_email.delay(email)
        send_mail(
            'Networks subscriptions report {0} - {1} Expiring'.format(datetime.now(
            ).strftime("%d %B %Y"), len(expired)),
            subject_string,
            'no-reply@peerbie.com',
            ['semih@peerbie.com ', 'sudheerkdty@gmail.com'],
            fail_silently=True,
        )
