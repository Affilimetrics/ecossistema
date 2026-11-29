"""Fórmulas comuns e estados de disponibilidade das métricas Scallora.

Este módulo é deliberadamente independente de modelos Django. As integrações
por domínio fornecem os valores observados; este módulo calcula somente
fórmulas cujos numeradores e denominadores foram informados explicitamente.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MONEY_QUANTUM = Decimal("0.01")
PERCENT_QUANTUM = Decimal("0.01")
ZERO = Decimal("0")


def as_decimal(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"Valor numérico inválido: {value!r}")


def quantize_decimal(value, *, places=2):
    """Padroniza casas decimais usando ROUND_HALF_UP."""
    value = as_decimal(value)
    if value is None:
        return None
    quantum = Decimal("1").scaleb(-int(places))
    return value.quantize(quantum, rounding=ROUND_HALF_UP)


def safe_ratio(numerator, denominator, *, multiplier=Decimal("1"), places=2):
    """Calcula uma razão arredondada; retorna None para dados ausentes/zero."""
    numerator = as_decimal(numerator)
    denominator = as_decimal(denominator)
    if numerator is None or denominator is None or denominator == ZERO:
        return None
    return quantize_decimal((numerator * as_decimal(multiplier)) / denominator, places=places)


def percentage(numerator, denominator):
    return safe_ratio(numerator, denominator, multiplier=Decimal("100"), places=2)


def roi_percentage(net_profit, investment):
    """ROI = lucro líquido / investimento × 100, sem inferir componentes."""
    return percentage(net_profit, investment)


def metric_result(
    key,
    label,
    value=None,
    *,
    status="available",
    formula="",
    source="",
    unit="number",
    currency=None,
    explanation="",
    limitation="",
):
    if status == "available" and value is None:
        status = "insufficient_data"
    return {
        "key": key,
        "label": label,
        "value": value,
        "status": status,
        "formula": formula,
        "source": source,
        "unit": unit,
        "currency": currency,
        "explanation": explanation,
        "limitation": limitation,
    }


def unavailable_metric(key, label, *, formula="", source="", limitation=""):
    return metric_result(
        key,
        label,
        None,
        status="insufficient_data",
        formula=formula,
        source=source,
        limitation=limitation,
    )


METRIC_DEFINITIONS = {
    "checkout_rate": {
        "label": "Taxa de checkout",
        "formula": "checkouts / cliques × 100",
        "unit": "percent",
        "source": "eventos de checkout e cliques com identidade compatível",
    },
    "visitor_conversion_rate": {
        "label": "Taxa de conversão por visitante",
        "formula": "conversões / visitantes × 100",
        "unit": "percent",
        "source": "eventos individuais de visitante e conversão",
    },
    "roi": {
        "label": "ROI",
        "formula": "lucro líquido / investimento × 100",
        "unit": "percent",
        "source": "financeiro.Commission aprovada e financeiro.Expense",
    },
    "cpc": {
        "label": "CPC",
        "formula": "gasto / cliques",
        "unit": "currency",
        "source": "cpa.PerformanceRecord",
    },
    "cpa": {
        "label": "CPA",
        "formula": "gasto / conversões registradas",
        "unit": "currency",
        "source": "cpa.PerformanceRecord",
    },
    "ctr": {
        "label": "CTR",
        "formula": "cliques / impressões × 100",
        "unit": "percent",
        "source": "cpa.PerformanceRecord",
    },
    "ltv": {
        "label": "LTV médio atribuído",
        "formula": "comissões aprovadas atribuídas / aquisições",
        "unit": "currency",
        "source": "ltv.Acquisition e ltv.Commission",
    },
    "total_clicks": {
        "label": "Cliques totais",
        "formula": "soma dos cliques registrados",
        "unit": "count",
        "source": "cpa.PerformanceRecord",
    },
    "total_conversions": {
        "label": "Conversões registradas",
        "formula": "soma das conversões registradas",
        "unit": "count",
        "source": "cpa.PerformanceRecord",
    },
    "ad_spend": {
        "label": "Gasto de anúncios",
        "formula": "soma do gasto de anúncios registrado",
        "unit": "currency",
        "source": "cpa.PerformanceRecord",
    },
    "investment": {
        "label": "Investimento registrado",
        "formula": "soma das despesas registradas no ROI Manager",
        "unit": "currency",
        "source": "financeiro.Expense",
    },
    "click_to_conversion_rate": {
        "label": "Conversões por clique",
        "formula": "conversões registradas / cliques × 100",
        "unit": "percent",
        "source": "cpa.PerformanceRecord (indicador auxiliar; não é conversão por visitante)",
    },
    "net_profit_roi": {
        "label": "Resultado líquido operacional (ROI Manager)",
        "formula": "comissões aprovadas − despesas registradas",
        "unit": "currency",
        "source": "financeiro.Commission aprovada e financeiro.Expense",
    },
    "sales_count": {
        "label": "Vendas identificadas",
        "formula": "contagem de pedidos ou transações com chave homogênea",
        "unit": "count",
        "source": "financeiro.Commission.order_id ou transaction_id",
    },
    "active_affiliate_links": {
        "label": "Links afiliados ativos",
        "formula": "count(Afiliado.status=OK e URL não vazia)",
        "unit": "count",
        "source": "core.Afiliado + core.Produto",
    },
    "gross_revenue": {
        "label": "Faturamento bruto informado",
        "formula": "soma de sale_value em comissões aprovadas identificadas",
        "unit": "currency",
        "source": "financeiro.Commission.sale_value",
    },
    "average_ticket": {
        "label": "Ticket médio informado",
        "formula": "faturamento bruto informado / vendas identificadas",
        "unit": "currency",
        "source": "financeiro.Commission.sale_value + order_id/transaction_id",
    },
    "refund_rate": {
        "label": "Taxa de reembolso",
        "formula": "não definida na fonte de requisitos",
        "unit": "percent",
        "source": "status de comissões, sem fórmula aprovada",
    },
}
