# payments/views.py
import json
from datetime import datetime, timedelta
from rest_framework.schemas import ManualSchema
import coreapi
import coreschema
import logging

import stripe
from django.conf import settings  # new
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.forms import forms
from django.http import HttpResponse, JsonResponse, Http404
from django.shortcuts import get_object_or_404, render, redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.translation import ugettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import TemplateView, FormView
from django.core.cache import cache
from rest_framework.response import Response

# from stripe.error import InvalidRequestError

from api.exceptions import ErrorBadRequest, ErrorNotFound, ErrorPermissions
from api.views import BaseView
from network_settings.models import SubscriptionTemplate
from networks.models import Network, Member
from payments.forms import NetworkPlanForm
from payments.models import (
    Transaction,
    Currency,
    NetworkCurrentPlan,
    # UserSubscriptionPlan,
    CouponCode,
)
from payments.serializers import (
    TransactionSerializer,
    CurrentPlanSerializer,
    CurrentPlanSerializerForNormalUser,
)
from payments.tasks import send_sales_mail, send_invoice_email, send_request_dump_email
from users.serializers import UserSerializer

stripe.api_key = settings.STRIPE_SECRET_KEY  # new

# You can find your endpoint's secret in your webhook settings
endpoint_secret = settings.SECRET_KEY


# Create your views here.

logger = logging.getLogger("payments.stripe_payment")


class LoginRequiredMixin(object):
    """It checks user is authenticated."""

    @classmethod
    def as_view(cls, **initkwargs):
        """It overrides the as_view set in the class definition."""
        view = super(LoginRequiredMixin, cls).as_view(**initkwargs)
        return login_required(view, login_url="/alpha/accounts/login/")


# class PaymentHome(LoginRequiredMixin, TemplateView):
#     template_name = 'payments_test.html'
#
#     def get_context_data(self, **kwargs):
#         context = super(PaymentHome, self).get_context_data(**kwargs)
#         networks = self.request.user.network_member.all().values('network__name', 'network__uid')
#         subs = SubscriptionTemplate.objects.get(uid='e23392ec-d156-448c-8761-8eaee692d8e7')
#         context.update({
#             'networks': networks,
#             'subscription': subs,
#             'username': self.request.user.profile.get_full_name,
#             'stripe_key': settings.STRIPE_PUBLISHABLE_KEY,
#             'CUSTOMER_ID': self.request.user.profile.get_stripe_customer_id()
#         })
#         return context
#
#     @csrf_exempt
#     def post(self, request, *args, **kwargs):
#         subs = SubscriptionTemplate.objects.get(uid='e23392ec-d156-448c-8761-8eaee692d8e7')
#         from networks.models import Network, Member
#         customer_id =  self.request.user.profile.get_stripe_customer_id()
#         payment_method_id = self.request.POST['payment_id']
#         member = Member.objects.get(uid='0d7d7fe5-ef7b-4fb9-842f-79cd90c2b002')
#         response = subs.purchase_subscription(member, customer_id, payment_method_id,5)
#         print(response.get('id'))
#         import ipdb;ipdb.set_trace()
#         pass
#         # purchase_subscription


# class PaymentView(TemplateView):
#     allowed_methods = ['get', 'post']
#     template_name = 'payments_test.html'
#
#     # authentication = (ApiKeyAuthentication, JWTAuthentication)
#
#     def get_context_data(self, **kwargs):  # new
#         context = super(PaymentView, self).get_context_data(**kwargs)
#         context.update({
#             'stripe_key': settings.STRIPE_PUBLISHABLE_KEY
#         })
#         return context

# def dispatch(self, request, *args, **kwargs):
#     if not self.request.user.is_authenticated():
#         raise ErrorPermissions()
#     return super(PaymentView, self).dispatch(request, *args, **kwargs)

# def get_session(self, amount, network, currency='USD', msg='', seats=1):
#     """Create a stripe session for payment."""
#     site_address = self.request.build_absolute_uri('/').strip("/")
#     success_url = site_address + '/alpha/payments/success/?session_id={CHECKOUT_SESSION_ID}'
#     cancel_url = site_address + '/alpha/payments/cancel/?session_id={CHECKOUT_SESSION_ID}'
#     description = '{0} subscription {1}'.format(msg, network)
#     if seats > 1:
#         description = description + "({0} seats)".format(seats)
#     print(success_url, cancel_url)
#     session = stripe.checkout.Session.create(
#         payment_method_types=['card'],
#         line_items=[{
#             'name': 'Susbcription',
#             'description': description,
#             'images': ['https://media.peerbie.com/media/peerbie_header.png'],
#             'amount': amount,
#             'currency': currency,
#             'quantity': 1,
#         }],
#
#         success_url=success_url,
#         cancel_url=cancel_url,
#     )
#     return session
#
# def get_payment_intent(self, amount, currency='USD'):
#     return stripe.PaymentIntent.create(
#         amount=amount,
#         currency=currency.lower(),
#         # Verify your integration in this guide by including this parameter
#         metadata={'integration_check': 'accept_a_payment'},
#     )

# def get_context_data(self, **kwargs):  # new
#     context = super(PaymentView, self).get_context_data(**kwargs)
#     subscription_templates = SubscriptionTemplate.objects.all()
#     circles = Circle.objects.all().order_by('name').values('name', 'uid')
#     context.update({
#         'circles': circles,
#         'subscription_templates': subscription_templates,
#     })
#     return context

# def get(self, request, *args, **kwargs):
#     network_uid = request.GET.get('network')
#     network = get_object_or_404(Network, uid=network_uid)
#     subscription_templates = SubscriptionTemplate.objects.filter(network_type__iexact=str(network.network_type))
#     if subscription_templates:
#         return JsonResponse(
#             {'subscription_templates': [template.summarized for template in subscription_templates]}, status=200)
#     return JsonResponse({'error': 'No subscription_template found for given details',
#                          }, status=404)

# @csrf_exempt
# def post(self, request, *args, **kwargs):
#     # subscription_uid = self.request.POST.get('subscription')
#     # seats_count = self.request.POST.get('seats_count')
#     network_uid = request.POST.get('network')
#     subscription_template_id = request.POST.get('subscription_template')
#     network = get_object_or_404(Network, uid=network_uid)
#     subscription_template = get_object_or_404(SubscriptionTemplate, uid=subscription_template_id)
#     seats_count = request.POST.get('seats', 0)
#     subscription_period = request.POST.get('renewal_frequency')
#     currency_code = request.POST.get('currency')
#     # response_type = request.POST.get('response_type')
#     subscription_msg = ''
#     if SubscriptionTemplate.RenewalFreequencies.from_slug(subscription_period) == \
#             SubscriptionTemplate.RenewalFreequencies.YEARLY.value:
#         fees = subscription_template.annual_fee
#         subscription_msg = "Annual"
#     elif SubscriptionTemplate.RenewalFreequencies.from_slug(subscription_period) == \
#             SubscriptionTemplate.RenewalFreequencies.MONTHLY.value:
#         fees = subscription_template.monthly_fee
#         subscription_msg = "Monthly"
#     else:
#         fees = 0
#         subscription_msg = "Not Defined"
#
#     user = self.user
#
#     error_list = []
#     seats_params = 1
#     if subscription_template.fee_type == SubscriptionTemplate.FeeTypes.PER_SEAT.value:
#         try:
#             seats_count = int(seats_count)
#             if seats_count > 0:
#                 fees = int(fees) * int(seats_count)
#                 seats_params = seats_count
#             else:
#                 fees = 0
#                 error_list.append('Invalid Seat Count')
#
#         except TypeError:
#             seats_count = None
#             seats_params = 1
#             error_list.append('Invalid Seat Count')
#     if not network:
#         error_list.append('Invalid Network')
#     if not subscription_template:
#         error_list.append('Invalid Subscription template')
#     if currency_code and not Currency.objects.filter(symbol__iexact=currency_code).exists():
#         error_list.append('Invalid Currency Code')
#     if fees < 0.5:
#         error_list.append('Payment amount is too low')
#
#     if not error_list:
#         # fees = int(subscription_template.fee) if subscription_template.fee else 0
#         total_fees = fees * 100
#         if not currency_code:
#             try:
#                 currency_code = user.profile.country.currency_code
#             except AttributeError:
#                 currency_code = 'USD'
#         # session = self.get_session(total_fees, network.name, currency_code.lower(),
#         #                            subscription_msg, seats_params)
#         # session_id = session.get('id')
#         payment_intent = self.get_payment_intent(total_fees, currency_code.lower())
#         payment_intent_id = payment_intent.get('id')
#         member = Member.objects.filter(user=self.user, network=network).first()
#         currency = Currency.objects.filter(symbol__iexact=currency_code).first()
#         # print(session_id)
#         Transaction.objects.create(stripe_charge_id=payment_intent_id,
#
#                                    member=member, status=Transaction.MembershipStatus.Pending.value,
#                                    amount=total_fees, currency=currency,
#                                    processed=datetime.now(), number_of_seats=seats_count,
#                                    user=user,
#                                    state=Transaction.States.PROCESSING.value,
#                                    subscription_template=subscription_template,
#                                    network=network
#                                    )
#         # if response_type and response_type.lower() == 'html':
#         #     return TemplateResponse(request, 'checkout_page.html', {
#         #         'CHECKOUT_SESSION_ID': session.get('id'),
#         #         'key': settings.STRIPE_PUBLISHABLE_KEY
#         #     })
#
#         description = '{0} subscription {1}'.format(subscription_msg, network)
#         if seats_params > 1:
#             description = description + "({0} seats)".format(seats_params)
#         return JsonResponse({
#             'CLIENT_SECRET': payment_intent.get('client_secret'),
#             'PAYMENT_INTENT_ID': payment_intent_id,
#             # 'CHECKOUT_SESSION_ID': session.get('id'),
#             'STRIPE_PUBLISHABLE_KEY': settings.STRIPE_PUBLISHABLE_KEY,
#             'amount': fees,
#             'description': description,
#         }, status=200)
#     return JsonResponse({'errors': error_list}, status=403)


# class SelectPlanView(LoginRequiredMixin, TemplateView):
#     template_name = 'select_plan.html'
#
#     def dispatch(self, request, *args, **kwargs):
#         network = get_object_or_404(Network, uid=kwargs.get('network_uid'))
#         return super(SelectPlanView, self).dispatch(request, *args, **kwargs)
#
#     def get_session(self, amount, network, currency='USD', msg='', seats=1):
#         """Create a stripe session for payment."""
#         site_address = self.request.build_absolute_uri('/').strip("/")
#         success_url = site_address + '/alpha/payments/success/?session_id={CHECKOUT_SESSION_ID}'
#         cancel_url = site_address + '/alpha/payments/cancel/?session_id={CHECKOUT_SESSION_ID}'
#         description = '{0} subscription {1}'.format(msg, network)
#         if seats > 1:
#             description = description + "({0} seats)".format(seats)
#         print(success_url, cancel_url)
#         session = stripe.checkout.Session.create(
#             payment_method_types=['card'],
#             line_items=[{
#                 'name': 'Susbcription',
#                 'description': description,
#                 'images': ['https://media.peerbie.com/media/peerbie_header.png'],
#                 'amount': amount,
#                 'currency': currency,
#                 'quantity': 1,
#             }],
#
#             success_url=success_url,
#             cancel_url=cancel_url,
#         )
#         return session
#
#     def get_context_data(self, **kwargs):  # new
#         context = super(SelectPlanView, self).get_context_data(**kwargs)
#         network = get_object_or_404(Network, uid=kwargs.get('network_uid'))
#         subscription_template = SubscriptionTemplate.objects.filter(
#          network_type__iexact=str(network.network_type)).first()
#         context.update({
#             'network_name': network.name,
#             'subscription': subscription_template
#         })
#         return context
#
#     def post(self, *args, **kwargs):
#         network = get_object_or_404(Network, uid=kwargs.get('network_uid'))
#
#         subscription_template = SubscriptionTemplate.objects.filter(
# network_type__iexact=str(network.network_type)).first()
#         seats_count = self.request.POST.get('seats', 0)
#         subscription_period = self.request.POST.get('subscription_period')
#         subscription_msg = ''
#         if int(subscription_period) == SubscriptionTemplate.RenewalFreequencies.YEARLY.value:
#             fees = subscription_template.annual_fee
#             subscription_msg = "Annual"
#         if int(subscription_period) == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value:
#             fees = subscription_template.monthly_fee
#             subscription_msg = "Monthly"
#         user = self.request.user
#
#         error_list = []
#         seats_params = 1
#         if subscription_template.fee_type == SubscriptionTemplate.FeeTypes.PER_SEAT.value:
#             try:
#                 seats_count = int(seats_count)
#                 fees = int(fees) * int(seats_count)
#                 seats_params = seats_count
#             except TypeError:
#                 seats_count = None
#                 seats_params = 1
#                 error_list.append('Invalid Seat Count')
#         if not network:
#             error_list.append('Invalid Network')
#         if not subscription_template:
#             error_list.append('Invalid Subscription template')
#         if not error_list:
#             # fees = int(subscription_template.fee) if subscription_template.fee else 0
#             total_fees = fees * 100
#             try:
#                 currency_code = user.profile.country.currency_code
#             except AttributeError:
#                 currency_code = 'USD'
#             session = self.get_session(total_fees, network.name, currency_code.lower(),
#                                        subscription_msg, seats_params)
#             session_id = session.get('id')
#             member = Member.objects.filter(user=self.request.user, network=network).first()
#             currency = Currency.objects.filter(symbol__iexact=currency_code).first()
#             print (session_id)
#             Transaction.objects.create(stripe_charge_id=session_id,
#                                        member=member, status=Transaction.MembershipStatus.Pending.value,
#                                        amount=total_fees, currency=currency,
#                                        processed=datetime.now(), number_of_seats=seats_count,
#                                        user=user,
#                                        state=Transaction.States.PROCESSING.value,
#                                        subscription_template=subscription_template
#                                        )
#             return TemplateResponse(self.request, 'checkout_page.html', {
#                 'CHECKOUT_SESSION_ID': session.get('id'),
#                 'key': settings.STRIPE_PUBLISHABLE_KEY
#             })
#         print (error_list)
#         return HttpResponseBadRequest(error_list=error_list)


class PaymentValidateView(BaseView):
    allowed_methods = ["get"]

    def get(self, request, *args, **kwargs):
        payment_intent_id = request.GET.get("payment_intent")
        try:
            payment_intent = stripe.PaymentIntent.retrieve(payment_intent_id)
        except Exception as e:
            return JsonResponse(
                {"error": "Couldnt fetch payment intent", "detail": str(e)}, status=400
            )
        amount = payment_intent.get("amount")
        transaction = get_object_or_404(Transaction, stripe_charge_id=payment_intent_id)
        if transaction and not transaction.member.user == self.user:
            return JsonResponse(
                {"error": "This payment was  performed by a different user"}, status=403
            )
        transaction.stripe_response_details = json.dumps(
            payment_intent.to_dict_recursive()
        )
        transaction.save()
        response_data = {}
        if payment_intent.get("status") == "succeeded":

            charges = payment_intent.get("charges")
            data = charges.get("data") if charges else []
            data = data[0]
            payment_date = data.get("created")
            if (
                payment_date
                and transaction.amount == amount
                and transaction.currency_id.lower() == payment_intent.get("currency")
            ):
                transaction.state = Transaction.States.OK.value
                payment_date = datetime.fromtimestamp(payment_date)
                transaction.start_date = payment_date
                if (
                    transaction.subscription_template.renewal_freequency
                    == SubscriptionTemplate.RenewalFreequencies.YEARLY.value
                ):
                    transaction.renewable_date = payment_date + timedelta(days=365)
                elif (
                    transaction.subscription_template.renewal_freequency
                    == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
                ):
                    transaction.renewable_date = payment_date + timedelta(days=30)
                transaction.status = Transaction.MembershipStatus.Active.value
                transaction.save()
                billing_details = data.get("billing_details")
                receipt_url = data.get("receipt_url")
                charge_id = data.get("id")
                response_data.update(
                    {
                        "billing_details": billing_details,
                        "receipt_url": receipt_url,
                        "amount": amount,
                        "renewable_date": transaction.renewable_date,
                        "receipt_number": data.get("receipt_number"),
                        "payment_method": data["payment_method_details"]["type"],
                        "transaction_id": charge_id,
                    }
                )
                if (
                    transaction.subscription_template.fee_type
                    == SubscriptionTemplate.FeeTypes.PER_SEAT.value
                ):
                    response_data.update({"seats": transaction.number_of_seats})

                # update to user's current plan table
                user_current_plan = NetworkCurrentPlan.objects.filter(
                    network=transaction.network
                ).first()
                created = False
                if not user_current_plan:
                    (
                        user_current_plan,
                        created,
                    ) = NetworkCurrentPlan.objects.get_or_create(
                        network=transaction.network, user=transaction.user
                    )
                if transaction not in user_current_plan.transactions.all():
                    user_current_plan.number_of_seats = (
                        user_current_plan.number_of_seats + transaction.number_of_seats
                    )
                    if (
                        user_current_plan.renewable_date
                        and user_current_plan.renewable_date
                        < transaction.renewable_date
                    ):
                        user_current_plan.renewable_date = transaction.renewable_date
                    user_current_plan.subscription_template = (
                        transaction.subscription_template
                    )
                    user_current_plan.transactions.add(transaction)
                    if created:
                        user_current_plan.start_date = transaction.start_date
                        user_current_plan.termination_request_date = (
                            transaction.termination_request_date
                        )
                    user_current_plan.save()
                # update to user's current plan table ends

            else:
                response_data.update(
                    {
                        "errors": "Payment succeeded but transaction amount or currency doesnt match with plan charges"
                    }
                )
        response_data.update({"status": payment_intent.get("status")})
        return JsonResponse(response_data)


@csrf_exempt
def webhook(request):
    data = json.loads(request.body)
    print(data)
    subscription_id = data.get("data", {}).get("object", {}).get("id", "")
    plan = NetworkCurrentPlan.objects.filter(
        stripe_subscription_id=subscription_id
    ).first()
    if plan:
        print(plan)
        plan.get_subscription_from_stripe()
    return HttpResponse(status=200)


@csrf_exempt
def invoice_webhook(request):

    try:
        data = json.loads(request.body)
        send_invoice_email.delay(data)
    except json.JSONDecodeError as e:
        print(e)
        pass
    except TypeError as e:
        print(e)
        pass
    return HttpResponse(status=200)


class TransactionsListView(BaseView):
    """
    Lists all the transactions of a user.
    url: alpha/payments/transactions
    """

    serializer_class = TransactionSerializer
    allowed_methods = ["get"]

    def get(self, request):
        """Returns a list of networks associated with a account"""

        # params = request.GET
        self.user = request.user

        queryset = Transaction.objects.filter(user=self.user)
        transaction_id = self.request.GET.get("transaction_id")
        if self.request.GET.get("transaction_id"):
            queryset = queryset.filter(uid=transaction_id)
        else:
            network_uid = request.GET.get("app_id", None) or request.GET.get(
                "network", None
            )
            if network_uid:
                queryset = queryset.filter(network_id=network_uid)

        serializer = TransactionSerializer(queryset, many=True)
        return Response(serializer.data)


class ActiveTransactions(BaseView):
    serializer_class = TransactionSerializer
    allowed_methods = ["get", "post"]
    network = None

    fields = [
        {
            "name": "action",
            "required": False,
            "description": "Action is used to cancel a subscription. Passing {action:cancel} cancels a subscription",
            "schema": coreschema.Array(),
        },
        {
            "name": "network",
            "required": True,
            "description": "Uid  of network",
            "schema": coreschema.String(),
        },
        {
            "name": "renewal_frequency",
            "required": True,
            "description": "Renewal Frequencies",
            "schema": coreschema.String(),
        },
        {
            "name": "subscription_template",
            "required": True,
            "description": "UID of the subscription_template",
            "schema": coreschema.String(),
        },
        {
            "name": "payment_id",
            "required": True,
            "description": "Stripe payment method id created from client side",
            "schema": coreschema.String(),
        },
        {
            "name": "seats",
            "required": False,
            "description": "Number of seats slected by customer. Default 1",
            "schema": coreschema.Integer(),
        },
        {
            "name": "coupon",
            "required": False,
            "description": "Coupon Code if any",
            "schema": coreschema.String(),
        },
    ]

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    def get(self, request):
        """Returns a list of networks associated with a account"""

        # params = request.GET
        network_uid = request.GET.get("app_id", None) or request.GET.get(
            "network", None
        )

        current_plan = (
            NetworkCurrentPlan.objects.filter(network=self.network)
            .select_related("network", "network__logo", "user", "subscription_template")
            .first()
        )
        if not current_plan:
            raise ErrorNotFound("Plan not found")

        if (
            current_plan.user == self.user
            or self.member.type == Member.Types.Admin.value
        ):
            serialiser = CurrentPlanSerializer
        else:
            serialiser = CurrentPlanSerializerForNormalUser
        if request.GET.get("remove_cache"):
            self.network.delete_from_cache()
            data = serialiser(instance=current_plan).data
            return Response(data)
        data = cache.get(f"{network_uid}-{serialiser.__class__.__name__}")
        if data:
            return Response(data)

        data = serialiser(instance=current_plan).data
        cache.set(f"{network_uid}-{serialiser.__class__.__name__}", data, 82800)
        return Response(data)

    def post(self, request):
        logger.info(f"Post call to update a plan, {request.user}")
        action = request.POST.get("action")
        network_uid = request.POST.get("network")
        subscription_period = request.POST.get("renewal_frequency")
        subscription_template_id = request.POST.get("subscription_template")
        payment_id = request.POST.get("payment_id")
        seats_count = request.POST.get("seats", 0)
        coupon_code = request.POST.get("coupon")
        currency_code = request.POST.get("currency") or "USD"
        try:
            seats_count = int(seats_count)
        except ValueError:
            seats_count = 0
        if not network_uid:
            raise ErrorBadRequest(_("Network is required"))
        current_plan = get_object_or_404(NetworkCurrentPlan, network_id=network_uid)
        try:
            current_plan.delete_from_cache()
        except Exception as e:
            print(e)
        if current_plan.is_appsumo:
            raise ErrorBadRequest(_("Not supported for appsumo"))
        currency = Currency.objects.filter(symbol__iexact=currency_code).first()
        if not currency_code:
            try:
                currency_code = self.user.profile.country.currency_code
            except AttributeError:
                currency_code = "USD"
        if not currency:
            currency = Currency.objects.filter(symbol__iexact=currency_code).first()

        network = get_object_or_404(Network, uid=network_uid)
        stripe_coupon_code = None
        coupon_obj = None
        if coupon_code:
            coupon_obj = get_object_or_404(CouponCode, code=coupon_code)
            stripe_coupon_code = coupon_obj.stripe_coupon_code
            if not coupon_obj.is_valid(network):
                return JsonResponse({"error": "Invalid Coupon"}, status=400)
        subscription = current_plan.get_subscription_from_stripe()
        if not subscription:
            # TODO Clean up this

            logger.info(f"No stripe subscription found. Creating a new one.")
            customer_id = self.user.profile.get_stripe_customer_id()

            subscription_template = get_object_or_404(
                SubscriptionTemplate, uid=subscription_template_id
            )
            member = Member.objects.filter(user=self.user, network=network).first()
            response = subscription_template.purchase_subscription(
                member=member,
                customer_id=customer_id,
                payment_method_id=payment_id,
                currency=currency,
                seats_count=seats_count,
                interval=subscription_period,
                coupon_code=stripe_coupon_code,
            )

            logger.info(f"Created a new subscription {response.get(subscription)}")
            if response.get("subscription"):
                data = {
                    "stripe_subscription_id": response.get("subscription").get("id"),
                    "start_date": response.get("start_date"),
                    "amount": response.get("amount"),
                    "seats": response.get("seats"),
                    "trial_end": response.get("trial_end", 0),
                    "trial_start": response.get("trial_start", 0),
                    "subscription": subscription_template.summarized,
                    "message": subscription_period,
                    "seats_params": seats_count,
                    "transaction_id": response.get("transaction_id"),
                    "status": response.get("status"),
                }

                current_plan = NetworkCurrentPlan.objects.filter(
                    network=network, stripe_subscription_id__isnull=False
                ).first()
                try:
                    current_plan.delete_from_cache()
                except Exception as e:
                    print(e)
                if current_plan:
                    if coupon_obj:
                        current_plan.save_coupon_transaction(
                            seats=seats_count,
                            coupon=coupon_obj,
                            subscription_period=subscription_period,
                        )
                    summarized_data = current_plan.get_subscription_summarized() or {}
                    data.update(
                        {
                            "subscription_stripe_data": summarized_data,
                            "invoice": summarized_data.get("invoice"),
                        }
                    )
                send_sales_mail.delay(
                    network_name=network.name,
                    admin_name=member.user.get_full_name(),
                    admin_phone=member.user.username,
                    admin_email=member.user.email,
                    purchase_type="New",
                    frequency=subscription_period,
                    seats=seats_count,
                    plan=subscription_template.name,
                    amount=data.get("amount"),
                )

                host = self.request.META.get("HTTP_HOST")
                meta = {
                    key: str(self.request.META[key]) for key in self.request.META.keys()
                }
                send_request_dump_email.delay(
                    host=host,
                    request_body=request.POST,
                    request_path=request.path,
                    request_headers=meta,
                    response=data,
                )
                try:
                    current_plan.get_subscription_from_stripe()
                except:
                    pass
                return JsonResponse(data, status=200)
            # TODO Clean up this ends
            raise ErrorBadRequest(str(response.get("error", str(response))))
        status = subscription.get("status")
        if status == "canceled":
            raise ErrorBadRequest(_("Subscription is cancelled purchase a new plan"))

        if not (
            Member.objects.filter(
                network_id=network_uid, type=Member.Types.Admin.value, user=self.user
            ).exists()
            or network.admin == self.user
        ):
            raise ErrorPermissions()
        subscription_template = None
        response = None
        actions = []
        if payment_id:
            try:
                success, message = self.user.profile.update_stripe_payment(payment_id)
            except Exception as e:
                success = False
                message = e
            if not success:
                return JsonResponse(
                    {"error": f"Attaching payment method failed {message}"}, status=400
                )
            else:
                actions.append("Payment Method Updated")

        if subscription_template_id:
            subscription_template = get_object_or_404(
                SubscriptionTemplate, uid=subscription_template_id
            )
        if subscription_period or seats_count or subscription_template_id:
            if action:
                raise ErrorBadRequest(_("Cant Pass action with other params"))
        actions_append, response = current_plan.manage_plan(
            seats_count,
            subscription_template,
            subscription_period,
            payment_id=payment_id,
            coupon_code=stripe_coupon_code,
        )
        if coupon_obj:
            current_plan.save_coupon_transaction(
                seats=seats_count,
                coupon=coupon_obj,
                subscription_period=subscription_period,
            )
        actions.append(actions_append)
        if action == "cancel":
            if not current_plan.stripe_subscription_id:
                raise ErrorBadRequest(_("No active subscriptions to cancel"))
            response = Response(current_plan.delete_stripe_subscription())
            actions.append("Cancelled Subscription")
        if response:
            if not response.data:
                response.data = {}
            response.data.update({"actions": actions})
            updated_plan = get_object_or_404(NetworkCurrentPlan, network_id=network_uid)
            summarized_subscription = updated_plan.get_subscription_summarized() or {}
            response.data.update(
                {
                    "subscription_stripe_data": summarized_subscription,
                    "invoice": summarized_subscription.get("invoice"),
                }
            )
            user = updated_plan.user
            amount = summarized_subscription.get("amount", 0)
            subscription_template = (
                subscription_template or updated_plan.subscription_template
            )
            try:
                updated_plan.get_subscription_from_stripe()
            except:
                pass
            if action != "cancel":
                send_sales_mail.delay(
                    network_name=network.name,
                    admin_name=user.get_full_name(),
                    admin_phone=user.username,
                    admin_email=user.email,
                    purchase_type="Existing",
                    frequency=subscription_period,
                    seats=seats_count,
                    plan=subscription_template.name,
                    amount=amount / 100,
                )

            host = self.request.META.get("HTTP_HOST")
            meta = {
                key: str(self.request.META[key]) for key in self.request.META.keys()
            }
            send_request_dump_email.delay(
                host=host,
                request_body=request.POST,
                request_path=request.path,
                request_headers=meta,
                response=response.data,
            )
            return response
        raise ErrorBadRequest(_("Incorrect Post"))


class SubscriptionViews(BaseView):
    allowed_methods = ["get", "post"]

    fields = [
        {
            "name": "action",
            "required": False,
            "description": "Action is used to cancel a subscription. Passing {action:cancel} cancels a subscription",
            "schema": coreschema.Array(),
        },
        {
            "name": "network",
            "required": True,
            "description": "Uid  of network",
            "schema": coreschema.String(),
        },
        {
            "name": "renewal_frequency",
            "required": True,
            "description": "Renewal Frequencies",
            "schema": coreschema.String(),
        },
        {
            "name": "subscription_template",
            "required": True,
            "description": "UID of the subscription_template",
            "schema": coreschema.String(),
        },
        {
            "name": "payment_id",
            "required": True,
            "description": "Stripe payment method id created from client side",
            "schema": coreschema.String(),
        },
        {
            "name": "seats",
            "required": False,
            "description": "Number of seats slected by customer. Default 1",
            "schema": coreschema.Integer(),
        },
        {
            "name": "coupon",
            "required": False,
            "description": "Coupon Code if any",
            "schema": coreschema.String(),
        },
    ]

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    def get(self, request, *args, **kwargs):
        network_uid = request.GET.get("network")
        if not network_uid or network_uid == "null":
            raise ErrorBadRequest("Invalid network")
        network = get_object_or_404(Network, uid=network_uid)
        subscriptions = SubscriptionTemplate.objects.filter(
            network_type__iexact=str(network.network_type)
        ).exclude(
            subscription_type=SubscriptionTemplate.SubscriptionTypes.INDIVIDUAL.value
        )
        subscription_templates = [template.summarized for template in subscriptions if not template.is_add_on]
        add_ons = [template.summarized for template in subscriptions if template.is_add_on]
        customer_id = request.user.profile.get_stripe_customer_id()
        if subscription_templates:
            return JsonResponse(
                {
                    "subscription_templates": subscription_templates,
                    "add_ons": add_ons,
                    "stripe_key": settings.STRIPE_PUBLISHABLE_KEY,
                    "stripe_customer_id": customer_id,
                    "user": UserSerializer(
                        instance=request.user,
                        context={"network": network, "user": request.user},
                    ).data,
                },
                status=200,
            )
        return JsonResponse(
            {
                "error": "No subscription_template found for given details",
            },
            status=404,
        )

    def post(self, request, *args, **kwargs):
        # subscription_uid = self.request.POST.get('subscription')
        # seats_count = self.request.POST.get('seats_count')
        from networks.models import Network, Member

        network_uid = request.POST.get("network")
        subscription_template_id = request.POST.get("subscription_template")
        add_ons = request.POST.get("add_on", [])
        network = get_object_or_404(Network, uid=network_uid)
        subscription_template = get_object_or_404(
            SubscriptionTemplate, uid=subscription_template_id
        )
        seats_count = request.POST.get("seats", 0)
        subscription_period = request.POST.get("renewal_frequency")
        currency_code = request.POST.get("currency") or "USD"
        customer_id = self.user.profile.get_stripe_customer_id()
        payment_method_id = request.POST.get("payment_id")

        # response_type = request.POST.get('response_type')
        subscription_msg = ""
        if not (
            Member.objects.filter(
                network_id=network_uid, type=Member.Types.Admin.value, user=self.user
            ).exists()
            or network.admin == self.user
        ):
            raise ErrorPermissions()
        stripe_price_id = ""
        coupon_code = request.POST.get("coupon")
        coupon_obj = None
        stripe_coupon_code = None
        if coupon_code:
            coupon_obj = get_object_or_404(CouponCode, code=coupon_code)
            stripe_coupon_code = coupon_obj.stripe_coupon_code
            if not coupon_obj.is_valid(network):
                return JsonResponse({"error": "Invalid Coupon"}, status=400)
        if (
            not subscription_period
            or subscription_period
            not in SubscriptionTemplate.RenewalFreequencies.as_slugs()
        ):

            raise ErrorBadRequest(_("Renewal frequency is required"))
        if (
            SubscriptionTemplate.RenewalFreequencies.from_slug(subscription_period)
            == SubscriptionTemplate.RenewalFreequencies.YEARLY.value
        ):
            fees = subscription_template.annual_fee
            subscription_msg = "Annual"
            stripe_price_id = subscription_template.get_yearly_price_id()
        elif (
            SubscriptionTemplate.RenewalFreequencies.from_slug(subscription_period)
            == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
        ):
            fees = subscription_template.monthly_fee
            subscription_msg = "Monthly"
            stripe_price_id = subscription_template.get_monthly_price_id()
        else:
            fees = 0
            subscription_msg = "Not Defined"

        user = self.user

        error_list = []
        seats_params = 1
        if (
            subscription_template.renewal_freequency
            == SubscriptionTemplate.RenewalFreequencies.YEARLY.value
        ):
            if (
                SubscriptionTemplate.RenewalFreequencies.from_slug(subscription_period)
                == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
            ):
                error_list.append("Monthly Plan not Available")
                fees = 0

        if (
            subscription_template.fee_type
            == SubscriptionTemplate.FeeTypes.PER_SEAT.value
        ):
            try:
                seats_count = int(seats_count)
                if seats_count > 0:
                    try:
                        fees = int(fees) * int(seats_count)
                        seats_params = seats_count
                    except ValueError:
                        fees = 0
                        seats_params = seats_count
                else:
                    fees = 0
                    error_list.append("Invalid Seat Count")

            except TypeError:
                seats_count = None
                seats_params = 1
                error_list.append("Invalid Seat Count")
        if not network:
            error_list.append("Invalid Network")
        if not subscription_template:
            error_list.append("Invalid Subscription template")
        if (
            currency_code
            and not Currency.objects.filter(symbol__iexact=currency_code).exists()
        ):
            error_list.append("Invalid Currency Code")
        if subscription_template.stripe_price_id and fees < 0.5:
            error_list.append("Payment amount is too low")

        if subscription_template.stripe_price_id and not stripe_price_id:
            error_list.append(
                "Couldn't find matching stripe plan for selected interval"
            )
        if not error_list:
            # fees = int(subscription_template.fee) if subscription_template.fee else 0
            member = Member.objects.filter(user=self.user, network=network).first()
            currency = Currency.objects.filter(symbol__iexact=currency_code).first()
            if not currency_code:
                try:
                    currency_code = user.profile.country.currency_code
                except AttributeError:
                    currency_code = "USD"
            if not currency:
                currency = Currency.objects.filter(symbol__iexact=currency_code).first()
            if not subscription_template.stripe_price_id:
                response = subscription_template.purchase_free_plan(member, seats_count)
                response["subscription"] = subscription_template.summarized
                return JsonResponse(data=response, status=200)
            try:
                seats_count = int(seats_count)
            except ValueError:
                seats_count = 1
            current_plan = NetworkCurrentPlan.objects.filter(network=network).first()
            active = False
            existing_plan = True
            if current_plan:
                if current_plan.is_appsumo:
                    raise ErrorBadRequest(_("Not supported for appsumo"))
            try:
                if current_plan and current_plan.get_subscription_from_stripe().get(
                    "status"
                ) in ["trialing", "active"]:
                    active = True
            except Exception:
                active = False
                existing_plan = False

            if current_plan and active:
                actions, response = current_plan.manage_plan(
                    seats_count,
                    subscription_template,
                    subscription_period,
                    payment_method_id,
                    coupon_code=stripe_coupon_code
                )
                if coupon_obj:
                    current_plan.save_coupon_transaction(
                        seats=seats_count,
                        coupon=coupon_obj,
                        subscription_period=subscription_period,
                    )
                # Handle addons
                success, error_list = current_plan.handle_add_on(add_ons)

                try:
                    current_plan.delete_from_cache()
                except Exception as e:
                    print(e)
                if response:
                    response.data.update({"actions": actions, "addons": {"success": success, "errors": error_list, "add_ons": current_plan.add_ons}})
                    return response
            else:
                response = subscription_template.purchase_subscription(
                    member=member,
                    customer_id=customer_id,
                    payment_method_id=payment_method_id,
                    currency=currency,
                    seats_count=seats_count,
                    interval=subscription_period,
                    coupon_code=stripe_coupon_code,
                )
                existing_plan = False
            if response.get("subscription"):
                data = {
                    "stripe_subscription_id": response.get("subscription").get("id"),
                    "start_date": response.get("start_date"),
                    "amount": response.get("amount"),
                    "seats": response.get("seats"),
                    "trial_end": response.get("trial_end", 0),
                    "trial_start": response.get("trial_start", 0),
                    "subscription": subscription_template.summarized,
                    "message": subscription_msg,
                    "seats_params": seats_params,
                    "transaction_id": response.get("transaction_id"),
                    "status": response.get("status"),
                }

                current_plan = NetworkCurrentPlan.objects.filter(
                    network=network, stripe_subscription_id__isnull=False
                ).first()

                # Handle addons for new plan
                success, error_list = current_plan.handle_add_on(add_ons)
                try:
                    current_plan.delete_from_cache()
                except Exception as e:
                    print(e)
                if current_plan:
                    if coupon_obj:
                        current_plan.save_coupon_transaction(
                            seats=seats_count,
                            coupon=coupon_obj,
                            subscription_period=subscription_period,
                        )
                    summarized_data = current_plan.get_subscription_summarized() or {}
                    data.update(
                        {
                            "subscription_stripe_data": summarized_data,
                            "invoice": summarized_data.get("invoice"),
                            "addons": {"success": success, "errors": error_list, "add_ons": current_plan.add_ons}
                        }
                    )
                send_sales_mail.delay(
                    network_name=network.name,
                    admin_name=member.user.get_full_name(),
                    admin_phone=member.user.username,
                    admin_email=member.user.email,
                    purchase_type="New" if not existing_plan else "Existing",
                    frequency=subscription_msg,
                    seats=seats_count,
                    plan=subscription_template.name,
                    amount=data.get("amount"),
                )

                host = self.request.META.get("HTTP_HOST")
                meta = {
                    key: str(self.request.META[key]) for key in self.request.META.keys()
                }
                send_request_dump_email.delay(
                    host=host,
                    request_body=request.POST,
                    request_path=request.path,
                    request_headers=meta,
                    response=data,
                )
                try:
                    current_plan.get_subscription_from_stripe()
                except:
                    pass
                return JsonResponse(data, status=200)
            else:
                host = self.request.META.get("HTTP_HOST")
                meta = {
                    key: str(self.request.META[key]) for key in self.request.META.keys()
                }
                send_request_dump_email.delay(
                    host=host,
                    request_body=request.POST,
                    request_path=request.path,
                    request_headers=meta,
                    response=response,
                )
                return JsonResponse({"errors": response}, status=400)
        return JsonResponse({"errors": error_list}, status=403)


class StripeCustomerView(BaseView):
    allowed_methods = ["get", "post"]
    valid_data = ["name", "email", "phone", "address", "shipping"]

    def get(self, request, *args, **kwargs):
        if self.user.profile.stripe_customer_id:
            return JsonResponse(self.user.profile.parse_stripe_data(), status=200)
        return JsonResponse({"No stripe data"}, status=400)

    def post(self, request, *args, **kwargs):
        response = self.user.profile.update_stripe_data(request.POST or request.data)
        return JsonResponse(response, status=400 if response.get("error") else 200)


class SubscriptionTrialView(BaseView):
    allowed_methods = ["post"]

    def post(self, request):
        network_uid = request.POST.get("network")
        if not network_uid:
            raise ErrorBadRequest(_("Network is required"))
        network = get_object_or_404(Network, uid=network_uid)
        if network:
            response = network.create_trial_subscription()
            return Response(response)


# class IndividualSubscriptionViews(BaseView):
#     allowed_methods = ['get', 'post']

#     def get(self, request, *args, **kwargs):
#         network_uid = request.GET.get('network')
#         network = get_object_or_404(Network, uid=network_uid)
#         templates = SubscriptionTemplate.objects.filter(
#             subscription_type=SubscriptionTemplate.SubscriptionTypes.INDIVIDUAL.value)
#         subscription_templates = []
#         for template in templates:
#             subscription_templates.append(template.summarized)
#         customer_id = request.user.profile.get_stripe_customer_id()
#         if subscription_templates:
#             return JsonResponse(
#                 {'subscription_templates': subscription_templates,
#                  'stripe_key': settings.STRIPE_PUBLISHABLE_KEY,
#                  'stripe_customer_id': customer_id,
#                  'user': UserSerializer(instance=request.user, context={'network': network, 'user': request.user}).data
#                  }, status=200)
#         return JsonResponse({'error': 'No subscription_template found for given details',
#                              }, status=404)

#     def post(self, request, *args, **kwargs):
#         # subscription_uid = self.request.POST.get('subscription')
#         # seats_count = self.request.POST.get('seats_count')
#         from networks.models import Network, Member
#         network_uid = request.POST.get('network')
#         subscription_template_id = request.POST.get('subscription_template')
#         network = get_object_or_404(Network, uid=network_uid)
#         subscription_template = get_object_or_404(SubscriptionTemplate, uid=subscription_template_id,
#                                                   subscription_type=SubscriptionTemplate.SubscriptionTypes.INDIVIDUAL.value)
#         subscription_period = request.POST.get('renewal_frequency')
#         currency_code = request.POST.get('currency') or 'USD'
#         customer_id = self.user.profile.get_stripe_customer_id()
#         payment_method_id = request.POST.get('payment_id')

#         # response_type = request.POST.get('response_type')
#         subscription_msg = ''
#         stripe_price_id = ''
#         if SubscriptionTemplate.RenewalFreequencies.from_slug(subscription_period) == \
#                 SubscriptionTemplate.RenewalFreequencies.YEARLY.value:
#             fees = subscription_template.annual_fee
#             subscription_msg = "Annual"
#             stripe_price_id = subscription_template.get_yearly_price_id()
#         elif SubscriptionTemplate.RenewalFreequencies.from_slug(subscription_period) == \
#                 SubscriptionTemplate.RenewalFreequencies.MONTHLY.value:
#             fees = subscription_template.monthly_fee
#             subscription_msg = "Monthly"
#             stripe_price_id = subscription_template.get_monthly_price_id()
#         else:
#             fees = 0
#             subscription_msg = "Not Defined"

#         user = self.user

#         error_list = []
#         seats_params = 1
#         if subscription_template.renewal_freequency == SubscriptionTemplate.RenewalFreequencies.YEARLY.value:
#             if SubscriptionTemplate.RenewalFreequencies.from_slug(subscription_period) == \
#                     SubscriptionTemplate.RenewalFreequencies.MONTHLY.value:
#                 error_list.append('Monthly Plan not Available')
#                 fees = 0

#         if not network:
#             error_list.append('Invalid Network')
#         if not subscription_template:
#             error_list.append('Invalid Subscription template')
#         if currency_code and not Currency.objects.filter(symbol__iexact=currency_code).exists():
#             error_list.append('Invalid Currency Code')
#         if subscription_template.stripe_price_id and fees < 0.5:
#             error_list.append('Payment amount is too low')

#         if subscription_template.stripe_price_id and not stripe_price_id:
#             error_list.append('Couldn\'t find matching stripe plan for selected interval')
#         if not error_list:
#             # fees = int(subscription_template.fee) if subscription_template.fee else 0
#             member = Member.objects.filter(user=self.user, network=network).first()
#             currency = Currency.objects.filter(symbol__iexact=currency_code).first()
#             if not currency_code:
#                 try:
#                     currency_code = user.profile.country.currency_code
#                 except AttributeError:
#                     currency_code = 'USD'
#             # if not subscription_template.stripe_price_id:
#             #     response = subscription_template.purchase_free_plan(member, seats_count)
#             #     response['subscription'] = subscription_template.summarized
#             #     return JsonResponse(
#             #         data=response, status=200
#             #     )

#             users_current_plan = UserSubscriptionPlan.objects.filter(
#                 user=self.user, network=network, stripe_subscription_id__isnull=False).first()
#             if users_current_plan:
#                 actions, response = users_current_plan.manage_plan(
#                     subscription_template, subscription_period, payment_method_id)
#                 if response:
#                     response.data.update({'actions': actions})
#                     return response
#             else:
#                 response = subscription_template.purchase_individual_subscription(
#                     member=member, customer_id=customer_id, payment_method_id=payment_method_id,
#                     currency=currency, interval=subscription_period)
#             if response.get('subscription'):
#                 data = {
#                     'stripe_subscription_id': response.get('subscription').get('id'),
#                     'start_date': response.get('start_date'),
#                     'amount': response.get('amount'),
#                     'seats': response.get('seats'),
#                     'trial_end': response.get('trial_end', 0),
#                     'trial_start': response.get('trial_start', 0),
#                     'subscription': subscription_template.summarized,
#                     'message': subscription_msg,
#                     'seats_params': seats_params,
#                     'transaction_id': response.get('transaction_id'),
#                 }
#                 current_plan = UserSubscriptionPlan.objects.filter(
#                     user=self.user, network=network, stripe_subscription_id__isnull=False).first()
#                 if current_plan:
#                     subscription_summarized = current_plan.get_subscription_summarized() or {}
#                     data.update({
#                         'subscription_stripe_data': subscription_summarized,
#                         'invoice': subscription_summarized.get('invoice'),
#                     })
#                 return JsonResponse(data, status=200)
#             else:
#                 return JsonResponse({'errors': response}, status=400)
#         return JsonResponse({'errors': error_list}, status=403)


class InvoiceListView(LoginRequiredMixin, TemplateView):
    template_name = "invoice_payment_page.html"
    network_current_plan = None

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_staff or request.user.is_superuser:
            self.network_current_plan = get_object_or_404(
                NetworkCurrentPlan, uid=kwargs.get("uid")
            )
            return super().dispatch(request, *args, **kwargs)
        return Http404()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        status = "open"
        if self.request.GET.get("status"):
            status = None
        context.update(
            {
                "invoices": self.network_current_plan.get_invoices(status=status),
                "status": status,
                "uid": kwargs.get("uid"),
                "admin_url": reverse(
                    "admin:payments_networkcurrentplan_change",
                    args=(kwargs.get("uid"),),
                ),
            }
        )
        return context

    def post(self, request, *args, **kwargs):
        invoice_id = request.POST.get("invoice")
        success, response = self.network_current_plan.mark_paid(invoice_id)
        return JsonResponse({"success": success, "message": response})


class ManualInvoiceCreateView(LoginRequiredMixin, FormView):
    template_name = "invoice_create.html"
    network_current_plan = None
    form_class = NetworkPlanForm

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_staff or request.user.is_superuser:
            return super().dispatch(request, *args, **kwargs)
        return Http404()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "uid": kwargs.get("uid"),
                "admin_url": reverse(
                    "admin:payments_networkcurrentplan_change",
                    args=(self.kwargs.get("uid"),),
                ),
                "invoice_list": reverse(
                    "payments:create_manual_invoice",
                    kwargs={"uid": self.kwargs.get("uid")},
                ),
                # 'network': self.network
                # "form": NetworkPlanForm
            }
        )
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if not self.network_current_plan:
            self.network_current_plan = NetworkCurrentPlan.objects.filter(
                uid=self.kwargs.get("uid")
            ).first()
        kwargs["network"] = self.network_current_plan.network
        return kwargs

    def form_valid(self, form):
        subscription_template = form.cleaned_data.get("subscription_template")
        seats_count = form.cleaned_data.get("seats")
        stripe_coupon_code = form.cleaned_data.get("coupon_code")
        subscription_period = form.cleaned_data.get("renewal_frequency")
        response = self.network_current_plan.manual_payment(
            renewal_freequency=subscription_period,
            subscription_template=subscription_template,
            seats=seats_count,
        )

        messages.add_message(self.request, messages.SUCCESS, response)
        return redirect(
            reverse(
                "payments:subscriptions_invoice",
                kwargs={"uid": self.network_current_plan.uid},
            )
        )


class InvoiceCreateView(LoginRequiredMixin, FormView):
    template_name = "invoice_create.html"
    network_current_plan = None
    form_class = NetworkPlanForm

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_staff or request.user.is_superuser:
            return super().dispatch(request, *args, **kwargs)
        return Http404()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "uid": kwargs.get("uid"),
                "admin_url": reverse(
                    "admin:payments_networkcurrentplan_change",
                    args=(self.kwargs.get("uid"),),
                ),
                "invoice_list": reverse(
                    "payments:create_stripe_invoice",
                    kwargs={"uid": self.kwargs.get("uid")},
                ),
                "no_card": True
                if not self.network_current_plan.get_payment_method()
                else False,
                "stripe_pk": settings.STRIPE_PUBLISHABLE_KEY
                # 'network': self.network
                # "form": NetworkPlanForm
            }
        )
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if not self.network_current_plan:
            self.network_current_plan = NetworkCurrentPlan.objects.filter(
                uid=self.kwargs.get("uid")
            ).first()
        kwargs["network"] = self.network_current_plan.network
        return kwargs

    def form_valid(self, form):
        subscription_template = form.cleaned_data.get("subscription_template")
        seats_count = form.cleaned_data.get("seats")
        stripe_coupon_code = form.cleaned_data.get("coupon_code")
        subscription_period = form.cleaned_data.get("renewal_frequency")
        if not self.network_current_plan.check_if_subscription_is_active():
            self.network_current_plan.network.create_trial_subscription(force=True)
        if self.request.POST.get("stripeToken"):
            success, message = self.network_current_plan.set_payment_method(
                self.request.POST.get("stripeToken")
            )
            if not success:
                messages.add_message(
                    self.request, messages.ERROR, f"Adding Card Failed: {message}"
                )
        response = self.network_current_plan.manage_plan(
            seats_count,
            subscription_template,
            subscription_period,
            coupon_code=stripe_coupon_code,
        )
        if stripe_coupon_code:
            self.network_current_plan.save_coupon_transaction(
                seats=seats_count,
                coupon=stripe_coupon_code,
                subscription_period=subscription_period,
            )
        messages.add_message(self.request, messages.INFO, response)
        return redirect(
            reverse(
                "payments:subscriptions_invoice",
                kwargs={"uid": self.network_current_plan.uid},
            )
        )


class CouponValidateView(BaseView):

    fields = [
        {
            "name": "network",
            "required": True,
            "description": "Uid  of network",
            "schema": coreschema.String(),
        },
        {
            "name": "coupon",
            "required": False,
            "description": "Coupon Code if any",
            "schema": coreschema.String(),
        },
    ]

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    def get(self, request, *args, **kwargs):
        network_uid = request.GET.get("network")
        coupon_code = request.GET.get("coupon")
        network = get_object_or_404(Network, uid=network_uid)
        coupon = get_object_or_404(CouponCode, code=coupon_code)
        if coupon.is_valid(network):
            return JsonResponse(
                {"valid": True, "percent_off": coupon.get_percent_discount()},
                status=200,
            )
        return JsonResponse({"error": "Invalid Coupon"}, status=400)