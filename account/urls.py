from django.urls import path
from .views import (

    ChangePasswordView, 
    LoginView, 
    LogoutView, 
    SendChangePasswordOTPView, 
    ForgotPasswordRequestView, 
    ForgotPasswordConfirmView
)
urlpatterns = [
    # For user login
    path("login/", LoginView.as_view(), name="login"),

    # For changing the password of an user who is already logged in
    path("send-otp/", SendChangePasswordOTPView.as_view(), name="send_password_otp"),
    path("change-password/", ChangePasswordView.as_view(), name="change_password"),

    # For resetting the password of an user who has forgotten their password
    path("forgot-password/request/", ForgotPasswordRequestView.as_view(), name="forgot_password_request"),
    path("forgot-password/confirm/", ForgotPasswordConfirmView.as_view(), name="forgot_password_confirm"),

    # For user logout
    path("logout/", LogoutView.as_view(), name="logout"),
]