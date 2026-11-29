from django.urls import path
from . import views

app_name = "integrations"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("amazon/conectar/", views.save_amazon_connection, name="amazon_connect"),
    path("oauth/<str:provider>/iniciar/", views.oauth_start, name="oauth_start"),
    path("oauth/<str:provider>/callback/", views.oauth_callback, name="oauth_callback"),
    path("<str:provider>/validar/", views.validate_marketplace_connection, name="validate"),
    path("<str:provider>/desconectar/", views.disconnect_marketplace, name="disconnect"),
    path("magalu/sincronizar-pedidos/", views.sync_magalu_orders, name="magalu_sync"),
    path("historico/previa/", views.historical_import_preview, name="history_preview"),
    path("historico/<int:run_id>/confirmar/", views.historical_import_confirm, name="history_confirm"),
    path("produtos/<int:product_id>/gerar-link-amazon/", views.generate_amazon_affiliate_link, name="generate_amazon_link"),
]
