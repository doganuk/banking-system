from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("login/2fa/", views.two_factor_view, name="two_factor"),
    path("logout/", views.logout_view, name="logout"),
    path("transfer/", views.transfer, name="transfer"),
    path("accounts/", views.account_list, name="account_list"),
    path("accounts/open/", views.account_open, name="account_open"),
    path("accounts/<str:account_number>/", views.account_detail, name="account_detail"),
]
