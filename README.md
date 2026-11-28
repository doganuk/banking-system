# Banking System

A small banking web application built for the MNK Re Limited assignment. It covers
registration and login with TOTP two-factor authentication, admin-managed savings
accounts, account search, transaction history, and multi-currency fund transfers
using live rates from [exchangeratesapi.io](https://exchangeratesapi.io/).

This is a demo application, not a production system. All assignment rules that could
be interpreted in more than one way are kept in one configuration section (see
[Configuration](#configuration)).

**Stack:** Python 3.12, Django 6.1, Django templates, Bootstrap 5 (CDN), SQLite.

---

## Features

| # | Requirement | Implementation |
|---|---|---|
| 1 | Registration & login | Username, email and password registration; login with username and password. |
| 2 | First user is admin | The first record in the user table is created as admin (`is_staff`); every later user is a normal user. |
| 3 | 2FA | TOTP (Google Authenticator, Microsoft Authenticator, Authy). After registration a QR code is shown; every login then asks for the 6-digit code. |
| 4 | Account opening | The admin opens savings accounts with First name, Last name, Date of birth and Address. Several accounts can be opened on one page (add/remove rows). Every account starts with 10,000 USD and is active immediately. |
| 4 | Unique account number | A random 10-digit number is generated and regenerated until it is unique (also enforced by a unique DB constraint). |
| 5 | Listing accounts | The admin sees all accounts and can search by name or account number (partial match) and filter by min/max balance. |
| 6 | Transaction history | Every account has a history of debits and credits with timestamp, description, amount and balance after the transaction. |
| 7 | Fund transfers | A user sends money by entering the recipient's account number and the amount. |
| 8 | Multi-currency | The transfer form has a USD / GBP / EUR dropdown. Non-USD transfers are converted at the live rate and a 1% spread is charged. |

## Design decisions

The assignment leaves some points open. These are the interpretations used:

1. **Balance model.** Each account has a single balance in USD (the base currency).
   A transfer in USD needs no conversion and has no spread. A transfer in GBP or EUR
   means the user does not hold that currency, so it is converted and the spread applies.
2. **Spread.** "0.01 spread" is taken as **1%** of the converted amount. The sender pays
   it on top of the converted amount; the recipient receives the converted amount
   without any deduction.
3. **One account per user.** The admin picks a registered user that has no account yet
   and enters the personal details. This keeps "any user has an initial balance of
   10,000 USD" literally true.
4. **Roles.** The admin opens, lists and filters accounts and can view any account's
   history. The admin has no account and does not transfer. A normal user sees their own
   account and history and makes transfers.
5. **Exchange rates.** The free plan of exchangeratesapi.io only returns EUR-based rates,
   so cross rates are calculated: `rate(GBP -> USD) = rates[USD] / rates[GBP]`. The API is
   called only for non-USD transfers. If the API fails, the transfer is not executed and
   the user sees an error.

### Transfer example

Alice sends **100 GBP** to Bob, with a live rate of 1 GBP = 1.27 USD:

| | Amount |
|---|---|
| Converted amount | 100 × 1.27 = 127.00 USD |
| Spread (1%) | 1.27 USD |
| Debited from Alice | 128.27 USD |
| Credited to Bob | 127.00 USD |

Both history entries show the original amount, currency and rate; Alice's entry also
shows the spread.

## Configuration

All assignment rules are in the **Banking configuration** section at the top of
[config/settings.py](config/settings.py):

| Setting | Default | Meaning |
|---|---|---|
| `BANK_BASE_CURRENCY` | `"USD"` | Currency of every account balance |
| `BANK_SUPPORTED_CURRENCIES` | `["USD", "GBP", "EUR"]` | Currencies in the transfer dropdown |
| `BANK_SPREAD_RATE` | `0.01` | Spread on currency conversion (1%) |
| `BANK_INITIAL_BALANCE` | `10000.00` | Starting balance of a new account |
| `BANK_ACCOUNT_NUMBER_LENGTH` | `10` | Digits in a generated account number |
| `TOTP_ISSUER` | `"MNK Banking System"` | Name shown in the authenticator app |

Secrets come from a `.env` file (see [.env.example](.env.example)):

| Variable | Required | Meaning |
|---|---|---|
| `EXCHANGE_API_KEY` | Yes, for GBP/EUR transfers | exchangeratesapi.io access key |
| `EXCHANGE_API_URL` | No | Defaults to `http://api.exchangeratesapi.io/v1/latest` |
| `DJANGO_SECRET_KEY` | No | Django secret key (a demo default is used) |
| `DJANGO_DEBUG` | No | `True` by default |

## Setup

Requirements: Python 3.12+ and an exchangeratesapi.io API key (free plan).

```bash
git clone https://github.com/doganuk/banking-system.git
cd banking-system

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # then put your API key in .env

python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000.

## Demo walkthrough

1. **Register the admin.** Register the first user. Scan the QR code with an
   authenticator app and enter the code. This user is the admin.
2. **Register normal users.** Log out and register two more users, for example
   `alice` and `bob`, each with their own 2FA setup. They see "Your account has not
   been opened yet".
3. **Open accounts.** Log in as admin, go to **Open accounts**, add a row per user,
   fill in the personal details and submit. Both accounts get a generated account
   number and 10,000 USD.
4. **Search.** On **Accounts**, search by name or account number, or filter by balance.
5. **Transfer in USD.** Log in as `alice`, go to **Transfer**, enter Bob's account
   number, an amount and USD. No spread is charged.
6. **Transfer in GBP or EUR.** Repeat with GBP or EUR. The success message shows the
   rate and the 1% spread.
7. **History.** Alice and Bob see the debits and credits on their dashboards; the admin
   can open any account's history from the account list.

## Project structure

```
config/
  settings.py        Django settings + banking configuration
  urls.py
bank/
  models.py          User (with TOTP fields), Account, Transaction
  services.py        Exchange rates, account opening, transfers (business logic)
  forms.py           Registration, 2FA, account opening formset, transfer, filter
  views.py           Auth + 2FA flow, admin pages, user pages
  urls.py
  templates/bank/    Bootstrap templates
  tests.py           Tests
```

Business logic is kept in `bank/services.py`, separate from the views. Transfers run
in a database transaction with row locks, so both balances and both history entries
are saved together or not at all.

## Tests

```bash
python manage.py test bank
```

The tests cover:
- first user becomes admin
- the TOTP login step
- initial balance and unique account numbers
- opening several accounts in one request
- account search and filters
- USD and GBP transfers, including the spread calculation
- insufficient balance, self-transfer and unknown recipient
- the EUR-based cross-rate calculation
- that every page renders and is restricted to the right role

The exchange rate API is mocked in the tests, so they do not use the API quota.

## Limitations

- The free exchangeratesapi.io plan allows 100 requests per month and only plain HTTP,
  so the API key is sent unencrypted. This is acceptable for a demo only.
- SQLite and Django's development server are used; the app is not configured for
  production deployment.
