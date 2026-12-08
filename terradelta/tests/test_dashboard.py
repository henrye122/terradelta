from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_demo_dashboard(demo):
    """Exercise the explicit submit path and confirm displayed metrics come from the completed run."""
    root = demo.path.parent.parent
    app = root/"app.py"
    app.write_bytes((Path(__file__).resolve().parents[1]/"app.py").read_bytes())
    ui = AppTest.from_file(str(app), default_timeout=45).run()
    assert not ui.exception
    next(button for button in ui.button if button.label == "Run detection").click().run()
    assert not ui.exception and not ui.error
    values = {metric.label: metric.value for metric in ui.metric}
    assert values["New water"] == "0.307 km²"
    assert values["Regions"] == "1"
