from decimal import Decimal

from django import forms
from django.utils.translation import ugettext as _


class GenericForm(forms.Form):
    """Subclasses of this form perform validation on the fields defined in them
    and save to the model instance passed as the 'instance' parameter in the
    save method."""

    def save(self, instance, commit=True):
        """By default the model instance gets saved to the database,
        but that can be overriden by setting the 'commit' parameter to false"""
        # set all the values retrieved from the subclassed form
        for key, value in self.cleaned_data.items():
            setattr(instance, key, value)

        # save the instance
        if commit:
            instance.save()
        return instance


class CommentForm(GenericForm):
    text = forms.CharField(widget=forms.Textarea, required=False)
    auto_generated = forms.BooleanField(required=False)


class FlagForm(GenericForm):
    # FIXME: should actually read a list of reasons from the model
    reason = forms.CharField(max_length=15)
    text = forms.CharField(max_length=200, required=False)


class RatingForm(GenericForm):
    rating = forms.ChoiceField(
        choices=(
            (1, "*"),
            (2, "**"),
            (3, "***"),
            (4, "****"),
            (5, "*****"),
        )
    )


class RSVPForm(GenericForm):
    attending = forms.CharField(max_length=5, required=False)

    def clean(self):
        cleaned_data = super(RSVPForm, self).clean()
        attending = cleaned_data.get("attending", None)
        if not bool(attending):
            attending = 1
        if isinstance(attending, str):
            attending = attending.lower()
            if attending.isdigit():
                attending = int(attending)
        if attending in [1, "attend", "going"]:
            cleaned_data["attending"] = 1
        elif attending == 0 or attending == "not_going":
            cleaned_data["attending"] = 0
        elif attending == 2 or attending == "maybe":
            cleaned_data["attending"] = 2
        else:
            raise forms.ValidationError(
                _(
                    "Select a valid choice. %(attending)s is not one of the available choices."
                )
                % {"attending": attending}
            )
        return cleaned_data


class PurchaseForm(GenericForm):
    savings = forms.DecimalField(max_digits=10, decimal_places=2, required=False)
    redeemed = forms.BooleanField(required=False, initial=False)
    totalSpent = forms.DecimalField(
        required=False, min_value=Decimal(0.0), max_value=Decimal(10000.0)
    )
    inStore = forms.IntegerField(initial=0, required=False)

    def save(self, instance, commit=True):
        """By default the model instance gets saved to the database,
        but that can be overriden by setting the 'commit' parameter to false"""
        # Copy the values to the instance
        instance.savings = self.cleaned_data["savings"]
        instance.redeemed = self.cleaned_data["redeemed"]

        # Only add the total spent if specified
        total_spent = self.cleaned_data.get("total_spent", None)
        if total_spent:
            instance.total_spent = total_spent
        else:
            # FIXME: one day this will have to take into consideration
            # objects that aren't offers
            instance.total_spent = 0  # instance.content.price_low
        instance.redemption_amount = 0  # instance.content.price_low
        instance.at_location = (
            self.cleaned_data["in_store"] if self.cleaned_data.get("in_store") else 0
        )

        # Save if required
        if commit:
            instance.save()
        return instance


class VoucherForm(GenericForm):
    paymentMethod = forms.CharField(max_length=32, required=False)
    credit = forms.CharField(max_length=32, required=False)
    quantity = forms.IntegerField(max_value=100, min_value=1, required=False, initial=1)
    savings = forms.DecimalField(max_digits=10, decimal_places=2, required=False)
    giftFlag = forms.BooleanField(required=False, initial=False)

    giftUserId = forms.IntegerField(required=False)
    giftToName = forms.CharField(required=False, max_length=30)
    giftToEmail = forms.CharField(required=False)
    giftToMessage = forms.CharField(required=False)
    giftDeliveryMethod = forms.IntegerField(required=False)
    stripeToken = forms.CharField(max_length=32, required=False)

    #
    # Initialization
    #
    def __init__(self, *args, **kwargs):
        self._content = kwargs.pop("content", None)
        self._user = kwargs.pop("user", None)
        self._payment_method = None
        self._stripe_token = None
        self._credit = None
        super(VoucherForm, self).__init__(*args, **kwargs)

    #
    # Properties
    #
    @property
    def user(self):
        return self._user

    @property
    def content(self):
        return self._content

    @property
    def parsed_payment_method(self):
        return self._payment_method

    @property
    def parsed_credit(self):
        return self._credit

    @property
    def parsed_stripe_token(self):
        return self._stripe_token

    #
    # Validation
    #
    def clean_payment_method(self):
        "Make sure the payment method exists and belongs to the user"
        from payments.models import PaymentMethod

        pm_pk = self.cleaned_data.get("payment_method", None)

        # Only validate if the payment method has been specified
        if bool(pm_pk):
            # Does it exist?
            try:
                pm = PaymentMethod.objects.get(pk=pm_pk)
            except PaymentMethod.DoesNotExist:
                raise forms.ValidationError(
                    _("The selected payment method doesn't exist")
                )

            # Does it belong to the user?
            if pm.user != self.user:
                raise forms.ValidationError(
                    _("The current user can't use the specified payment method")
                )

            # Save in the property
            self._payment_method = pm

        return pm_pk

    def clean_credit(self):
        "Retrieve the specified credit and check it belongs to the user"
        from payments.models import Reward

        credit_pk = self.cleaned_data.get("credit", None)

        if credit_pk:
            try:
                credit = Reward.objects.get(pk=credit_pk)
            except Reward.DoesNotExist:
                raise forms.ValidationError(_("The selected credit doesn't exist"))

            # Does it belong to the user
            if credit.user != self.user:
                raise forms.ValidationError(
                    _("The current user can't use the specified credit")
                )

            # Is it expired?
            if credit.is_expired:
                raise forms.ValidationError(
                    _("The credit you are trying to use has expired")
                )

            # Store for later use
            self._credit = credit

        return credit_pk

    def clean_gift_user_id(self):
        from django.contrib.auth.models import User

        user_pk = self.cleaned_data.get("gift_user_id", None)
        if user_pk:
            try:
                User.objects.get(pk=user_pk)
            except User.DoesNotExist:
                raise forms.ValidationError(_("The selected user doesn't exist"))
        return user_pk

    def clean_quantity(self):
        """
        Make sure the count of items isn't bigger than the amount the user is
        allowed to redeem for this content, minus the other purchases made by the
        same user on the same offer.

        NOTICE: this will only work for Offers as it is!
        """
        quantity = self.cleaned_data.get("count", 1)
        return quantity

    def clean_stripe_token(self):
        "Make sure the stripe token exists and belongs to the user"

        strip_token = self.cleaned_data.get("stripe_token", None)
        if bool(strip_token):
            # Save in the property
            self._stripe_token = strip_token

        return strip_token

    def save(self, instance, commit=True):
        from models import Voucher

        gift_flag = self.cleaned_data.get("gift_flag", None)
        instance.gift_delivery_method = self.cleaned_data.get(
            "gift_delivery_method", None
        )
        if gift_flag:
            if instance.gift_delivery_method is None:
                instance.gift_delivery_method = Voucher.DeliveryMethod.EMAIL.value

            if instance.gift_delivery_method == Voucher.DeliveryMethod.PRINT.value:
                instance.state = Voucher.States.OK.value
            else:
                instance.state = Voucher.States.UNCLAIMED.value

        # Save the instance
        if commit:
            instance.save()

        return instance


class VoucherPutForm(GenericForm):
    used = forms.DateTimeField(required=False)
    totalSpent = forms.DecimalField(
        required=False, min_value=Decimal(0.0), max_value=Decimal(10000.0)
    )

    def __init__(self, *args, **kwargs):
        "Save the `instance` parameter if present"
        self.instance = kwargs.pop("instance", None)
        self.error_code = None
        super(VoucherPutForm, self).__init__(*args, **kwargs)

    def clean_used(self):
        "Make sure to keep the state of the voucher consistent"

        used = self.cleaned_data.get("used", None)

        # Don't allow the merchant to 'unuse' the voucher
        if not used:
            self.error_code = "admin_action"
            raise forms.ValidationError(_("Only admins can mark vouchers as not used"))
        elif used and not self.instance.is_usable:
            # Fail if used
            if self.instance.is_used:
                self.error_code = "voucher_used"
                raise forms.ValidationError(_("Voucher already used"))

            # Fail if expired
            if self.instance.is_expired:
                self.error_code = "voucher_expired"
                raise forms.ValidationError(_("Trying to use an expired voucher"))

            # Fail if refunded
            if self.instance.is_refunded:
                self.error_code = "voucher_refunded"
                raise forms.ValidationError(_("This voucher has been refunded"))

            # Fail if claimed
            if self.instance.is_claimed:
                self.error_code = "voucher_claimed"
                raise forms.ValidationError(_("Cannot refund a claimed gift"))

        return used

    def save(self, commit=True):
        """By default the model instance gets saved to the database,
        but that can be overriden by setting the 'commit' parameter to false"""

        # Save used if specified and the previous value isn't `True`
        used = self.cleaned_data.get("used", None)
        if used is not None:
            self.instance.used = used

        # Save total_spent if specified
        total_spent = self.cleaned_data.get("total_spent", None)
        if total_spent is not None:
            self.instance.total_spent = total_spent

        # Save the instance
        if commit:
            self.instance.save()

        return self.instance


class UserVoucherPutForm(VoucherPutForm):
    def save(self, commit=True):
        """By default the model instance gets saved to the database,
        but that can be overriden by setting the 'commit' parameter to false"""

        # Save used if specified and the previous value isn't `True`
        used = self.cleaned_data.get("used", None)
        if used is not None:
            self.instance.used = used

        # Save total_spent if specified
        total_spent = self.cleaned_data.get("total_spent", None)
        price_low = 0  # self.instance.content.price_low

        if total_spent is not None:
            if Decimal(total_spent) < Decimal(price_low):
                self.instance.total_spent = price_low
            elif Decimal(total_spent) >= Decimal(price_low):
                self.instance.total_spent = total_spent
        else:
            self.instance.total_spent = price_low

        # Save the instance
        if commit:
            self.instance.save()

        return self.instance
