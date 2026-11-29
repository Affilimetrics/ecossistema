from decimal import Decimal
from django.db.models import Sum
from django.db.models.functions import Coalesce
from financeiro.models import Commission, Expense
from .roi import calculate_result, ZERO

def dashboard_metrics(user, start=None, end=None, marketplace=None, campaign=None, product=None, niche=None):
    commissions = Commission.objects.filter(user=user, status="approved")
    pending = Commission.objects.filter(user=user, status="pending")
    expenses = Expense.objects.filter(user=user)
    for qs_name, qs in (("commissions", commissions), ("pending", pending), ("expenses", expenses)):
        if start:
            qs = qs.filter(**({"commission_date__gte": start} if qs_name != "expenses" else {"date__gte": start}))
        if end:
            qs = qs.filter(**({"commission_date__lte": end} if qs_name != "expenses" else {"date__lte": end}))
        if marketplace:
            qs = qs.filter(marketplace_id=marketplace)
        if campaign:
            qs = qs.filter(campaign_id=campaign)
        if product:
            qs = qs.filter(product_id=product)
        if niche:
            qs = qs.filter(product__category=niche)
        if qs_name == "commissions": commissions = qs
        elif qs_name == "pending": pending = qs
        else: expenses = qs
    total = lambda qs, field: qs.aggregate(v=Coalesce(Sum(field), Decimal("0.00")))["v"]
    approved_total = total(commissions, "amount")
    pending_total = total(pending, "amount")
    expense_total = total(expenses, "amount")
    approved_count = commissions.count()
    pending_count = pending.count()
    expense_count = expenses.count()
    result = calculate_result(approved_total, pending_total, expense_total)

    # Ausência de lançamentos não equivale a lucro/investimento zero.
    # O cálculo do domínio permanece disponível para compatibilidade, mas
    # a interface recebe estados explícitos para não apresentar conclusões
    # com uma das entradas financeiras ausente.
    has_any_rows = bool(approved_count or pending_count or expense_count)
    has_complete_inputs = bool(approved_count and expense_count)
    profit_status = (
        "no_data" if not has_any_rows else
        "available" if has_complete_inputs else
        "insufficient_data"
    )
    roi_status = (
        "no_data" if not has_any_rows else
        "insufficient_data" if not has_complete_inputs else
        "available" if result.roi is not None else
        "undefined"
    )
    return {
        "result": result,
        "approved_count": approved_count,
        "pending_count": pending_count,
        "expense_count": expense_count,
        "approved": approved_total,
        "pending": pending_total,
        "investment": expense_total,
        "profit": result.profit,
        "roi": result.roi,
        "profit_status": profit_status,
        "roi_status": roi_status,
    }
