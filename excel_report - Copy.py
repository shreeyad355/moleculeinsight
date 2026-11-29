"""Populate the authored XLSX report template using standard OOXML.

The template's layout, formulas, chart objects and styles are authored with the
artifact spreadsheet tool. Runtime hydration preserves those objects, updates
typed source cells and chart caches, and runs without Node or Excel on the host.
"""
import io
import math
from datetime import datetime, timezone
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from explanations import PROPERTIES, endpoint_explanation

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
CHART = "http://schemas.openxmlformats.org/drawingml/2006/chart"
S = {"s": NS}
C = {"c": CHART}
ET.register_namespace("", NS)


def _tag(name):
    return f"{{{NS}}}{name}"


def _text_cell(address, value, style):
    attributes = {"r": address}
    if style is not None:
        attributes["s"] = style
    cell = ET.Element(_tag("c"), attributes)
    if isinstance(value, dict) and "formula" in value:
        ET.SubElement(cell, _tag("f")).text = value["formula"].lstrip("=")
        ET.SubElement(cell, _tag("v")).text = str(value["cached"])
    elif isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value):
        ET.SubElement(cell, _tag("v")).text = str(value)
    elif value is not None:
        cell.set("t", "inlineStr")
        ET.SubElement(ET.SubElement(cell, _tag("is")), _tag("t")).text = str(value)
    return cell


def _column(number):
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def _populate(xml, rows, first_row=7):
    root = ET.fromstring(xml)
    data = root.find("s:sheetData", S)
    prototype = data.find(f"s:row[@r='{first_row}']", S)
    styles = {}
    if prototype is not None:
        styles = {re.sub(r"\d", "", cell.get("r")): cell.get("s") for cell in prototype}
    for row in list(data):
        if int(row.get("r")) >= first_row:
            data.remove(row)
    for row_index, values in enumerate(rows, first_row):
        row = ET.SubElement(data, _tag("row"), {"r": str(row_index), "ht": "25", "customHeight": "1"})
        for col_index, value in enumerate(values, 1):
            col = _column(col_index)
            row.append(_text_cell(f"{col}{row_index}", value, styles.get(col)))
    last = max(first_row, first_row + len(rows) - 1)
    cols = max((len(row) for row in rows), default=1)
    dimension = root.find("s:dimension", S)
    if dimension is not None:
        dimension.set("ref", f"A1:{_column(cols)}{last}")
    for conditional in root.findall("s:conditionalFormatting", S):
        reference = conditional.get("sqref", "")
        conditional.set("sqref", re.sub(r"([A-Z]+)7:[A-Z]+8", lambda m: f"{m.group(1)}7:{m.group(1)}{last}", reference))
    auto_filter = root.find("s:autoFilter", S)
    if auto_filter is not None:
        root.remove(auto_filter)
    auto_filter = ET.Element(_tag("autoFilter"), {"ref": f"A6:{_column(cols)}{last}"})
    # OOXML worksheet order places autoFilter after sheetData and preceding
    # conditional formatting / drawing elements.
    data_index = list(root).index(data)
    root.insert(data_index + 1, auto_filter)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _chart(xml, source_cells, compound_count):
    root = ET.fromstring(xml)
    for ref_type, cache_type in (("strRef", "strCache"), ("numRef", "numCache")):
        for reference in root.findall(f".//c:{ref_type}", C):
            formula = reference.find("c:f", C)
            if formula is None or not formula.text:
                continue
            match = re.fullmatch(r"'?([^'!]+)'?!\$([A-Z]+)\$7:\$\2\$\d+", formula.text)
            if not match:
                continue
            sheet, column = match.groups()
            formula.text = f"'{sheet}'!${column}$7:${column}${6 + compound_count}"
            cache = reference.find(f"c:{cache_type}", C)
            if cache is not None:
                reference.remove(cache)
            cache = ET.SubElement(reference, f"{{{CHART}}}{cache_type}")
            if ref_type == "numRef":
                ET.SubElement(cache, f"{{{CHART}}}formatCode").text = "General"
            ET.SubElement(cache, f"{{{CHART}}}ptCount", {"val": str(compound_count)})
            for index in range(compound_count):
                value = source_cells.get((sheet, f"{column}{index + 7}"))
                if isinstance(value, dict):
                    value = value["cached"]
                if value is None:
                    continue
                point = ET.SubElement(cache, f"{{{CHART}}}pt", {"idx": str(index)})
                ET.SubElement(point, f"{{{CHART}}}v").text = str(value)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def report_xlsx(runs, imports=()):
    if not runs:
        raise ValueError("Select at least one analysis run.")
    template = Path(__file__).with_name("assets") / "report_template.xlsx"
    properties, predictions, overview = [], [], []
    for run in runs:
        c, d = run["compound"], run["compound"]["descriptors"]
        properties.append([
            c["name"], d["molecular_weight"], d["logp"], d["tpsa"],
            d["hbd"], d["hba"], d["rotatable_bonds"], d.get("qed"),
            c["inchikey"], d["formula"], d["canonical_smiles"], c["structure_source"],
            c["rdkit_version"], run["run_id"],
        ])
        for row in run["predictions"]:
            predictions.append([
                c["name"], run["run_id"], c["inchikey"], row["category"], row["label"],
                row["value"], row["unit"], endpoint_explanation(row), row["platform"],
                row["model_version"], row["reference"], row["endpoint"],
            ])
    selected_keys = {run["compound"]["inchikey"] for run in runs}
    for row in imports:
        if row["inchikey"] not in selected_keys:
            continue
        imported_value = row["value"]
        try:
            number = float(imported_value)
            if math.isfinite(number):
                imported_value = number
        except (TypeError, ValueError):
            pass
        predictions.append([
            row.get("compound", ""), "external-import", row["inchikey"], "Imported",
            row["endpoint"], imported_value, row["unit"], "Imported platform result",
            row["platform"], row["model_version"], row.get("source_file", ""), row["endpoint"],
        ])
    final_prediction_row = max(7, 6 + len(predictions))
    for index, run in enumerate(runs, 7):
        c, d = run["compound"], run["compound"]["descriptors"]
        formula = (
            f'=IF(Properties!B{index}<=Guide!$B$6,1,0)+IF(Properties!C{index}<=Guide!$B$7,1,0)'
            f'+IF(Properties!E{index}<=Guide!$B$8,1,0)+IF(Properties!F{index}<=Guide!$B$9,1,0)'
        )
        met = sum(d[key] <= limit for key, limit in [
            ("molecular_weight", 500), ("logp", 5), ("hbd", 5), ("hba", 10)
        ])
        overview.append([
            c["name"], {"formula": formula, "cached": met},
            {"formula": f'=COUNTIFS(Predictions!$B$7:$B${final_prediction_row},Properties!N{index})',
             "cached": len(run["predictions"])},
            "Complete" if run["predictions"] else "Unavailable",
            " ".join(c["warnings"]) or "No structure warnings detected",
            (datetime.fromisoformat(run["created_at"]).astimezone(timezone.utc).replace(tzinfo=None) - datetime(1899, 12, 30)).total_seconds() / 86400,
        ])
    all_rows = {"Summary": overview, "Properties": properties, "Predictions": predictions}
    source_cells = {
        (sheet, f"{_column(col)}{row_number}"): value
        for sheet, rows in all_rows.items()
        for row_number, row in enumerate(rows, 7) for col, value in enumerate(row, 1)
    }
    sheet_paths = {"xl/worksheets/sheet1.xml": "Summary",
                   "xl/worksheets/sheet3.xml": "Properties",
                   "xl/worksheets/sheet4.xml": "Predictions"}
    output = io.BytesIO()
    with zipfile.ZipFile(template) as source, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as destination:
        for name in source.namelist():
            content = source.read(name)
            if name in sheet_paths:
                content = _populate(content, all_rows[sheet_paths[name]])
            elif re.fullmatch(r"xl/(?:drawings/)?charts/chart\d+\.xml", name):
                content = _chart(content, source_cells, min(8, len(runs)))
            elif name == "xl/workbook.xml":
                root = ET.fromstring(content)
                calc = root.find("s:calcPr", S)
                if calc is None:
                    calc = ET.SubElement(root, _tag("calcPr"))
                calc.set("fullCalcOnLoad", "1")
                calc.set("forceFullCalc", "1")
                content = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            destination.writestr(name, content)
    return output.getvalue()
