"""MoleculeInsight consolidated research application."""
import hashlib
import html
import logging
import os
import platform
import tempfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from uuid import uuid4

import pandas as pd
import plotly.express as px
import streamlit as st
from rdkit import Chem
from rdkit.Chem import Draw

from agent import HELP, llm_plan, local_plan
from chemistry import REFERENCE_STRUCTURES, lookup_compound, prepare_structure
from prediction import PredictionEngine
from explanations import PROPERTIES, CATEGORY_HELP, endpoint_explanation, rule_rows
from excel_report import report_xlsx
from storage import Store
from workflows import DISCLAIMER, analyze, comparison_rows, csv_bytes, report_bundle, screen, summary, validate_import

st.set_page_config(page_title="MoleculeInsight", page_icon="🧬", layout="wide")
ROOT = Path(__file__).resolve().parent
logging.basicConfig(level=logging.INFO)


@st.cache_resource
def get_engine():
    return PredictionEngine()


@st.cache_resource
def get_store():
    return Store(Path(os.getenv("MI_DATA_DIR", str(ROOT / "data"))) / "moleculeinsight_v3.db")


def setting(name):
    if os.getenv(name):
        return os.environ[name]
    try:
        return str(st.secrets.get(name, ""))
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return ""


def latest_runs(history):
    seen, results = set(), []
    for run in history:
        key = run["compound"]["inchikey"]
        if key not in seen:
            results.append(run)
            seen.add(key)
    return results


def run_analysis(record):
    return analyze(record, get_engine, store, workspace, run_model=run_predictions)


def presentation_chart(frame, x, y, title, unit="", probability=False):
    fig = px.bar(frame, x=x, y=y, text_auto=".3g",
                 color_discrete_sequence=["#197c91"], title=title)
    fig.update_layout(
        template="plotly_white", height=340, margin=dict(l=10, r=10, t=55, b=25),
        font=dict(family="Arial", size=13, color="#234155"),
        xaxis_title="", yaxis_title=unit, showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_yaxes(rangemode="tozero", gridcolor="#e5ecf0")
    if probability:
        fig.update_yaxes(range=[0, 1])
    fig.update_traces(textposition="outside", cliponaxis=False)
    return fig


def display_results(runs):
    if not runs:
        st.info("Analyze a compound to see its structure, properties and model estimates here.")
        return
    if len(runs) > 1:
        st.subheader("Compare your compounds")
        frame = pd.DataFrame([
            {"Compound": run["compound"]["name"] + " · " + run["compound"]["inchikey"][:8],
             **run["compound"]["descriptors"]} for run in runs
        ])
        metric = st.selectbox("Which property would you like to compare?",
                              ["molecular_weight", "logp", "tpsa", "qed"],
                              format_func=lambda key: PROPERTIES[key][0], key="comparison_metric")
        label, unit, meaning, _ = PROPERTIES[metric]
        st.caption(meaning)
        st.plotly_chart(presentation_chart(frame, "Compound", metric, label, unit), width="stretch")
        endpoint_rows = [
            {"Compound": run["compound"]["name"] + " · " + run["compound"]["inchikey"][:8], **row}
            for run in runs for row in run["predictions"]
        ]
        if endpoint_rows:
            table = pd.DataFrame(endpoint_rows)
            groups = table[["endpoint", "label", "unit", "platform", "model_version"]].drop_duplicates()
            options = list(groups.itertuples(index=False, name=None))
            chosen = st.selectbox("Compare a predicted endpoint", options,
                                  format_func=lambda row: f"{row[1]} ({row[2]}) · {row[3]} {row[4]}",
                                  key="comparison_endpoint")
            matching = table[
                (table.endpoint == chosen[0]) & (table.unit == chosen[2]) &
                (table.platform == chosen[3]) & (table.model_version == chosen[4])
            ]
            st.plotly_chart(presentation_chart(
                matching, "Compound", "value", chosen[1], chosen[2],
                bool((matching["task_type"] == "classification").all())
            ), width="stretch")
            st.caption(f"{len(matching)} of {len(runs)} selected runs have this endpoint. "
                       "Missing estimates are omitted from the chart.")
        with st.expander("Open complete comparison table"):
            comparison = comparison_rows(runs, imports)
            comparison["Compound"] = comparison["compound"] + " · " + comparison["inchikey"].str[:14]
            pivot = comparison.pivot_table(
                index=["kind", "endpoint", "unit", "platform", "model_version"],
                columns="Compound", values="value", aggfunc=lambda values: " | ".join(map(str, values))
            )
            st.dataframe(pivot.reset_index(), width="stretch", hide_index=True)

    for run in runs:
        compound = run["compound"]
        d = compound["descriptors"]
        with st.expander(compound["name"] + " — analysis", expanded=len(runs) == 1):
            overview, property_tab, admet, identity = st.tabs(
                ["Overview", "Molecular properties", "ADMET estimates", "Identity & sources"]
            )
            with overview:
                left, right = st.columns([1, 3])
                with left:
                    st.image(Draw.MolToImage(Chem.MolFromSmiles(d["canonical_smiles"])), width=240)
                with right:
                    st.markdown(f"### {compound['name']}")
                    st.write("The structure shown is the molecular form used for this analysis.")
                    cards = st.columns(3)
                    cards[0].metric("Molecular weight", f'{d["molecular_weight"]:.2f}', help="g/mol. The mass of one mole.")
                    cards[1].metric("LogP", f'{d["logp"]:.2f}', help=PROPERTIES["logp"][2])
                    cards[2].metric("Model endpoints", len(run["predictions"]),
                                    help="The number of prediction outputs available for this run.")
                met = sum(row["Result"] == "Within reference" for row in rule_rows(compound))
                st.markdown(f"**{met} of 4 Lipinski reference criteria met**")
                st.caption("These four structural criteria are commonly used for preliminary oral-drug screening. "
                           "The count summarizes the listed rules.")
                st.dataframe(pd.DataFrame(rule_rows(compound)), hide_index=True, width="stretch")
                for warning in compound["warnings"]:
                    st.warning(warning)
                if not run["predictions"]:
                    st.warning(run["prediction_error"])
            with property_tab:
                st.write("Calculated from the submitted molecular structure using RDKit.")
                properties = [
                    {"Property": label, "Value": d[key], "Unit": unit, "What it means": meaning}
                    for key, (label, unit, meaning, _) in PROPERTIES.items()
                ]
                st.dataframe(pd.DataFrame(properties), hide_index=True, width="stretch")
            with admet:
                st.caption("ADMET covers absorption, distribution, metabolism, excretion and toxicity.")
                if run["predictions"]:
                    predictions = pd.DataFrame(run["predictions"])
                    categories = list(predictions.category.unique())
                    category = st.selectbox("Explore an analysis area", categories, key=f"area_{run['run_id']}")
                    st.write(CATEGORY_HELP.get(category, "See the endpoint reference for its definition."))
                    selected = predictions[predictions.category == category].copy()
                    selected["Explanation"] = [endpoint_explanation(row) for row in selected.to_dict("records")]
                    st.dataframe(selected[["label", "value", "unit", "Explanation"]].rename(columns={
                        "label": "Endpoint", "value": "Model estimate", "unit": "Unit"
                    }), hide_index=True, width="stretch")
                    st.caption("Classification estimates refer to the positive class defined by the source dataset. "
                               "Their meaning differs across endpoints. Regression estimates use the units shown.")
                    detail = st.selectbox("Read an endpoint definition", selected.endpoint.tolist(),
                                          format_func=lambda key: selected.loc[selected.endpoint == key, "label"].iloc[0],
                                          key=f"endpoint_{run['run_id']}")
                    row = selected[selected.endpoint == detail].iloc[0]
                    st.write(endpoint_explanation(row))
                    if row["reference"]:
                        st.link_button("Open source dataset definition", row["reference"])
                else:
                    st.info("This run contains molecular descriptors only. Turn on predictions and analyze again to add ADMET estimates.")
            with identity:
                st.write(f"**Structure source** · {compound['structure_source']}")
                st.write(f"**Molecular formula** · {d['formula']}")
                st.write(f"**InChIKey** · {compound['inchikey']}")
                st.caption("InChIKey is a standardized structure identifier. SMILES below represents the analyzed structure as text.")
                st.code(d["canonical_smiles"], language=None)
                st.write(f"RDKit {compound['rdkit_version']} · analyzed {run['created_at']}")
                if run["predictions"]:
                    st.write(f"Prediction source · {run['predictions'][0]['platform']} {run['predictions'][0]['model_version']}")
    st.subheader("Save your analysis")
    st.caption("The Excel report contains charts, a summary, properties, endpoint estimates and definitions.")
    st.download_button("Download Excel report", report_xlsx(
        runs, [row for row in imports if row["inchikey"] in {r["compound"]["inchikey"] for r in runs}]),
        "MoleculeInsight_Report.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.download_button("Download complete report bundle",
                       report_bundle(runs, [row for row in imports
                                            if row["inchikey"] in {r["compound"]["inchikey"] for r in runs}]),
                       "MoleculeInsight_Report.zip", "application/zip")
    st.caption("The bundle includes the Excel report, a printable visual report, CSV and JSON data.")


def screening_panel(runs):
    st.subheader("Choose your screening criteria")
    st.caption("Set limits for the properties you want to screen. The CSV below records these custom criteria. "
               "The Excel overview separately summarizes the four standard Lipinski reference criteria.")
    cols = st.columns(5)
    mw = cols[0].number_input("Max MW (g/mol)", min_value=0.0, value=500.0)
    logp = cols[1].number_input("Max LogP", value=5.0)
    hbd = cols[2].number_input("Max HBD", min_value=0, value=5)
    hba = cols[3].number_input("Max HBA", min_value=0, value=10)
    tpsa = cols[4].number_input("Max TPSA (Å²)", min_value=0.0, value=140.0)
    if runs:
        results = screen(runs, mw, logp, hbd, hba, tpsa)
        st.dataframe(results, width="stretch", hide_index=True)
        st.download_button("Download screening CSV", csv_bytes(results), "screening.csv", "text/csv")


st.markdown("""
<style>
.block-container {max-width:1260px;padding-top:2rem;padding-bottom:3rem}
h1,h2,h3 {letter-spacing:-.035em;color:#17354a}
[data-testid="stAppViewContainer"] {background:#f4f7fa}
[data-testid="stSidebar"] {background:#e8eff4;border-right:1px solid #d7e2e9}
[data-testid="stMetric"] {background:#fff;border:1px solid #dce6ed;padding:18px;border-radius:12px}
[data-testid="stMetricLabel"] {color:#5b7284}
[data-testid="stExpander"] {background:white;border-radius:12px;border:1px solid #dce6ed}
.stButton>button,.stDownloadButton>button {border-radius:8px}
.hero {background:#14364b;color:#f5fbff;border-radius:16px;padding:28px 32px;margin:4px 0 24px}
.hero h2 {color:white;margin:0 0 8px;font-size:30px}
.hero p {margin:0;color:#d3e4ee;line-height:1.6;max-width:780px}
.kicker {font-size:11px;letter-spacing:.18em;color:#477089;font-weight:700}
</style>
<div class="kicker">MOLECULEINSIGHT / RESEARCH WORKSPACE</div>
""", unsafe_allow_html=True)
st.title("Understand your molecule")
st.caption("Explore its structure, compare properties and review ADMET model estimates.")

public_mode = os.getenv("MI_PUBLIC_MODE", "0") == "1"
if "workspace" not in st.session_state:
    st.session_state.workspace = uuid4().hex if public_mode else "local-project"
workspace = st.session_state.workspace
try:
    store = get_store()
except Exception:
    st.error("The application cannot open its data directory. Set MI_DATA_DIR to a writable folder.")
    st.stop()
history = store.history(workspace)
imports = store.imported(workspace)
latest = latest_runs(history)
with st.sidebar:
    st.markdown("### Research workspace")
    page = st.radio("Open", ["Dashboard", "Analyze", "Batch", "Agent", "Compare & Screen",
                             "Import Results", "History & Reports", "Diagnostics", "About"], key="nav")
    run_predictions = st.checkbox("Run ADMET-AI predictions", value=True)
    st.caption("Turn off for a descriptor-only run.")
    if public_mode:
        st.caption("Session-isolated workspace. Download reports before closing this session.")
    else:
        st.caption("Local project history persists across restarts.")
    st.divider()
    st.caption("ADMET-AI · RDKit · PubChem")
    st.caption("Language-model planning is optional.")

if page == "Dashboard":
    columns = st.columns(4)
    for column, label, value in zip(columns,
        ["Analyzed structures", "Saved runs", "Runs with predictions", "Imported endpoints"],
        [len(latest), len(history), sum(bool(r["predictions"]) for r in history), len(imports)]):
        column.metric(label, value)
    st.markdown("""<div class="hero"><h2>Start with a compound. Build an analysis.</h2>
    <p>Search by name, PubChem ID or molecular structure. Review clearly labeled results,
    compare candidates and take your charts and data into a presentation.</p></div>""", unsafe_allow_html=True)
    actions = st.columns(3)
    for column, target, title, description in [
        (actions[0], "Analyze", "Analyze a compound", "Enter a name, CID or SMILES and confirm the structure."),
        (actions[1], "Batch", "Compare a compound set", "Upload molecular structures from a CSV file."),
        (actions[2], "Agent", "Use the workflow assistant", "Ask the assistant to run the analysis tools.")
    ]:
        with column:
            st.markdown(f"#### {title}")
            st.write(description)
            st.button("Open " + target, on_click=lambda page=target: st.session_state.update(nav=page))
    with st.expander("Preparing for a demonstration?"):
        st.write("Use Diagnostics → Test live PubChem lookup first. If it succeeds, enter a compound name or CID. "
                 "If lookup is unavailable, choose SMILES and paste the structure. "
                 "Offline reference mode contains five example compounds.")
    if latest:
        st.dataframe(pd.DataFrame([
            {"compound": r["compound"]["name"], "InChIKey": r["compound"]["inchikey"],
             "prediction endpoints": len(r["predictions"]), "analyzed": r["created_at"]} for r in latest
        ]), width="stretch", hide_index=True)
    st.caption(DISCLAIMER)

elif page == "Analyze":
    st.subheader("Analyze a compound")
    with st.form("prepare"):
        kind = st.selectbox("Input type", ["Name / CID", "SMILES", "Offline reference"])
        st.caption("Name / CID searches PubChem. SMILES accepts a molecular structure written as text. "
                   "Offline reference uses one of five bundled examples.")
        query = st.text_input("Compound name, CID or SMILES", placeholder="Enter the examiner's compound")
        submitted = st.form_submit_button("Preview structure", type="primary")
    if submitted:
        st.session_state.pop("prepared", None)
        st.session_state.pop("single_result", None)
        try:
            with st.spinner("Resolving structure…"):
                st.session_state.prepared = lookup_compound(query, kind)
        except Exception as exc:
            st.error(f"Structure retrieval failed. {exc}")
    record = st.session_state.get("prepared")
    if record:
        st.image(Draw.MolToImage(Chem.MolFromSmiles(record["descriptors"]["canonical_smiles"])), width=280)
        st.write(record["name"])
        st.code(record["descriptors"]["canonical_smiles"], language=None)
        st.caption(f'{record["inchikey"]} · {record["structure_source"]}')
        for warning in record["warnings"]:
            st.warning(warning)
        if st.button("Analyze confirmed structure", type="primary"):
            with st.spinner("Calculating descriptors and running prediction tools…"):
                st.session_state.single_result = run_analysis(record)
        if st.session_state.get("single_result"):
            display_results([st.session_state.single_result])

elif page == "Batch":
    st.subheader("Batch analysis")
    st.write("Upload a CSV with smiles and optional name columns. Each row is validated independently.")
    st.download_button("Download example compound CSV", (ROOT / "examples/compounds.csv").read_bytes(),
                       "example_compounds.csv", "text/csv")
    uploaded = st.file_uploader("Compound CSV", type="csv", key="batch_upload")
    if uploaded:
        digest = hashlib.sha256(uploaded.getvalue()).hexdigest()
        if st.session_state.get("batch_file_digest") != digest:
            st.session_state.pop("batch_results", None)
            st.session_state.pop("batch_errors", None)
            st.session_state.batch_file_digest = digest
        try:
            incoming = pd.read_csv(uploaded, dtype=str, keep_default_na=False)
            if "smiles" not in incoming or not 1 <= len(incoming) <= 50:
                raise ValueError("Supply 1–50 rows and a smiles column.")
            st.dataframe(incoming.head(50), width="stretch")
            if st.button("Analyze batch", type="primary"):
                results, errors, seen = [], [], set()
                progress = st.progress(0)
                for index, row in incoming.iterrows():
                    try:
                        record = prepare_structure(row["smiles"], row.get("name", f"Row {index + 1}"),
                                                   source=f"Compound CSV · {uploaded.name}")
                        if record["inchikey"] in seen:
                            raise ValueError("Duplicate structure in this batch. The first occurrence is retained.")
                        seen.add(record["inchikey"])
                        results.append(run_analysis(record))
                    except Exception as exc:
                        errors.append({"row": int(index) + 2, "error": str(exc)})
                    progress.progress((index + 1) / len(incoming))
                st.session_state.batch_results = results
                st.session_state.batch_errors = errors
            if "batch_errors" in st.session_state:
                if st.session_state.batch_errors:
                    errors = pd.DataFrame(st.session_state.batch_errors)
                    st.warning(f"{len(errors)} row(s) need review.")
                    st.dataframe(errors, hide_index=True)
                    st.download_button("Download batch errors", csv_bytes(errors), "batch_errors.csv", "text/csv")
                display_results(st.session_state.get("batch_results", []))
        except Exception as exc:
            st.error(f"Batch file could not be processed. {exc}")

elif page == "Agent":
    st.subheader("Molecular workflow agent")
    has_key = bool(setting("OPENAI_API_KEY") and setting("OPENAI_MODEL"))
    planner = st.selectbox("Planner", ["Local commands"] + (["Language model"] if has_key else []))
    st.caption("The agent resolves requests into bounded tool calls. All numerical results come from the analysis tools.")
    with st.expander("Supported requests and examples"):
        st.text(HELP)
        st.write("Configure OPENAI_API_KEY and OPENAI_MODEL to enable language-model planning. "
                 "The optional planner sends the request text to OpenAI.")
    if "agent_messages" not in st.session_state:
        st.session_state.agent_messages = []
    for message in st.session_state.agent_messages[-12:]:
        with st.chat_message(message["role"]):
            st.write(message["text"])
    prompt = st.chat_input("Try 'offline aspirin and curcumin' or 'compare'")
    if prompt:
        st.session_state.pop("agent_result", None)
        st.session_state.agent_messages.append({"role": "user", "text": prompt})
        with st.chat_message("user"):
            st.write(prompt)
        trace, results = [], []
        try:
            with st.spinner("Planning and executing the workflow…"):
                plan = llm_plan(prompt, setting("OPENAI_API_KEY"), setting("OPENAI_MODEL")) if planner == "Language model" else local_plan(prompt)
                trace.append({"tool": "plan", "result": plan})
                if plan["action"] == "analyze":
                    for query in plan["compounds"]:
                        try:
                            record = lookup_compound(query, plan["input_kind"])
                            trace.append({"tool": "resolve_structure", "query": query, "inchikey": record["inchikey"]})
                            result = run_analysis(record)
                            results.append(result)
                            trace.append({"tool": "predict_and_save", "run_id": result["run_id"],
                                          "status": result["prediction_status"], "endpoints": len(result["predictions"])})
                        except Exception as exc:
                            trace.append({"tool": "compound_error", "query": query, "error": str(exc)})
                    answer = "\n\n".join(summary(run) for run in results) or "No compounds could be analyzed. Review the tool trace."
                elif plan["action"] in {"compare", "report", "screen"}:
                    results = latest[:8]
                    answer = f'Prepared {plan["action"]} for {len(results)} saved structures.'
                else:
                    answer = HELP
            st.session_state.agent_messages.append({"role": "assistant", "text": answer})
            st.session_state.agent_result = {"trace": trace, "runs": results, "action": plan["action"]}
            with st.chat_message("assistant"):
                st.write(answer)
        except Exception as exc:
            st.error(f"Planner unavailable. Select Local commands to continue. {type(exc).__name__}")
    if st.session_state.get("agent_result"):
        result = st.session_state.agent_result
        with st.expander("Tool execution trace"):
            st.json(result["trace"])
        if result["action"] == "screen":
            screening_panel(result["runs"])
        else:
            display_results(result["runs"])

elif page == "Compare & Screen":
    st.subheader("Compare saved compounds")
    chosen = st.multiselect("Choose up to eight structures", [r["run_id"] for r in latest],
                           default=[r["run_id"] for r in latest[:4]], max_selections=8,
                           format_func=lambda key: next(
                               f'{r["compound"]["name"]} · {r["compound"]["inchikey"][:14]}' for r in latest if r["run_id"] == key))
    selected = [r for r in latest if r["run_id"] in chosen]
    display_results(selected)
    screening_panel(selected)

elif page == "Import Results":
    st.subheader("Import external prediction results")
    st.write("Import authentic SwissADME, ADMETlab or other platform exports after mapping them to the template. "
             "Match compounds by exact InChIKey.")
    st.download_button("Download prediction template", (ROOT / "examples/prediction_template.csv").read_bytes(),
                       "prediction_template.csv", "text/csv")
    platform_name = st.selectbox("Prediction source", ["SwissADME", "ADMETlab 3.0", "Other"])
    if platform_name == "Other":
        platform_name = st.text_input("Platform name")
    model_version = st.text_input("Platform version or export date")
    upload = st.file_uploader("Mapped prediction CSV", type="csv", key="prediction_upload")
    if upload:
        try:
            frame = pd.read_csv(upload, dtype=str, keep_default_na=False)
            if len(frame) > 10000:
                raise ValueError("Limit imports to 10,000 rows.")
            st.dataframe(frame.head(30), hide_index=True)
            if st.button("Validate and import", type="primary"):
                valid, errors = validate_import(frame, history, platform_name, model_version, upload.name)
                added = store.import_predictions(workspace, valid)
                st.success(f"Imported {added} new rows. Skipped {len(valid) - added} repeated predictions.")
                if errors:
                    st.dataframe(pd.DataFrame(errors), hide_index=True)
        except Exception as exc:
            st.error(str(exc))
    if imports:
        st.dataframe(pd.DataFrame(imports), hide_index=True)

elif page == "History & Reports":
    st.subheader("Saved analysis runs")
    if history:
        selected_ids = st.multiselect("Select runs for report", [r["run_id"] for r in history],
                                     default=[history[0]["run_id"]], max_selections=8,
                                     format_func=lambda key: next(
                                         f'{r["compound"]["name"]} · {r["created_at"]} · {key[:6]}'
                                         for r in history if r["run_id"] == key))
        display_results([r for r in history if r["run_id"] in selected_ids])
        if not public_mode and st.button("Create database backup"):
            with tempfile.TemporaryDirectory() as directory:
                backup = Path(directory) / "moleculeinsight_backup.db"
                store.backup(backup)
                st.session_state.backup_bytes = backup.read_bytes()
        if not public_mode and st.session_state.get("backup_bytes"):
            st.download_button("Download database backup", st.session_state.backup_bytes,
                               "moleculeinsight_backup.db", "application/octet-stream")
    else:
        st.info("Your saved runs will appear here.")

elif page == "Diagnostics":
    st.subheader("Installation and service checks")
    records = [{"component": "Python", "version": platform.python_version()}]
    for name in ["streamlit", "rdkit", "admet-ai", "torch", "chemprop"]:
        try:
            records.append({"component": name, "version": version(name)})
        except PackageNotFoundError:
            records.append({"component": name, "version": "Missing"})
    st.dataframe(pd.DataFrame(records), hide_index=True)
    st.write(f'Planner configuration · {"Available" if setting("OPENAI_API_KEY") and setting("OPENAI_MODEL") else "Local commands"}')
    if st.button("Run real model self-test"):
        try:
            with st.spinner("Loading models and predicting Aspirin…"):
                record = lookup_compound("aspirin", "Offline reference")
                predictions = get_engine().predict(record["descriptors"]["canonical_smiles"])
                st.success(f'ADMET-AI returned {len(predictions)} endpoints. InChIKey {record["inchikey"]}.')
                st.dataframe(pd.DataFrame(predictions), hide_index=True)
        except Exception as exc:
            st.error(f"Model self-test failed. {exc}")
    if st.button("Test live PubChem lookup"):
        try:
            result = lookup_compound("2244")
            st.success(f'PubChem returned {result["name"]} · {result["inchikey"]}')
        except Exception as exc:
            st.error(f"PubChem unavailable. {exc}")

else:
    st.subheader("About this release")
    st.write(DISCLAIMER)
    st.write("ADMET-AI supplies pre-trained predictions. RDKit supplies structural descriptors. "
             "The local command planner and optional language-model planner orchestrate the same analysis tools.")
    st.write("Each analysis saves the exact isomeric SMILES, InChIKey, source, RDKit version, model version "
             "and timestamp. The dedicated v3 database stores immutable runs.")
    st.write("Lipinski counts use MW >500, RDKit LogP >5, HBD >5 and HBA >10. "
             "QED is the RDKit quantitative estimate of druglikeness. Screening thresholds are configurable.")
    st.markdown("[ADMET-AI source and publication](https://github.com/swansonk14/admet_ai) · "
                "[RDKit documentation](https://www.rdkit.org/docs/) · "
                "[PubChem](https://pubchem.ncbi.nlm.nih.gov/) · "
                "[SwissADME](https://www.swissadme.ch/)")
