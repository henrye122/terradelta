"""Cloud-friendly review of the archived real Sentinel-2 case.

This viewer reads small files committed to Git. The full local analysis stays in
app.py because its prepared source rasters are intentionally absent from GitHub.
"""

import csv
import json
from pathlib import Path

import streamlit as st


ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "docs" / "verification" / "real_data"
REPORT = json.loads((EVIDENCE / "report.json").read_text(encoding="utf-8"))
with (EVIDENCE / "components.csv").open(encoding="utf-8", newline="") as stream:
    COMPONENTS = list(csv.DictReader(stream))

st.set_page_config(page_title="TerraDelta | Satellite water change", page_icon="🌊", layout="wide")

st.title("TerraDelta")
st.caption("Satellite surface-water change | Forli, Italy | Sentinel-2 Level-2A")
st.info(
    "This is an archived, read-only result from a real pair of observations. "
    "The online viewer does not download satellite scenes or rerun the detector. "
    "The full analysis runs locally with prepared source data."
)

before, after = REPORT["scenes"]
st.write(
    f"**Question:** Where did the optical water signal change between **{before['date']}** "
    f"and **{after['date']}** in the studied area?"
)

one, two, three, four = st.columns(2) + st.columns(2)
one.metric("Candidate new water", f"{REPORT['new_water_km2']:.4f} km²")
two.metric("Valid coverage", f"{REPORT['valid_fraction']:.2%}")
three.metric("New-water pixels", f"{REPORT['class_counts']['2']:,}")
four.metric("Connected regions", f"{REPORT['component_count']:,}")

overview, method, details = st.tabs(["Map and imagery", "How it works", "Numbers and provenance"])

with overview:
    st.subheader("Observed change classes")
    st.image(str(EVIDENCE / "change_overview.png"), use_container_width=True)
    st.caption(
        "Turquoise is candidate new water. Dark gray is invalid coverage, not dry land. "
        "The map shows analysis rows and columns; the GeoTIFF contains geographic coordinates."
    )
    left, right = st.columns(2)
    with left:
        st.image(str(EVIDENCE / "before_rgb.png"), caption=f"Before: {before['date']}",
                 use_container_width=True)
    with right:
        st.image(str(EVIDENCE / "after_rgb.png"), caption=f"After: {after['date']}",
                 use_container_width=True)
    st.warning(
        "This is an unvalidated optical change estimate. Cloud and other exclusions leave "
        f"{REPORT['invalid_pixels']:,} of {REPORT['total_pixels']:,} cells unmeasured. "
        "The images are 30 days apart; this map does not represent peak flood extent."
    )

with method:
    st.subheader("From satellite bands to a map")
    st.markdown(
        "1. Align five calibrated bands from both dates to the same 20 m projected grid.\n"
        "2. Remove cloud, shadow, missing data and other excluded scene classes.\n"
        "3. Compute **MNDWI = (green - SWIR1) / (green + SWIR1)** for each date.\n"
        "4. Mark a new-water candidate when MNDWI crosses above the shared threshold "
        "and increases by at least the minimum amount.\n"
        "5. Keep connected candidate groups with at least the minimum number of pixels. "
        "Multiply their pixel count by the projected area per pixel."
    )
    p = REPORT["parameters"]
    st.write(
        f"**Settings used:** {p['mode']} threshold {p['threshold']:g}; "
        f"minimum increase {p['delta_min']:g}; at least {p['min_pixels']} pixels per region; "
        f"{p['connectivity']}-neighbor connectivity. "
        "The documented result used the C++ numerical backend."
    )
    st.markdown(
        "The Python reference and C++ implementation produced the same class code "
        "for all 256,452 cells in this pair. That checks software agreement, "
        "not real-world classification accuracy."
    )

with details:
    st.subheader("What the numbers mean")
    st.write(
        f"The grid contains **{REPORT['total_pixels']:,}** cells. "
        f"**{REPORT['valid_pixels']:,}** ({REPORT['valid_fraction']:.2%}) are usable on both dates. "
        f"Each cell covers {REPORT['grid']['pixel_area_m2']:g} m², so "
        f"{REPORT['class_counts']['2']:,} × {REPORT['grid']['pixel_area_m2']:g} = "
        f"{REPORT['new_water_m2']:,.0f} m² of candidate new water within the valid area."
    )
    names = REPORT["legend"]
    st.table([{"Class": code, "Meaning": label, "Pixels": REPORT["class_counts"][code]}
              for code, label in names.items()])
    st.subheader("Retained regions")
    st.dataframe(COMPONENTS, hide_index=True, use_container_width=True)
    for warning in REPORT["warnings"]:
        st.warning(warning)
    st.caption(
        "Product IDs, acquisition details, input hashes, source attribution and processing "
        "metadata are included with the linked case study and manifests. "
        "No independent flood labels were used, so precision and recall are unknown."
    )
    a, b = st.columns(2)
    a.download_button("Download report.json", (EVIDENCE / "report.json").read_bytes(),
                      file_name="report.json", mime="application/json")
    b.download_button("Download georeferenced change map", (EVIDENCE / "change_classes.tif").read_bytes(),
                      file_name="change_classes.tif", mime="image/tiff")

st.divider()
st.markdown(
    "**Explore the work:** [Case study and limitations]"
    "(https://github.com/henrye122/terradelta/blob/main/docs/real_data_case.md) · "
    "[Code, installation and local run instructions]"
    "(https://github.com/henrye122/terradelta#readme)"
)
st.caption("Contains modified Copernicus Sentinel data (2023). Event context: Copernicus EMSR664.")
