"""Run before a demonstration. Use --real to include actual model inference."""
import argparse
import io
import json
import tempfile
import zipfile
from pathlib import Path

from agent import local_plan
from chemistry import lookup_compound
from prediction import PredictionEngine
from storage import Store
from workflows import analyze, report_bundle


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--real", action="store_true", help="Run real ADMET-AI prediction for two references")
    parser.add_argument("--pubchem", action="store_true", help="Also test live PubChem access")
    args = parser.parse_args()
    engine = PredictionEngine() if args.real else None
    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder) / "test.db")
        runs = []
        for name in ("aspirin", "curcumin"):
            record = lookup_compound(name, "Offline reference")
            run = analyze(record, lambda: engine, store, "self-test", run_model=args.real)
            if args.real and len(run["predictions"]) < 30:
                raise RuntimeError(f"Prediction failed for {name}: {run['prediction_error']}")
            runs.append(run)
            print(f"PASS {name}: {record['inchikey']}; {len(run['predictions'])} predicted endpoints", flush=True)
        assert local_plan("offline aspirin and curcumin")["compounds"] == ["aspirin", "curcumin"]
        with zipfile.ZipFile(io.BytesIO(report_bundle(runs))) as archive:
            assert len(json.loads(archive.read("analysis.json"))["runs"]) == 2
        print("PASS storage, command planning and report bundle", flush=True)
    if args.pubchem:
        record = lookup_compound("2244")
        print(f"PASS live PubChem: {record['inchikey']}", flush=True)


if __name__ == "__main__":
    main()
