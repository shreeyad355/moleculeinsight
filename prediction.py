"""Local ADMET-AI adapter with versioned endpoint metadata."""
import math
from importlib.metadata import version
from importlib.resources import files
from threading import Lock

import pandas as pd


class PredictionEngine:
    def __init__(self):
        from admet_ai import ADMETModel

        self.version = version("admet-ai")
        self.lock = Lock()
        resource = files("admet_ai").joinpath("resources", "data", "admet.csv")
        with resource.open(encoding="utf-8") as handle:
            self.metadata = pd.read_csv(handle).fillna("").set_index("id").to_dict("index")
        self.model = ADMETModel(include_physchem=False, drugbank_path=None, num_workers=0)

    def predict(self, smiles):
        with self.lock:
            values = self.model.predict(smiles=smiles)
        if not isinstance(values, dict) or not values:
            raise ValueError("The prediction model returned no endpoint values.")
        rows = []
        for endpoint, value in values.items():
            if not math.isfinite(float(value)):
                continue
            meta = self.metadata.get(endpoint, {})
            classification = meta.get("task_type") == "classification"
            rows.append({
                "endpoint": endpoint, "label": meta.get("name", endpoint),
                "value": float(value), "unit": "probability (0–1)" if classification else meta.get("units", ""),
                "category": meta.get("category", "Uncategorized"),
                "task_type": meta.get("task_type", ""), "platform": "ADMET-AI",
                "model_version": self.version, "reference": meta.get("url", ""),
            })
        if not rows:
            raise ValueError("The prediction model returned no finite values.")
        return rows
