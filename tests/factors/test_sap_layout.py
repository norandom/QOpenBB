"""Presentation checks use invented amounts and no network or private bundle."""

import json
from pathlib import Path

import pytest

MODULES = Path(__file__).resolve().parents[2] / "verification/issuer-evidence"


@pytest.fixture
def view(monkeypatch):
    monkeypatch.syspath_prepend(str(MODULES))
    import sap_view
    return sap_view


def test_chart_and_table_preserve_opposite_signs_and_zero(view):
    points = [(12, -3, 10), (0, 0, 11), (-8, 2, 12)]
    chart = view.chart(points)
    assert 'data-value="-3"' in chart and 'data-value="0"' in chart
    assert "−3" in view.cells(points)
    assert "+15" in view.cells(points)
    assert "−10" in view.cells(points)
    assert "0" in view.cells(points)


def test_app_binds_the_generated_document_only(view, tmp_path):
    view.write_app(tmp_path, "<html>example</html>")
    widget, = json.loads((tmp_path / "widgets.json").read_text()).values()
    app, = json.loads((tmp_path / "apps.json").read_text())
    item, = app["tabs"]["Review"]["layout"]
    assert item["i"] == "annual_evidence"
    assert widget["type"] == "html"
    assert (tmp_path / widget["endpoint"]).read_text() == "<html>example</html>"


@pytest.mark.parametrize("change", ["missing", "value", "page", "currency"])
def test_frozen_ledger_requires_the_reviewed_observations(view, change):
    facts = list(view.report_facts())
    view.validate_reports(facts)
    lease = next(f for f in facts if f.metric_id.startswith("lease_principal@"))
    facts.remove(lease)
    if change != "missing":
        replacements = dict(value=-1, page=1, currency="USD")
        facts.append(lease.model_copy(update={change: replacements[change]}))
    with pytest.raises(ValueError, match="Frozen SAP"):
        view.validate_reports(facts)


def test_native_connector_pins_the_snapshot_and_refuses_replacement(view, tmp_path):
    from hashlib import sha256
    from sap_workspace import write_connector

    data = {"issuer": "example"}
    write_connector(tmp_path, data)
    write_connector(tmp_path, data)
    widgets = json.loads((tmp_path / "widgets.json").read_text())
    app, = json.loads((tmp_path / "apps.json").read_text())
    item, = app["tabs"]["Review"]["layout"]
    widget = widgets[item["i"]]
    assert item["i"] == "sap_annual_review" and widget["type"] == "table"
    envelope = json.loads((tmp_path / widget["endpoint"]).read_text())
    assert json.loads(envelope["payload"]) == data
    assert sha256(envelope["payload"].encode()).hexdigest() == envelope["sha256"]
    assert widget["endpoint"] == f'annual-{envelope["sha256"]}.json'
    with pytest.raises(ValueError, match="new connector directory"):
        write_connector(tmp_path, {"issuer": "different"})
    assert json.loads((tmp_path / "widgets.json").read_text()) == widgets
