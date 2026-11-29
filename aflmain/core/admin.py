from django.contrib import admin
from .models import Produto, Afiliado, Execucao, Mensagem, Oferta, ConfiguracaoCanal, LogExecucao, ConfiguracaoAutomacao, TemplateOferta, AlertaSistema, ProdutoQuente

for model in (Produto, Afiliado, Execucao, Mensagem, Oferta, ConfiguracaoCanal, LogExecucao, ConfiguracaoAutomacao, TemplateOferta, AlertaSistema, ProdutoQuente):
    admin.site.register(model)

from .models import HistoricoPreco, OnboardingTutorial
admin.site.register(HistoricoPreco)


@admin.register(OnboardingTutorial)
class OnboardingTutorialAdmin(admin.ModelAdmin):
    list_display = ("experience_level", "title", "is_active", "updated_at")
    list_filter = ("experience_level", "is_active")
    search_fields = ("title", "video_url")
    fields = ("experience_level", "title", "video_url", "is_active")

from .models import AccountSecuritySettings, TrustedDevice, LoginThrottle, AccountRecoveryToken, SecurityEvent
for model in (AccountSecuritySettings, TrustedDevice, LoginThrottle, AccountRecoveryToken, SecurityEvent):
    admin.site.register(model)
