from datetime import datetime

import peerbie.celery as peerbie_celery
from django.core.mail import EmailMessage, send_mail
from django.template.loader import get_template
from django.conf import settings

from payments.partnerstack_helpers import PartnerStack


@peerbie_celery.app.task
def send_sales_mail(
    network_name,
    admin_name,
    admin_phone,
    admin_email,
    purchase_type,
    frequency,
    seats,
    plan,
    amount,
):

    from_email = settings.DEFAULT_FROM_EMAIL
    to_email = "sales@peerbie.com"

    template_name = "email/email_template.html"
    subject = "New purchase on network {0}".format(network_name)

    data = {
        "Network Name:": network_name,
        "Admin Name:": admin_name,
        "Admin Phone Number :": admin_phone,
        "Admin Email Address:": admin_email,
        "Purchase Type:": purchase_type,  # New / Existing
        "Frequency :": frequency,  # Monthly / Yearly
        "Number of seats :": seats,
        "Package :": plan,  # Premium / Business
        "Amount Charged:": amount,
    }
    message = ""
    for key, value in data.items():
        message += "{0} {1} <br>".format(key, value)
    data = {"en": True, "title_message": subject, "message_body1": message}

    message = get_template(template_name).render(data)
    msg = EmailMessage(subject, message, to=[to_email], from_email=from_email)
    msg.content_subtype = "html"
    msg.send()


@peerbie_celery.app.task
def send_invoice_email(data):
    from_email = settings.DEFAULT_FROM_EMAIL
    template_name = "email/email_template.html"
    invoice_type = data.get("type")
    data = data.get("data") or data
    # invoice_number = data.get('object', {}).get('id')
    invoice_number = data.get("object", {}).get("number")
    subscription_data = data.get("object", {}).get("subscription", {})
    invoice_obj = data.get("object", {})
    amount_due = invoice_obj.get("amount_due", 0) or 0
    amount_paid = invoice_obj.get("amount_paid", 0) or 0
    is_paid = invoice_obj.get("paid")
    amount_remaining = invoice_obj.get("amount_remaining", 0) or 0
    if amount_remaining == 0 and amount_paid == 0:
        print("Trial subscription")
        return False
    payment_status = "Failed" if invoice_type == "invoice.payment_failed" else "Success"
    if isinstance(subscription_data, dict):
        subscription_id = subscription_data.get("id")
    else:
        subscription_id = subscription_data

    network_plan = None
    if subscription_id:
        from payments.models import NetworkCurrentPlan

        network_plan = NetworkCurrentPlan.objects.filter(
            stripe_subscription_id=subscription_id
        ).first()
    email = invoice_obj.get("customer_email")
    if network_plan:
        cached_subscription = network_plan.get_subscription_summarized(update=True)
        interval = cached_subscription.get("interval")
        seats = cached_subscription.get("number_of_seats")
        interval = (
            "Monthly" if interval == "month" else "Yearly" if interval == "year" else ""
        )
        invoice_url = network_plan.generate_invoice_url
        plan_name = network_plan.subscription_template.name
        plan = "({0}) {1} seats {2} Package".format(interval, seats, plan_name)
        if is_paid and payment_status != "Failed":
            amount_remaining = 0
            amount_paid = amount_due

        table_data = {
            "Workspace Name": network_plan.network.name,
            "Plan": plan,
            "Date": datetime.fromtimestamp(invoice_obj.get("created")),
            "Invoice Number": invoice_number,
            # 'Subscription Id': subscription_id,
            "Payment Method": invoice_obj.get("default_payment_method"),
            "Amount Due": "{0} {1}".format(
                amount_due / 100, invoice_obj.get("currency")
            ),
            "Amount Paid": "{0} {1}".format(
                amount_paid / 100, invoice_obj.get("currency")
            ),
            "Amount Remaining": "{0} {1}".format(
                amount_remaining / 100, invoice_obj.get("currency")
            ),
        }

        if network_plan.user.email:
            email = network_plan.user.email

        message_body2 = "IMPORTANT: The balance will be automatically charged so you don’t need to take any action."

        if payment_status == "Failed":
            message_body2 = "IMPORTANT: Automatic Payment Was failed. Please update your card or pay using the link in the invoice attached."
        else:
            try:
                from networks.models import Member

                emails = list(
                    Member.objects.filter(
                        network_id=network_plan.network.uid,
                        type=Member.Types.Admin.value,
                    ).values_list("user__email", flat=True)
                )
                if network_plan.network.admin:
                    emails.append(network_plan.network.admin.email)
                PartnerStack().create_transaction(
                    user_email=email,
                    amount=amount_paid,
                    product=subscription_id,
                    currency=invoice_obj.get("currency"),
                    network_uid=network_plan.network.uid,
                    emails=emails,
                    subscription_name=plan_name,
                )
            except Exception as e:
                print(e)
                pass
        subject = "PeerBie MyWork Payments {0}".format(payment_status)
        message_body1 = (
            "Your PeerBie MyWork Workspace {0} invoice is available. "
            "Please find the PDF document <a href='{1}'>here</a> .".format(
                interval, invoice_url
            )
        )
        message_body3 = 'Have a billing question? <a href="mailto:sales@peerbie.com">Contact us</a> and include invoice number'

        context = {
            "en": True,
            "email": email,
            "title_message": subject,
            "message_body1": message_body1,
            "message_body2": message_body2,
            "message_body3": message_body3,
            "btn_text": None,
            "btn_url": "https://my.peerbie.com/",
            "image1": None,
            "image2": None,
            "table_data": table_data,
        }
        message = get_template(template_name).render(context)
        msg = EmailMessage(
            subject,
            message,
            to=[email],
            cc=["sales@peerbie.com"],
            bcc=["peerbie@googlegroups.com"],
            from_email=from_email,
        )
        msg.content_subtype = "html"
        msg.send()


@peerbie_celery.app.task
def send_request_dump_email(
    host, request_path, request_headers, request_body, response
):
    subject = "[Debug mail] Payment on {0}".format(host)
    body = """
    path - {0}
    request headers - {1}
    request body - {2}
    response from server - {3}
    """.format(
        request_path, request_headers, request_body, response
    )
    if "127.0.0.1" in host or "localhost" in host:
        print("Disabling for ", host)
        return False
    from_email = settings.DEFAULT_FROM_EMAIL
    send_mail(
        subject,
        body,
        from_email,
        ["sudheerkdty@gmail.com", "kishorekdty@gmail.com"],
        fail_silently=False,
    )


@peerbie_celery.app.task
def send_manual_payment_receipt(plan_id, interval, seats, amount_paid, invoice_number):
    from_email = settings.DEFAULT_FROM_EMAIL
    template_name = "email/email_template.html"
    from payments.models import NetworkCurrentPlan

    plan = NetworkCurrentPlan.objects.get(uid=plan_id)
    subscription_template = plan.subscription_template
    plan_name = subscription_template.name
    network = plan.network
    plan = "({0}) {1} seats {2} Package".format(interval, seats, plan_name)

    table_data = {
        "Workspace Name": network.name,
        "Plan": plan,
        "Date": datetime.today(),
        "Invoice Number": invoice_number,
        # 'Subscription Id': subscription_id,
        "Payment Method": "Cash",
        "Amount Due": "{0} {1}".format(amount_paid, "USD"),
        "Amount Paid": "{0} {1}".format(amount_paid, "USD"),
        "Amount Remaining": "{0} {1}".format(0, "USD"),
    }

    # message_body2 = "IMPORTANT: The balance will be automatically charged so you don’t need to take any action."
    email = ""
    try:
        from networks.models import Member

        emails = list(
            Member.objects.filter(
                network_id=network.uid, type=Member.Types.Admin.value
            ).values_list("user__email", flat=True)
        )
        if network.admin:
            emails.append(network.admin.email)
            email = network.admin.email
        if not email:
            email = emails[0] if emails else ""
    except Exception as e:
        print(e)
        pass
    subject = "PeerBie MyWork Payments {0}".format("Success")
    message_body1 = (
        f"Your PeerBie MyWork Workspace {network.name} invoice is available. "
    )
    message_body3 = 'Have a billing question? <a href="mailto:sales@peerbie.com">Contact us</a> and include invoice number'

    context = {
        "en": True,
        "email": email,
        "title_message": subject,
        "message_body1": message_body1,
        "message_body2": "",
        "message_body3": message_body3,
        "btn_text": None,
        "btn_url": "https://my.peerbie.com/",
        "image1": None,
        "image2": None,
        "table_data": table_data,
    }
    message = get_template(template_name).render(context)
    msg = EmailMessage(
        subject,
        message,
        to=[email],
        cc=["sales@peerbie.com"],
        bcc=["peerbie@googlegroups.com"],
        from_email=from_email,
    )
    msg.content_subtype = "html"
    msg.send()