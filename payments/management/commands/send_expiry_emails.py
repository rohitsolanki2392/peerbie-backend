"""Module includes management command that calculates expiring subscriptions."""
import logging

from django.core.management.base import BaseCommand
from datetime import datetime, timedelta
from networks.models import Member
from payments.models import NetworkCurrentPlan
from django.core.mail import send_mail
from django.conf import settings

from users.tasks import payment_reminder_email, account_deletion_reminder_email

logger = logging.getLogger("networks.tasks")


class Command(BaseCommand):
    """Command baseclass."""

    # 0 5 1 * * At 05:00 on day-of-month 1..
    # 0 5 * * 0 At 00:00 on At 05:00 on Sunday.
    # 0 5 * * * At 05:00.
    """ 
        0 5 * * * /home/peerbie/.venv/backend/bin/python2.7 /home/peerbie/backend/manage.py  send_expiry_emails
    """

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        date = datetime.now()

        subject_string_trail = "These networks are expiring in 3 days."
        subject_string_expired = "These networks will be deleted in 5 days."
        self.stdout.write(self.style.WARNING(date.strftime("%d %B %Y, %H:%M:%S %p")))
        expiring_in_three_days = []
        expired = []

        for plan in NetworkCurrentPlan.objects.all():

            try:
                subscription = plan.get_subscription_from_stripe()
            except Exception as e:
                print(datetime.now().isoformat(), plan.network, e)
                logger.exception(e)
                continue
            diff_trial = diff_ended = None
            try:
                if subscription:
                    parsed_subscription = plan.get_plan_if_multiple(subscription)
                    plan.update_from_stripe(subscription, parsed_subscription)
                    diff_trial = date.today() - date.fromtimestamp(
                        subscription.get("trial_end") or 0
                    )
                    diff_ended = date.today() - date.fromtimestamp(
                        subscription.get("ended_at") or 0
                    )
                    self.stdout.write(
                        self.style.WARNING(str(diff_trial) + str(diff_ended))
                    )
                    print(diff_trial, diff_ended)
                elif plan.is_manual_payment:
                    diff_trial = date.today() - plan.renewable_date
                    diff_ended = diff_trial
                    # if subscription and (diff_trial or diff_ended):
                    # diff_trial = date.today()
                    # diff_bill = date.today()
                    # if subscription.get('trial_end'):
                    #     diff_trial = date.today() - date.fromtimestamp(subscription.get('trial_end'))
                    # if subscription.get('current_period_end'):
                    #     diff_bill = date.today() - date.fromtimestamp(subscription.get('current_period_end'))
                    # diff_ended = date.today()
                    # if subscription.get('ended_at'):
                    #     diff_ended = date.today() - date.fromtimestamp(subscription.get('ended_at'))
                if diff_trial or diff_ended:
                    email = plan.user.email
                    try:
                        language = plan.user.profile.language.code
                    except:
                        language = "tr"
                    if not email:
                        admin = plan.network.admin
                        try:
                            language = plan.network.admin.profile.language.code
                        except:
                            language = "tr"
                        if not (admin and admin.email):
                            admin = (
                                Member.objects.filter(
                                    network_id=plan.network.uid,
                                    type=Member.Types.Admin.value,
                                )
                                .exclude(user__email__isnull=True)
                                .first()
                            )
                            email = admin.user.email if admin else None
                    # for reminding emails expiring in 3 days
                    if diff_trial.days == -3:  # or diff_bill == timedelta(days=-3)
                        expiring_in_three_days.append(plan)
                        subject_string_trail += "\n {0} - {1}".format(
                            plan.network.name, email or "No email"
                        )
                        self.stdout.write(
                            self.style.WARNING("expired" + plan.network.name)
                        )
                        print("expired", plan.network.name)
                        if email:
                            payment_reminder_email.delay(
                                email, network=plan.network.name, language=language
                            )

                    if diff_trial.days == 0:
                        plan.network.downgrade_free_plan()
                        subject_string_trail += "\n {0} - {1}".format(
                            plan.network.name, email or "No email"
                        )
                        self.stdout.write(
                            self.style.WARNING(
                                "switching to free plan" + plan.network.name
                            )
                        )
                        print("expired", plan.network.name)
                        if email:
                            pass
                            # payment_reminder_email.delay(email, network=plan.network.name, language=language)

                    # for reminding emails expired in 85 days before getting deleted
                    if diff_ended.days == 85:  # == timedelta(days=85):
                        expired.append(plan)
                        subject_string_expired += "\n {0} - {1}".format(
                            plan.network.name, email or "No email"
                        )
                        self.stdout.write(
                            self.style.WARNING("deletion" + plan.network.name)
                        )
                        print("deletion", plan.network.name)
                        if email:
                            account_deletion_reminder_email.delay(
                                email, network=plan.network.name, language=language
                            )
            except Exception as e:
                logger.exception(e)
        subject_string = "{0}\n\n\n\n\n{1}".format(
            subject_string_trail, subject_string_expired
        )
        send_mail(
            "Networks subscriptions report {0} - {1} Expiring {2} Expired".format(
                datetime.now().strftime("%d %B %Y"),
                len(expiring_in_three_days),
                len(expired),
            ),
            subject_string,
            settings.DEFAULT_FROM_EMAIL,
            ["semih@peerbie.com ", "sales@peerbie.com", "peerbie@googlegroups.com"],
            fail_silently=True,
        )