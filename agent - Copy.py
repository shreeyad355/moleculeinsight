"""Bounded workflow agent. Optional LLM planning uses an explicit tool schema."""
import json
import os
import re
import requests

SCHEMA = {
    "type": "function", "name": "molecule_workflow",
    "description": "Plan a molecular analysis, comparison, screening, or report request.",
    "strict": True,
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["analyze", "compare", "screen", "report", "help"]},
            "compounds": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
            "input_kind": {"type": "string", "enum": ["Name / CID", "SMILES", "Offline reference"]},
        },
        "required": ["action", "compounds", "input_kind"], "additionalProperties": False
    }
}
HELP = """Try one of these commands.
• analyze aspirin and curcumin
• offline aspirin and caffeine
• smiles CC(=O)Oc1ccccc1C(=O)O
• compare
• screen
• report
The local planner supports these commands. Optional language-model planning supports freer wording.
Comparison, screening and reports use completed runs in this workspace."""


def validate_plan(plan):
    if not isinstance(plan, dict) or set(plan) != {"action", "compounds", "input_kind"}:
        raise ValueError("Planner returned an invalid workflow.")
    if plan["action"] not in {"analyze", "compare", "screen", "report", "help"}:
        raise ValueError("Unsupported workflow action.")
    if plan["input_kind"] not in {"Name / CID", "SMILES", "Offline reference"}:
        raise ValueError("Unsupported input type.")
    compounds = plan["compounds"]
    if not isinstance(compounds, list) or len(compounds) > 8 or any(
        not isinstance(item, str) or not item.strip() or len(item) > 4000 for item in compounds
    ):
        raise ValueError("Supply up to eight compound names, CIDs or structures.")
    if plan["action"] == "analyze" and not compounds:
        raise ValueError("Specify at least one compound to analyze.")
    return plan


def local_plan(prompt):
    prompt = prompt.strip()
    command, _, arguments = prompt.partition(" ")
    command = command.lower()
    actions = {"analyze": "analyze", "analyse": "analyze", "offline": "analyze", "smiles": "analyze",
               "compare": "compare", "screen": "screen", "report": "report", "help": "help"}
    if command not in actions:
        return {"action": "help", "compounds": [], "input_kind": "Name / CID"}
    kind = {"offline": "Offline reference", "smiles": "SMILES"}.get(command, "Name / CID")
    compounds = []
    if actions[command] == "analyze":
        # SMILES can contain commas in annotations; each SMILES uses a separate line.
        separator = r"[\n;]+" if kind == "SMILES" else r"\s+and\s+|[\n;,]+"
        compounds = [part.strip() for part in re.split(separator, arguments) if part.strip()]
    return validate_plan({"action": actions[command], "compounds": compounds, "input_kind": kind})


def llm_plan(prompt, api_key, model):
    if not api_key or not model:
        raise ValueError("Configure OPENAI_API_KEY and OPENAI_MODEL for language-model planning.")
    response = requests.post(
        "https://api.openai.com/v1/responses",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model, "store": False,
            "instructions": (
                "Translate the user's request into a molecule_workflow call. "
                "Never invent SMILES or compound identifiers. Use Name / CID for names. "
                "Choose offline only when explicitly requested. Comparison, screening and reports "
                "apply to the current workspace. Use help for unsupported requests. "
                "Do not provide clinical advice or change endpoint values."
            ),
            "input": prompt[:8000], "tools": [SCHEMA],
            "tool_choice": {"type": "function", "name": "molecule_workflow"},
            "parallel_tool_calls": False,
        }, timeout=(5, 45)
    )
    response.raise_for_status()
    calls = [item for item in response.json().get("output", [])
             if item.get("type") == "function_call" and item.get("name") == "molecule_workflow"]
    if len(calls) != 1:
        raise ValueError("The planner did not return a single supported workflow.")
    return validate_plan(json.loads(calls[0]["arguments"]))
