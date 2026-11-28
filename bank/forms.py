from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.forms import BaseFormSet, formset_factory

from .models import User


def add_bootstrap_classes(form):
    for field in form.fields.values():
        css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
        field.widget.attrs.setdefault("class", css)


class BootstrapMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)


class LoginForm(BootstrapMixin, AuthenticationForm):
    pass


class RegisterForm(BootstrapMixin, UserCreationForm):
    class Meta:
        model = User
        fields = ["username", "email"]


class TOTPForm(BootstrapMixin, forms.Form):
    code = forms.CharField(
        label="6-digit code", max_length=6, min_length=6,
        widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric", "autofocus": True}),
    )


class AccountOpenForm(BootstrapMixin, forms.Form):
    user = forms.ModelChoiceField(queryset=User.objects.none(), empty_label="Select user")
    first_name = forms.CharField(max_length=100)
    last_name = forms.CharField(max_length=100)
    date_of_birth = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    address = forms.CharField(max_length=255)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only normal users that do not have an account yet (one account per user).
        self.fields["user"].queryset = User.objects.filter(is_staff=False, account__isnull=True).order_by("username")


class BaseAccountOpenFormSet(BaseFormSet):
    def clean(self):
        if any(self.errors):
            return
        users = [f.cleaned_data["user"] for f in self.forms if f.cleaned_data]
        if len(users) != len(set(users)):
            raise forms.ValidationError("The same user is selected in more than one row.")


AccountOpenFormSet = formset_factory(AccountOpenForm, formset=BaseAccountOpenFormSet, extra=0, min_num=1, validate_min=True)


class TransferForm(BootstrapMixin, forms.Form):
    recipient_account_number = forms.CharField(max_length=20)
    amount = forms.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    currency = forms.ChoiceField(choices=[(c, c) for c in settings.BANK_SUPPORTED_CURRENCIES])


class AccountFilterForm(BootstrapMixin, forms.Form):
    q = forms.CharField(required=False, label="Name or account number")
    min_balance = forms.DecimalField(required=False, label="Min balance")
    max_balance = forms.DecimalField(required=False, label="Max balance")
