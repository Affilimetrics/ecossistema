# Auditoria complementar — correção do bootstrap e relacionamentos Marketplace

**Data:** 29/11/2026  
**Base:** `Scallora_Issue12_Correcao_Bootstrap_Qualidade.zip` (correção inicial) + segundo log de execução Windows recebido em 29/11/2026  
**Escopo:** erro observado na primeira execução Windows, integridade do código/migrations e revisão dos documentos vigentes.

## 1. Evidência original do usuário

O log de `INICIAR_SCALLORA.bat` mostrou sucesso nas etapas de criação da `.venv`, atualização do pip, instalação de `requirements.txt` e preparação do `.env`. A inicialização parou em `[5/7]`, durante `python manage.py check`, com:

- `integrations.MarketplaceRecord.user`: `fields.E304` e `fields.E305`;
- `ltv.Marketplace.user`: `fields.E304` e `fields.E305`.

Ambos os campos estavam tentando registrar o mesmo accessor/query name `User.marketplace_records`. Como o comando `check` falhou, `makemigrations --check`, `migrate --plan`, `migrate`, criação de superuser e `runserver` não foram executados naquela tentativa.

## 2. Causa raiz

`ltv.OwnedModel.user` declarava `related_name="%(class)s_records"`. Para `ltv.Marketplace`, o Django expandia o padrão para `marketplace_records`. Separadamente, `integrations.MarketplaceRecord.user` declara explicitamente `related_name="marketplace_records"`. O conflito existia no registro dos modelos Django, antes de tocar no banco de dados.

O projeto já tinha um precedente documentado em `cpa/migrations/0003_channel_user_related_name.py`, que isolou o accessor de `cpa.Channel` para não colidir com `financeiro.Channel`.

## 3. Correção aplicada

| Arquivo | Mudança |
|---|---|
| `ltv/models.py` | `ltv.Marketplace.user` usa `related_name="ltv_marketplace_records"`; a correção seguinte removeu `user` de `OwnedModel` e passou a declarar o FK explicitamente em todos os oito modelos concretos, preservando os nomes relacionados do histórico. |
| `ltv/migrations/0003_marketplace_user_related_name.py` | `AlterField` registra o novo accessor no estado de migrations. Não altera o nome/estrutura da coluna física, tabela ou valores já persistidos. |
| `ltv/tests/test_model_relationships.py` | Teste cria um marketplace LTV e um snapshot de integração para o mesmo usuário, confirma os gerenciadores reversos independentes e verifica os oito `related_name` contra os nomes das migrations. |
| `run_tests.cmd` | Adiciona o teste aos alvos `ltv`, `issue12` e `all`. |

Contrato após a correção:

- `user.ltv_marketplace_records` → `ltv.Marketplace`;
- `user.marketplace_records` → `integrations.MarketplaceRecord`.

Não foi alterada nenhuma migration anterior. Não é preciso apagar banco, executar `flush` ou usar `--fake`.

## 4. Revisão de documentação

Foram inventariados os 46 documentos Markdown que já existiam na árvore `aflmain/` na entrada; os documentos operacionais diretamente afetados foram revisados em profundidade e os documentos históricos/restantes foram conferidos por inventário, referências e links antes de serem preservados. A planilha de requisitos original foi analisada nas cinco abas e permaneceu byte a byte inalterada (SHA-256: `bbe6e6ecf0283d81c63d52acf4e889e1bb15c3bd4ad6e04849bd5875254bae54`).

Documentos operacionais atualizados: Bíblia principal, Bíblia LTV (as duas cópias mantidas), README principal do `aflmain`, README LTV, README Integrações, Roadmap, Matriz de Testes, Elicitação de Requisitos, Impedimentos e Auditoria do Commit 12. O README da referência histórica do ROI teve um link relativo corrigido. Documentos de referência/históricos fora do escopo foram preservados.

## 5. Verificações realizadas nesta revisão

| Verificação | Resultado |
|---|---|
| Integridade do ZIP de entrada | Aprovada (`testzip()` sem erro; 402 arquivos extraídos) |
| Sintaxe Python | 244 arquivos analisados via AST; 0 erros |
| Sintaxe JavaScript | 10 arquivos verificados com `node --check`; 0 erros |
| Estrutura básica de blocos Django em templates | 60 templates examinados; 0 blocos desbalanceados detectados pela verificação estática |
| Links locais Markdown | 48 documentos Markdown na distribuição completa (`Scallora/README.md` + 47 em `aflmain/`); 1 link relativo quebrado foi encontrado na revisão inicial, corrigido e a varredura final ficou com 0 links quebrados |
| Grafo local de migrations | 31 migrations; 0 dependências locais ausentes e 0 ciclos |
| Referências de módulos do `run_tests.cmd` | 29 rótulos distintos; 0 módulos inexistentes |
| Planilha de requisitos | 5 abas lidas; arquivo original mantido sem alteração |

## 6. O que ainda não foi homologado

A tentativa de instalar Django no container desta revisão falhou por indisponibilidade DNS ao acessar o índice de pacotes. Por isso, ainda não foram executados após a correção:

- `python manage.py check`;
- `python manage.py makemigrations --check --dry-run`;
- `python manage.py migrate --plan`;
- `python manage.py migrate`;
- `run_tests.cmd issue12`, `run_tests.cmd ltv` e `run_tests.cmd all`.

A correção está incluída no código e no ZIP, mas não será declarada homologada até esses comandos passarem no Windows do usuário. APIs reais, SMTP, Redis distribuído, TLS de produção, browser matrix, 1.000 usuários concorrentes, RNF017 e recuperação de backup continuam exigindo credenciais/ambiente externo conforme a matriz de testes.

## 7. Procedimento após extrair a entrega

1. Faça backup do `aflmain/db.sqlite3` caso já exista e preserve `aflmain/.env` e suas chaves.
2. Substitua os arquivos pelo conteúdo do ZIP, mantendo a pasta raiz `Scallora/`.
3. No CMD/PowerShell, a partir de `Scallora/aflmain/`, use a `.venv` já criada na raiz:

```powershell
..\.venv\Scripts\python.exe manage.py check
..\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
..\.venv\Scripts\python.exe manage.py migrate --plan
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py showmigrations ltv integrations
..\.venv\Scripts\python.exe manage.py test ltv.tests.test_model_relationships --verbosity 2
```

4. Se os comandos anteriores passarem, execute `run_tests.cmd issue12`, `run_tests.cmd ltv` e `run_tests.cmd all`.
5. Depois, execute `INICIAR_SCALLORA.bat` na raiz para confirmar todo o fluxo de bootstrap.

A migration é aditiva no estado Django e não deve eliminar os dados LTV existentes.

## 8. Commit sugerido

```text
fix(ltv): resolver colisão de relacionamento com integrações
```

O ZIP não contém metadados `.git`; nenhum commit Git real foi criado.


## 9. Segundo log do Windows — `makemigrations --check` (29/11/2026)

### Evidência recebida

O usuário substituiu o pacote, executou novamente `INICIAR_SCALLORA.bat` e apresentou a saída:

- `[4/7]` `.env` preparado; segredos existentes preservados.
- `[5/7]` `manage.py check`: **`System check identified no issues (0 silenced)`**. A colisão `E304/E305` foi resolvida.
- `makemigrations --check --dry-run`: reportou alterações de campo em `financeiro.Expense.amount`, `financeiro.RecurringExpense.amount` e nos FKs `user` de sete modelos LTV. O processo terminou com código 1.
- Como a interrupção ocorreu antes do bloco `[6/7]`, `migrate --noinput` não foi executado por esse BAT. Não há evidência de migration aplicada nessa tentativa.

### Causa da divergência

1. Em `financeiro.models`, os validadores de `Expense.amount` e `RecurringExpense.amount` usavam o literal `0.01` (float), enquanto `financeiro.0001_initial` os serializa com `Decimal("0.01")`. O domínio e o limite não mudavam, mas o autodetector via diferença na representação do validador.
2. `ltv.OwnedModel.user` usava `related_name="%(class)s_records"`, ao passo que `ltv.0001_initial` registrou nomes concretos (`channel_records`, `product_records`, `campaign_records`, `acquisition_records`, `commission_records`, `importbatch_records` e `automationrun_records`). `Marketplace` já tinha override explícito e `ltv.0003` o moveu para `ltv_marketplace_records`.

### Correção aplicada nesta versão

- `financeiro/models.py`: adiciona import de `Decimal` e usa `MinValueValidator(Decimal("0.01"))` nos dois campos; a migration `0001` permanece intacta.
- `ltv/models.py`: `OwnedModel` passa a compartilhar apenas `created_at` e `updated_at`. Os oito modelos concretos declaram `user` com `related_name` explícito igual ao estado histórico de migration. `Marketplace` conserva `ltv_marketplace_records`, preservando a correção `E304/E305`.
- `ltv/tests/test_model_relationships.py`: adiciona teste de contrato que verifica os oito nomes reversos. O teste anterior ainda verifica que `user.ltv_marketplace_records` e `user.marketplace_records` são relações distintas.
- Nenhuma nova migration foi criada: as mudanças alinham os modelos ao estado já versionado e não alteram tabela, coluna, constraint, registros ou semântica de valor. As migrations históricas não foram reescritas.

### Verificações deste segundo ciclo

| Verificação | Resultado |
|---|---|
| `compile()` dos 245 arquivos Python | 245 aprovados, 0 falhas |
| `node --check` | 10 arquivos aprovados |
| AST das migrations | 31 arquivos sintaticamente válidos |
| Grafo local de migrations | 31 nós e 28 dependências locais; 0 dependências locais ausentes e 0 ciclos (análise estática) |
| Contrato dos 8 `related_name` LTV | Correspondência estática com o histórico confirmada; teste com `MigrationLoader` adicionado |
| Validadores `Decimal` Financeiro | Correspondência estática com `financeiro.0001_initial` confirmada; teste com `MigrationLoader` adicionado em `financeiro.tests.test_migration_contract` |
| Accessors/query names para os 57 FKs `AUTH_USER_MODEL` | 57 nomes únicos; 0 colisões detectadas por análise estática |
| Templates HTML | 60 arquivos; verificação lexical de blocos sem problemas |
| Documentação Markdown | 48 arquivos; 0 links locais quebrados (varredura em toda a raiz `Scallora/`) |
| Django runtime e suítes | **NÃO EXECUTADOS**: ambiente virtual Python 3.13.5 criado; instalação Django falhou por DNS indisponível |

A prova conclusiva continua sendo a execução, no Windows do usuário, de `manage.py check`, `makemigrations --check --dry-run`, `migrate --plan`, `migrate` e das suítes. Não afirmar homologação até receber essa saída.
