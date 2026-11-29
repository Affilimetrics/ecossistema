# Auditoria complementar — correção do bootstrap e relacionamentos Marketplace

**Data:** 29/11/2026  
**Base:** `Scallora_Issue12_Qualidade_de_Producao(1).zip`  
**Escopo:** erro observado na primeira execução Windows, integridade do código/migrations e revisão dos documentos vigentes.

## 1. Evidência original do usuário

O log de `INICIAR_SCALLORA.bat` mostrou sucesso nas etapas de criação da `.venv`, atualização do pip, instalação de `requirements.txt` e preparação do `.env`. A inicialização parou em `[5/7]`, durante `python manage.py check`, com:

- `integrations.MarketplaceRecord.user`: `fields.E304` e `fields.E305`;
- `ltv.Marketplace.user`: `fields.E304` e `fields.E305`.

Ambos os campos estavam tentando registrar o mesmo accessor/query name `User.marketplace_records`. Como o comando `check` falhou, `makemigrations --check`, `migrate --plan`, `migrate`, criação de superuser e `runserver` não foram executados naquela tentativa.

## 2. Causa raiz

`ltv.OwnedModel.user` declara `related_name="%(class)s_records"`. Para `ltv.Marketplace`, o Django expande o padrão para `marketplace_records`. Separadamente, `integrations.MarketplaceRecord.user` declara explicitamente `related_name="marketplace_records"`. O conflito existe no registro dos modelos Django, antes de tocar no banco de dados.

O projeto já tinha um precedente documentado em `cpa/migrations/0003_channel_user_related_name.py`, que isolou o accessor de `cpa.Channel` para não colidir com `financeiro.Channel`.

## 3. Correção aplicada

| Arquivo | Mudança |
|---|---|
| `ltv/models.py` | `ltv.Marketplace.user` sobrescreve o campo herdado e usa `related_name="ltv_marketplace_records"`. |
| `ltv/migrations/0003_marketplace_user_related_name.py` | `AlterField` registra o novo accessor no estado de migrations. Não altera o nome/estrutura da coluna física, tabela ou valores já persistidos. |
| `ltv/tests/test_model_relationships.py` | Teste cria um marketplace LTV e um snapshot de integração para o mesmo usuário e confirma os gerenciadores reversos independentes. |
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
| Links locais Markdown | 47 documentos no pacote final; 1 link relativo quebrado foi encontrado na revisão inicial, corrigido e a varredura final ficou com 0 links quebrados |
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
