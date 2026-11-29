"""Fachada de métricas reutilizável por Home, Avançado, relatórios e alertas.

Os domínios CPA, ROI e LTV são calculados separadamente. Não há soma ou
atribuição cruzada entre gasto de anúncio, despesas, vendas e comissões.
"""
from django.db.models import Count, Q, Sum

from .metrics import (
    METRIC_DEFINITIONS,
    metric_result,
    percentage,
    safe_ratio,
    unavailable_metric,
)


def _ratio_status(*, source_count, denominator, value, source_complete=True):
    """Distingue ausência de origem, dado incompleto e denominador zero."""
    if not source_count:
        return "no_data"
    if not source_complete:
        return "insufficient_data"
    if denominator is None:
        return "insufficient_data"
    if denominator == 0:
        return "undefined"
    return "available" if value is not None else "insufficient_data"


def _sales_metrics(user, *, start=None, end=None, marketplace=None, campaign=None, product=None, niche=None):
    """Usa sale_value somente quando toda comissão aprovada tem ID de venda.

    Commission não é uma entidade Sale universal. Esta métrica permanece no
    domínio ROI e só é liberada quando todas as linhas aprovadas possuem um
    identificador estável (pedido/transação) e sale_value preenchido.
    """
    from financeiro.models import Commission

    approved = Commission.objects.filter(user=user, status="approved")
    if start:
        approved = approved.filter(commission_date__gte=start)
    if end:
        approved = approved.filter(commission_date__lte=end)
    if marketplace:
        approved = approved.filter(marketplace_id=marketplace)
    if campaign:
        approved = approved.filter(campaign_id=campaign)
    if product:
        approved = approved.filter(product_id=product)
    if niche:
        approved = approved.filter(product__category=niche)
    coverage = approved.aggregate(
        total_rows=Count("id"),
        order_id_rows=Count("id", filter=~Q(order_id="")),
        transaction_id_rows=Count("id", filter=~Q(transaction_id="")),
        valued_rows=Count("id", filter=Q(sale_value__isnull=False)),
        gross_total=Sum("sale_value"),
    )
    total_rows = coverage["total_rows"] or 0
    if not total_rows:
        return (
            metric_result("gross_revenue", "Faturamento bruto informado", None, status="no_data", formula=METRIC_DEFINITIONS["gross_revenue"]["formula"], source="financeiro.Commission.sale_value", unit="currency", currency="BRL"),
            metric_result("average_ticket", "Ticket médio informado", None, status="no_data", formula=METRIC_DEFINITIONS["average_ticket"]["formula"], source="financeiro.Commission", unit="currency", currency="BRL"),
            metric_result("sales_count", "Vendas identificadas", None, status="no_data", formula="contagem de linhas com pedido/transação identificável", source="financeiro.Commission", unit="count"),
        )

    # Os identificadores order_id e transaction_id não são intercambiáveis.
    # Só aceitamos uma chave homogênea no lote para evitar duplicidade entre esquemas.
    if coverage["order_id_rows"] == total_rows:
        identity_field = "order_id"
    elif coverage["transaction_id_rows"] == total_rows:
        identity_field = "transaction_id"
    else:
        identity_field = None
    identified_count = total_rows if identity_field else 0
    valued_count = coverage["valued_rows"] or 0
    is_complete = identity_field is not None and valued_count == total_rows
    if not is_complete:
        reason = (
            "Cobertura incompleta ou identificadores heterogêneos: todos os registros aprovados precisam usar "
            "a mesma chave estável (order_id ou transaction_id) e possuir sale_value."
        )
        status = "insufficient_data"
        gross = None
        average = None
        count_value = None
    else:
        status = "available"
        gross = coverage["gross_total"]
        count_value = identified_count
        average = safe_ratio(gross, count_value) if count_value else None
        reason = f"Calculado apenas com comissões aprovadas identificadas por {identity_field} e com sale_value; não combina esquemas de ID."

    return (
        metric_result("gross_revenue", "Faturamento bruto informado", gross, status=status, formula=METRIC_DEFINITIONS["gross_revenue"]["formula"], source="financeiro.Commission.sale_value", unit="currency", currency="BRL", limitation=reason),
        metric_result("average_ticket", "Ticket médio informado", average, status=status, formula=METRIC_DEFINITIONS["average_ticket"]["formula"], source="financeiro.Commission.sale_value + order_id/transaction_id", unit="currency", currency="BRL", limitation=reason),
        metric_result("sales_count", "Vendas identificadas", count_value, status=status, formula="contagem de linhas com pedido/transação identificável", source="financeiro.Commission", unit="count", limitation=reason),
    )


def build_metrics_snapshot(
    user, *, cpa_start_date=None, cpa_end_date=None,
    ad_platform_id=None, ad_channel_id=None,
    roi_start=None, roi_end=None, roi_marketplace_id=None, roi_campaign_id=None, roi_product_id=None, roi_niche=None,
    ltv_marketplace_id=None, ltv_product_id=None, ltv_campaign_id=None, ltv_channel_id=None, ltv_niche=None,
    include_cpa_details=False,
):
    """Retorna métricas e painéis por domínio, sem criar uma fonte financeira falsa.

    CPA usa o período de 30 dias padrão do seu dashboard, salvo datas explícitas.
    ROI e LTV mantêm o escopo histórico padrão de seus próprios módulos.
    """
    from core.models import Afiliado
    from cpa.analytics import build_dashboard_data
    from financeiro.services.indicadores import dashboard_metrics as roi_dashboard_metrics
    from ltv.analytics.metrics import dashboard_metrics as ltv_dashboard_metrics

    cpa_data = build_dashboard_data(
        user,
        start_date=cpa_start_date,
        end_date=cpa_end_date,
        include_details=include_cpa_details,
        platform_id=ad_platform_id,
        channel_id=ad_channel_id,
    )
    roi_data = roi_dashboard_metrics(
        user, roi_start, roi_end, roi_marketplace_id, roi_campaign_id, roi_product_id, niche=roi_niche
    )
    ltv_data = ltv_dashboard_metrics(
        user, marketplace=ltv_marketplace_id, product=ltv_product_id,
        campaign=ltv_campaign_id, channel=ltv_channel_id, niche=ltv_niche,
    )

    cpa_totals = cpa_data["totals"]
    has_cpa = bool(cpa_totals.get("record_count", 0))
    cpc = cpa_totals.get("cpc")
    cpa = cpa_totals.get("cpa")
    clicks = cpa_totals.get("clicks", 0)
    conversions = cpa_totals.get("conversions", 0)
    impressions = cpa_totals.get("impressions")
    impressions_records = cpa_totals.get("impressions_records", 0)
    record_count = cpa_totals.get("record_count", 0)

    roi_has_any_rows = bool(roi_data["approved_count"] or roi_data["expense_count"] or roi_data["pending_count"])
    roi_has_complete_inputs = bool(roi_data["approved_count"] and roi_data["expense_count"])
    metrics = {
        "checkout_rate": unavailable_metric(
            "checkout_rate", "Taxa de checkout",
            formula=METRIC_DEFINITIONS["checkout_rate"]["formula"],
            source="eventos de checkout e cliques",
            limitation="Não existe evento/modelo transversal de checkout na base auditada.",
        ),
        "visitor_conversion_rate": unavailable_metric(
            "visitor_conversion_rate", "Taxa de conversão por visitante",
            formula=METRIC_DEFINITIONS["visitor_conversion_rate"]["formula"],
            source="eventos individuais de visitante e conversão",
            limitation="CPA armazena conversões agregadas e cliques; clique não será tratado como visitante.",
        ),
        "cpc": metric_result(
            "cpc", "CPC", cpc,
            status=_ratio_status(source_count=record_count, denominator=clicks, value=cpc),
            formula="gasto / cliques", source="cpa.PerformanceRecord",
            unit="currency", currency="BRL", explanation="Gasto de anúncios dividido pelos cliques registrados.",
        ),
        "cpa": metric_result(
            "cpa", "CPA", cpa,
            status=_ratio_status(source_count=record_count, denominator=conversions, value=cpa),
            formula="gasto / conversões registradas", source="cpa.PerformanceRecord",
            unit="currency", currency="BRL", explanation="Custo por conversão registrada no módulo CPA; o tipo depende do objetivo da campanha.",
        ),
        "total_clicks": metric_result(
            "total_clicks", "Cliques totais", clicks if has_cpa else None,
            status="available" if has_cpa else "no_data",
            formula=METRIC_DEFINITIONS["total_clicks"]["formula"],
            source="cpa.PerformanceRecord", unit="count",
            explanation="Soma dos cliques no recorte atualmente aplicado ao CPA.",
        ),
        "total_conversions": metric_result(
            "total_conversions", "Conversões registradas", conversions if has_cpa else None,
            status="available" if has_cpa else "no_data",
            formula=METRIC_DEFINITIONS["total_conversions"]["formula"],
            source="cpa.PerformanceRecord", unit="count",
            explanation="Soma das conversões reportadas pelas campanhas no recorte CPA; não significa venda ou comissão confirmada.",
        ),
        "ad_spend": metric_result(
            "ad_spend", "Gasto de anúncios", cpa_totals.get("spend") if has_cpa else None,
            status="available" if has_cpa else "no_data",
            formula=METRIC_DEFINITIONS["ad_spend"]["formula"],
            source="cpa.PerformanceRecord", unit="currency", currency="BRL",
            explanation="Gasto informado no CPA. Não é combinado automaticamente com despesas do ROI Manager.",
        ),
        "investment": metric_result(
            "investment", "Investimento registrado", roi_data["investment"] if roi_data["expense_count"] else None,
            status="available" if roi_data["expense_count"] else "no_data",
            formula=METRIC_DEFINITIONS["investment"]["formula"],
            source="financeiro.Expense", unit="currency", currency="BRL",
            explanation="Soma apenas despesas lançadas no ROI Manager; gasto de anúncio do CPA não é somado automaticamente.",
            limitation="Sem despesas registradas, ausência de lançamento não é interpretada como investimento comprovadamente zero.",
        ),
        "ctr": metric_result(
            "ctr", "CTR", percentage(clicks, impressions) if impressions is not None and record_count and impressions_records == record_count else None,
            status=_ratio_status(
                source_count=record_count,
                denominator=impressions,
                value=percentage(clicks, impressions) if impressions is not None else None,
                source_complete=bool(record_count and impressions_records == record_count),
            ),
            formula="cliques / impressões × 100", source="cpa.PerformanceRecord",
            unit="percent", explanation="Cliques divididos por impressões.",
            limitation="Exige impressões preenchidas em todos os registros do período; não trata ausência como zero.",
        ),
        "click_to_conversion_rate": metric_result(
            "click_to_conversion_rate", "Conversões por clique", percentage(conversions, clicks),
            status=_ratio_status(source_count=record_count, denominator=clicks, value=percentage(conversions, clicks)),
            formula="conversões registradas / cliques × 100", source="cpa.PerformanceRecord",
            unit="percent", explanation="Indicador auxiliar do CPA; não substitui a taxa de conversão por visitante exigida na especificação.",
        ),
        "roi": metric_result(
            "roi", "ROI (ROI Manager; escopo restrito)", roi_data["roi"],
            status=(
                "no_data" if not roi_has_any_rows else
                "insufficient_data" if not roi_has_complete_inputs else
                "available" if roi_data["roi"] is not None else "undefined"
            ),
            formula="lucro operacional do ROI Manager / investimento × 100",
            source="financeiro.Commission aprovada e financeiro.Expense",
            unit="percent", explanation="Mantém a regra já usada no ROI Manager: comissões aprovadas menos despesas, dividido pelo investimento.",
            limitation="Não é ROI consolidado de todos os módulos. A composição global do lucro líquido depende da DEC-02.",
        ),
        "net_profit_roi": metric_result(
            "net_profit_roi", "Resultado operacional (ROI Manager)", roi_data["profit"] if roi_has_complete_inputs else None,
            status=("no_data" if not roi_has_any_rows else "available" if roi_has_complete_inputs else "insufficient_data"), formula="comissões aprovadas − despesas registradas",
            source="financeiro.Commission aprovada e financeiro.Expense", unit="currency", currency="BRL",
            explanation="Resultado restrito aos registros do ROI Manager; comissões pendentes não entram.",
            limitation="Exige ao menos um lançamento de comissão aprovada e uma despesa no recorte. Não representa lucro líquido consolidado da Scallora; DEC-02 ainda exige aprovação do produto/financeiro.",
        ),
        "ltv": metric_result(
            "ltv", "LTV médio atribuído", ltv_data["average_ltv"] if ltv_data["acquisition_count"] and ltv_data["attributed_count"] else None,
            status=("no_data" if not ltv_data["acquisition_count"] else "available" if ltv_data["attributed_count"] else "insufficient_data"),
            formula="comissões aprovadas atribuídas / aquisições cadastradas",
            source="ltv.Acquisition e ltv.Commission", unit="currency", currency="BRL",
            explanation="Mantém a fórmula do módulo LTV e considera somente comissões aprovadas atribuídas no numerador.",
            limitation="Aquisições sem comissão aprovada atribuída não são convertidas em LTV zero; o resultado fica insuficiente até haver dado de comissão.",
        ),
        "refund_rate": unavailable_metric(
            "refund_rate", "Taxa de reembolso",
            formula="não definida na planilha de requisitos", source="status das comissões",
            limitation="A planilha pede a métrica, mas não determina taxa por quantidade ou por valor; não escolher uma fórmula sem DEC-02.",
        ),
    }
    gross_revenue, average_ticket, sales_count = _sales_metrics(
        user, start=roi_start, end=roi_end, marketplace=roi_marketplace_id,
        campaign=roi_campaign_id, product=roi_product_id, niche=roi_niche,
    )
    metrics["gross_revenue"] = gross_revenue
    metrics["average_ticket"] = average_ticket
    metrics["sales_count"] = sales_count

    active_links = Afiliado.objects.filter(
        produto__owner=user, status="OK", link_afiliado__isnull=False
    ).exclude(link_afiliado="").count()
    metrics["active_affiliate_links"] = metric_result(
        "active_affiliate_links", "Links afiliados ativos", active_links,
        status="available", formula="contagem de Afiliado.status=OK com URL não vazia",
        source="core.Afiliado + core.Produto", unit="count",
        explanation="Contagem do catálogo local; não prova cliques ou vendas.",
    )

    return {
        "domains": {"cpa": cpa_data, "roi": roi_data, "ltv": ltv_data},
        "metrics": metrics,
        "definitions": METRIC_DEFINITIONS,
        "scopes": {
            "cpa": {"start": cpa_data["start_date"], "end": cpa_data["end_date"], "platform_id": ad_platform_id, "channel_id": ad_channel_id},
            "roi": {"start": roi_start, "end": roi_end, "marketplace_id": roi_marketplace_id, "campaign_id": roi_campaign_id, "product_id": roi_product_id, "niche": roi_niche, "default_period": "histórico completo"},
            "ltv": {"default_period": "histórico completo", "marketplace_id": ltv_marketplace_id, "product_id": ltv_product_id, "campaign_id": ltv_campaign_id, "channel_id": ltv_channel_id, "niche": ltv_niche},
        },
    }
