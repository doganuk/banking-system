"""
Django settings for the Banking System demo.

All assignment-specific, tweakable values live in the "Banking configuration"
section below. Secrets are read from the .env file (see .env.example).
"""

import os
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


# ---------------------------------------------------------------------------
# Banking configuration (single place to change assignment rules)
# ---------------------------------------------------------------------------

# Every account holds one balance in this currency.
BANK_BASE_CURRENCY = "USD"

# Currencies offered in the transfer dropdown.
BANK_SUPPORTED_CURRENCIES = ["USD", "GBP", "EUR"]

# Spread taken when a transfer currency differs from the base currency (1%).
BANK_SPREAD_RATE = Decimal("0.01")

# Balance every newly opened account starts with (in BANK_BASE_CURRENCY).
BANK_INITIAL_BALANCE = Decimal("10000.00")

# Number of digits of the generated account number.
BANK_ACCOUNT_NUMBER_LENGTH = 10

# exchangeratesapi.io (free plan: EUR base only, HTTP only).
EXCHANGE_API_URL = os.getenv("EXCHANGE_API_URL", "http://api.exchangeratesapi.io/v1/latest")
EXCHANGE_API_KEY = os.getenv("EXCHANGE_API_KEY", "")

# Name shown in the authenticator app for TOTP 2FA.
TOTP_ISSUER = "MNK Banking System"


# ---------------------------------------------------------------------------
# Django
# ---------------------------------------------------------------------------

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "django-insecure-demo-key-change-me")
DEBUG = os.getenv("DJANGO_DEBUG", "True") == "True"
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "bank",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_USER_MODEL = "bank.User"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
CSRF_FAILURE_VIEW = "bank.views.csrf_failure"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
