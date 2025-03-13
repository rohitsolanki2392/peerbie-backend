import codecs

# from django.core.mail import EmailMultiAlternatives
# from django.db.models import Q
from django.template import loader

from django.utils.translation import ugettext as _
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.conf import settings
from django import forms
from django.contrib.auth.models import User
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.forms import PasswordResetForm, UsernameField
from django.contrib.sites.shortcuts import get_current_site
from django.urls import reverse
from django.db.models import Q

from utils.forms.widgets.dateofbirth import DateOfBirthWidget
from users.models import Profile, ContactInformation, PasswordResetToken

from geo.models import GeoDataSource

DATA_SOURCE = GeoDataSource.from_code("system")
MULTIPLE_ACCOUNT_ENABLED_EMAILS = getattr(
    settings, "MULTIPLE_ACCOUNT_ENABLED_EMAILS", []
)

UserModel = get_user_model()


def get_genders():
    """
    Ugly hack. For some reason inserting the empty element in the list returned
    by as_user_friendly would generate *two* entries instead of one. Weird.
    """
    return (("-", "---"),) + tuple(Profile.Genders.as_user_friendly())


class PeerPasswordResetForm(PasswordResetForm):

    # country_code = forms.CharField(required=False, max_length=20)
    # username = forms.CharField(
    #     required=False, max_length=20,
    #     label="Mobile Number",
    #     widget=forms.TextInput(
    #         attrs={'placeholder': "Eg 905361234599 (with country code)"}))
    email = forms.EmailField(
        label=_("Email"),
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
        required=False,
    )

    # def get_username(self):
    #     phone = self.cleaned_data.get('username')
    #     if phone:
    #         phone = phone.replace(' ', '')
    #     country_code = self.cleaned_data.get('country_code')
    #     return '{0}{1}'.format(country_code, phone)

    def clean(self):
        cleaned_data = super().clean()
        # country_code = cleaned_data.get('username')
        # username = self.get_username()
        email = cleaned_data.get("email")
        # print(username)
        # if (username == country_code) and not email:
        #     raise forms.ValidationError(_("You need to provide a valid phone number."))
        users_by_email = []
        # users_by_num = []
        if email:
            users_by_email = User.objects.filter(is_active=True, email__iexact=email)
        # else:
        #     users_by_num = User.objects.filter(is_active=True, username__iexact=username)

        if not users_by_email:
            if email:
                raise forms.ValidationError(_("The specified e-mail wasn't found"))
            # else:
            #     raise forms.ValidationError(_("The specified phone number wasn't found"))

        return cleaned_data

    def get_users(self, email):
        """Given an email, return matching user(s) who should receive a reset.

        This allows subclasses to more easily customize the default policies
        that prevent inactive users and users with unusable passwords from
        resetting their password.
        """

        active_users = []
        # username = self.get_username()
        data_email = self.cleaned_data.get("email")
        # print(username)
        # if username and username != self.cleaned_data.get('country_code'):
        #     users = User.objects.filter(is_active=True, username__iexact=username)
        #     active_users.extend(u for u in users if u.has_usable_password())
        if data_email:

            users = User.objects.filter(
                Q(is_active=True) & Q(email__iexact=data_email)
                | Q(username__iexact=data_email)
            )
            active_users.extend(u for u in users if u.has_usable_password())
        return active_users

    def save(
        self,
        domain_override=None,
        subject_template_name="registration/password_reset_subject.txt",
        email_template_name="registration/password_reset_email.html",
        use_https=False,
        token_generator=default_token_generator,
        from_email=None,
        request=None,
        html_email_template_name=None,
        extra_email_context=None,
    ):
        """
        Generate a one-use only link for resetting password and send it to the
        user.
        """
        for user in self.get_users(email=""):
            # self.send_mail(
            #     subject_template_name, email_template_name, context, from_email,
            #     email, html_email_template_name=html_email_template_name,
            # )
            if not user.has_usable_password():
                continue
            if not domain_override:
                current_site = get_current_site(request)
                site_name = current_site.name
                domain = current_site.domain
            else:
                site_name = domain = domain_override
            language = "tr"
            try:
                if user.profile:
                    language = user.profile.language.code
                    if language not in ["en", "tr"]:
                        language = "tr"
            except:
                pass

            c = {
                "email": user.email,
                "domain": domain,
                "site_name": site_name,
                "uid": urlsafe_base64_encode(force_bytes(user.pk)),
                "user": user,
                "token": token_generator.make_token(user),
                "protocol": "https",
                "language": language,
            }
            subject = loader.render_to_string(subject_template_name, c)
            subject = "".join(subject.splitlines())
            print(111)
            if user.email:
                self.send_mail(
                    subject_template_name,
                    email_template_name,
                    c,
                    from_email,
                    to_email=user.email,
                    html_email_template_name=html_email_template_name,
                )
            print(22)

            # else:
            # email = loader.render_to_string(email_template_name, c)
            # self.send_mail(subject, email, from_email, [user.email])
            reset_url = reverse(
                "password_reset_confirm",
                kwargs={"uidb64": c.get("uid"), "token": c.get("token")},
            )
            reset_url = "{0}?l={1}".format(reset_url, language)
            token_uid = PasswordResetToken.objects.create(token=reset_url)
            custom_reset_url = reverse(
                "custom_password_reset", kwargs={"token": token_uid.uid}
            )
            reset_url = "{0}{1}".format(domain, custom_reset_url)
            print(333)
            if not reset_url.startswith("http"):
                reset_url = "https://" + reset_url
            # from users.tasks import password_reset_sms
            # phone_number = '+' + user.username
            # message = subject + ' \n ' + reset_url
            # print (444)
            # password_reset_sms.delay(message, phone_number)
            # print (555)


# class CustomPasswordResetForm(PasswordResetForm):
#
#     phone = forms.CharField(required=False, max_length=20,
#                             label="Mobile Number",
#                             widget=forms.TextInput(
#                                 attrs={'placeholder': "Eg 905361234599 (with country code)"}))
#
#     def get_users(self, email):
#         """Given an email, return matching user(s) who should receive a reset.
#
#         This allows subclasses to more easily customize the default policies
#         that prevent inactive users and users with unusable passwords from
#         resetting their password.
#         """
#
#         active_users = []
#
#         if 'email' in self.cleaned_data:
#             email = self.cleaned_data["email"]
#             active_users = UserModel._default_manager.filter(
#                 email__iexact=email, is_active=True)
#         elif 'phone' in self.cleaned_data:
#
#             phone = self.cleaned_data["phone"]
#             phone = phone.replace('+', '')
#             active_users = UserModel._default_manager.filter(
#                 username__iexact=phone, is_active=True)
#         return (u for u in active_users if u.has_usable_password())
#
#     def clean(self):
#         cleaned_data = super().clean()
#         if cleaned_data.get('phone'):
#             self.errors.pop('email')
#             phone = self.cleaned_data.get('phone')
#             if phone:
#                 phone = phone.replace('+', '')
#             if not User.objects.filter(username__iexact=phone, is_active=True).exists():
#                 self.errors['noemailuser'] = self.error_class(["The specified phone number wasn't found"])
#                 raise forms.ValidationError(_("The specified phone number wasn't found"))
#             return cleaned_data
#
#         elif not cleaned_data.get('email'):
#             raise forms.ValidationError(_("The specified e-mail wasn't found"))
#         email = cleaned_data["email"]
#
#         if not User.objects.filter(email__iexact=email, is_active=True).exists():
#             self.errors['noemailuser'] = self.error_class(
#                 ['User matching email not found. Please try with phone number.'])
#             raise forms.ValidationError(_("The specified e-mail wasn't found"))
#
#         return cleaned_data
#
#     def save(self, domain_override=None,
#              subject_template_name='registration/password_reset_subject.txt',
#              email_template_name='registration/password_reset_email.html',
#              use_https=False, token_generator=default_token_generator,
#              from_email=None, request=None, html_email_template_name=None,
#              extra_email_context=None):
#         """
#         Generate a one-use only link for resetting password and send it to the
#         user.
#         """
#         email = self.cleaned_data.get("email")
#         phone = self.cleaned_data.get("phone")
#         for user in self.get_users(email):
#             # self.send_mail(
#             #     subject_template_name, email_template_name, context, from_email,
#             #     email, html_email_template_name=html_email_template_name,
#             # )
#             if 'phone' in self.cleaned_data:
#                 phone = phone.replace('+', '')
#             if not user.has_usable_password():
#                 continue
#             if not domain_override:
#                 current_site = get_current_site(request)
#                 site_name = current_site.name
#                 domain = current_site.domain
#             else:
#                 site_name = domain = domain_override
#             c = {
#                 'email': user.email,
#                 'domain': domain,
#                 'site_name': site_name,
#                 'uid': urlsafe_base64_encode(force_bytes(user.pk)),
#                 'user': user,
#                 'token': token_generator.make_token(user),
#                 'protocol': 'https' if use_https else 'http',
#             }
#             subject = loader.render_to_string(subject_template_name, c)
#             subject = ''.join(subject.splitlines())
#
#             if phone:
#                 reset_url = reverse('password_reset_confirm', kwargs={'uidb64': c.get('uid'), 'token': c.get('token')})
#                 token_uid = PasswordResetToken.objects.create(token=reset_url)
#                 custom_reset_url = reverse('custom_password_reset', kwargs={'token': token_uid.uid})
#                 reset_url = "{0}{1}".format(domain, custom_reset_url)
#                 from users.tasks import password_reset_sms
#                 phone_number = '+' + user.username
#                 message = subject + ' \n ' + reset_url
#                 password_reset_sms.delay(message, phone_number)
#             else:
#                 # email = loader.render_to_string(email_template_name, c)
#                 # self.send_mail(subject, email, from_email, [user.email])
#                 self.send_mail(subject_template_name, email_template_name, c, from_email,
#                                to_email=email, html_email_template_name=html_email_template_name,)


class ProfileForm(forms.Form):
    email = forms.EmailField(required=False)
    first_name = forms.CharField(max_length=30, required=False)
    last_name = forms.CharField(max_length=30, required=False)
    gender = forms.ChoiceField(choices=get_genders(), required=False)
    dob = forms.DateField(
        label=_("Date of birth"), widget=DateOfBirthWidget(), required=False
    )
    phone_number = forms.CharField(max_length=15, required=False)

    def __init__(self, *args, **kwargs):
        # get values from user parameter
        if "instance" not in kwargs:
            raise ValueError(_("`instance` parameter must be specified"))

        self.user = kwargs.pop("instance")
        profile = Profile.objects.get(user=self.user)

        kwargs["initial"] = {
            "first_name": self.user.first_name,
            "last_name": self.user.last_name,
            "email": self.user.email,
            "gender": profile.gender,
            "dob": profile.dob,
            "phone_number": profile.phone_number,
        }

        super(ProfileForm, self).__init__(*args, **kwargs)

    def clean_email(self):
        """
        Validate that the supplied email address is unique for the
        site.

        """

        if (
            self.cleaned_data.get("email")
            and not self.user.email == self.cleaned_data["email"]
        ):
            multiple_account_enabled = (
                self.cleaned_data["email"] in MULTIPLE_ACCOUNT_ENABLED_EMAILS
            )
            if (
                User.objects.filter(
                    email__iexact=self.cleaned_data["email"], groups__name="Users"
                )
                and not multiple_account_enabled
            ):
                raise forms.ValidationError(
                    _(
                        "This email address is already in use. Please supply a different email address."
                    )
                )
        return self.cleaned_data["email"]

    def save(self):
        "Saves the data in the right fields of user and profile"
        if self.is_valid():
            profile = Profile.objects.get(user=self.user)
            user = self.user
            user.email = self.cleaned_data.get("email", "") or self.user.email
            user.first_name = (
                self.cleaned_data.get("first_name", "") or self.user.first_name
            )
            user.last_name = (
                self.cleaned_data.get("last_name", "") or self.user.last_name
            )
            if self.cleaned_data.get("gender", None):
                profile.gender = self.cleaned_data.get("gender", None)
            if self.cleaned_data.get("dob", None):
                profile.dob = self.cleaned_data.get("dob", None)
            if self.cleaned_data.get("phone_number", None):
                profile.phone_number = self.cleaned_data.get("phone_number", None)
            profile.save()

            user.save()
            profile.save()


class ContactInformationForm(forms.Form):

    firstname = forms.CharField(required=False, max_length=50)
    lastname = forms.CharField(required=False, max_length=50)
    phone = forms.CharField(max_length=20, required=False)
    phone1 = forms.CharField(max_length=20, required=False)
    mobile = forms.CharField(max_length=20, required=False)
    workphone = forms.CharField(max_length=20, required=False)
    email = forms.EmailField(required=False)

    FIELD_NAME_MAP = {
        "first_name": "firstname",
        "last_name": "lastname",
        "phone1": "phone",
        "email": "email",
        "phone2": "phone1",
        "mobile": "mobile",
        "work_phone": "workphone",
    }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(ContactInformationForm, self).__init__(*args, **kwargs)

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
        cleaned_data = super(ContactInformationForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def copy_values(self, contact):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(contact, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(contact, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(contact, field_name, value)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            contact = self.instance
        else:
            # Set sensible defaults if this is a newly created contact information
            contact = ContactInformation()

        # Save values to the contact information
        self.copy_values(contact)
        return contact


class ChannelChoiceField(forms.MultipleChoiceField):
    def validate(self, values):
        from networks.models import Channel

        for value in values:
            value = Channel.objects.filter(uid=value)
            if not value.exists():
                raise forms.ValidationError(_("Invalid choice"))


class BulkUploadForm(forms.Form):
    CHOICES = []
    csv_file = forms.FileField(label="CSV File")
    password = forms.CharField(label="Default Password", required=False)
    network = forms.CharField(
        label="Network",
        widget=forms.TextInput(attrs={"class": "vForeignKeyRawIdAdminField"}),
        required=False,
    )
    send_welcome_email = forms.BooleanField(label="Send Welcome email", required=False)
    is_external = forms.BooleanField(label="External Member", required=False)
    channel = ChannelChoiceField(
        choices=CHOICES, widget=forms.SelectMultiple, required=False
    )

    class Media:
        js = ("admin/js/admin/RelatedObjectLookups.js",)

    def clean_csv_file(self):
        import csv

        csv_file = self.cleaned_data["csv_file"]

        try:
            dialect = csv.Sniffer().sniff(csv_file.read(102400).decode("UTF-8"))
            csv_file.seek(0)
        except Exception as e:
            print(e)
            raise forms.ValidationError("Upload a valid CSV file!")
        try:
            records = csv.DictReader(
                codecs.iterdecode(self.cleaned_data["csv_file"], "utf-8"),
                delimiter=dialect.delimiter
            )
        except Exception as e:
            raise forms.ValidationError(e.message)
        try:
            no_of_fields = len(records.fieldnames)
        except Exception as e:
            raise forms.ValidationError(e.message)

        if not all(
            i in records.fieldnames

            for i in [
                "email_address",
                "first_name",
                "last_name",
                "country",
                "DOB",
                "sex",
            ]
        ):
            raise forms.ValidationError(_("Please use the default CSV template!"))
        for row in records:
            if "".join(row.values()):
                if len(row) > no_of_fields:
                    raise forms.ValidationError(
                        _("Line Number: %d :- Extra Column!!") % (records.line_num - 1,)
                    )
                if len(row["email_address"]) > 75:
                    raise forms.ValidationError(
                        _("Line Number: %d :- Email length greater than 75!!")
                        % (records.line_num - 1,)
                    )
                # if len(row['phone_number']) <= 10:
                #     raise forms.ValidationError(
                #         _("Line Number: %d :- Invalid phone number(Should contain countrycode) Eg:19015145784, 1: country code, 19015145784 - phone no") % (records.line_num - 1,))
        return csv_file


class RoleChoiceField(forms.ChoiceField):
    def validate(self, value):
        from network_settings.models import Role

        if value:
            value = Role.objects.filter(id=value)
            if not value.exists():
                raise forms.ValidationError(_("Invalid choice"))


class LevelChoiceField(forms.ChoiceField):
    def validate(self, value):
        from network_settings.models import SubscriptionTemplate

        if value and not value == "0":
            value = SubscriptionTemplate.objects.filter(uid=value)
            if not value.exists():
                raise forms.ValidationError(_("Invalid choice"))


class CSVGenerateForm(forms.Form):

    network = forms.CharField(
        label="Network",
        widget=forms.TextInput(attrs={"class": "vForeignKeyRawIdAdminField"}),
        required=True,
    )

    CHOICES = []

    role = RoleChoiceField(
        choices=CHOICES,
        required=True,
        label="Network Roles",
        widget=forms.Select(
            attrs={"onchange": "generic_drop_down(this.id);", "class": "generic_select"}
        ),
    )
    level = LevelChoiceField(
        choices=CHOICES,
        required=False,
        label="Network Levels",
        widget=forms.Select(
            attrs={"onchange": "generic_drop_down(this.id);", "class": "generic_select"}
        ),
    )
    channel = ChannelChoiceField(choices=CHOICES, widget=forms.SelectMultiple)

    class Media:
        js = ("admin/js/admin/RelatedObjectLookups.js",)


class UserSignupForm(forms.ModelForm):
    """
    A form that creates a user, with no privileges, from the given username and
    password.
    """

    error_messages = {
        "password_mismatch": _("The two password fields didn’t match."),
    }
    password = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=password_validation.password_validators_help_text_html(),
        required=True,
    )
    email = forms.EmailField(required=False)

    class Meta:
        model = User
        fields = ("username", "email")
        field_classes = {"username": UsernameField}

    def clean_username(self):
        username = self.data.get("username")
        if isinstance(username, list):
            return username[0]
        return username

    def clean_password(self):
        password = self.cleaned_data.get("password") or self.cleaned_data.get(
            "password1"
        )
        if password:
            try:
                password_validation.validate_password(password, self.instance)
            except forms.ValidationError as error:
                self.add_error("password", error)
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user