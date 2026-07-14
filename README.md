# Documentação de Jobs do Databricks

Extrai metadados de **todos os jobs** de um workspace Databricks para uma tabela Delta e
disponibiliza um app Streamlit (Databricks Apps) para navegar, gerar documentação em
Markdown e diagramas de arquitetura (via LLM) por job ou para o workspace inteiro.

## Estrutura

```
documentacao-jobs-databricks/
├── notebooks/
│   └── 01_extrai_metadados_jobs.ipynb   # widgets: catalog, schema, table -> grava tabela Delta
    |── 02_teste_tokens_documentacao.ipynb   # widgets: catalog, schema, table -> teste de quantos token leva para gerar markdown e diagrama
└── app/
    ├── app.py                        # Streamlit: lista, detalhes, gerar markdown, gerar diagrama
    ├── app.yaml                      # Config do Databricks App (env vars)
    └── requirements.txt
```

## O que é extraído por job

job id, nome, tags, owner/creator, run_as, link direto para a UI, tasks que compõem o job,
tipo de cada task, código/artefato executado, tipo de trigger (cron/contínuo/file
arrival/table update/manual) + cron + timezone + status, política de concorrência
(`max_concurrent_runs`), configuração do cluster agendado de cada task, e tabelas de
leitura/escrita (lineage via `system.access.table_lineage`, best-effort).

## Passo 1 — Rodar o notebook

Importe `notebooks/01_extrai_metadados_jobs.py` no workspace e execute informando os widgets
`catalog`, `schema` e `table`. Padrão: `fevm_shared_catalog.job_docs.jobs_metadata`.

## Passo 2 — Deploy do app
Faça o deploy do Databricks apps.


Depois conceda ao service principal do app:
- `SELECT` na tabela + `USE CATALOG`/`USE SCHEMA`
- `CAN USE` no SQL Warehouse
- `CAN QUERY` no endpoint de modelo (`databricks-claude-sonnet-4-5`)

## Configuração (env vars do `app.yaml`)

Atualize o app/app.yaml (ou as variáveis de ambiente) com o nome do catálogo e faça o deploy do Databricks App. Não se esqueça de permitir ao service_principal do app permissões ao catálogo e ao schema da tabela de resultados. Este app não está utilizando o OBO (On-Behalf-Of (OBO) Authorization), ou seja, todos os usuários herdam a mesma permissão para visualizar os dados. Caso queira restringir o acesso de acordo com a identidade de cada usuário use https://github.com/databricks-solutions/databricks-apps-examples/blob/main/auth-demo/README.md .

- `JOBS_TABLE` — tabela de metadados (default `fevm_shared_catalog.job_docs.jobs_metadata`)
- `SERVING_ENDPOINT` — modelo LLM (default `databricks-claude-sonnet-4-5`)
- `DATABRICKS_WAREHOUSE_ID` — warehouse para ler a tabela
