import base64
import io

import pyotp
import qrcode
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction as db_transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import AccountFilterForm, AccountOpenFormSet, LoginForm, RegisterForm, TOTPForm, TransferForm
from .models import Account, User
from .services import TransferError, open_account, transfer_funds

PENDING_2FA_KEY = "pending_2fa_user_id"

admin_required = user_passes_test(lambda u: u.is_authenticated and u.is_staff)


# ---------------------------------------------------------------------------
# Authentication: register / login -> TOTP 2FA -> logged in
# ---------------------------------------------------------------------------

def register_view(request):
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with db_transaction.atomic():
            is_first_user = not User.objects.exists()
            user = form.save(commit=False)
            user.is_staff = user.is_superuser = is_first_user  # first record is the admin
            user.save()
        request.session[PENDING_2FA_KEY] = user.pk
        messages.success(request, "Registered" + (" as admin" if is_first_user else "") + ". Set up 2FA to continue.")
        return redirect("two_factor")
    return render(request, "bank/register.html", {"form": form})


def login_view(request):
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        request.session[PENDING_2FA_KEY] = form.get_user().pk
        return redirect("two_factor")
    return render(request, "bank/login.html", {"form": form})


def two_factor_view(request):
    user_id = request.session.get(PENDING_2FA_KEY)
    if not user_id:
        return redirect("login")
    user = get_object_or_404(User, pk=user_id)

    if not user.totp_secret:
        user.totp_secret = pyotp.random_base32()
        user.save(update_fields=["totp_secret"])
    totp = pyotp.TOTP(user.totp_secret)

    form = TOTPForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if totp.verify(form.cleaned_data["code"], valid_window=1):
            if not user.totp_confirmed:
                user.totp_confirmed = True
                user.save(update_fields=["totp_confirmed"])
            del request.session[PENDING_2FA_KEY]
            login(request, user)
            return redirect("dashboard")
        form.add_error("code", "Invalid code. Please try again.")

    context = {"form": form, "setup": not user.totp_confirmed}
    if not user.totp_confirmed:
        uri = totp.provisioning_uri(name=user.username, issuer_name=settings.TOTP_ISSUER)
        buffer = io.BytesIO()
        qrcode.make(uri).save(buffer, format="PNG")
        context["qr_code"] = base64.b64encode(buffer.getvalue()).decode()
        context["secret"] = user.totp_secret
    return render(request, "bank/two_factor.html", context)


def logout_view(request):
    logout(request)
    return redirect("login")


def csrf_failure(request, reason=""):
    """Friendly replacement for Django's CSRF error page (e.g. stale form after login in another tab)."""
    messages.warning(request, "Your session changed (for example you logged in or out in another tab). Please try again.")
    return redirect(request.path)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@login_required
def dashboard(request):
    if request.user.is_staff:
        return redirect("account_list")
    account = Account.objects.filter(user=request.user).first()
    transactions = account.transactions.all() if account else []
    return render(request, "bank/dashboard.html", {"account": account, "transactions": transactions})


# ---------------------------------------------------------------------------
# Admin: open, list and inspect accounts
# ---------------------------------------------------------------------------

@admin_required
def account_open(request):
    formset = AccountOpenFormSet(request.POST or None)
    if request.method == "POST" and formset.is_valid():
        with db_transaction.atomic():
            accounts = [open_account(**form.cleaned_data) for form in formset]
        numbers = ", ".join(a.account_number for a in accounts)
        messages.success(request, f"{len(accounts)} account(s) opened: {numbers}")
        return redirect("account_list")
    has_eligible_users = User.objects.filter(is_staff=False, account__isnull=True).exists()
    return render(request, "bank/account_open.html", {"formset": formset, "has_eligible_users": has_eligible_users})


@admin_required
def account_list(request):
    form = AccountFilterForm(request.GET or None)
    accounts = Account.objects.select_related("user")
    if form.is_valid():
        q = form.cleaned_data["q"]
        if q:
            accounts = accounts.filter(
                Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(account_number__icontains=q)
            )
        if form.cleaned_data["min_balance"] is not None:
            accounts = accounts.filter(balance__gte=form.cleaned_data["min_balance"])
        if form.cleaned_data["max_balance"] is not None:
            accounts = accounts.filter(balance__lte=form.cleaned_data["max_balance"])
    return render(request, "bank/account_list.html", {"form": form, "accounts": accounts})


@admin_required
def account_detail(request, account_number):
    account = get_object_or_404(Account, account_number=account_number)
    return render(request, "bank/account_detail.html", {"account": account, "transactions": account.transactions.all()})


# ---------------------------------------------------------------------------
# User: fund transfer
# ---------------------------------------------------------------------------

@login_required
def transfer(request):
    account = Account.objects.filter(user=request.user).first()
    if not account:
        messages.warning(request, "Your account has not been opened yet.")
        return redirect("dashboard")

    form = TransferForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            quote = transfer_funds(
                account,
                form.cleaned_data["recipient_account_number"].strip(),
                form.cleaned_data["amount"],
                form.cleaned_data["currency"],
            )
        except TransferError as exc:
            form.add_error(None, str(exc))
        else:
            msg = f"Sent {quote.amount} {quote.currency}. Debited {quote.total_debit} {account.currency}"
            if quote.spread:
                msg += f" (rate {quote.rate:.6f}, spread {quote.spread})"
            messages.success(request, msg + ".")
            return redirect("dashboard")
    return render(request, "bank/transfer.html", {
        "form": form,
        "account": account,
        "spread_percent": settings.BANK_SPREAD_RATE * 100,
        "base_currency": settings.BANK_BASE_CURRENCY,
    })
