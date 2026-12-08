"""Local TerraDelta dashboard. Launch with streamlit run app.py from the repository root."""

import json
from pathlib import Path

import numpy as np
import rasterio
import streamlit as st
from matplotlib import colormaps
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from terradelta.config import load_config, overrides
from terradelta.demo_data import write_demo
from terradelta.pipeline import run

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="TerraDelta", layout="wide")
st.title("TerraDelta")
st.caption("Historical surface-water change · projected optical imagery")
configs = sorted(p for p in (ROOT/"configs").glob("*.toml") if p.name != "historical_example.toml")
choice = st.sidebar.selectbox("Configuration", [p.relative_to(ROOT).as_posix() for p in configs]+["Local path"])
raw = st.sidebar.text_input("Project-relative TOML path") if choice == "Local path" else choice
if choice == "configs/demo.toml" and not (ROOT/"data/demo/truth.tif").is_file():
    if st.button("Generate synthetic observations"):
        with st.spinner("Writing the seeded demo"):
            write_demo(ROOT/"data/demo")
        st.rerun()
    st.info("Generate the demo to inspect the synthetic flood.")
    st.stop()
try:
    cfg = load_config(ROOT/raw, root=ROOT)
except (ValueError, KeyError, OSError, TypeError) as exc:
    st.error(str(exc))
    st.stop()
with st.sidebar.form("settings-"+str(cfg.path)):
    mode = st.selectbox("Threshold mode", ("fixed", "otsu"), index=int(cfg.parameters.mode == "otsu"))
    threshold = st.number_input("Fixed threshold / Otsu fallback", value=float(cfg.parameters.threshold))
    size = (int(np.ceil(cfg.parameters.min_area_m2/cfg.resolution**2))
            if cfg.parameters.min_area_m2 else cfg.parameters.min_pixels)
    minimum = st.number_input("Minimum region (pixels)", 1, 2147483647, size)
    selected = st.selectbox("Backend", ("auto", "python", "cpp"))
    submit = st.form_submit_button("Run detection", type="primary")
if submit:
    try:
        with st.spinner("Aligning scenes and detecting change"):
            result = run(overrides(cfg, mode=mode, threshold=threshold, min_pixels=minimum,
                                   min_area_m2=None), selected)
            st.session_state["result"] = str(result)
            st.session_state["config"] = str(cfg.path)
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        st.error(str(exc))
        st.stop()
if st.session_state.get("config") != str(cfg.path):
    st.info("Choose settings and run detection to view results.")
    st.stop()
folder = Path(st.session_state["result"])
report = json.loads((folder/"report.json").read_text())
for message in report["warnings"]:
    st.warning(message)
columns = st.columns(4)
for col, label, value in zip(columns, ("New water", "Valid coverage", "Regions", "Threshold"),
                             (f"{report['new_water_km2']:.3g} km²", f"{report['valid_fraction']:.1%}",
                              report["component_count"], f"{report['threshold_decision']['threshold']:.4g}"),
                             strict=True):
    col.metric(label, value)
st.caption(f"{report['backend']} backend · {report['duration_seconds']['total_before_report_write']:.2f} s"
           f" · {report['grid']['crs']} · {report['grid']['resolution_m']:g} m grid")
left, right = st.columns(2)
for col, name, scene in zip((left, right), ("before", "after"), report["scenes"], strict=True):
    col.image(str(folder/f"{name}_rgb.png"), caption=f"{name.title()} · {scene['date']}", width="stretch")
st.image(str(folder/"change_overview.png"), caption="Temporal classes after region filtering")
fig = Figure(figsize=(11, 3.5), layout="constrained")
FigureCanvasAgg(fig)
for ax, name, title, limit in zip(fig.subplots(1, 3), ("mndwi_before", "mndwi_after", "delta_mndwi"),
                                  ("Before MNDWI", "After MNDWI", "Change in MNDWI"), (1, 1, 2), strict=True):
    with rasterio.open(folder/f"{name}.tif") as ds:
        a = ds.read(1, masked=True)
    cmap = colormaps["BrBG"].with_extremes(bad="#545861")
    im = ax.imshow(a, vmin=-limit, vmax=limit, cmap=cmap, interpolation="nearest")
    ax.set_title(title)
    ax.set_axis_off()
    fig.colorbar(im, ax=ax, shrink=.8, extend="both")
st.pyplot(fig)
st.caption("Index colors saturate at the displayed limits. Gray marks invalid pixels.")
a, b = st.columns(2)
a.download_button("Download report", (folder/"report.json").read_bytes(),
                  file_name="report.json", mime="application/json")
b.download_button("Download change map", (folder/"change_overview.png").read_bytes(),
                  file_name="change_overview.png", mime="image/png")
