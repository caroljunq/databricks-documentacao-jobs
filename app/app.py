"""
App Streamlit — Documentação de Jobs do Databricks

Lê a tabela de metadados de jobs (gerada pelo notebook 01_extrai_metadados_jobs) e
oferece:
  - Lista de jobs com filtro/busca.
  - Tela de detalhes de cada job.
  - Botão "Gerar markdown": documentação completa do job (ou de todos) via LLM.
  - Botão "Gerar imagem da arquitetura": diagrama (Mermaid) gerado por LLM mostrando
    tabelas de leitura -> processamento do job -> tabelas de saída.
"""

import os
import json
import base64
import streamlit as st
from databricks.sdk import WorkspaceClient
from openai import OpenAI

# ----------------------------------------------------------------------------
# Configuração (via env vars no app.yaml; com defaults sensatos)
# ----------------------------------------------------------------------------
JOBS_TABLE = os.environ.get("JOBS_TABLE", "serverless_stable_go25oh_catalog.documenta_jobs.jobs_metadata")
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
SERVING_ENDPOINT = os.environ.get("SERVING_ENDPOINT", "databricks-claude-sonnet-4-5")

st.set_page_config(
    page_title="Catálogo de Jobs · Databricks",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ----------------------------------------------------------------------------
# Identidade visual (CSS) — paleta inspirada no Databricks
# ----------------------------------------------------------------------------
BRAND = {
    "accent": "#FF3621",   # Databricks red
    "navy": "#1B3139",     # dark slate
    "ink": "#11171A",
    "muted": "#5A6E78",
    "line": "#E3E6E8",
    "bg": "#F6F7F8",
}


def inject_css():
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        html, body, [class*="css"], .stApp {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }}
        .stApp {{ background: {BRAND['bg']}; }}
        .block-container {{ padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1200px; }}
        #MainMenu, footer, header [data-testid="stToolbar"] {{ visibility: hidden; }}

        /* Cabeçalho / hero */
        .app-hero {{
            background: linear-gradient(120deg, {BRAND['navy']} 0%, #25444F 100%);
            border-radius: 16px;
            padding: 26px 30px;
            color: #fff;
            margin-bottom: 22px;
            box-shadow: 0 10px 30px rgba(27,49,57,0.18);
        }}
        .app-hero h1 {{
            font-size: 1.7rem; font-weight: 800; margin: 0; letter-spacing: -0.02em; color: #fff;
        }}
        .app-hero .sub {{ color: #C7D2D7; font-size: 0.96rem; margin-top: 6px; }}
        .app-hero .brand-tag {{
            display: inline-flex; align-items: center; gap: 8px;
            background: rgba(255,54,33,0.15); color: #FF8A78;
            border: 1px solid rgba(255,54,33,0.35);
            padding: 4px 12px; border-radius: 999px; font-size: 0.74rem;
            font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 14px;
        }}
        .app-hero .brand-dot {{ width: 8px; height: 8px; border-radius: 50%; background: {BRAND['accent']}; }}

        /* KPIs */
        div[data-testid="stMetric"] {{
            background: #fff; border: 1px solid {BRAND['line']}; border-radius: 14px;
            padding: 16px 18px; box-shadow: 0 1px 2px rgba(17,23,26,0.04);
        }}
        div[data-testid="stMetric"] [data-testid="stMetricValue"] {{
            font-size: 1.7rem; font-weight: 700; color: {BRAND['navy']};
        }}
        div[data-testid="stMetric"] [data-testid="stMetricLabel"] p {{
            color: {BRAND['muted']}; font-weight: 600; font-size: 0.8rem;
            text-transform: uppercase; letter-spacing: 0.05em;
        }}

        /* Cards de job */
        .job-card {{
            background: #fff; border: 1px solid {BRAND['line']}; border-radius: 14px;
            padding: 16px 18px; margin-bottom: 12px; transition: all 0.15s ease;
        }}
        .job-card:hover {{ border-color: #C6CDD1; box-shadow: 0 6px 18px rgba(17,23,26,0.08); }}
        .job-card .job-name {{ font-weight: 700; font-size: 1.02rem; color: {BRAND['navy']}; }}
        .job-card .job-id {{ color: {BRAND['muted']}; font-size: 0.78rem; font-family: ui-monospace, monospace; }}

        /* Badges */
        .badge {{
            display: inline-block; padding: 3px 10px; border-radius: 999px;
            font-size: 0.72rem; font-weight: 600; letter-spacing: 0.02em; margin-right: 6px;
            border: 1px solid transparent; white-space: nowrap;
        }}
        .badge-blue {{ background: #E7F0FF; color: #1F5FBF; border-color: #CFE0FB; }}
        .badge-green {{ background: #E6F6EC; color: #1E7E45; border-color: #C9ECD5; }}
        .badge-amber {{ background: #FCF1DC; color: #9A6700; border-color: #F4E0B5; }}
        .badge-gray {{ background: #EEF1F2; color: {BRAND['muted']}; border-color: {BRAND['line']}; }}
        .badge-red {{ background: #FDE8E5; color: #C5341F; border-color: #F8CcC4; }}

        /* Section title */
        .section-title {{
            font-size: 1.05rem; font-weight: 700; color: {BRAND['navy']};
            margin: 6px 0 2px 0; display: flex; align-items: center; gap: 8px;
        }}
        .section-title::before {{
            content: ""; width: 4px; height: 18px; border-radius: 4px; background: {BRAND['accent']};
        }}

        /* Botões */
        .stButton > button {{
            border-radius: 10px; font-weight: 600; border: 1px solid {BRAND['line']};
            transition: all 0.15s ease;
        }}
        .stButton > button[kind="primary"] {{
            background: {BRAND['accent']}; border-color: {BRAND['accent']};
        }}
        .stButton > button[kind="primary"]:hover {{ background: #E22E1C; border-color: #E22E1C; }}

        /* Sidebar */
        section[data-testid="stSidebar"] {{ background: #fff; border-right: 1px solid {BRAND['line']}; }}
        .sb-card {{
            background: {BRAND['bg']}; border: 1px solid {BRAND['line']};
            border-radius: 10px; padding: 12px 14px; margin-bottom: 10px;
        }}
        .sb-label {{ color: {BRAND['muted']}; font-size: 0.7rem; font-weight: 700;
            text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 3px; }}
        .sb-value {{ color: {BRAND['navy']}; font-size: 0.86rem; font-weight: 600;
            word-break: break-all; font-family: ui-monospace, monospace; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


inject_css()


# ----------------------------------------------------------------------------
# Helpers de UI (badges, cabeçalho)
# ----------------------------------------------------------------------------
_TRIGGER_LABELS = {
    "CRON": ("Agendado", "badge-blue"),
    "SCHEDULED": ("Agendado", "badge-blue"),
    "CONTINUOUS": ("Contínuo", "badge-green"),
    "FILE_ARRIVAL": ("File arrival", "badge-amber"),
    "TABLE_UPDATE": ("Table update", "badge-amber"),
    "MANUAL": ("Manual", "badge-gray"),
}


def badge(text: str, kind: str = "badge-gray") -> str:
    return f'<span class="badge {kind}">{text}</span>'


def trigger_badge(trigger_type) -> str:
    if not trigger_type:
        return badge("Manual", "badge-gray")
    label, kind = _TRIGGER_LABELS.get(str(trigger_type).upper(), (str(trigger_type), "badge-gray"))
    return badge(label, kind)


def status_badge(status) -> str:
    s = str(status or "").upper()
    if s in ("PAUSED", "UNPAUSED"):
        return badge("Ativo", "badge-green") if s == "UNPAUSED" else badge("Pausado", "badge-amber")
    return ""


def hero(title: str, subtitle: str):
    st.markdown(
        f"""
        <div class="app-hero">
            <div class="brand-tag"><span class="brand-dot"></span>Databricks · Lakehouse Jobs</div>
            <h1>{title}</h1>
            <div class="sub">{subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def section(title: str):
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)


@st.cache_resource
def get_workspace_client():
    return WorkspaceClient()


w = get_workspace_client()


def _host_with_scheme() -> str:
    """Host do workspace com https://. Em Databricks Apps, DATABRICKS_HOST vem sem esquema."""
    host = os.environ.get("DATABRICKS_HOST") or (w.config.host or "")
    if host and not host.startswith("http"):
        host = f"https://{host}"
    return host


def get_oai_client():
    """Cliente OpenAI apontando para o Foundation Model (system.ai) via /serving-endpoints.

    Constrói o cliente a cada chamada com um token OAuth fresco do service principal do
    app (tokens expiram em ~1h). Aponta para o endpoint de Model Serving que serve o
    modelo `system.ai.databricks-claude-sonnet-4-5` do Unity Catalog.
    """
    host = _host_with_scheme()
    auth_headers = w.config.authenticate() or {}
    token = (auth_headers.get("Authorization") or "").replace("Bearer ", "")
    if not host or not token:
        return None
    return OpenAI(api_key=token, base_url=f"{host}/serving-endpoints")


@st.cache_data(show_spinner=False)
def resolve_warehouse_id() -> str:
    """Usa o warehouse do env var ou descobre um serverless/iniciável no workspace."""
    if WAREHOUSE_ID:
        return WAREHOUSE_ID
    best = None
    for wh in w.warehouses.list():
        d = wh.as_dict()
        if d.get("enable_serverless_compute"):
            return d.get("id")
        best = best or d.get("id")
    return best or ""


# ----------------------------------------------------------------------------
# Leitura da tabela via SQL Warehouse (Statement Execution API)
# ----------------------------------------------------------------------------
@st.cache_data(ttl=120, show_spinner="Carregando jobs...")
def load_jobs():
    wid = resolve_warehouse_id()
    if not wid:
        st.error("Nenhum SQL Warehouse disponível. Configure DATABRICKS_WAREHOUSE_ID.")
        return []
    sql = (
        "SELECT job_id, name, creator, run_as, tags, job_url, trigger_type, "
        "schedule_cron, schedule_timezone, schedule_status, max_concurrent_runs, "
        "task_count, task_types, tasks_json, source_tables, target_tables, extracted_at "
        f"FROM {JOBS_TABLE} ORDER BY name"
    )
    resp = w.statement_execution.execute_statement(
        warehouse_id=wid, statement=sql, wait_timeout="50s"
    )
    if not resp.result or not resp.manifest:
        return []
    cols = [c.name for c in resp.manifest.schema.columns]
    data = resp.result.data_array or []
    return [dict(zip(cols, r)) for r in data]


def parse_json(s, default):
    try:
        return json.loads(s) if s else default
    except Exception:
        return default


# ----------------------------------------------------------------------------
# LLM helpers
# ----------------------------------------------------------------------------
def llm(prompt: str, system: str, max_tokens: int = 3000) -> str:
    client = get_oai_client()
    if client is None:
        return "_LLM indisponível: não foi possível obter host/token OAuth do workspace._"
    try:
        resp = client.chat.completions.create(
            model=SERVING_ENDPOINT,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            max_tokens=max_tokens,
            temperature=0.2,
        )
        return resp.choices[0].message.content
    except Exception as e:
        return (
            f"_Erro ao chamar o modelo `{SERVING_ENDPOINT}`: {e}_\n\n"
            "Verifique se o endpoint de Model Serving está vinculado como **recurso** do "
            "app e se o service principal tem permissão **CAN QUERY**."
        )


def gen_markdown_job(job: dict) -> str:
    sys = (
        "Você é um engenheiro de dados sênior que escreve documentação técnica clara em "
        "português do Brasil. Gere documentação em Markdown bem estruturada."
    )
    payload = {k: job.get(k) for k in job}
    payload["tasks"] = parse_json(job.get("tasks_json"), [])
    payload["tags"] = parse_json(job.get("tags"), {})
    payload["source_tables"] = parse_json(job.get("source_tables"), [])
    payload["target_tables"] = parse_json(job.get("target_tables"), [])
    payload.pop("tasks_json", None)
    prompt = (
        "Gere a documentação COMPLETA em Markdown deste job do Databricks. Inclua seções: "
        "Visão geral, Agendamento/Trigger, Tasks (com tipo e artefato), Configuração de "
        "cluster, Tabelas de entrada e saída, Concorrência, e um resumo do propósito do job "
        "inferido a partir dos nomes/artefatos. Use tabelas markdown quando fizer sentido. "
        "Não invente dados que não estão no JSON.\n\nDADOS DO JOB (JSON):\n"
        + json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    )
    return llm(prompt, sys, max_tokens=3500)


def gen_markdown_all(jobs: list) -> str:
    sys = (
        "Você é um engenheiro de dados sênior. Gere documentação em Markdown em português "
        "do Brasil, objetiva e bem estruturada."
    )
    compact = [
        {
            "job_id": j.get("job_id"),
            "name": j.get("name"),
            "trigger_type": j.get("trigger_type"),
            "schedule_cron": j.get("schedule_cron"),
            "task_count": j.get("task_count"),
            "task_types": parse_json(j.get("task_types"), []),
            "sources": parse_json(j.get("source_tables"), []),
            "targets": parse_json(j.get("target_tables"), []),
        }
        for j in jobs
    ]
    prompt = (
        "Gere uma documentação geral em Markdown de TODOS os jobs do workspace abaixo. "
        "Comece com uma visão geral, depois uma tabela-índice (Job, Trigger, Frequência, "
        "Nº tasks), e em seguida uma subseção curta por job com propósito inferido, "
        "tabelas de entrada e saída. Não invente dados.\n\nJOBS (JSON):\n"
        + json.dumps(compact, ensure_ascii=False, indent=2, default=str)
    )
    return llm(prompt, sys, max_tokens=4000)


def gen_mermaid(job: dict) -> str:
    sys = (
        "Você gera APENAS código de diagrama Mermaid válido, sem explicações e sem cercas "
        "de código (sem ```)."
    )
    payload = {
        "name": job.get("name"),
        "tasks": parse_json(job.get("tasks_json"), []),
        "task_types": parse_json(job.get("task_types"), []),
        "sources": parse_json(job.get("source_tables"), []),
        "targets": parse_json(job.get("target_tables"), []),
    }
    prompt = (
        "Crie um diagrama Mermaid 'flowchart LR' representando a arquitetura deste job: "
        "à ESQUERDA as tabelas de leitura (sources), no CENTRO um ou mais nós de "
        "PROCESSAMENTO (baseados nas tasks e seus tipos), e à DIREITA as tabelas de saída "
        "(targets). Use subgraphs 'Entrada', 'Processamento' e 'Saída'. Se não houver "
        "lineage de tabelas, infira a partir dos artefatos das tasks e marque como "
        "'(inferido)'. Responda SOMENTE com o código Mermaid.\n\nDADOS (JSON):\n"
        + json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    )
    return _clean_mermaid(llm(prompt, sys, max_tokens=1500))


def gen_mermaid_all(jobs: list) -> str:
    sys = (
        "Você gera APENAS código de diagrama Mermaid válido, sem explicações e sem cercas "
        "de código (sem ```)."
    )
    compact = [
        {
            "name": j.get("name"),
            "sources": parse_json(j.get("source_tables"), []),
            "targets": parse_json(j.get("target_tables"), []),
        }
        for j in jobs
    ]
    prompt = (
        "Crie um diagrama Mermaid 'flowchart LR' da arquitetura GERAL do workspace: cada "
        "job como um nó central, ligando suas tabelas de leitura (à esquerda) às de saída "
        "(à direita). Agrupe com subgraphs por job quando ajudar a leitura. Responda "
        "SOMENTE com o código Mermaid.\n\nJOBS (JSON):\n"
        + json.dumps(compact, ensure_ascii=False, indent=2, default=str)
    )
    return _clean_mermaid(llm(prompt, sys, max_tokens=2500))


def _clean_mermaid(text: str) -> str:
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.endswith("```"):
            t = t.rsplit("```", 1)[0]
        if t.lstrip().lower().startswith("mermaid"):
            t = t.split("\n", 1)[1] if "\n" in t else t
    return t.strip()


def render_mermaid(code: str, height: int = 520):
    """Renderiza Mermaid no navegador (client-side) e oferece link de imagem PNG."""
    html = f"""
    <div class="mermaid">{code}</div>
    <script type="module">
      import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
      mermaid.initialize({{ startOnLoad: true, theme: 'default' }});
    </script>
    """
    st.components.v1.html(html, height=height, scrolling=True)
    b64 = base64.b64encode(code.encode("utf-8")).decode("ascii")
    st.caption(f"[Abrir/baixar imagem PNG](https://mermaid.ink/img/{b64})")
    with st.expander("Ver código Mermaid"):
        st.code(code, language="mermaid")


# ----------------------------------------------------------------------------
# UI — estado
# ----------------------------------------------------------------------------
if "selected_job" not in st.session_state:
    st.session_state.selected_job = None

with st.sidebar:
    st.markdown(
        '<div class="section-title">Configuração</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f"""
        <div class="sb-card"><div class="sb-label">Tabela de metadados</div>
            <div class="sb-value">{JOBS_TABLE}</div></div>
        <div class="sb-card"><div class="sb-label">Modelo (Foundation)</div>
            <div class="sb-value">{SERVING_ENDPOINT}</div></div>
        <div class="sb-card"><div class="sb-label">SQL Warehouse</div>
            <div class="sb-value">{resolve_warehouse_id() or '—'}</div></div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("↻ Recarregar dados", use_container_width=True):
        load_jobs.clear()
        st.rerun()
    st.markdown(
        f'<div style="color:{BRAND["muted"]};font-size:0.72rem;margin-top:14px;">'
        "Documentação gerada por IA · Claude Sonnet via Unity Catalog</div>",
        unsafe_allow_html=True,
    )

jobs = load_jobs()
jobs_by_id = {str(j.get("job_id")): j for j in jobs}


def render_detail(job: dict):
    if st.button("← Voltar para a lista"):
        st.session_state.selected_job = None
        st.rerun()

    name = job.get("name") or f"Job {job.get('job_id')}"
    badges = trigger_badge(job.get("trigger_type")) + status_badge(job.get("schedule_status"))
    st.markdown(
        f"""
        <div class="app-hero">
            <div class="brand-tag"><span class="brand-dot"></span>Job</div>
            <h1>{name}</h1>
            <div class="sub">{badges} &nbsp; <span style="font-family:ui-monospace,monospace;">id {job.get('job_id')}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if job.get("job_url"):
        st.markdown(f"🔗 [Abrir job na UI do Databricks]({job.get('job_url')})")

    c1, c2 = st.columns(2)
    if c1.button("✨ Gerar documentação (Markdown)", type="primary", use_container_width=True, key="md_job"):
        with st.spinner("Gerando documentação..."):
            st.session_state["md_out"] = gen_markdown_job(job)
    if c2.button("🧭 Gerar diagrama de arquitetura", use_container_width=True, key="dg_job"):
        with st.spinner("Gerando diagrama..."):
            st.session_state["dg_out"] = gen_mermaid(job)

    if st.session_state.get("md_out"):
        st.divider()
        section("Documentação gerada")
        st.download_button(
            "⬇ Baixar .md", st.session_state["md_out"],
            file_name=f"{job.get('name', 'job')}.md", mime="text/markdown",
        )
        st.markdown(st.session_state["md_out"])
    if st.session_state.get("dg_out"):
        st.divider()
        section("Arquitetura do job")
        render_mermaid(st.session_state["dg_out"])

    st.divider()
    section("Detalhes extraídos")
    meta = {
        "Job ID": job.get("job_id"),
        "Creator/Owner": job.get("creator"),
        "Run as": job.get("run_as"),
        "Trigger": job.get("trigger_type"),
        "Cron": job.get("schedule_cron"),
        "Timezone": job.get("schedule_timezone"),
        "Status agendamento": job.get("schedule_status"),
        "Máx. execuções simultâneas": job.get("max_concurrent_runs"),
        "Nº de tasks": job.get("task_count"),
    }
    st.table({"Campo": list(meta.keys()), "Valor": [str(v) for v in meta.values()]})

    tags = parse_json(job.get("tags"), {})
    if tags:
        st.markdown(
            "".join(badge(f"{k}={v}", "badge-gray") for k, v in tags.items()),
            unsafe_allow_html=True,
        )

    st.write("")
    section("Tasks")
    tasks = parse_json(job.get("tasks_json"), [])
    if tasks:
        st.dataframe(
            [
                {
                    "task_key": t.get("task_key"),
                    "tipo": t.get("task_type"),
                    "artefato": t.get("artifact"),
                    "depende_de": ", ".join(t.get("depends_on", []) or []),
                    "cluster": (t.get("cluster") or {}).get("compute"),
                }
                for t in tasks
            ],
            use_container_width=True,
        )
        with st.expander("Configuração de cluster (detalhada por task)"):
            for t in tasks:
                st.markdown(f"**{t.get('task_key')}**")
                st.json(t.get("cluster") or {})

    st.write("")
    sc1, sc2 = st.columns(2)
    with sc1:
        section("Tabelas de leitura")
        st.write(parse_json(job.get("source_tables"), []) or "—")
    with sc2:
        section("Tabelas de escrita")
        st.write(parse_json(job.get("target_tables"), []) or "—")


def _kpis(jobs: list):
    total = len(jobs)

    def _is(trigger, *vals):
        return str(trigger or "").upper() in vals

    scheduled = sum(1 for j in jobs if _is(j.get("trigger_type"), "CRON", "SCHEDULED"))
    continuous = sum(1 for j in jobs if _is(j.get("trigger_type"), "CONTINUOUS"))
    total_tasks = sum(int(j.get("task_count") or 0) for j in jobs)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Jobs", total)
    k2.metric("Agendados", scheduled)
    k3.metric("Contínuos", continuous)
    k4.metric("Total de tasks", total_tasks)


def render_list():
    hero(
        "Catálogo de Jobs do Workspace",
        "Explore, documente e visualize a arquitetura de todos os jobs do Lakehouse — "
        "documentação e diagramas gerados por IA.",
    )

    _kpis(jobs)
    st.write("")

    section("Documentação do workspace inteiro")
    c1, c2 = st.columns(2)
    if c1.button("✨ Gerar documentação (todos os jobs)", type="primary", use_container_width=True, key="md_all"):
        with st.spinner("Gerando documentação geral..."):
            st.session_state["md_all_out"] = gen_markdown_all(jobs)
    if c2.button("🧭 Gerar diagrama geral de arquitetura", use_container_width=True, key="dg_all"):
        with st.spinner("Gerando diagrama geral..."):
            st.session_state["dg_all_out"] = gen_mermaid_all(jobs)

    if st.session_state.get("md_all_out"):
        with st.expander("Documentação geral (Markdown)", expanded=True):
            st.download_button(
                "⬇ Baixar .md", st.session_state["md_all_out"],
                file_name="jobs_workspace.md", mime="text/markdown",
            )
            st.markdown(st.session_state["md_all_out"])
    if st.session_state.get("dg_all_out"):
        with st.expander("Arquitetura geral", expanded=True):
            render_mermaid(st.session_state["dg_all_out"], height=620)

    st.divider()
    section("Jobs")
    q = st.text_input(
        "Filtrar", placeholder="🔍  buscar por nome do job...", label_visibility="collapsed"
    )
    filtered = [j for j in jobs if not q or q.lower() in (j.get("name") or "").lower()]
    st.markdown(
        f'<div style="color:{BRAND["muted"]};font-size:0.82rem;margin:4px 0 12px;">'
        f"{len(filtered)} de {len(jobs)} job(s)</div>",
        unsafe_allow_html=True,
    )

    for j in filtered:
        with st.container():
            info, action = st.columns([6, 1])
            badges = trigger_badge(j.get("trigger_type")) + status_badge(j.get("schedule_status"))
            cron = j.get("schedule_cron")
            cron_html = (
                f'<span style="font-family:ui-monospace,monospace;color:{BRAND["muted"]};'
                f'font-size:0.78rem;">{cron}</span>'
                if cron else ""
            )
            tasks_n = j.get("task_count") or 0
            info.markdown(
                f"""
                <div class="job-card">
                    <div class="job-name">{j.get('name')}</div>
                    <div style="margin:8px 0 4px;">{badges}
                        {badge(f"{tasks_n} task(s)", "badge-gray")}</div>
                    <div class="job-id">id {j.get('job_id')} &nbsp; {cron_html}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            action.write("")
            if action.button("Detalhes →", key=f"open_{j.get('job_id')}", use_container_width=True):
                st.session_state.selected_job = str(j.get("job_id"))
                st.session_state.pop("md_out", None)
                st.session_state.pop("dg_out", None)
                st.rerun()


if not jobs:
    hero(
        "Catálogo de Jobs do Workspace",
        "Documentação e diagramas de arquitetura gerados por IA.",
    )
    st.warning(
        f"Nenhum job encontrado em `{JOBS_TABLE}`. Rode o notebook de extração primeiro "
        "e confira as permissões do app sobre a tabela/warehouse."
    )
elif st.session_state.selected_job and st.session_state.selected_job in jobs_by_id:
    render_detail(jobs_by_id[st.session_state.selected_job])
else:
    render_list()
