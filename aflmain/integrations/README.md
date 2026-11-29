# Central de Integrações — Issue 05

**Commit previsto:** `feat(integrations): centralizar conexões e sincronizações`  
**App Django:** `integrations`  
**Rota:** `/integracoes/`  
**Migration inicial:** `integrations.0001_initial` (depende de `core.0013`)  
**Tutoriais iniciais:** `integrations.0002_integration_tutorials`

## Objetivo

Centralizar o ciclo de vida das conexões, tutoriais por marketplace, importação histórica padronizada, registros externos e histórico das execuções. A interface exibe as capacidades por provedor sem inferir que uma API de seller seja uma API de afiliado.

## Capacidades nesta entrega

| Provedor | Conexão implementada | Operação de API implementada | Link de afiliado | Histórico |
|---|---|---|---|---|
| Amazon Associates / Creators API | Login with Amazon (LwA), token para `creatorsapi::default` | `GetItems` por ASIN | Usa `detailPageURL` retornada e valida host HTTPS e Partner Tag | Não há importação de comissões históricas por `GetItems`; usar arquivo Scallora |
| Magalu | OAuth ID Magalu | Leitura paginada de pedidos seller | Não implementado/validado | Pedidos seller são snapshots separados de comissões; comissões via arquivo Scallora |
| Mercado Livre | OAuth Authorization Code, refresh token e `/users/me` | Identidade da conta | Geração manual no Portal de Afiliados; API automática não implementada | Arquivo Scallora; layout nativo não homologado |
| Shopee | Sem conexão API | Sem conector técnico nesta entrega | Geração manual no Portal/App de Afiliados | Arquivo Scallora; layout nativo não homologado |

**Estado de teste externo:** chamadas reais de cada provedor **NÃO TESTADAS, EXIGEM API** e credenciais autorizadas do usuário. Os testes automatizados usam respostas simuladas e verificam contratos locais; eles não comprovam acesso na conta real, permissão, elegibilidade de afiliado, aprovação de programa ou estabilidade do endpoint.

## Configuração

Configure no `.env`/ambiente e nunca versione valores reais:

- `CREDENTIAL_ENCRYPTION_KEY`: chave própria, durável e estável usada para cifrar tokens e credenciais por usuário.
- `MERCADOLIVRE_CLIENT_ID`, `MERCADOLIVRE_CLIENT_SECRET`, `MERCADOLIVRE_REDIRECT_URI`.
- `MAGALU_CLIENT_ID`, `MAGALU_CLIENT_SECRET`, `MAGALU_REDIRECT_URI`, `MAGALU_SCOPES`.
- Amazon Credential ID, Credential Secret, Partner Tag e marketplace são informados na Central e armazenados criptografados.

Não troque `CREDENTIAL_ENCRYPTION_KEY` após persistir credenciais sem plano de recriptografia. A remoção local de uma conexão não revoga necessariamente autorização no provedor; use também o painel oficial quando a plataforma oferecer revogação.

## Fluxo de importação histórica

1. Baixe `integrations/static/integrations/modelo_importacao_historica.csv`.
2. Normalize o arquivo da plataforma para as colunas do modelo, incluindo `external_id`, `amount`, `sale_date`, `status`, `marketplace` e `currency`.
3. Envie CSV ou XLSX, até 10 MB e 2.000 linhas, e examine a prévia.
4. Cada linha precisa de um identificador externo estável e único no arquivo. A moeda precisa ser `BRL`, pois `ltv.Commission` não guarda moeda nesta versão.
5. Confirme a gravação somente quando a prévia estiver sem erros.

O hash do arquivo e o provedor geram uma chave idempotente. Reenviar exatamente o mesmo arquivo retorna a execução já registrada. A importação alimenta o domínio LTV de comissões, não o ROI Manager; não inventa evento individual nem faz vínculo por similaridade de nome/data/valor.

## Modelos

- `MarketplaceConnection`: uma conexão por usuário/provedor; tokens e payload de credenciais são `EncryptedTextField`.
- `IntegrationSyncRun`: operação, estado, duração, contadores, erro sanitizado, resumo e checkpoint.
- `MarketplaceRecord`: snapshot mínimo de objeto externo com ID estável e restrição única por conexão/tipo/ID.
- `AffiliateLinkAction`: estados explícitos de descoberta, elegibilidade, solicitação, geração, validação, rejeição ou ação manual.
- `IntegrationTutorial`: instruções editáveis no Django Admin.

## Segurança e limites

- Views autenticadas e consultas de objetos limitadas a `request.user`.
- Tokens e credenciais são cifrados em repouso; segredos nunca devem ser incluídos em logs ou mensagens.
- HTTP tem timeout. Retentativas para falhas transitórias e `429`/`5xx` são automáticas somente para métodos seguros (`GET`/`HEAD`/`OPTIONS`) e para `GetItems`, explicitamente identificado como POST de leitura. POSTs OAuth/token não são repetidos automaticamente porque authorization codes e refresh tokens podem ser de uso único. `Retry-After` numérico é limitado a oito segundos.
- A sincronização Magalu mantém pedidos de seller separados de comissões de afiliado. Não alimenta `ltv.Commission`, ROI nem métricas consolidadas por inferência.
- Falhas de API não apagam os registros válidos já persistidos. Reexecuções são deduplicadas pelos IDs externos.
- Não há geração universal de link. URLs comuns nunca são marcadas como afiliadas.

## Validação e operação

No diretório `aflmain/`:

```bash
python manage.py migrate
python manage.py check
python manage.py test integrations
python -m unittest desktop_app.tests.test_ml_output -v
```

Nesta entrega, os testes Django foram adicionados, mas **não executados no ambiente de empacotamento**, que não tinha Django instalado. Os três testes unitários do parser desktop foram executados e passaram. `compileall` também passou, mas não substitui execução da suíte Django nem homologação com API real.

Consulte também:

- `../docs/ELICITACAO_REQUISITOS_FONTE_E_DIVERGENCIAS.md`
- `../docs/IMPEDIMENTOS_E_SOLUCOES_DE_INTEGRACAO.md`
- `../docs/ROADMAP_ISSUES_COMMITS.md`
- `../docs/MODELO_CANONICO_DADOS.md`
- `../docs/BIBLIA_RECONSTRUCAO.md`

## Notificações de falha — Issue 08

O método `IntegrationSyncRun.finish(status)` atualiza a execução persistida e, após commit, integra-se à Central de Notificações: status `failed` abre/agrupa um episódio de alerta por usuário/provedor/operação; status `success` resolve o episódio ativo. Estados `warning`, `preview` e `cancelled` não são falhas terminais para esse mecanismo. A falha do subsistema de notificação é registrada no log e não desfaz a execução de integração já persistida.

O alerta não substitui o histórico `IntegrationSyncRun`, não envia e-mail e não testa a disponibilidade de um provedor sem uma operação efetivamente executada. A notificação é filtrada pelo usuário e fica acessível em `/notificacoes/`. APIs reais permanecem **NÃO TESTADAS, EXIGEM API**.


## Uso no catálogo de produtos — Issue 11

A tela Produtos chama o fluxo de geração de link Amazon já implementado nesta Central. O botão só aparece para produto do marketplace Amazon cuja URL HTTP(S) pertença à loja brasileira `amazon.com.br` (ou subdomínio) e contenha ASIN nos caminhos `/dp/` ou `/gp/product/`. URLs de busca, encurtadores e domínios não reconhecidos exigem ação manual no portal oficial. A operação ainda exige conexão válida e resposta oficial da Creators API contendo a URL de detalhe elegível e Partner Tag. O sistema não constrói links por concatenação nem afirma afiliação antes da resposta da plataforma.

Para Mercado Livre, Magalu e Shopee, a Issue 11 não adiciona API nem automatiza portal por Selenium. A tela orienta geração manual onde a capacidade oficial não foi homologada. API Amazon real **NÃO TESTADA, EXIGE API/credenciais**; ver `docs/PRODUTOS_RF017_RF019.md` e `docs/IMPEDIMENTOS_E_SOLUCOES_DE_INTEGRACAO.md` seção 15.
