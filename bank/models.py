import secrets

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Login user. The first registered user becomes the admin (is_staff=True)."""

    totp_secret = models.CharField(max_length=32, blank=True)
    totp_confirmed = models.BooleanField(default=False)

    @property
    def is_bank_admin(self):
        return self.is_staff


def generate_account_number():
    """Random numeric account number, regenerated until it is unique."""
    length = settings.BANK_ACCOUNT_NUMBER_LENGTH
    while True:
        number = str(secrets.randbelow(9 * 10 ** (length - 1)) + 10 ** (length - 1))
        if not Account.objects.filter(account_number=number).exists():
            return number


class Account(models.Model):
    """Savings account opened by the admin. One account per user."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="account")
    account_number = models.CharField(max_length=20, unique=True, editable=False)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField()
    address = models.CharField(max_length=255)
    balance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="USD")
    is_active = models.BooleanField(default=True)  # active immediately, no approval
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.account_number} - {self.full_name}"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def save(self, *args, **kwargs):
        if not self.account_number:
            self.account_number = generate_account_number()
        super().save(*args, **kwargs)


class Transaction(models.Model):
    """One debit or credit line in an account's history (amounts in account currency)."""

    DEBIT = "DEBIT"
    CREDIT = "CREDIT"
    TYPE_CHOICES = [(DEBIT, "Debit"), (CREDIT, "Credit")]

    account = models.ForeignKey(Account, on_delete=models.CASCADE, related_name="transactions")
    type = models.CharField(max_length=6, choices=TYPE_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    balance_after = models.DecimalField(max_digits=14, decimal_places=2)
    description = models.CharField(max_length=255)
    counterparty = models.ForeignKey(Account, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # Original transfer details (for multi-currency transfers)
    original_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    original_currency = models.CharField(max_length=3, blank=True)
    exchange_rate = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True)
    spread_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
