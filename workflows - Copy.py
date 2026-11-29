"""Analysis orchestration, validated imports, comparison and portable reports."""
import html
import io
import json
import math
import re
import zipfile

import pandas as pd

from chemistry import DESCRIPTOR_UNITS
from excel_report import report_xlsx
from visual_report import visual_html

DISCLAIMER = ("Preliminary in-silico research screening. Endpoint predictions depend on the model's "
              "training data and applicability. Compound efficacy and clinical safety require separate validation.")


def analyze(record, engine, store, workspace, run_model=True):
    predictions, error = [], ""
    if run_model:
        try:
            predictions = engine().predict(record["descriptors"]["canonical_smiles"])
        except Exception as exc:
            import logging
            logging.getLogger(__name__).exception("Prediction unavailable")
            error = f"{type(exc).__name__}: model unavailable. Check Diagnostics and retry."
    else:
        error = "Descriptor-only run selected."
    return store.save(workspace, record, predictions, error)


def comparison_rows(runs, imports=()):
    rows = []
    for run in runs:
        compound = run["compound"]
        common = {
            "run_id": run["run_id"], "created_at": run["created_at"],
            "compound": compound["name"], "cid": compound["cid"], "inchikey": compound["inchikey"],
            "canonical_smiles": compound["descriptors"]["canonical_smiles"],
            "structure_source": compound["structure_source"],
        }
        for key, value in compound["descriptors"].items():
            if key in {"canonical_smiles", "formula"}:
                continue
            rows.append({**common, "kind": "Calculated descriptor", "endpoint": key, "value": value,
                         "unit": DESCRIPTOR_UNITS.get(key, ""), "platform": "RDKit",
                         "model_version": compound["rdkit_version"], "category": "Physicochemical"})
        for row in run["predictions"]:
            rows.append({**common, "kind": "Model prediction", **row})
    keys = {run["compound"]["inchikey"] for run in runs}
    for row in imports:
        if row["inchikey"] in keys:
            rows.append({"kind": "Imported prediction", **row})
    return pd.DataFrame(rows)


def screen(runs, max_mw=500.0, max_logp=5.0, max_hbd=5, max_hba=10, max_tpsa=140.0):
    results = []
    limits = {"molecular_weight": max_mw, "logp": max_logp, "hbd": max_hbd,
              "hba": max_hba, "tpsa": max_tpsa}
    for run in runs:
        compound = run["compound"]
        failed = [key for key, limit in limits.items() if compound["descriptors"][key] > limit]
        results.append({"compound": compound["name"], "inchikey": compound["inchikey"],
                        "criteria_met": len(limits) - len(failed), "criteria_total": len(limits),
                        "passes_selected_criteria": not failed, "exceeded": ", ".join(failed)})
    return pd.DataFrame(results)


def validate_import(frame, runs, platform, model_version, source_file):
    if not platform.strip() or not model_version.strip():
        raise ValueError("Supply the platform and version or export date.")
    required = {"inchikey", "endpoint", "value", "unit"}
    if not required.issubset(frame.columns):
        raise ValueError("CSV needs inchikey, endpoint, value and unit columns.")
    known = {run["compound"]["inchikey"]: run["compound"]["name"] for run in runs}
    valid, errors = [], []
    for index, row in frame.fillna("").iterrows():
        key, endpoint, unit = str(row["inchikey"]).strip(), str(row["endpoint"]).strip(), str(row["unit"]).strip()
        value = str(row["value"]).strip()
        reason = ""
        if key not in known:
            reason = "InChIKey is absent from this workspace. Analyze the compound first."
        elif not endpoint or not value or not unit:
            reason = "Endpoint, value and unit are required. Use 'dimensionless' for unitless endpoints."
        elif value.lower() in {"nan", "inf", "-inf", "infinity", "null", "none"}:
            reason = "The value is missing or non-finite."
        else:
            try:
                if not math.isfinite(float(value)):
                    reason = "The value is non-finite."
            except ValueError:
                pass  # Authentic categorical platform outputs are retained as text.
        if reason:
            errors.append({"row": int(index) + 2, "error": reason})
        else:
            valid.append({"inchikey": key, "compound": known[key], "endpoint": endpoint, "value": value,
                          "unit": unit, "platform": platform.strip(), "model_version": model_version.strip(),
                          "source_file": source_file, "category": "Imported"})
    return valid, errors


def csv_bytes(frame):
    # Prevent spreadsheet applications from evaluating untrusted text as formulas.
    safe = frame.copy()
    for column in safe.select_dtypes(include=["object", "string"]).columns:
        safe[column] = safe[column].map(
            lambda value: "'" + value if isinstance(value, str) and
            value.lstrip().startswith(("=", "+", "-", "@")) else value)
    return safe.to_csv(index=False).encode("utf-8-sig")


def summary(run):
    compound, rows = run["compound"], run["predictions"]
    d = compound["descriptors"]
    text = (f'{compound["name"]} · {compound["inchikey"]}\n\n'
            f'Molecular weight {d["molecular_weight"]} g/mol; RDKit LogP {d["logp"]}; '
            f'TPSA {d["tpsa"]} Å²; HBD {d["hbd"]}; HBA {d["hba"]}. '
            f'Lipinski violations {d["lipinski_violations"]}.\n\n')
    if rows:
        text += (f'{len(rows)} predicted endpoints from {rows[0]["platform"]} '
                 f'{rows[0]["model_version"]}. View endpoint definitions and units before interpretation.')
    else:
        text += f'ADMET predictions unavailable. {run["prediction_error"]}'
    if compound["warnings"]:
        text += "\n\nStructure review — " + " ".join(compound["warnings"])
    return text


def report_bundle(runs, imports=()):
    frame = comparison_rows(runs, imports)
    metadata = {
        "application": "MoleculeInsight 3.1", "scope": DISCLAIMER,
        "runs": runs, "imported_predictions": list(imports)
    }
    html_report = visual_html(runs)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("analysis.xlsx", report_xlsx(runs, imports))
        archive.writestr("analysis.csv", csv_bytes(frame))
        archive.writestr("analysis.json", json.dumps(metadata, indent=2, ensure_ascii=False, allow_nan=False))
        archive.writestr("report.html", html_report)
    return output.getvalue()
