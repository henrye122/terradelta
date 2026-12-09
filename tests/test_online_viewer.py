"""The public viewer must render from committed evidence alone."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_online_viewer_renders_archived_case():
    app = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    ui = AppTest.from_file(str(app), default_timeout=20).run()
    assert not ui.exception and not ui.error
    values = {item.label: item.value for item in ui.metric}
    assert values["Candidate new water"] == "0.2236 km²"
    assert values["Valid coverage"] == "55.13%"
    assert values["Connected regions"] == "10"
