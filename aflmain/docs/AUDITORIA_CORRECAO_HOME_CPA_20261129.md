# Auditoria de correção — Home / agregação CPA

**Data:** 29/11/2026  
**Base:** `Scallora_Issue12_Correcao_Migrations_Qualidade.zip`  
**Erro relatado:** `FieldError at /home/: Cannot compute Count('impressions'): 'impressions' is an aggregate`  

## Causa raiz

Em `cpa.analytics.aggregate_metrics()`, o mesmo `QuerySet.aggregate()` declarava `impressions=Sum("impressions")` e `impressions_records=Count("impressions")`. O alias `impressions` conflitava com o nome do campo de origem. Durante a resolução da segunda expressão, o Django tratava `impressions` como a agregação recém-criada, e não mais como o campo do modelo, produzindo `FieldError`.

A cadeia de chamadas da rota afetada é:

`GET /home/` → `core.views.home` → `core.panorama.build_panorama_context` → `core.analytics.build_metrics_snapshot` → `cpa.analytics.build_dashboard_data` → `cpa.analytics.aggregate_metrics`.

A mesma função CPA é usada pelo dashboard CPA e pela fachada compartilhada de métricas; portanto, a correção evita que o mesmo defeito afete outras telas que usam o serviço.

## Correção aplicada

- Alias SQL interno de `Sum("impressions")` renomeado para `impressions_total`.
- `Count("impressions")` continua contando valores não nulos do campo real.
- Chave pública retornada continua `totals["impressions"]`, preservando compatibilidade com consumidores.
- CTR continua sendo omitido quando qualquer registro do recorte está sem impressões.
- Imports `Count` e `Sum` consolidados.

Não foi criada migration: a alteração é somente na consulta ORM e nos testes.

## Testes de regressão adicionados

1. CPA soma impressões e conta cobertura não nula separadamente em um conjunto misto de registros.
2. Todos os registros sem impressões mantêm CTR indisponível.
3. CPA calcula CTR quando todos os registros possuem impressões.
4. Zero cliques com impressões positivas produz CTR observado de 0%.
5. CTR com impressões iguais a zero permanece indefinido sem divisão por zero.
6. O dashboard CPA detalhado retorna totais, série diária e campanhas usando a agregação compartilhada.
7. Home renderiza com dados CPA parciais e retorna HTTP 200, mantendo CTR como `insufficient_data`.
8. O teste pré-existente da Home sem registros CPA continua cobrindo o caso vazio.

Comandos para executar no Windows (a partir da pasta `Scallora`):

```bat
.venv\Scripts\activate.bat
cd aflmain
run_tests.cmd cpa
run_tests.cmd dashboard
run_tests.cmd metricas
run_tests.cmd all
```

## Escopo da revisão adicional

Foram inventariados os blocos `aggregate()` e `annotate()` de CPA, métricas centrais, ROI, LTV, panorama e recomendações. A colisão explícita encontrada era o alias `impressions` em `cpa/analytics.py`. A varredura AST dos demais blocos examinados não encontrou alias de saída referenciado por outra expressão agregada na mesma chamada (0 colisões cruzadas após a correção). As rotas URL foram inventariadas por app e os pacotes de testes existentes foram revisados para identificar comandos de execução.

## Limites de validação — não homologado neste ambiente

O ZIP foi extraído e a correção e os testes passaram por inspeção estática. A compilação Python, a auditoria estática de handlers de URL, a estrutura dos templates e a semântica SQL isolada foram verificadas. Não puderam ser executados imports Django em runtime, templates pelo engine real, SQL gerado pelo ORM, `manage.py test`, `manage.py check`, `migrate` nem navegação HTTP porque Django não está instalado no ambiente isolado. A tentativa de instalar `Django>=5.2,<7` falhou por indisponibilidade DNS (`Temporary failure in name resolution`).

Não foi possível testar integrações com Amazon, Meta, Magalu, Mercado Livre, Shopee, Telegram, WhatsApp, Redis ou serviços de e-mail com credenciais reais. Esses cenários permanecem **NÃO TESTADOS, EXIGEM API/credenciais/serviço externo**, conforme o caso. Os testes existentes usam mocks e dados fictícios; eles não comprovam acesso real às APIs.

A frase “todas as rotas e funcionalidades testadas” não deve ser usada até a execução da suíte completa e dos testes de aceitação que dependem dos serviços externos e do ambiente de implantação.


## Resultados estáticos complementares

- 245 fontes Python: compilação sem erro.
- 10 arquivos JavaScript: `node --check` sem erro.
- 60 templates HTML: blocos Django estruturais balanceados na verificação estática (não equivale a renderização pelo engine Django).
- 156 chamadas `path()` em 9 arquivos de URL; 147 destinos de view importados foram conferidos estaticamente e não há destino referenciado ausente.
- 31 migrations: nenhum ciclo ou predecessor local ausente no grafo estático.
- 49 documentos Markdown: nenhum link local quebrado detectado.
- 29 módulos/rótulos de teste presentes entre as referências da suíte `run_tests.cmd`.
- Simulação SQL SQLite independente com casos vazio, todos nulos, cobertura parcial, cobertura completa e isolamento por usuário: resultados de soma/contagem coerentes. Essa simulação não substitui a execução do ORM Django.
