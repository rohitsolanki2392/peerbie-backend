from django import forms

from network_settings.models import SubscriptionTemplate
from uploads.fields import MultipleUploadField

from payments.models import RewardTrigger, CouponCode


class RewardTriggerForm(forms.Form):
    member_message = forms.CharField(required=True, max_length=100)
    image = MultipleUploadField(max_uids=1, required=False)

    title = forms.CharField(max_length=250, required=True)
    slug = forms.SlugField(max_length=75)
    member_limit = forms.IntegerField(initial=0, required=True)
    total_quantity = forms.IntegerField(initial=0, required=True)
    notifications_enabled = forms.BooleanField(initial=False, required=False)
    active = forms.BooleanField(initial=False, required=False)
    trigger = forms.SlugField(max_length=75, required=False)
    count = forms.IntegerField(initial=0, required=True)
    period = forms.IntegerField(initial=0, required=True)
    reward_type = forms.ChoiceField(
        initial=0, choices=RewardTrigger.Types.as_user_friendly()
    )
    reward_value = forms.CharField(max_length=250, required=True, initial="0")
    context = forms.ChoiceField(
        initial=RewardTrigger.Contexts.NETWORK.value,
        choices=RewardTrigger.Contexts.as_user_friendly(),
    )
    context_uid = forms.CharField(max_length=36, required=False)
    fine_print = forms.CharField(max_length=250, required=False)
    instruction = forms.CharField(widget=forms.Textarea, required=False)
    trigger_type = forms.ChoiceField(
        initial=RewardTrigger.TriggerTypes.REAL_TIME.value,
        choices=RewardTrigger.TriggerTypes.as_user_friendly(),
    )
    quick_action = forms.BooleanField(initial=False)
    quick_action_points = forms.IntegerField(required=False, initial=0)
    quick_action_time_minutes = forms.IntegerField(required=False, initial=1)

    FIELD_NAME_MAP = {"name": "name", "abbreviation": "abbreviation"}

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(RewardTriggerForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(RewardTriggerForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def copy_values(self, reward_trigger):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(reward_trigger, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(reward_trigger, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(reward_trigger, field_name, value)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            reward_trigger = self.instance
        else:
            reward_trigger = RewardTrigger()
        self.copy_values(reward_trigger)
        return reward_trigger


class NetworkPlanForm(forms.Form):
    subscription_template = forms.ModelChoiceField(
        queryset=SubscriptionTemplate.objects.filter(stripe_price_id__isnull=False)
    )
    seats = forms.IntegerField(min_value=1)
    coupon_code = forms.CharField(max_length=100, required=False)
    renewal_frequency = forms.ChoiceField(
        choices=SubscriptionTemplate.RenewalFreequencies.MONTHLY.as_user_friendly_slugs()
    )

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop("network", None)
        super().__init__(*args, **kwargs)

    def clean_renewal_frequency(self):
        renewal_frequency = self.cleaned_data["renewal_frequency"]
        if (
            renewal_frequency == "null"
            or renewal_frequency == SubscriptionTemplate.RenewalFreequencies.NULL.value
        ):
            raise forms.ValidationError("renewal_frequency must not be Null")
        return renewal_frequency

    def clean_coupon_code(self):
        coupon_code = self.cleaned_data.get("coupon_code")
        if not coupon_code:
            return coupon_code
        coupon_obj = CouponCode.objects.filter(code=coupon_code).first()
        stripe_coupon_code = getattr(coupon_obj, "stripe_coupon_code", None)
        if not coupon_obj:
            raise forms.ValidationError("Invalid coupon code")
        if coupon_obj and not coupon_obj.is_valid(self.network):
            raise forms.ValidationError("Invalid coupon code")
        return stripe_coupon_code


class CouponCodeAdminForm(forms.ModelForm):
    stripe_coupon_code = forms.ChoiceField(choices=CouponCode.get_stripe_coupons())
    code = forms.CharField(initial=CouponCode.generate_coupon_code)

    class Meta:
        model = CouponCode
        fields = [
            "name",
            "code",
            "stripe_coupon_code",
            "network",
            "network_type",
            "country",
            "expiry",
            "active",
            "is_global",
        ]
