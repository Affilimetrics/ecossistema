# Modelo canônico de dados e proveniência — Scallora

**Issue:** 04 — Modelo canônico de dados e rastreabilidade de origem  
**Commit previsto:** `refactor(data): estabelecer modelo canônico e proveniência`  
**Migration adicionada:** `core/migrations/0013_data_provenance_and_relationships.py`  
**Situação desta entrega:** implementação e testes adicionados; validação Django/migration pendente neste ambiente.

## 1. Objetivo e limite do modelo canônico

O modelo canônico desta etapa é uma **camada transversal de identidade, proveniência e vínculos verificáveis**. Ele não substitui os modelos de negócio dos aplicativos `core`, `ads_manager`, `cpa`, `ltv` e `financeiro`, não muda o dono funcional dos registros e não consolida domínios financeiros diferentes em uma tabela genérica.

Cada aplicativo continua responsável por suas entidades e regras. A camada central permite responder, de forma consistente: de qual fonte veio o registro, qual identificador foi recebido, a qual conta pertence, quando foi visto/importado, que evidência sustenta uma relação e qual o estado de qualidade conhecido.

A migration é aditiva. Não cria vendas, visitantes, cliques ou conversões individuais inexistentes, não altera os valores históricos e não faz backfill por semelhança de nome, valor, data ou URL.

## 2. Inventário verificado dos modelos atuais

| Domínio | Modelo existente | O que representa hoje | Limite observado |
|---|---|---|---|
| Catálogo | `core.Produto` | Produto coletado, marketplace, URL, categoria, preços e campos de comissão | `vendas_count` é um contador agregado; não identifica vendas individuais |
| Afiliação | `core.Afiliado` | Link afiliado/status associado ao produto por `OneToOneField` | É o estado atual do link por produto; não é um histórico de cliques |
| Tráfego pago | `ads_manager.ConnectedAccount`, `AdAccount`, `Campaign` | Conexão com provedor, conta de anúncio e campanhas sincronizadas | A integração operacional atual é Meta Ads; as opções de provedor em `choices` não significam conectores ativos |
| CPA | `cpa.Campaign`, `cpa.PerformanceRecord` | Campanha e desempenho por data: gasto, cliques, conversões e impressões opcionais | `PerformanceRecord` é agregado diário, não evento de clique, visitante ou conversão individual |
| LTV | `ltv.Acquisition`, `ltv.Commission` | Aquisições e comissões do domínio LTV; a comissão pode ter FK opcional para aquisição | `Acquisition` não é um visitante anônimo ou evento universal de conversão |
| ROI | `financeiro.Expense`, `financeiro.Commission`, `financeiro.ImportedFile` | Despesas/investimentos, comissões e controle de arquivo importado por SHA-256 | `Commission.sale_value` é um campo da comissão; não é um modelo autônomo de venda |

### 2.1 Entidades que não existem como eventos individuais

Na versão auditada não foram encontrados modelos canônicos próprios para `Click`, `Visitor`, `Conversion` ou `Sale` que representem cada evento individual em todos os módulos. Portanto:

- Cliques e conversões do CPA permanecem contagens agregadas no `PerformanceRecord`, por campanha e data.
- `Produto.vendas_count` permanece contador agregado, sem `sale_id` ou detalhe transacional por venda.
- `ltv.Acquisition` e `ltv.Commission` são objetos do domínio LTV; não devem ser renomeados para visitante/venda sem evidência semântica.
- `financeiro.Commission.sale_value` não autoriza criar uma venda separada nem somar o valor de venda à comissão.
- A camada `DataRelationship` já reserva tipos para relações futuras (clique, visitante, conversão e venda), mas nenhum evento será criado enquanto a origem não fornecer registros e chaves suficientes.

## 3. Domínios que continuam separados

Existem modelos de comissão em domínios diferentes:

- `financeiro.Commission`: comissão utilizada pelo ROI Manager, com marketplace, pedido/transação, valor e possível `sale_value`.
- `ltv.Commission`: comissão utilizada pelo LTV Manager, com status, origem, valor e FK opcional para `ltv.Acquisition`.

Eles não são a mesma entidade física e não são unidos nesta issue. Da mesma forma, desempenho CPA, vendas/contadores do catálogo, aquisições LTV, comissões ROI e comissões LTV não podem ser somados como eventos independentes sem uma regra de atribuição aprovada.

Uma relação entre domínios só deve ser criada quando houver identificador externo idêntico, tracking code comprovado, chave estrangeira persistida ou atribuição manual documentada com evidência. Nome de campanha, valor, produto textual e proximidade de datas não constituem prova.

## 4. Estrutura transversal adicionada

### 4.1 `core.DataProvenance`

Um registro associa um objeto de negócio a uma fonte específica. Os campos principais são:

| Campo | Finalidade |
|---|---|
| `user` | Dono da proveniência; consultas e unicidade são delimitadas por usuário |
| `source_system` | Código estável do importador/conector (ex.: `meta_ads_api`, `cpa_file_import`) |
| `platform` | Plataforma identificável (ex.: `meta`, `magalu`), quando conhecida |
| `entity_type` | Tipo do objeto recebido na origem |
| `content_type` + `object_id` | Referência genérica ao registro pertencente ao app de negócio |
| `external_id` | ID exato entregue pela fonte, quando houver |
| `deduplication_key` | SHA-256 calculado de componentes estáveis explicitamente fornecidos pelo importador |
| `import_batch_reference` | Identificador do lote/arquivo/sessão, quando conhecido |
| `source_reference` | Referência auditável, por exemplo lote/linha ou URL de origem |
| `payload_sha256` | Hash do conteúdo serializado recebido; não armazena o payload bruto nem é identidade de negócio |
| `quality_status` | `imported`, `confirmed`, `pending`, `invalid` ou `duplicate` |
| `quality_note`, `duplicate_of` | Justificativa e referência ao registro canônico quando marcado como duplicado |
| `first_seen_at`, `last_seen_at` | Primeira e última observação desta identidade |

Restrições únicas são aplicadas por usuário, fonte, plataforma, tipo de entidade e `external_id` não vazio; outra restrição equivalente vale para `deduplication_key` não vazia. Isso permite que o mesmo ID exista em plataformas/fontes diferentes sem colisão global indevida.

**Não há chave inventada quando não existe identidade estável.** Nesses casos o campo fica vazio e a camada não afirma deduplicação. `payload_sha256` serve para integridade/comparação do payload recebido, não para encontrar ou unir registros.

### 4.2 `core.DataRelationship`

Registra um vínculo dirigido entre dois objetos existentes e do mesmo usuário. Os endpoints são referências genéricas (`ContentType` + `object_id`) para que os aplicativos mantenham seus modelos de negócio.

Tipos previstos incluem `product_link`, `product_click`, `click_visitor`, `click_conversion`, `visitor_conversion`, `conversion_sale`, `sale_commission`, `product_sale`, `product_commission`, `acquisition_commission`, `campaign_performance`, `account_campaign`, `campaign_conversion`, `campaign_commission` e `other`.

Cada vínculo exige `relationship_type`, `match_method` e `evidence_reference`. Os métodos permitidos são identificador externo exato, tracking code exato, ID de campanha comprovado, FK interna persistida e atribuição manual documentada. Há restrição contra autorrelacionamento, endpoint inexistente, relação entre contas diferentes e duplicação do mesmo vínculo.

## 5. Serviços compartilhados

O serviço `core/data_provenance.py` disponibiliza:

- `resolve_record_owner_id(record)`: resolve o usuário por campos diretos ou relações internas explícitas já existentes; não procura proprietário por valores de negócio.
- `build_deduplication_key(**identity_parts)`: gera SHA-256 determinístico somente dos identificadores estáveis informados pelo adaptador.
- `payload_sha256(payload)`: calcula hash do payload serializado sem persistir o conteúdo bruto.
- `record_provenance(...)`: cria/atualiza a proveniência de um registro do mesmo usuário; impede que uma identidade previamente atribuída seja movida para outro objeto.
- `find_provenance_target(...)`: localiza um objeto somente por external ID ou chave de deduplicação exata.
- `mark_provenance_duplicate(...)`: marca uma proveniência como duplicada e aponta para o registro canônico da mesma conta.
- `create_data_relationship(...)`: cria relação idempotente e exige evidência; não substitui evidência diferente silenciosamente.
- `provenance_queryset(...)` e `relationship_queryset(...)`: consultas obrigatoriamente escopadas ao usuário.
- `data_quality_summary(user)`: agrega estados e origens apenas da conta solicitante.

Conflitos de identidade levantam `DataIdentityConflict`; tentativas de cruzar usuários levantam `DataOwnershipError`. O adaptador deve tratar esses conflitos como erros de integridade, não contorná-los criando associação alternativa.

## 6. Integrações de proveniência desta entrega

| Fluxo | Fonte gravada | Identidade/critério | Relação registrada |
|---|---|---|---|
| Coleta geral Magalu (`magalu_bot/persistencia/django_db.py`) | Produto e link afiliado capturado | URL de produto; ID interno do produto para o registro Afiliado | `Produto → Afiliado` por `Afiliado.produto_id` |
| Ingestão desktop (`core/desktop_api.py`) | Produto e link afiliado informado pelo desktop | URL do produto; ID interno do produto para o Afiliado | `Produto → Afiliado` por FK |
| Sincronização Meta (`ads_manager/services/campaign_sync.py`) | AdAccount e Campaign | IDs externos de conta e campanha fornecidos pela API Meta | `AdAccount → Campaign` por FK |
| Importação CPA (`cpa/views.py`) | `PerformanceRecord` agregado | ID externo da linha quando fornecido; lote e número da linha como referência | `Campaign → PerformanceRecord` por FK |
| Importação LTV (`ltv/services/importer.py`) | `ltv.Commission` | `external_id` somente quando recebido pela planilha/importação | `Acquisition → Commission` apenas quando a FK foi resolvida pela referência externa exata de aquisição |
| Importação automática ROI (`financeiro/services/automacao.py`) | `Expense` e `financeiro.Commission` | Arquivo SHA-256 + linha; ou ID de pedido/transação quando existe | Sem ligação cruzada inferida |
| Importação manual de investimentos ROI (`financeiro/views.py`) | `Expense` | Arquivo SHA-256 + linha confirmada | Sem ligação cruzada inferida |

A integração CPA não converte o agregado diário em eventos individuais. Quando a linha CPA não fornece ID externo, esta camada não cria uma chave artificial; a deduplicação da própria linha importada não pode ser garantida por proveniência. A importação LTV também só deduplica com o `external_id` recebido; quando ele está ausente, não é inventada identidade. A integração LTV não associa aquisição por nome, data ou valor: somente usa a referência externa exata que resultou na FK `Commission.acquisition_id`. A importação de despesas preserva duas linhas iguais do mesmo arquivo como registros distintos, porque a identidade é arquivo + número da linha e não a combinação de descrição/valor/data.

## 7. Escopo por usuário e integridade

- `DataProvenance.user` e `DataRelationship.user` são obrigatórios.
- Os serviços verificam que os objetos relacionados pertencem ao mesmo usuário informado.
- Queries compartilhadas recebem o usuário como argumento e não devolvem registros de outra conta.
- IDs externos e chaves são únicos somente dentro do escopo da fonte/plataforma/entidade/usuário.
- O registro relacionado continua armazenado na tabela do módulo proprietário; proveniência não concede permissão de acesso ao objeto.
- O Admin apresenta as duas estruturas em modo somente leitura para auditoria, sem edição manual arbitrária de vínculos.

## 8. Política de correção e retenção

1. Reimportações com identidade estável atualizam `last_seen_at`, referências do lote e hash do payload no mesmo registro de proveniência; não criam uma segunda identidade.
2. Uma identidade existente não pode ser movida para outro registro. Divergência gera `DataIdentityConflict` e exige análise/correção explícita.
3. Estados `confirmed`, `invalid` e `duplicate` não são revertidos automaticamente por sincronização posterior.
4. Para marcar duplicidade, a proveniência duplicada deve apontar para uma proveniência canônica da mesma conta; o registro canônico não pode ser marcado como duplicado.
5. A camada não guarda payload bruto. O registro de negócio continua sendo a fonte para os dados operacionais; payload hash/reference são metadados de rastreabilidade.
6. Não há backfill automático dos registros históricos anteriores à migration `0013`: apenas novos registros e registros tocados por fluxos integrados recebem proveniência quando há contexto suficiente.
7. Metadados acompanham o ciclo de vida do objeto de negócio. O sinal `post_delete` remove proveniência/vínculos genéricos do objeto apagado para evitar referências órfãs; isso não executa exclusão adicional do negócio.
8. A remoção de uma conexão/conta que cause cascata sobre snapshots de campanha também remove os metadados desses snapshots. Se o produto exigir arquivo imutável de auditoria no futuro, será necessária política própria de retenção e arquivamento, fora do escopo desta issue.
9. Não corrija registros importados alterando sua identidade silenciosamente. Corrija o negócio pela rotina autorizada do módulo de origem e revise explicitamente a proveniência/evidência correspondente.

## 9. Migration e implantação

A migration `core/0013_data_provenance_and_relationships.py` cria somente `DataProvenance`, `DataRelationship`, índices e restrições. Não altera tabelas financeiras existentes, não reescreve IDs, não apaga linhas e não cria vínculos históricos. A instalação registra `CoreConfig` em `INSTALLED_APPS` para importar o signal de limpeza.

Antes de aplicar em um ambiente real:

```bash
# Backup do banco e do .env antes de atualizar
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python manage.py migrate
run_tests.cmd core.test_data_provenance
run_tests.cmd cpa.tests.test_importer
run_tests.cmd ltv.tests.test_importer
run_tests.cmd ads_manager.tests
run_tests.cmd financeiro.tests.test_provenance
run_tests.cmd all
```

A migration e os testes Django não foram executados no ambiente desta entrega porque Django não está instalado nele. Não considerar a issue validada até executar os comandos acima em ambiente com as dependências do projeto.

## 10. Relação com as próximas issues

- **Issue 05:** pode aproveitar proveniência, identidade externa e lotes para conexões/sincronizações históricas; ainda precisa centralizar conexões e retomar importações.
- **Issue 06:** deve definir fórmulas e semântica financeira usando dados suficientes e regras aprovadas; esta issue não implementa consolidação de métricas.
- **Issue 07 em diante:** dashboards, relatórios e recomendações não devem presumir eventos ou vínculos que as fontes atuais não fornecem.

---

## Apêndice — Nomes internos preservados

O pacote do projeto passa a se chamar `Scallora/` e a marca visível passa a ser **Scallora**. O pacote Python/Django `aflmain` foi preservado como identificador técnico de importação utilizado por `manage.py`, WSGI, ASGI, gunicorn e configurações. Ele não é uma referência à marca antiga; renomeá-lo nesta entrega exigiria alterar em conjunto esses entrypoints, deploy e referências históricas, sem ser necessário para a renomeação de marca.
