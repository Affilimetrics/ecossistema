from __future__ import annotations

import json
import re
import secrets
from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.data_provenance import (
    DataIdentityConflict, build_deduplication_key, create_data_relationship,
    record_provenance,
)
from core.models import Afiliado, Produto
from integrations.forms import AmazonConnectionForm
from integrations.models import AffiliateLinkAction, IntegrationSyncRun, IntegrationTutorial, MarketplaceConnection, MarketplaceRecord
from integrations.services.imports import confirm_historical_file, preview_historical_file
from integrations.services.providers import (
    IntegrationError, amazon_get_items, exchange_oauth_code,
    oauth_authorization_url, provider_capabilities, sync_magalu_seller_orders,
    issue_amazon_access_token, validate_affiliate_url, validate_connection, _now_expiry,
)
from ltv.models import ImportBatch


ASIN_RE = re.compile(r"/(?:dp|gp/product)/([A-Z0-9]{10})(?:[/?]|$)", re.IGNORECASE)


def _get_or_create_connection(user, provider):
    connection, _ = MarketplaceConnection.objects.get_or_create(user=user, provider=provider)
    return connection


def _provider_run(user, connection, provider, operation, source="api"):
    return IntegrationSyncRun.objects.create(
        user=user, connection=connection, provider=provider,
        source=source, operation=operation, status="running",
    )


@login_required
def dashboard(request):
    providers = provider_capabilities()
    connections = {item.provider: item for item in MarketplaceConnection.objects.filter(user=request.user)}
    runs = IntegrationSyncRun.objects.filter(user=request.user).select_related("connection")[:25]
    latest_preview = IntegrationSyncRun.objects.filter(
        user=request.user, operation="history_import", status="preview"
    ).first()
    preview_batch = None
    if latest_preview:
        preview_batch = ImportBatch.objects.filter(
            user=request.user,
            pk=(latest_preview.checkpoint or {}).get("ltv_import_batch_id"),
            status="preview",
        ).first()
    capabilities = {
        "mercado_livre_configured": bool(getattr(settings, "MERCADOLIVRE_CLIENT_ID", "") and getattr(settings, "MERCADOLIVRE_CLIENT_SECRET", "") and getattr(settings, "MERCADOLIVRE_REDIRECT_URI", "")),
        "magalu_configured": bool(getattr(settings, "MAGALU_CLIENT_ID", "") and getattr(settings, "MAGALU_CLIENT_SECRET", "") and getattr(settings, "MAGALU_REDIRECT_URI", "")),
        "encryption_configured": bool(getattr(settings, "CREDENTIAL_ENCRYPTION_KEY", "")),
    }
    return render(request, "integrations/dashboard.html", {
        "providers": providers, "connections": connections, "tutorials": {item.provider: item for item in IntegrationTutorial.objects.filter(active=True)}, "runs": runs,
        "amazon_form": AmazonConnectionForm(), "capabilities": capabilities,
        "preview_run": latest_preview, "preview_batch": preview_batch,
        "recent_records": MarketplaceRecord.objects.filter(user=request.user).select_related("connection")[:20],
    })


@login_required
@require_POST
def save_amazon_connection(request):
    form = AmazonConnectionForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Revise os campos das credenciais Amazon.")
        return redirect("integrations:dashboard")
    if not getattr(settings, "CREDENTIAL_ENCRYPTION_KEY", ""):
        messages.error(request, "Configure CREDENTIAL_ENCRYPTION_KEY antes de armazenar credenciais de marketplace.")
        return redirect("integrations:dashboard")
    connection = _get_or_create_connection(request.user, "amazon")
    run = _provider_run(request.user, connection, "amazon", "oauth", source="manual")
    credentials = {
        "client_id": form.cleaned_data["client_id"].strip(),
        "client_secret": form.cleaned_data["client_secret"].strip(),
        "partner_tag": form.cleaned_data["partner_tag"].strip(),
        "marketplace": form.cleaned_data["marketplace"],
    }
    try:
        # Testa as novas credenciais sem sobrescrever a conexão válida. Só
        # persiste o payload cifrado e o token depois da resposta do LwA.
        token_payload = issue_amazon_access_token(credentials)
        connection.credential_payload = json.dumps(credentials)
        connection.access_token = token_payload["access_token"]
        connection.refresh_token = ""
        connection.token_expires_at = _now_expiry(token_payload, 3600)
        connection.scopes = str(token_payload.get("scope", "creatorsapi::default"))
        connection.status = "connected"
        connection.account_label = credentials["partner_tag"]
        connection.metadata = {**(connection.metadata or {}), "marketplace": credentials["marketplace"], "credential_version": "Creators API / LwA", "get_items_tested": False}
        connection.last_validated_at = timezone.now()
        connection.save(update_fields=["credential_payload", "access_token", "refresh_token", "token_expires_at", "scopes", "status", "account_label", "metadata", "last_validated_at", "updated_at"])
        run.finish("success", total_items=1, created_items=1)
        messages.success(request, "Credenciais Amazon aceitas pelo Login with Amazon. A chamada GetItems ainda NÃO FOI TESTADA com esta conta; será validada na primeira busca/geração de link.")
    except (IntegrationError, ImproperlyConfigured, ValueError, json.JSONDecodeError) as exc:
        # Se havia uma conexão válida antes, mantém suas credenciais/tokens.
        connection.refresh_from_db()
        if connection.status != "connected":
            connection.status = "error"
            connection.save(update_fields=["status", "updated_at"])
        run.finish("failed", error_message=str(exc), error_items=1)
        messages.error(request, str(exc))
    return redirect("integrations:dashboard")


@login_required
def oauth_start(request, provider):
    if provider not in {"magalu", "mercado_livre"}:
        messages.error(request, "Este provedor não usa OAuth nesta versão.")
        return redirect("integrations:dashboard")
    if not getattr(settings, "CREDENTIAL_ENCRYPTION_KEY", ""):
        messages.error(request, "Configure CREDENTIAL_ENCRYPTION_KEY antes de conectar qualquer marketplace.")
        return redirect("integrations:dashboard")
    try:
        state = secrets.token_urlsafe(32)
        request.session[f"integration_oauth_state_{provider}"] = state
        request.session[f"integration_oauth_started_{provider}"] = timezone.now().isoformat()
        connection = _get_or_create_connection(request.user, provider)
        connection.status = "pending"
        connection.save(update_fields=["status", "updated_at"])
        return redirect(oauth_authorization_url(provider, state))
    except IntegrationError as exc:
        messages.error(request, str(exc))
        return redirect("integrations:dashboard")


@login_required
def oauth_callback(request, provider):
    expected = request.session.pop(f"integration_oauth_state_{provider}", None)
    started_at = request.session.pop(f"integration_oauth_started_{provider}", None)
    received = request.GET.get("state", "")
    expired = True
    if started_at:
        try:
            started = datetime.fromisoformat(started_at)
            expired = (timezone.now() - started).total_seconds() > 600
        except (TypeError, ValueError):
            expired = True
    if expired or not expected or not received or not secrets.compare_digest(str(expected), str(received)):
        messages.error(request, "Estado OAuth inválido ou expirado. Inicie a conexão novamente.")
        return redirect("integrations:dashboard")
    if request.GET.get("error"):
        messages.error(request, "A autorização foi recusada ou cancelada no marketplace.")
        return redirect("integrations:dashboard")
    code = request.GET.get("code", "").strip()
    if not code:
        messages.error(request, "O marketplace não retornou o código de autorização.")
        return redirect("integrations:dashboard")
    connection = _get_or_create_connection(request.user, provider)
    run = _provider_run(request.user, connection, provider, "oauth")
    try:
        tokens, metadata = exchange_oauth_code(provider, code)
        if not tokens.get("access_token") or not tokens.get("refresh_token"):
            raise IntegrationError("A resposta OAuth não contém os tokens necessários.")
        connection.access_token = tokens["access_token"]
        connection.refresh_token = tokens["refresh_token"]
        connection.token_expires_at = _now_expiry(tokens, 7200 if provider == "magalu" else 21600)
        connection.scopes = str(tokens.get("scope", ""))[:2000]
        connection.external_account_id = str(metadata.get("account_id", ""))[:180]
        connection.account_label = str(metadata.get("nickname", "") or metadata.get("account_id", ""))[:180]
        connection.metadata = metadata
        connection.status = "connected"
        connection.last_validated_at = timezone.now() if provider == "mercado_livre" else None
        connection.save()
        run.finish("success", total_items=1, created_items=1)
        if provider == "magalu":
            messages.success(request, "Autorização ID Magalu concluída. A leitura de pedidos e os escopos serão testados quando você executar a sincronização.")
        else:
            messages.success(request, "Conta Mercado Livre autorizada e identidade validada por /users/me.")
    except (IntegrationError, ImproperlyConfigured, ValueError) as exc:
        connection.status = "error"
        connection.save(update_fields=["status", "updated_at"])
        run.finish("failed", error_message=str(exc), error_items=1)
        messages.error(request, str(exc))
    return redirect("integrations:dashboard")


@login_required
@require_POST
def validate_marketplace_connection(request, provider):
    connection = get_object_or_404(MarketplaceConnection, user=request.user, provider=provider)
    run = _provider_run(request.user, connection, provider, "validate")
    try:
        metadata = validate_connection(connection)
        run.summary = {"validated": True, "metadata_keys": sorted(metadata.keys())}
        run.save(update_fields=["summary"])
        run.finish("success", total_items=1, created_items=1)
        if provider == "amazon":
            messages.success(request, "Token Login with Amazon aceito. A operação GetItems e o link de catálogo ainda dependem de teste com a conta autorizada.")
        elif provider == "magalu":
            messages.success(request, "Leitura do endpoint oficial de pedidos seller respondeu. Isso não comprova acesso a comissões de afiliados.")
        else:
            messages.success(request, "OAuth e endpoint oficial /users/me responderam para esta conta.")
    except (IntegrationError, ImproperlyConfigured, ValueError, json.JSONDecodeError) as exc:
        if getattr(exc, "status_code", None) in {401, 403}:
            connection.status = "reauth_required"
            connection.save(update_fields=["status", "updated_at"])
        run.finish("failed", error_message=str(exc), error_items=1)
        messages.error(request, str(exc))
    return redirect("integrations:dashboard")


@login_required
@require_POST
def sync_magalu_orders(request):
    connection = get_object_or_404(MarketplaceConnection, user=request.user, provider="magalu", status="connected")
    # Só retoma a última execução global do conector. Uma falha antiga não
    # pode continuar sendo usada como checkpoint depois de uma execução nova
    # concluída com sucesso. Se a última execução terminou normalmente, a
    # sincronização recomeça no offset zero e deduplica pelos IDs externos.
    latest_run = IntegrationSyncRun.objects.filter(
        user=request.user, connection=connection, operation="marketplace_sync",
    ).order_by("-started_at", "-pk").first()
    previous = latest_run if latest_run and latest_run.status in {"warning", "failed"} else None
    offset_start = (previous.checkpoint or {}).get("offset", 0) if previous else 0
    run = _provider_run(request.user, connection, "magalu", "marketplace_sync")
    run.checkpoint = {"offset": offset_start, "resumed_from_run": previous.pk if previous else None}
    run.save(update_fields=["checkpoint"])
    try:
        result = sync_magalu_seller_orders(connection, run=run, offset_start=offset_start)
        run.summary = result
        run.save(update_fields=["summary"])
        run.finish(
            "warning" if result["partial"] or result["errors"] else "success",
            total_items=result["total"], created_items=result["created"],
            updated_items=result["updated"], skipped_items=result["skipped"],
            error_items=result["errors"],
        )
        messages.success(request, f"Pedidos seller sincronizados: {result['created']} novos, {result['updated']} atualizados, {result['skipped']} sem alteração.")
        if result["partial"]:
            messages.warning(request, "Limite de páginas por execução alcançado. Execute novamente para continuar do checkpoint.")
    except (IntegrationError, DataIdentityConflict, ImproperlyConfigured, ValueError) as exc:
        run.finish("failed", error_message=str(exc), error_items=1)
        if getattr(exc, "status_code", None) in {401, 403}:
            connection.status = "reauth_required"
            connection.save(update_fields=["status", "updated_at"])
        messages.error(request, str(exc))
    return redirect("integrations:dashboard")


@login_required
@require_POST
def disconnect_marketplace(request, provider):
    connection = get_object_or_404(MarketplaceConnection, user=request.user, provider=provider)
    connection.access_token = ""
    connection.refresh_token = ""
    connection.credential_payload = ""
    connection.token_expires_at = None
    connection.status = "revoked"
    connection.save(update_fields=["access_token", "refresh_token", "credential_payload", "token_expires_at", "status", "updated_at"])
    messages.warning(request, "Credenciais locais removidas. Revogue também o acesso no painel do marketplace quando a plataforma oferecer essa opção; esta ação não garante revogação remota.")
    return redirect("integrations:dashboard")


@login_required
@require_POST
def historical_import_preview(request):
    provider = request.POST.get("provider", "")
    uploaded_file = request.FILES.get("file")
    if not uploaded_file:
        messages.error(request, "Selecione um CSV ou XLSX para importar.")
        return redirect("integrations:dashboard")
    try:
        result = preview_historical_file(uploaded_file, request.user, provider)
        existing = result.get("existing")
        if existing:
            messages.info(request, f"Este arquivo já foi processado ou está aguardando confirmação. Execução #{existing.pk}: {existing.get_status_display()}.")
        else:
            messages.success(request, f"Prévia criada com {result['batch'].total_rows} linha(s). Revise os erros antes de confirmar.")
    except (ValidationError, ValueError) as exc:
        messages.error(request, "; ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc))
    return redirect("integrations:dashboard")


@login_required
@require_POST
def historical_import_confirm(request, run_id):
    run = get_object_or_404(IntegrationSyncRun, pk=run_id, user=request.user, operation="history_import", status="preview")
    try:
        result = confirm_historical_file(run, request.user)
        messages.success(request, f"Importação concluída: {result['imported']} novas, {result['updated']} atualizadas e {result['skipped']} sem alteração.")
    except (ValidationError, ValueError) as exc:
        messages.error(request, "; ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc))
    return redirect("integrations:dashboard")


@login_required
@require_POST
def generate_amazon_affiliate_link(request, product_id):
    product = get_object_or_404(Produto, pk=product_id, owner=request.user)
    if "amazon" not in str(product.marketplace or "").lower():
        messages.error(request, "A geração automática nesta versão está disponível apenas para produtos identificados como Amazon.")
        return redirect("produtos_quentes")

    connection = MarketplaceConnection.objects.filter(
        user=request.user, provider="amazon", status="connected"
    ).first()
    action = AffiliateLinkAction.objects.create(
        user=request.user, connection=connection, product=product,
        provider="amazon", state="product_found",
        validation_note="Produto identificado; elegibilidade de comissão ainda não consultada.",
    )
    if not connection:
        action.state = "manual_action_required"
        action.validation_note = "Conecte uma conta Amazon Associates / Creators API autorizada."
        action.save(update_fields=["state", "validation_note", "updated_at"])
        messages.error(request, "Conecte sua conta Amazon Associates / Creators API antes de gerar o link.")
        return redirect("integrations:dashboard")

    match = ASIN_RE.search(product.url_produto or "")
    if not match:
        action.state = "manual_action_required"
        action.validation_note = "URL do produto sem ASIN reconhecível; não foi feita busca aproximada."
        action.save(update_fields=["state", "validation_note", "updated_at"])
        messages.error(request, "Não foi possível identificar um ASIN de 10 caracteres na URL deste produto.")
        return redirect("produtos_quentes")

    asin = match.group(1).upper()
    action.state = "eligibility_unknown"
    action.external_reference = asin
    action.validation_note = "Elegibilidade e retorno do link dependem da resposta da Creators API."
    action.save(update_fields=["state", "external_reference", "validation_note", "updated_at"])
    run = _provider_run(request.user, connection, "amazon", "affiliate_link")
    try:
        response = amazon_get_items(connection, asin)
        items = ((response.get("itemsResult") or {}).get("items") or []) if isinstance(response, dict) else []
        item = next((entry for entry in items if str(entry.get("asin", "")).upper() == asin), None)
        if not item:
            action.state = "rejected"
            action.validation_note = "Creators API não retornou o ASIN solicitado."
            action.save(update_fields=["state", "validation_note", "updated_at"])
            run.finish("warning", total_items=1, error_items=1)
            messages.warning(request, "A Creators API não retornou o ASIN solicitado. Nenhum link foi criado.")
            return redirect("produtos_quentes")

        link_url = str(item.get("detailPageURL") or "")
        action.state = "link_generated" if link_url else "rejected"
        action.link_url = link_url
        action.validation_note = "URL retornada pela Creators API; aguardando validação do domínio e Partner Tag."
        action.save(update_fields=["state", "link_url", "validation_note", "updated_at"])
        credentials = json.loads(connection.credential_payload or "{}")
        valid, note = validate_affiliate_url("amazon", link_url, credentials)
        if not valid:
            action.validation_note = note
            action.save(update_fields=["validation_note", "updated_at"])
            run.finish("warning", total_items=1, error_items=1)
            messages.warning(request, f"A API respondeu, mas a URL não passou pela validação do Partner Tag: {note}")
            return redirect("produtos_quentes")

        affiliate, _ = Afiliado.objects.update_or_create(
            produto=product,
            defaults={"link_afiliado": link_url, "status": "OK"},
        )
        action.state = "link_validated"
        action.validation_note = note
        action.save(update_fields=["state", "validation_note", "updated_at"])
        record_provenance(
            affiliate, user=request.user, source_system="amazon_creators_api",
            platform="amazon", entity_type="affiliate_link",
            deduplication_key=build_deduplication_key(
                product_id=product.pk, asin=asin,
                partner_tag=credentials.get("partner_tag"), provider="amazon",
                relation="affiliate_link",
            ),
            source_reference=f"Creators API GetItems ASIN {asin}",
            payload={"asin": asin, "partner_tag": credentials.get("partner_tag"), "link_url": link_url},
            quality_status="confirmed", quality_note=note,
        )
        try:
            create_data_relationship(
                product, affiliate, user=request.user, relationship_type="product_link",
                match_method="external_id",
                evidence_reference=f"Amazon Creators API GetItems retornou detailPageURL para ASIN {asin}",
                confidence=100,
            )
        except DataIdentityConflict:
            # Um vínculo interno anterior já é suficiente; não sobrescrevemos sua evidência.
            pass
        run.finish("success", total_items=1, created_items=1)
        connection.last_sync_at = timezone.now()
        connection.save(update_fields=["last_sync_at", "updated_at"])
        messages.success(request, "URL oficial retornada pela Creators API e Partner Tag conferido. A elegibilidade de comissão permanece sujeita às regras da sua conta e do programa.")
    except (IntegrationError, DataIdentityConflict, ImproperlyConfigured, ValueError, json.JSONDecodeError) as exc:
        run.finish("failed", error_message=str(exc), error_items=1)
        if getattr(exc, "status_code", None) in {401, 403}:
            connection.status = "reauth_required"
            connection.save(update_fields=["status", "updated_at"])
        messages.error(request, str(exc))
    return redirect("produtos_quentes")
