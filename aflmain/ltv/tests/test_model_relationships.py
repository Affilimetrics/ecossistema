from django.contrib.auth import get_user_model
from django.db.migrations.loader import MigrationLoader
from django.test import SimpleTestCase, TestCase

from integrations.models import MarketplaceConnection, MarketplaceRecord
from ltv.models import (
    Acquisition,
    AutomationRun,
    Campaign,
    Channel,
    Commission,
    ImportBatch,
    Marketplace,
    Product,
)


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


class LTVOwnerRelatedNameMigrationCompatibilityTests(TestCase):
    def test_all_ltv_owner_accessors_match_the_historical_migration_state(self):
        expected_related_names = {
            Marketplace: "ltv_marketplace_records",
            Channel: "channel_records",
            Product: "product_records",
            Campaign: "campaign_records",
            Acquisition: "acquisition_records",
            Commission: "commission_records",
            ImportBatch: "importbatch_records",
            AutomationRun: "automationrun_records",
        }

        for model, expected in expected_related_names.items():
            with self.subTest(model=model.__name__):
                self.assertEqual(
                    model._meta.get_field("user").remote_field.related_name,
                    expected,
                )


class LTVMigrationStateContractTests(SimpleTestCase):
    def test_owner_fields_match_the_latest_migration_state(self):
        migration_state = MigrationLoader(None).project_state()
        models = (
            Marketplace,
            Channel,
            Product,
            Campaign,
            Acquisition,
            Commission,
            ImportBatch,
            AutomationRun,
        )

        for model in models:
            with self.subTest(model=model.__name__):
                key = (model._meta.app_label, model._meta.model_name)
                historical_field = migration_state.models[key].fields["user"]
                current_field = model._meta.get_field("user")
                self.assertEqual(
                    current_field.remote_field.related_name,
                    historical_field.remote_field.related_name,
                )
