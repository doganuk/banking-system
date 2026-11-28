"""Business logic: exchange rates, account opening and fund transfers."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

import requests
from django.conf import settings
from django.db import transaction as db_transaction

from .models import Account, Transaction

CENT = Decimal("0.01")


class TransferError(Exception):
    """Raised when a transfer cannot be completed; the message is shown to the user."""


def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Exchange rates
# ---------------------------------------------------------------------------

def get_exchange_rate(from_currency, to_currency):
    """Rate to convert 1 unit of from_currency into to_currency.

    The free exchangeratesapi.io plan only returns EUR-based rates, so the
    cross rate is computed as rates[to] / rates[from].
    """
    if from_currency == to_currency:
        return Decimal("1")
    if not settings.EXCHANGE_API_KEY:
        raise TransferError("Exchange rate API key is not configured.")

    try:
        response = requests.get(
            settings.EXCHANGE_API_URL,
            params={"access_key": settings.EXCHANGE_API_KEY, "symbols": f"{from_currency},{to_currency}"},
            timeout=10,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise TransferError("Could not fetch the exchange rate. Please try again.") from exc

    if not data.get("success"):
        raise TransferError("Could not fetch the exchange rate. Please try again.")

    rates = {k: Decimal(str(v)) for k, v in data["rates"].items()}
    rates[data["base"]] = Decimal("1")
    return rates[to_currency] / rates[from_currency]


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

@db_transaction.atomic
def open_account(user, first_name, last_name, date_of_birth, address):
    """Create an active savings account with the configured initial balance."""
    initial = money(settings.BANK_INITIAL_BALANCE)
    account = Account.objects.create(
        user=user,
        first_name=first_name,
        last_name=last_name,
        date_of_birth=date_of_birth,
        address=address,
        balance=initial,
        currency=settings.BANK_BASE_CURRENCY,
    )
    Transaction.objects.create(
        account=account,
        type=Transaction.CREDIT,
        amount=initial,
        balance_after=initial,
        description="Initial deposit",
    )
    return account


# ---------------------------------------------------------------------------
# Transfers
# ---------------------------------------------------------------------------

@dataclass
class TransferQuote:
    amount: Decimal          # amount entered by the user, in `currency`
    currency: str
    rate: Decimal            # 1 `currency` = rate * base currency
    converted: Decimal       # amount in base currency, credited to the recipient
    spread: Decimal          # spread in base currency, paid by the sender
    total_debit: Decimal     # converted + spread, debited from the sender


def quote_transfer(amount, currency):
    base = settings.BANK_BASE_CURRENCY
    rate = get_exchange_rate(currency, base)
    converted = money(amount * rate)
    spread = money(converted * settings.BANK_SPREAD_RATE) if currency != base else Decimal("0.00")
    return TransferQuote(amount, currency, rate, converted, spread, converted + spread)


def transfer_funds(sender, recipient_number, amount, currency):
    """Move money from the sender's account to the recipient's account."""
    amount = money(amount)
    if amount <= 0:
        raise TransferError("Amount must be greater than zero.")
    if currency not in settings.BANK_SUPPORTED_CURRENCIES:
        raise TransferError("Unsupported currency.")
    if recipient_number == sender.account_number:
        raise TransferError("You cannot transfer to your own account.")

    quote = quote_transfer(amount, currency)  # API call happens outside the DB transaction

    with db_transaction.atomic():
        sender = Account.objects.select_for_update().get(pk=sender.pk)
        try:
            recipient = Account.objects.select_for_update().get(account_number=recipient_number, is_active=True)
        except Account.DoesNotExist:
            raise TransferError("Recipient account not found.")

        if sender.balance < quote.total_debit:
            raise TransferError(
                f"Insufficient balance. Required {quote.total_debit} {sender.currency} "
                f"(including {quote.spread} spread)."
            )

        sender.balance -= quote.total_debit
        recipient.balance += quote.converted
        sender.save(update_fields=["balance"])
        recipient.save(update_fields=["balance"])

        details = f"{amount} {currency}"
        if currency != settings.BANK_BASE_CURRENCY:
            details += f" @ {quote.rate:.6f}"
        common = dict(original_amount=amount, original_currency=currency, exchange_rate=quote.rate)

        Transaction.objects.create(
            account=sender, type=Transaction.DEBIT, amount=quote.total_debit,
            balance_after=sender.balance, counterparty=recipient, spread_amount=quote.spread,
            description=f"Transfer to {recipient.account_number} ({details})"
                        + (f", spread {quote.spread}" if quote.spread else ""),
            **common,
        )
        Transaction.objects.create(
            account=recipient, type=Transaction.CREDIT, amount=quote.converted,
            balance_after=recipient.balance, counterparty=sender,
            description=f"Transfer from {sender.account_number} ({details})",
            **common,
        )
    return quote
