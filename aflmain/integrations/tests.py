from datetime import timedelta
import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.db import connection as db_connection
from django.test import TestCase, override_settings
from django.utils import timezone

from integrations.models import (
    AffiliateLinkAction,
    IntegrationSyncRun,
    IntegrationTutorial,
    MarketplaceConnection,
    MarketplaceRecord,
)
from integrations.services.imports import confirm_historical_file, preview_historical_file
from integrations.services.providers import (
    provider_capabilities,
    IntegrationError,
    request_json,
    sync_magalu_seller_orders,
    validate_affiliate_url,
    amazon_get_items,
)
from core.models import Afiliado, DataProvenance, DataRelationship, Produto
from ltv.models import Commission


User = get_user_model()


class IntegrationHttpPolicyTests(TestCase):
    @patch("integrations.services.providers.time.sleep")
    @patch("integrations.services.providers.requests.request")
    def test_oauth_post_is_not_retried_after_transient_http_error(self, request_mock, sleep_mock):
        response = request_mock.return_value
        response.status_code = 503
        response.headers = {}
        response.content = b""
        with self.assertRaises(IntegrationError):
            request_json("POST", "https://id.example.test/oauth/token", data={"code": "one-time"})
        request_mock.assert_called_once()
        sleep_mock.assert_not_called()

    @patch("integrations.services.providers.time.sleep")
    @patch("integrations.services.providers.requests.request")
    def test_safe_get_retries_transient_http_errors_with_limit(self, request_mock, sleep_mock):
        response = request_mock.return_value
        response.status_code = 503
        response.headers = {}
        response.content = b""
        with self.assertRaises(IntegrationError):
            request_json("GET", "https://api.example.test/resource")
        self.assertEqual(request_mock.call_count, 3)
        self.assertEqual(sleep_mock.call_count, 2)


class IntegrationHubTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="integration-owner",
            email="integration-owner@example.com",
            password="SenhaSegura123!",
        )

    def test_dashboard_requires_login_and_is_scoped_to_authenticated_user(self):
        response = self.client.get("/integracoes/")
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.user)
        response = self.client.get("/integracoes/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Central de Integrações")
        self.assertEqual(IntegrationTutorial.objects.filter(active=True).count(), 4)
        self.assertContains(response, "passo a passo")

    def test_shopee_and_unavailable_capabilities_are_not_reported_as_active(self):
        caps = provider_capabilities()
        self.assertFalse(caps["shopee"]["catalog"])
        self.assertFalse(caps["shopee"]["affiliate_link"])
        self.assertFalse(caps["shopee"]["history_api"])
        self.assertIn("help.shopee.com.br", caps["shopee"]["docs"])
        self.assertIn("manual", caps["shopee"]["note"].lower())

    def test_amazon_link_requires_official_host_and_exact_partner_tag(self):
        credentials = {"partner_tag": "scallora-20"}
        valid_url = "https://www.amazon.com.br/dp/B012345678?tag=scallora-20"
        self.assertTrue(validate_affiliate_url("amazon", valid_url, credentials)[0])
        self.assertFalse(validate_affiliate_url(
            "amazon", "https://example.com/dp/B012345678?tag=scallora-20", credentials
        )[0])
        self.assertFalse(validate_affiliate_url(
            "amazon", "http://www.amazon.com.br/dp/B012345678?tag=scallora-20", credentials
        )[0])
        self.assertFalse(validate_affiliate_url(
            "amazon", "https://www.amazon.com.br/dp/B012345678?tag=other-20", credentials
        )[0])

    def test_historical_import_requires_external_id_and_explicit_brl(self):
        csv_data = (
            "external_id,amount,sale_date,status,marketplace,currency\n"
            "commission-001,12.50,2026-10-01,approved,Amazon,BRL\n"
            ",8.00,2026-10-02,pending,Amazon,BRL\n"
            "commission-003,7.00,2026-10-03,pending,Amazon,USD\n"
        ).encode("utf-8")
        upload = SimpleUploadedFile("commissions.csv", csv_data, content_type="text/csv")
        result = preview_historical_file(upload, self.user, "amazon")
        batch = result["batch"]
        self.assertEqual(batch.total_rows, 3)
        self.assertEqual(batch.preview_json[0]["errors"], [])
        self.assertTrue(any("ID externo" in item for item in batch.preview_json[1]["errors"]))
        self.assertTrue(any("BRL" in item for item in batch.preview_json[2]["errors"]))

    def test_duplicate_external_ids_inside_one_file_are_rejected_in_preview(self):
        csv_data = (
            "external_id,amount,sale_date,status,marketplace,currency\n"
            "commission-repeat,12.50,2026-10-01,approved,Amazon,BRL\n"
            "commission-repeat,8.00,2026-10-02,pending,Amazon,BRL\n"
        ).encode("utf-8")
        upload = SimpleUploadedFile("duplicate-ids.csv", csv_data, content_type="text/csv")
        result = preview_historical_file(upload, self.user, "amazon")
        rows = result["batch"].preview_json
        self.assertEqual(rows[0]["errors"], [])
        self.assertTrue(any("repetido" in error for error in rows[1]["errors"]))
        with self.assertRaisesMessage(ValidationError, "ainda existem linhas com erro"):
            confirm_historical_file(result["run"], self.user)

    def test_same_historical_file_creates_only_one_preview_and_one_commit(self):
        csv_data = (
            "external_id,amount,sale_date,status,marketplace,currency\n"
            "commission-unique,22.40,2026-10-01,approved,Amazon,BRL\n"
        ).encode("utf-8")
        upload1 = SimpleUploadedFile("commissions.csv", csv_data, content_type="text/csv")
        first = preview_historical_file(upload1, self.user, "amazon")
        upload2 = SimpleUploadedFile("commissions.csv", csv_data, content_type="text/csv")
        second = preview_historical_file(upload2, self.user, "amazon")
        self.assertIn("batch", first)
        self.assertEqual(second["existing"].pk, first["run"].pk)
        result = confirm_historical_file(first["run"], self.user)
        self.assertEqual(result["imported"], 1)
        self.assertEqual(Commission.objects.filter(user=self.user).count(), 1)
        self.assertEqual(first["run"].status, "success")

    @override_settings(CREDENTIAL_ENCRYPTION_KEY="integration-test-key")
    @patch("integrations.services.providers.request_json")
    def test_amazon_get_items_uses_asin_marketplace_and_partner_tag(self, request_mock):
        connection = MarketplaceConnection.objects.create(
            user=self.user,
            provider="amazon",
            status="connected",
            access_token="already-issued-token",
            token_expires_at=timezone.now() + timedelta(hours=1),
            credential_payload=json.dumps({
                "client_id": "credential-id",
                "client_secret": "credential-secret",
                "partner_tag": "scallora-20",
                "marketplace": "www.amazon.com.br",
            }),
        )
        request_mock.return_value = {"itemsResult": {"items": []}}
        amazon_get_items(connection, "B012345678")
        self.assertEqual(request_mock.call_args.args[:2], (
            "POST", "https://creatorsapi.amazon/catalog/v1/getItems"
        ))
        self.assertEqual(
            request_mock.call_args.kwargs["json_body"]["itemIds"], ["B012345678"]
        )
        self.assertEqual(
            request_mock.call_args.kwargs["json_body"]["partnerTag"], "scallora-20"
        )
        self.assertEqual(
            request_mock.call_args.kwargs["headers"]["x-marketplace"], "www.amazon.com.br"
        )
        self.assertTrue(request_mock.call_args.kwargs["retry_safe"])

    @override_settings(CREDENTIAL_ENCRYPTION_KEY="integration-test-key")
    @patch("integrations.views.amazon_get_items")
    def test_amazon_products_screen_persists_only_api_returned_validated_affiliate_link(self, api_mock):
        connection = MarketplaceConnection.objects.create(
            user=self.user,
            provider="amazon",
            status="connected",
            credential_payload=json.dumps({"partner_tag": "scallora-20"}),
        )
        product = Produto.objects.create(
            owner=self.user,
            marketplace="AMAZON",
            categoria="Teste",
            nome="Produto de teste",
            url_produto="https://www.amazon.com.br/dp/B012345678",
        )
        api_mock.return_value = {"itemsResult": {"items": [{
            "asin": "B012345678",
            "detailPageURL": "https://www.amazon.com.br/dp/B012345678?tag=scallora-20",
        }]}}
        response = self.client.post(f"/integracoes/produtos/{product.pk}/gerar-link-amazon/")
        self.assertEqual(response.status_code, 302)
        affiliate = Afiliado.objects.get(produto=product)
        self.assertEqual(affiliate.status, "OK")
        self.assertEqual(affiliate.link_afiliado, "https://www.amazon.com.br/dp/B012345678?tag=scallora-20")
        action = AffiliateLinkAction.objects.get(product=product)
        self.assertEqual(action.state, "link_validated")
        self.assertTrue(DataProvenance.objects.filter(
            user=self.user, source_system="amazon_creators_api", entity_type="affiliate_link"
        ).exists())
        self.assertTrue(DataRelationship.objects.filter(
            user=self.user, relationship_type="product_link"
        ).exists())
        self.assertEqual(connection.status, "connected")

    @override_settings(CREDENTIAL_ENCRYPTION_KEY="integration-test-key")
    def test_marketplace_tokens_are_encrypted_in_database(self):
        connection = MarketplaceConnection.objects.create(
            user=self.user,
            provider="mercado_livre",
            access_token="access-secret-token",
            refresh_token="refresh-secret-token",
        )
        table = MarketplaceConnection._meta.db_table
        with db_connection.cursor() as cursor:
            cursor.execute(
                f"SELECT access_token, refresh_token FROM {table} WHERE id = %s",
                [connection.pk],
            )
            stored_access, stored_refresh = cursor.fetchone()
        self.assertNotIn("access-secret-token", stored_access)
        self.assertNotIn("refresh-secret-token", stored_refresh)
        connection.refresh_from_db()
        self.assertEqual(connection.access_token, "access-secret-token")
        self.assertEqual(connection.refresh_token, "refresh-secret-token")


class MagaluSellerSyncTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="magalu-owner", password="x")
        self.connection = MarketplaceConnection.objects.create(
            user=self.user,
            provider="magalu",
            status="connected",
            access_token="already-issued-token",
            token_expires_at=timezone.now() + timedelta(hours=2),
        )
        self.run = IntegrationSyncRun.objects.create(
            user=self.user, connection=self.connection, provider="magalu",
            source="api", operation="marketplace_sync", status="running",
        )

    @patch("integrations.services.providers.request_json")
    def test_sync_is_idempotent_and_keeps_seller_orders_separate_from_commissions(self, request_mock):
        order = {
            "code": "ORDER-100",
            "status": "paid",
            "purchased_at": "2026-10-20T12:30:00-03:00",
            "amounts": {"total": 25990, "normalizer": 100, "currency": "BRL"},
            "items": [{"id": "SKU-1"}],
            "channel": {"id": "STORE-1", "alias": "Loja Teste"},
        }
        request_mock.return_value = [order]
        first = sync_magalu_seller_orders(
            self.connection, run=self.run, page_size=1, max_pages=1
        )
        self.assertEqual(first["created"], 1)
        self.assertTrue(first["partial"])
        self.assertEqual(MarketplaceRecord.objects.count(), 1)
        record = MarketplaceRecord.objects.get()
        self.assertEqual(record.amount, Decimal("259.90"))
        self.assertEqual(record.currency, "BRL")
        self.assertNotIn("buyer", record.summary)
        self.assertEqual(Commission.objects.filter(user=self.user).count(), 0)

        request_mock.return_value = [order]
        second = sync_magalu_seller_orders(
            self.connection, run=self.run, offset_start=0, page_size=1, max_pages=1
        )
        self.assertEqual(second["created"], 0)
        self.assertEqual(second["skipped"], 1)
        self.assertEqual(MarketplaceRecord.objects.count(), 1)

    def test_link_action_state_is_explicit_and_user_owned(self):
        product = Produto.objects.create(
            owner=self.user,
            marketplace="AMAZON",
            categoria="Teste",
            nome="Produto Amazon",
            url_produto="https://www.amazon.com.br/dp/B012345678",
        )
        action = AffiliateLinkAction.objects.create(
            user=self.user, connection=None, product=product,
            provider="amazon", state="manual_action_required",
        )
        self.assertEqual(action.state, "manual_action_required")
        self.assertEqual(action.user_id, product.owner_id)


class MagaluResumeViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="resume-owner", password="x")
        self.client.force_login(self.user)
        self.connection = MarketplaceConnection.objects.create(
            user=self.user, provider="magalu", status="connected",
        )

    @patch("integrations.views.sync_magalu_seller_orders")
    def test_old_failed_checkpoint_is_not_resumed_after_newer_success(self, sync_mock):
        older = IntegrationSyncRun.objects.create(
            user=self.user, connection=self.connection, provider="magalu",
            source="api", operation="marketplace_sync", status="failed",
            checkpoint={"offset": 400},
            started_at=timezone.now() - timedelta(hours=2),
        )
        IntegrationSyncRun.objects.create(
            user=self.user, connection=self.connection, provider="magalu",
            source="api", operation="marketplace_sync", status="success",
            checkpoint={"offset": 600},
            started_at=timezone.now() - timedelta(hours=1),
        )
        sync_mock.return_value = {
            "partial": False, "errors": 0, "total": 0, "created": 0,
            "updated": 0, "skipped": 0,
        }
        response = self.client.post("/integracoes/magalu/sincronizar-pedidos/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(sync_mock.call_args.kwargs["offset_start"], 0)
        self.assertNotEqual(older.pk, sync_mock.call_args.kwargs["run"].pk)

    @patch("integrations.views.sync_magalu_seller_orders")
    def test_latest_failed_checkpoint_is_resumed(self, sync_mock):
        failed = IntegrationSyncRun.objects.create(
            user=self.user, connection=self.connection, provider="magalu",
            source="api", operation="marketplace_sync", status="failed",
            checkpoint={"offset": 120},
            started_at=timezone.now() - timedelta(minutes=10),
        )
        sync_mock.return_value = {
            "partial": False, "errors": 0, "total": 0, "created": 0,
            "updated": 0, "skipped": 0,
        }
        response = self.client.post("/integracoes/magalu/sincronizar-pedidos/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(sync_mock.call_args.kwargs["offset_start"], 120)
        self.assertNotEqual(failed.pk, sync_mock.call_args.kwargs["run"].pk)
