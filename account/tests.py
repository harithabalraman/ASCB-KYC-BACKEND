from datetime import date
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .email import EmailDeliveryError
from .models import PasswordResetOTP

User = get_user_model()


class CustomerLoginTokenTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.customer = User.objects.create_user(
            customer_id="CUST1001",
            date_of_birth=date(1995, 8, 15),
        )

    def test_jwt_login_does_not_require_csrf_token(self):
        login_url = reverse("login")
        payload = json.dumps({"customer_id": "CUST1001", "password": "15081995"})

        response = self.client.post(
            login_url,
            payload,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.json())
        self.assertNotIn("refresh", response.json())


class CustomerLoginTests(APITestCase):
    def setUp(self):
        self.url = reverse("login")
        self.dob = date(1995, 8, 15)
        self.customer = User.objects.create_user(
            customer_id="CUST1001",
            date_of_birth=self.dob,
        )

    def test_login_with_default_dob_ddmmyyyy(self):
        response = self.client.post(
            self.url,
            {"customer_id": "cust1001", "password": "15081995"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["customer_id"], "CUST1001")
        self.assertTrue(response.data["must_change_password"])

    def test_login_with_formatted_dob(self):
        response = self.client.post(
            self.url,
            {"customer_id": "CUST1001", "password": "15/08/1995"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_login_with_rotated_password(self):
        self.customer.set_password("NewPass@123")
        self.customer.must_change_password = False
        self.customer.save(update_fields=["password", "must_change_password"])

        response = self.client.post(
            self.url,
            {"customer_id": "CUST1001", "password": "NewPass@123"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["must_change_password"])

    def test_login_fails_with_wrong_password(self):
        response = self.client.post(
            self.url,
            {"customer_id": "CUST1001", "password": "00000000"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_fails_for_inactive_customer(self):
        self.customer.is_active = False
        self.customer.save(update_fields=["is_active"])

        response = self.client.post(
            self.url,
            {"customer_id": "CUST1001", "password": "15081995"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class ChangePasswordOTPTests(APITestCase):
    def setUp(self):
        self.login_url = reverse("login")
        self.send_otp_url = reverse("send_password_otp")
        self.change_url = reverse("change_password")

        self.customer = User.objects.create_user(
            customer_id="CUST1001",
            date_of_birth=date(1995, 8, 15),
            email="customer@example.com",
            is_email_verified=True,
        )

    def _auth_header(self):
        resp = self.client.post(
            self.login_url,
            {"customer_id": "CUST1001", "password": "15081995"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        return {"HTTP_AUTHORIZATION": f"Bearer {resp.data['access']}"}

    def test_change_password_requires_bearer_token(self):
        response = self.client.post(
            self.send_otp_url,
            {"purpose": "change_password"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_change_password_fails_if_no_email_registered(self):
        self.customer.email = None
        self.customer.save(update_fields=["email"])

        response = self.client.post(
            self.send_otp_url,
            {"purpose": "change_password"},
            format="json",
            **self._auth_header(),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("account.views.send_otp_email", side_effect=EmailDeliveryError("SMTP unavailable"))
    def test_send_otp_marks_record_used_on_email_failure(self, mock_email):
        response = self.client.post(
            self.send_otp_url,
            {"purpose": "change_password"},
            format="json",
            **self._auth_header(),
        )
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        mock_email.assert_called_once()
        otp = PasswordResetOTP.objects.get(user=self.customer)
        self.assertTrue(otp.is_used)

    @patch("account.views.send_otp_email")
    def test_change_password_with_valid_otp_updates_password(self, mock_email):
        headers = self._auth_header()

        send_resp = self.client.post(
            self.send_otp_url,
            {"purpose": "change_password"},
            format="json",
            **headers,
        )
        self.assertEqual(send_resp.status_code, status.HTTP_200_OK)
        self.assertIn("email_masked", send_resp.data)
        mock_email.assert_called_once()
        otp_code = mock_email.call_args[0][1]

        confirm_resp = self.client.post(
            self.change_url,
            {
                "current_password": "15081995",
                "otp": otp_code,
                "new_password": "KycPass@2026",
                "confirm_password": "KycPass@2026",
            },
            format="json",
            **headers,
        )
        self.assertEqual(confirm_resp.status_code, status.HTTP_200_OK)

        self.customer.refresh_from_db()
        self.assertFalse(self.customer.must_change_password)
        self.assertIsNotNone(self.customer.password_changed_at)
        self.assertTrue(self.customer.check_password("KycPass@2026"))

        # OTP cannot be reused
        reuse_resp = self.client.post(
            self.change_url,
            {
                "current_password": "KycPass@2026",
                "otp": otp_code,
                "new_password": "AnotherPass@2026",
                "confirm_password": "AnotherPass@2026",
            },
            format="json",
            **headers,
        )
        self.assertEqual(reuse_resp.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("account.views.send_otp_email")
    def test_change_password_rejects_weak_password_and_same_password(self, mock_email):
        headers = self._auth_header()
        self.client.post(self.send_otp_url, {"purpose": "change_password"}, format="json", **headers)
        otp_code = mock_email.call_args[0][1]

        weak_resp = self.client.post(
            self.change_url,
            {
                "current_password": "15081995",
                "otp": otp_code,
                "new_password": "password123",
                "confirm_password": "password123",
            },
            format="json",
            **headers,
        )
        self.assertEqual(weak_resp.status_code, status.HTTP_400_BAD_REQUEST)

        same_resp = self.client.post(
            self.change_url,
            {
                "current_password": "15081995",
                "otp": otp_code,
                "new_password": "15081995",
                "confirm_password": "15081995",
            },
            format="json",
            **headers,
        )
        self.assertEqual(same_resp.status_code, status.HTTP_400_BAD_REQUEST)


class ForgotPasswordOTPTests(APITestCase):
    def setUp(self):
        self.request_url = reverse("forgot_password_request")
        self.confirm_url = reverse("forgot_password_confirm")

        self.customer = User.objects.create_user(
            customer_id="CUST1001",
            date_of_birth=date(1995, 8, 15),
            email="customer@example.com",
            is_email_verified=True,
        )

    def test_forgot_password_request_rejects_mismatched_email(self):
        response = self.client.post(
            self.request_url,
            {"customer_id": "CUST1001", "email": "other@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("account.views.send_otp_email")
    def test_forgot_password_flow_resets_password_and_allows_login(self, mock_email):
        req_resp = self.client.post(
            self.request_url,
            {"customer_id": "cust1001", "email": "CUSTOMER@example.com"},
            format="json",
        )
        self.assertEqual(req_resp.status_code, status.HTTP_200_OK)
        self.assertIn("email_masked", req_resp.data)
        mock_email.assert_called_once()
        otp_code = mock_email.call_args[0][1]

        confirm_resp = self.client.post(
            self.confirm_url,
            {
                "customer_id": "CUST1001",
                "otp": otp_code,
                "new_password": "ResetPass@2026",
                "confirm_password": "ResetPass@2026",
            },
            format="json",
        )
        self.assertEqual(confirm_resp.status_code, status.HTTP_200_OK)

        self.customer.refresh_from_db()
        self.assertFalse(self.customer.must_change_password)
        self.assertTrue(self.customer.check_password("ResetPass@2026"))

        login_resp = self.client.post(
            reverse("login"),
            {"customer_id": "CUST1001", "password": "ResetPass@2026"},
            format="json",
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)

    @patch("account.views.send_otp_email")
    def test_change_password_otp_cannot_reset_forgot_password(self, mock_email):
        login_resp = self.client.post(
            reverse("login"),
            {"customer_id": "CUST1001", "password": "15081995"},
            format="json",
        )
        headers = {"HTTP_AUTHORIZATION": f"Bearer {login_resp.data['access']}"}

        self.client.post(
            reverse("send_password_otp"),
            {"purpose": "change_password"},
            format="json",
            **headers,
        )
        change_otp = mock_email.call_args[0][1]

        confirm_resp = self.client.post(
            self.confirm_url,
            {
                "customer_id": "CUST1001",
                "otp": change_otp,
                "new_password": "ResetPass@2026",
                "confirm_password": "ResetPass@2026",
            },
            format="json",
        )
        self.assertEqual(confirm_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(
            PasswordResetOTP.objects.filter(
                user=self.customer,
                purpose=PasswordResetOTP.Purpose.CHANGE_PASSWORD,
                is_used=False,
            ).exists()
        )