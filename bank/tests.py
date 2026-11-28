from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pyotp
from django.test import TestCase
from django.urls import reverse

from .models import Account, Transaction, User
from .services import TransferError, open_account, transfer_funds


def make_account(username):
    user = User.objects.create_user(username=username, password="pass12345")
    return open_account(user, username.title(), "Test", date(1990, 1, 1), "London")


class RegistrationTests(TestCase):
    def register(self, username):
        return self.client.post(reverse("register"), {
            "username": username, "email": f"{username}@example.com",
            "password1": "Secret-pass-123", "password2": "Secret-pass-123",
        })

    def test_first_user_is_admin_rest_are_normal(self):
        self.register("first")
        self.register("second")
        self.assertTrue(User.objects.get(username="first").is_staff)
        self.assertFalse(User.objects.get(username="second").is_staff)

    def test_login_requires_totp_code(self):
        self.register("alice")
        self.client.get(reverse("two_factor"))  # generates the secret
        user = User.objects.get(username="alice")

        self.client.post(reverse("two_factor"), {"code": "000000"})
        self.assertNotIn("_auth_user_id", self.client.session)

        self.client.post(reverse("two_factor"), {"code": pyotp.TOTP(user.totp_secret).now()})
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)


class AccountTests(TestCase):
    def test_open_account_sets_initial_balance_and_unique_number(self):
        a, b = make_account("alice"), make_account("bob")
        self.assertEqual(a.balance, Decimal("10000.00"))
        self.assertTrue(a.is_active)
        self.assertEqual(len(a.account_number), 10)
        self.assertNotEqual(a.account_number, b.account_number)
        self.assertEqual(a.transactions.get().description, "Initial deposit")

    def test_admin_can_filter_accounts(self):
        admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        alice, bob = make_account("alice"), make_account("bob")
        bob.balance = Decimal("500")
        bob.save()
        self.client.force_login(admin)

        resp = self.client.get(reverse("account_list"), {"q": "ali"})
        self.assertEqual(list(resp.context["accounts"]), [alice])
        resp = self.client.get(reverse("account_list"), {"max_balance": "1000"})
        self.assertEqual(list(resp.context["accounts"]), [bob])
        resp = self.client.get(reverse("account_list"), {"q": bob.account_number[:6]})
        self.assertIn(bob, resp.context["accounts"])


class TransferTests(TestCase):
    def setUp(self):
        self.alice, self.bob = make_account("alice"), make_account("bob")

    def refresh(self):
        self.alice.refresh_from_db()
        self.bob.refresh_from_db()

    def test_usd_transfer_has_no_spread(self):
        transfer_funds(self.alice, self.bob.account_number, Decimal("100"), "USD")
        self.refresh()
        self.assertEqual(self.alice.balance, Decimal("9900.00"))
        self.assertEqual(self.bob.balance, Decimal("10100.00"))

    @patch("bank.services.get_exchange_rate", return_value=Decimal("1.2"))
    def test_foreign_currency_transfer_charges_one_percent_spread(self, _):
        quote = transfer_funds(self.alice, self.bob.account_number, Decimal("100"), "GBP")
        self.refresh()
        self.assertEqual(quote.converted, Decimal("120.00"))
        self.assertEqual(quote.spread, Decimal("1.20"))
        self.assertEqual(self.alice.balance, Decimal("9878.80"))  # 10000 - 120 - 1.20
        self.assertEqual(self.bob.balance, Decimal("10120.00"))   # recipient pays no spread
        debit = self.alice.transactions.get(type=Transaction.DEBIT)
        self.assertEqual(debit.original_currency, "GBP")
        self.assertEqual(debit.spread_amount, Decimal("1.20"))

    def test_insufficient_balance_is_rejected(self):
        with self.assertRaises(TransferError):
            transfer_funds(self.alice, self.bob.account_number, Decimal("20000"), "USD")
        self.refresh()
        self.assertEqual(self.alice.balance, Decimal("10000.00"))

    def test_self_transfer_and_unknown_recipient_are_rejected(self):
        with self.assertRaises(TransferError):
            transfer_funds(self.alice, self.alice.account_number, Decimal("10"), "USD")
        with self.assertRaises(TransferError):
            transfer_funds(self.alice, "0000000000", Decimal("10"), "USD")

    @patch("bank.services.requests.get")
    def test_cross_rate_from_eur_base(self, mock_get):
        from .services import get_exchange_rate
        with self.settings(EXCHANGE_API_KEY="test"):
            mock_get.return_value.json.return_value = {
                "success": True, "base": "EUR", "rates": {"USD": 1.10, "GBP": 0.85},
            }
            self.assertAlmostEqual(float(get_exchange_rate("GBP", "USD")), 1.10 / 0.85, places=6)
            mock_get.return_value.json.return_value = {"success": True, "base": "EUR", "rates": {"USD": 1.10}}
            self.assertAlmostEqual(float(get_exchange_rate("EUR", "USD")), 1.10, places=6)


class PageRenderTests(TestCase):
    def test_all_pages_render(self):
        for name in ["login", "register"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

        admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        alice = make_account("alice")
        User.objects.create_user(username="carol", password="x")  # user without account
        self.client.force_login(admin)
        for url in [reverse("account_list"), reverse("account_open"), reverse("account_detail", args=[alice.account_number])]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertContains(self.client.get(reverse("account_open")), "carol")

        self.client.force_login(alice.user)
        for url in [reverse("dashboard"), reverse("transfer")]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertEqual(self.client.get(reverse("account_list")).status_code, 302)  # not admin

    def test_admin_opens_multiple_accounts_on_one_page(self):
        admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        u1 = User.objects.create_user(username="u1", password="x")
        u2 = User.objects.create_user(username="u2", password="x")
        self.client.force_login(admin)
        row = lambda i, u: {f"form-{i}-user": u.pk, f"form-{i}-first_name": "A", f"form-{i}-last_name": "B",
                            f"form-{i}-date_of_birth": "1990-01-01", f"form-{i}-address": "London"}
        data = {"form-TOTAL_FORMS": "2", "form-INITIAL_FORMS": "0", **row(0, u1), **row(1, u2)}
        resp = self.client.post(reverse("account_open"), data)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Account.objects.count(), 2)


class SessionUxTests(TestCase):
    def test_logout_via_get_redirects_to_login(self):
        self.client.force_login(User.objects.create_user(username="u", password="x"))
        resp = self.client.get(reverse("logout"))
        self.assertRedirects(resp, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_stale_csrf_token_redirects_back_with_message(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        resp = client.post(reverse("login"), {"username": "x", "password": "y"}, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Your session changed")
