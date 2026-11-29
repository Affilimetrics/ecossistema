# Scallora

O projeto Django principal está em [`aflmain/`](aflmain/).

- Instalação, uso, dependências e histórico: [`aflmain/README.md`](aflmain/README.md)
- Arquitetura geral e reconstrução: [`aflmain/docs/BIBLIA_RECONSTRUCAO.md`](aflmain/docs/BIBLIA_RECONSTRUCAO.md)
- Mapa de integração e operação dos quatro módulos avançados: [`aflmain/docs/INTEGRACAO_FERRAMENTAS_AVANCADAS.md`](aflmain/docs/INTEGRACAO_FERRAMENTAS_AVANCADAS.md)
- Implementação do desktop: [`aflmain/docs/IMPLEMENTACAO_DESKTOP.md`](aflmain/docs/IMPLEMENTACAO_DESKTOP.md)
- Modelo canônico e proveniência: [`aflmain/docs/MODELO_CANONICO_DADOS.md`](aflmain/docs/MODELO_CANONICO_DADOS.md)
- Renomeação e compatibilidade Scallora: [`aflmain/docs/RENOMEACAO_SCALLORA.md`](aflmain/docs/RENOMEACAO_SCALLORA.md)
- Segurança/TOTP e reconstrução: seção 20 de [`aflmain/docs/BIBLIA_RECONSTRUCAO.md`](aflmain/docs/BIBLIA_RECONSTRUCAO.md) e [`aflmain/docs/TESTES.md`](aflmain/docs/TESTES.md)
- Metas e onboarding: seção 21 de [`aflmain/docs/BIBLIA_RECONSTRUCAO.md`](aflmain/docs/BIBLIA_RECONSTRUCAO.md), com tutorial configurável no Django Admin.

A área **Avançado** da sidebar contém ferramentas acessíveis separadamente, todas integradas à mesma aplicação Django, sessão, banco e dependências:

- **Tráfego Pago / TPB:** `/trafego-pago/` — integração Meta Ads.
- **LTV Manager:** `/ltv/dashboard/` — aquisições, comissões, coortes e análise de LTV.
- **CPA Manager:** `/cpa/` — campanhas, gastos, cliques, conversões e indicadores de CPA/CPC.
- **ROI Manager:** `/roi/` — investimentos, comissões, despesas e retorno sobre investimento.

A Home apresenta resumos dos quatro módulos por meio dos mesmos serviços de métricas utilizados nas respectivas dashboards. Os domínios financeiros e de tráfego continuam separados: não há atribuição automática entre conversões, aquisições, despesas e comissões.

Após atualizar, faça backup do banco e do `.env`, instale as dependências com `python -m pip install -r requirements.txt` e execute, na pasta `aflmain/`, `python manage.py migrate`, `python manage.py check` e `python manage.py makemigrations --check --dry-run`. Para executar **todos os módulos de teste catalogados**, inclusive Magalu e Desktop, use `run_tests.cmd all`; para uma suíte isolada, passe o rótulo ao mesmo script. Consulte o comando completo e as opções em [`aflmain/docs/TESTES.md`](aflmain/docs/TESTES.md); `python manage.py test` sem rótulos cobre apenas a descoberta padrão dos apps instalados. O cadastro, perfil e testes isolados estão descritos no mesmo documento.

A Issue 01 acrescenta o gerenciamento de conta em `/perfil/`. A Issue 02 acrescenta TOTP, dispositivos confiáveis e bloqueio persistente em `/perfil/seguranca/`; configure `TOTP_ENCRYPTION_KEY` e SMTP conforme `aflmain/.env.example` antes de habilitar recuperação em produção. A Issue 03 acrescenta o fluxo `/onboarding/` para metas, preferências e experiência no mercado de afiliados; os vídeos são configurados por usuário staff em **Admin → Tutoriais de onboarding**. O commit correspondente é `feat(profile): adicionar metas, preferências e onboarding`. Em desenvolvimento, usuário staff pode abrir `/desenvolvimento/testes/` para executar suítes isoladas em SQLite temporário; a página exige `DEBUG=True` e não é habilitada em produção.

A Issue 04 adiciona identidade e proveniência transversal sem unificar os modelos CPA, ROI, LTV ou inventar eventos ausentes. Consulte [`aflmain/docs/MODELO_CANONICO_DADOS.md`](aflmain/docs/MODELO_CANONICO_DADOS.md), a seção 22 da Bíblia e a matriz da Issue 04 no roadmap. A marca atual do projeto é **Scallora**; ações de compatibilidade da renomeação estão em [`aflmain/docs/RENOMEACAO_SCALLORA.md`](aflmain/docs/RENOMEACAO_SCALLORA.md).
