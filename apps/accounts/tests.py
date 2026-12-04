from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class AccountsPageTests(TestCase):
    def test_account_page_requires_login(self):
        response = self.client.get(reverse("accounts:accounts"))
        self.assertEqual(response.status_code, 302)

    def test_new_customer_sees_no_orders(self):
        user = get_user_model().objects.create_user(username="fresh", password="test-password")
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:accounts"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No history")
