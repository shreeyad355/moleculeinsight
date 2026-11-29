"""Public deployment entry point. Execute the app on every Streamlit rerun."""
import os
import runpy
from pathlib import Path

os.environ["MI_PUBLIC_MODE"] = "1"
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
runpy.run_path(str(Path(__file__).resolve().with_name("app.py")), run_name="__main__")
