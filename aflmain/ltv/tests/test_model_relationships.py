from django.contrib.auth import get_user_model
from django.test import TestCase

from integrations.models import MarketplaceConnection, MarketplaceRecord
from ltv.models import Marketplace


class MarketplaceReverseRelationTests(TestCase):
    def test_ltv_and_integration_marketplaces_have_distinct_user_accessors(self):
        user = get_user_model().objects.create_user(
            username="reverse-relations", password="Test-password-123!"
        )
        ltv_marketplace = Marketplace.objects.create(
            user=user, name="Marketplace LTV", code="marketplace-ltv"
        )
        connection = MarketplaceConnection.objects.create(
            user=user, provider="amazon", account_label="Conta de teste"
        )
        integration_record = MarketplaceRecord.objects.create(
            user=user,
            connection=connection,
            entity_type="product",
            external_id="reverse-relation-test",
        )

        self.assertEqual(user.ltv_marketplace_records.get(), ltv_marketplace)
        self.assertEqual(user.marketplace_records.get(), integration_record)
