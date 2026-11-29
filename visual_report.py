"""Portable visual HTML report based entirely on recorded analysis values."""
import html

from explanations import PROPERTIES, rule_rows, endpoint_explanation


def _esc(value):
    return html.escape(str(value))


def bar_chart(runs, key, title, unit):
    values = []
    for index, run in enumerate(runs, 1):
        value = (sum(row["Result"] == "Within reference" for row in rule_rows(run["compound"]))
                 if key == "rules" else run["compound"]["descriptors"][key])
        values.append((f'{index}. {run["compound"]["name"]}', value))
    low, high = min(0, min(value for _, value in values)), max(0, max(value for _, value in values))
    if key == "rules":
        high = 4
    if low == high:
        high = low + 1
    width, left, plot = 620, 170, 390
    height = 70 + 34 * len(values)
    def x(value):
        return left + (value - low) / (high - low) * plot
    zero = x(0)
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{_esc(title)}">']
    for tick in [low, (low + high) / 2, high]:
        tick_x = x(tick)
        parts.append(f'<line x1="{tick_x}" x2="{tick_x}" y1="15" y2="{height-35}" stroke="#e0e8ef"/>')
        parts.append(f'<text x="{tick_x}" y="{height-12}" text-anchor="middle" fill="#607689" font-size="12">{tick:.2g}</text>')
    for index, (name, value) in enumerate(values):
        y = 20 + 34 * index
        start, end = min(zero, x(value)), max(zero, x(value))
        parts.append(f'<text x="{left-12}" y="{y+16}" text-anchor="end" fill="#234155" font-size="12">{_esc(name[:24])}</text>')
        parts.append(f'<rect x="{start}" y="{y}" width="{max(1,end-start)}" height="23" rx="3" fill="#197c91"/>')
        label_x = end + 5
        parts.append(f'<text x="{label_x}" y="{y+16}" fill="#234155" font-size="12">{value:.3g}</text>')
    parts.append("</svg>")
    return f'<article class="chart"><h3>{_esc(title)} <span>{_esc(unit)}</span></h3>{"".join(parts)}</article>'


def visual_html(runs):
    charts = "".join(bar_chart(runs, key, title, unit) for key, title, unit in [
        ("molecular_weight", "Molecular weight", "g/mol"), ("tpsa", "Polar surface area", "Å²"),
        ("logp", "Lipophilicity", "LogP"), ("rules", "Reference criteria met", "of 4")
    ])
    sections = []
    for index, run in enumerate(runs, 1):
        c, d = run["compound"], run["compound"]["descriptors"]
        properties = "".join(
            f'<tr><td>{_esc(label)}</td><td class="number">{d[key]:.3g}</td>'
            f'<td>{_esc(unit)}</td><td>{_esc(meaning)}</td></tr>'
            for key, (label, unit, meaning, _) in PROPERTIES.items()
        )
        rules = "".join(
            f'<tr><td>{_esc(row["Property"])}</td><td>{row["Value"]:.3g}</td>'
            f'<td>≤ {row["Reference maximum"]}</td><td>{_esc(row["Result"])}</td></tr>'
            for row in rule_rows(c)
        )
        predictions = "".join(
            f'<tr><td>{_esc(row["category"])}</td><td>{_esc(row["label"])}</td>'
            f'<td class="number">{row["value"]:.4g}</td><td>{_esc(row["unit"])}</td>'
            f'<td>{_esc(endpoint_explanation(row))}</td></tr>' for row in run["predictions"]
        )
        source = ""
        if run["predictions"]:
            p = run["predictions"][0]
            source = f'<p class="meta">Prediction source {_esc(p["platform"])} {_esc(p["model_version"])}</p>'
        else:
            source = f'<p class="notice">{_esc(run["prediction_error"])}</p>'
        warnings = f'<p class="notice">{_esc(" ".join(c["warnings"]))}</p>' if c["warnings"] else ""
        sections.append(
            f'<section><h2>{index}. {_esc(c["name"])}</h2><p class="meta">'
            f'{_esc(d["formula"])} · {_esc(c["inchikey"])}</p><p class="meta">'
            f'Structure source {_esc(c["structure_source"])} · RDKit {_esc(c["rdkit_version"])}<br>'
            f'Analyzed {_esc(run["created_at"])}</p>{warnings}'
            f'<h3>Molecular properties</h3><table><thead><tr><th>Property</th><th>Value</th>'
            f'<th>Unit</th><th>Meaning</th></tr></thead><tbody>{properties}</tbody></table>'
            f'<h3>Four reference criteria</h3><p>MW ≤500 g/mol, LogP ≤5, HBD ≤5, HBA ≤10.</p>'
            f'<table><thead><tr><th>Property</th><th>Value</th><th>Maximum</th><th>Result</th></tr>'
            f'</thead><tbody>{rules}</tbody></table><h3>ADMET model estimates</h3>{source}'
            f'<table><thead><tr><th>Area</th><th>Endpoint</th><th>Estimate</th><th>Unit</th>'
            f'<th>Meaning</th></tr></thead><tbody>{predictions}</tbody></table>'
            f'<p class="meta">Analyzed SMILES</p><p class="structure">{_esc(d["canonical_smiles"])}</p></section>'
        )
    return """<!doctype html><html><head><meta charset="utf-8"><title>MoleculeInsight screening report</title>
<style>
body{font:14px Arial,sans-serif;color:#234155;max-width:1200px;margin:40px auto;padding:0 24px;background:#f4f7fa}
header{border-bottom:2px solid #197c91;padding-bottom:18px}h1{font-size:30px;margin:8px 0}
h2{font-size:23px}h3{font-size:16px;color:#17354a}h3 span{font-weight:normal;color:#607689}
.kicker{font-size:11px;letter-spacing:2px;color:#197c91}.meta{color:#617486;font-size:12px;line-height:1.7}
.charts{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:24px 0}.chart,section{background:#fff;border:1px solid #dce6ed;border-radius:10px;padding:20px}
.chart svg{width:100%;display:block}.chart h3{margin:0 0 12px}section{margin:24px 0}
table{border-collapse:collapse;width:100%;font-size:12px}thead{background:#e9f0f5;text-align:left}
td,th{padding:9px 10px;border-bottom:1px solid #e3eaf0;vertical-align:top}tr{break-inside:avoid}
td.number{text-align:right;font-variant-numeric:tabular-nums}.structure{font:12px monospace;overflow-wrap:anywhere}
.notice{border-left:3px solid #cb942e;padding:10px 14px;background:#fff6e4}
@media(max-width:700px){.charts{grid-template-columns:1fr}}
@media print{body{background:white;margin:0;padding:0}.charts{break-inside:avoid}section{border:0;padding:0;break-before:page}.chart{border-color:#ddd}thead{display:table-header-group}}
</style></head><body><header><div class="kicker">MOLECULEINSIGHT / SCREENING REPORT</div>
<h1>Compound analysis</h1><p>Calculated structural properties and attributed ADMET model estimates.</p></header>
""" + f'<div class="charts">{charts}</div>' + (
        '<p class="meta">Each chart uses its own units. The four criteria describe structural screening limits. '
        'Classification probabilities refer to the class defined by each endpoint dataset. '
        'Model outputs support preliminary screening and require experimental validation.</p>'
    ) + "".join(sections) + "</body></html>"
