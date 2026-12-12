"""Generate the private data connector for the fork's SAP review widget."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from sap_checks import operating_components
from sap_replay import SAP, YEARS
from sap_view import LABELS, NOTES, evaluate, reviewed_checks


def line(key, points):
    name, prior = key
    suffix = (" · open" if prior else " · close") if name.startswith("owc_") else ""
    return dict(id=name + ("_open" if prior else ""), label=LABELS[name] + suffix, note=NOTES[name],
                points=[dict(year=year, provider=a, report=b, page=page, field=field, delta=a-b)
                        for year, (a, b, page, field) in zip(YEARS, points, strict=True)])


def snapshot(raw):
    bundle = EvidenceBundle.model_validate_json(raw)
    series, messages, runs = evaluate(bundle)
    if (series, messages, runs) != evaluate(bundle):
        raise ValueError("The frozen observations did not reproduce")
    checks = reviewed_checks(bundle, series)
    ordered = sorted(series, key=lambda key: (-max(abs(a-b) for a, b, *_ in series[key]), key))
    results = []
    for index, (reason, (inputs, outputs, rules)) in enumerate(zip(messages, runs, strict=True)):
        output = "fcf" if index < 3 else "equity_fcf_yield"
        results.append(dict(output=output, year=YEARS[min(index, 2)], status="withheld", reason=reason,
                            inputs=inputs, fingerprint=outputs[output], rules=rules))
    return dict(version=1, issuer=SAP.listing_id, unit="EUR m", digest=sha256(raw).hexdigest(),
                close=str(bundle.cutoff_for(SAP.listing_id).observation_date) if bundle.issuer_market_values(SAP.entity_id) else None,
                frozen=bundle.frozen_at.isoformat(), lines=[line(key, series[key]) for key in ordered],
                checks=[dict(year=y, components=operating_components(y), **row) for y, row in zip(YEARS, checks, strict=True)], runs=results)


def write_connector(root, data):
    root.mkdir(exist_ok=True, parents=True, mode=0o700)
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    envelope = dict(payload=payload, sha256=sha256(payload.encode()).hexdigest())
    endpoint = "annual-" + envelope["sha256"]
    key = "sap_annual_review"
    layout = [dict(i=key, x=0, y=0, w=40, h=32)]
    widget = dict(name="Annual evidence", type="table", category="Equity", endpoint=endpoint + ".json",
                  description="SAP financial evidence for QOpenBB", params=[], gridData=dict(w=40, h=32))
    app = dict(name="Annual Review", description="Inspect annual cash flows and their verification steps",
               allowCustomization=True, tabs={"Review": dict(id="Review", name="Review", layout=layout)})
    for name, value in ((endpoint, envelope), ("widgets", {key: widget}), ("apps", [app])):
        path = root / f"{name}.json"
        encoded = (json.dumps(value) + "\n").encode()
        if path.exists():
            if path.read_bytes() != encoded:
                raise ValueError("Choose a new connector directory for a different frozen review")
            continue
        with path.open("xb") as target:
            path.chmod(0o600)
            target.write(encoded)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    write_connector(args.destination, snapshot(args.bundle.read_bytes()))
