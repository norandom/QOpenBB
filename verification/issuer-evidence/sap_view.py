"""Render a private, offline SAP evidence review for a Workspace HTML widget."""

import argparse
import json
from hashlib import sha256
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from qopenbb_data.modeling.service.evidence_store import FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate
from qopenbb_data.modeling.service.resolved_orchestrator import EVIDENCE_DIRECTORY, open_resolved_orchestrator
from sap_replay import OWNER, SAP, YEARS, annual, equity_yield, fingerprints, report_facts

LABELS = {
    "noncash_deferred_tax": "Deferred tax",
    "noncash_stock_compensation": "Equity-settled awards",
    "owc_trade_receivables": "Trade receivables",
    "acquisitions": "Acquisitions",
    "net_income": "Continuing profit",
    "discontinued_operations": "Discontinued profit",
    "owc_contract_liabilities": "Current contract liabilities",
}
NOTES = {
    "noncash_deferred_tax": "The FMP field equals total income tax expense in this capture. The report shows a deferred tax benefit. The difference equals current tax expense.",
    "noncash_stock_compensation": "The FMP amount matches both award classes combined. Adding cash-settled expense again would double count it. The comparison uses only the equity-settled charge in Note B.3.",
    "owc_trade_receivables": "The FY2025 provider balance matches trade and other receivables on page 213. The report comparison uses current net trade receivables only.",
    "acquisitions": "The FY2023 gap matches a separate derivative outflow on sales of businesses (p.157). Whether FMP grouped these lines is unconfirmed. Acquisitions stay outside FCF.",
    "net_income": "Profit from continuing operations is the starting line. It includes the share attributable to noncontrolling interests.",
    "discontinued_operations": "The method keeps the result from discontinued operations separate from continuing profit.",
    "owc_contract_liabilities": "Only current contract liabilities enter this comparison. Long-term balances remain outside this line.",
}


def amount(row):
    value = row.value.scaleb(row.context.scale - 6)
    if row.context.currency != "EUR" or value != value.to_integral_value():
        raise ValueError("This report view requires whole EUR millions")
    return int(value)


def compare(run, bundle, year):
    tables = {t.table_id: t.rows for t in run.inputs.tables}
    pages = {f.fact_id: f.page for f in bundle.report_facts}
    source = {f.fact_id: f for f in bundle.provider_facts}
    anchors = {(r.metric_id, r.observation_date): r for r in tables["anchors"]}
    points = {}
    for row in tables["house_lines"]:
        anchor = anchors.get((row.metric_id, row.observation_date))
        if row.capture != "provider_api" or anchor is None:
            continue
        name = row.metric_id.partition("@")[0]
        key = name, row.observation_date.year < year
        fact = source[row.record_id]
        if fact.provider != "fmp" or key in points or amount(row) != fact.value.scaleb(fact.scale - 6):
            raise ValueError("Unresolved provider identity or amount")
        points[key] = (amount(row), amount(anchor), pages[anchor.record_id], fact.metric_id)
    return points


def validate_reports(facts):
    if sorted(facts, key=lambda f: f.fact_id) != sorted(report_facts(), key=lambda f: f.fact_id):
        raise ValueError("Frozen SAP report observations do not match the reviewed annual reports")


def evaluate(bundle):
    validate_reports(bundle.report_facts)
    with TemporaryDirectory() as directory:
        root = Path(directory)
        FileEvidenceStore(root / EVIDENCE_DIRECTORY).save(bundle, OWNER)
        service = open_resolved_orchestrator(root, CapacityGate())
        years = [annual(service, bundle, year) for year in YEARS]
        result = equity_yield(service, bundle, *years[-1])
        runs = [run for _, run in years] + [result]
        messages = []
        for run, output_id in zip(runs, ["fcf"] * 3 + ["equity_fcf_yield"], strict=True):
            output = next(out for out in run.outputs if out.output_id == output_id)
            if output.status != "withheld":
                raise ValueError("This exception review expects withheld results")
            messages.append(output.reason)
        series = [compare(run, bundle, y) for (_, run), y in zip(years, YEARS, strict=True)]
        if len(series[0]) != 9 or any(rows.keys() != series[0].keys() for rows in series):
            raise ValueError("Expected the same nine independent comparisons in every year")
        return ({key: [rows[key] for rows in series] for key in series[0]}, messages,
                [(run.inputs.fingerprint(), fingerprints(run), [check.model_dump(mode="json", exclude_none=True)
                 for check in run.checks]) for run in runs])


def fmt(value, signed=False):
    return ("+" if signed and value > 0 else "") + f"{value:,}".replace("-", "−")


def cells(points):
    parts = []
    for provider, report, *_ in points:
        difference = provider - report
        mark = "gap" if difference else "same"
        parts.append(f'<td>{fmt(provider)}</td><td>{fmt(report)}</td><td class="{mark}">{fmt(difference, True)}</td>')
    return "".join(parts)


def chart(points):
    values = [v for pair in points for v in pair[:2]]
    low, high = min(0, *values), max(0, *values)
    span = high - low or 1
    step = 10 ** max(0, len(str(span)) - 2)
    tick = max(step, (span + 4 * step - 1) // (4 * step) * step)
    top, bottom = (high + tick - 1) // tick or int(low == 0), low // tick
    scale = 136 / ((top - bottom) * tick)
    zero = 23 + top * tick * scale
    marks = ['<svg viewBox="0 0 680 210" role="img" aria-label="FMP and report amounts by fiscal year in EUR millions">']
    for n in range(bottom, top + 1):
        y = zero - n * tick * scale
        marks.append(f'<path class="{"grid" if n else "axis"}" d="M66 {y}H668"/>'
                     f'<text x="58" y="{y+4}" text-anchor="end">{fmt(n*tick)}</text>')
    for i, (year, pair) in enumerate(zip(YEARS, points, strict=True)):
        x = 168 + i * 198
        marks.append(f'<text x="{x}" y="201" text-anchor="middle">FY{year}</text>')
        for offset, value, color in zip((-31, 31), pair[:2], ("fmp", "report"), strict=True):
            y = zero - value * scale
            marks.append(f'<rect class="{color}" data-value="{value}" x="{x+offset-27}" y="{min(y, zero)}" '
                         f'width="54" height="{abs(value)*scale}"><title>{year} {color.upper()} {fmt(value)}</title></rect>'
                         f'<text class="{color}" x="{x+offset}" y="{y+(-6 if value >= 0 else 15)}" '
                         f'text-anchor="middle">{fmt(value)}</text>')
    return "".join(marks) + "</svg>"


def write_app(root, html):
    root.mkdir(exist_ok=True, parents=True)
    widget = dict(name="Annual evidence", description="Frozen annual statement comparisons", type="html",
                  endpoint="review.html", category="Equity", gridData=dict(w=40, h=32), params=[])
    layout = [dict(i="annual_evidence", x=0, y=0, w=40, h=32)]
    app = dict(name="Issuer evidence", description="SAP SE annual cash flow review in EUR millions",
               allowCustomization=True, tabs={"Review": dict(id="Review", name="Review", layout=layout)})
    for name, value in (("widgets", {"annual_evidence": widget}), ("apps", [app])):
        (root / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n")
    (root / "review.html").write_text(html, encoding="utf-8")


def citation(year, page):
    url = f"https://www.sap.com/docs/download/investors/{year}/sap-{year}-integrated-report.pdf#page={page}"
    return f'<a href="{url}" target="_blank" rel="noopener noreferrer">FY{year} p.{page} ↗</a>'


def inspector(name, label, points):
    refs = " ".join(citation(y, point[2]) for y, point in zip(YEARS, points, strict=True))
    index = max((i for i, (a, b, *_) in enumerate(points) if a != b), default=-1)
    a, b = points[index][:2]
    return f'''<section class="pair">
    <article><h2><b>01</b>{label}<small class="legend"><i></i> FMP <i></i> SAP report</small></h2>
    {chart(points)}</article>
    <aside><h2><b>02</b>Source check <small>FY{YEARS[index]} · EUR m</small></h2>
    <div class="explain"><div class="equation">{fmt(a)} − ({fmt(b)}) = <strong>{fmt(a-b, True)}</strong></div>
    <p>{NOTES[name]}</p><code>FMP / {escape(points[index][3])}</code><div class="refs">{refs}</div></div></aside>
    </section>'''


def matrix(series):
    panels, rows, rules = [], [], []
    ordered = sorted(series, key=lambda key: (-max(abs(a-b) for a,b,*_ in series[key]), key))
    for i, key in enumerate(ordered):
        name, prior = key
        points = series[key]
        label = LABELS[name] + ((" · open" if prior else " · close") if name.startswith("owc_") else "")
        panels.append(inspector(name, label, points))
        rows.append(f'''<tr><th scope="row"><label><input id="line{i}" name="line" type="radio"
            {"checked" if i == 0 else ""}>{label}</label></th>{cells(points)}</tr>''')
        rules.append(f'main:has(#line{i}:checked) .pair:nth-child({i+1})' + '{display:grid}')
    cols = "".join(f'<th colspan="3" scope="colgroup">FY{y}</th>' for y in YEARS)
    fields = '<th>FMP</th><th>Report</th><th>Δ</th>' * 3
    return f'''<style>{"".join(rules)}</style><div class="panels">{"".join(panels)}</div>
    <section><h2><b>03</b>Statement comparison <small>Select a row to update the chart</small></h2>
    <div class="scroll" tabindex="0" role="region" aria-label="Statement observations">
    <table class="matrix"><thead><tr><th>EUR million</th>{cols}</tr><tr><th>Annual line</th>{fields}</tr></thead>
    <tbody>{"".join(rows)}</tbody></table></div></section>'''


def ledgers(checks):
    labels = [
        ("Continuing operating cash flow", [("As first published", "operating"), ("Interest received in operations", "received"),
         ("Interest paid in operations", "paid"), ("On FY2025 basis", "restated")],
         "Subtract both signed interest lines from the original amount. SAP moved receipts to investing and payments to financing in FY2025."),
        ("Share-based awards", [("Equity-settled expense", "equity"), ("Cash-settled expense", "cash"),
         ("Total expense", "total")], "Expense is distinct from cash paid. The FMP amount matches total expense."),
        ("Investment and leases", [("Combined asset purchases", "capex"), ("Lease principal", "lease")],
         "SAP combines tangible and intangible purchases. The method requires separate cash outflows and owned-asset depreciation."),
    ]
    sections = []
    for i, (title, items, note) in enumerate(labels):
        heads = "".join(f"<th>FY{y}</th>" for y in YEARS)
        rows = "".join(f'<tr><th>{label}</th>' + "".join(f'<td>{fmt(row[key])}</td>' for row in checks)
                       + "</tr>" for label, key in items)
        refs = " ".join(citation(y, data["awards_page" if i == 1 else "operating_page"])
                        for y, data in zip(YEARS, checks, strict=True))
        if i == 0:
            refs += " " + citation(2025, 219)
        sections.append(f'''<article><h2><b>0{i+4}</b>{title}</h2><table><thead><tr><th>EUR m</th>{heads}</tr></thead>
        <tbody>{rows}</tbody></table><p>{note}</p><div class="refs">{refs}</div></article>''')
    return '<div class="ledgers">' + "".join(sections) + '</div>'


def reviewed_checks(bundle, series):
    from sap_checks import report_checks

    checks = [report_checks(y) for y in YEARS]
    awards = series["noncash_stock_compensation", False]
    tax = series["noncash_deferred_tax", False]
    for year, row, payment, taxes in zip(YEARS, checks, awards, tax, strict=True):
        current = next(f for f in bundle.report_facts if f.metric_id == f"current_tax_expense@annual.{year}-12-31")
        if (payment[:2] != (row["total"], row["equity"]) or taxes[0]-taxes[1] != current.value.scaleb(current.scale-6)):
            raise ValueError("This capture does not support the SAP source explanations")
    if series["owc_trade_receivables", False][-1][:2] != (6675, 5790):
        raise ValueError("Unexpected FY2025 receivables comparison")
    if series["acquisitions", False][0][:2] != (-1259, -1168):
        raise ValueError("Unexpected FY2023 acquisitions comparison")
    return checks


def document(bundle, results, digest):
    series, messages, hashes = results
    checks = reviewed_checks(bundle, series)
    count = sum(a != b for points in series.values() for a, b, *_ in points)
    css = Path(__file__).with_name("sap_view.css").read_text()
    details = "".join(f'<details><summary>{label} · withheld</summary><p>{escape(reason)}</p>'
                      f'<code>Input SHA-256 {fingerprints[0]}</code></details>'
                      for label, reason, fingerprints in zip(["FY2023 FCF", "FY2024 FCF", "FY2025 FCF", "FY2025 equity yield"],
                                                              messages, hashes, strict=True))
    date = bundle.cutoff_for(SAP.listing_id).observation_date
    price = "Retrospective close" if bundle.issuer_market_values(SAP.entity_id) else "Close unavailable"
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>SAP SE | Annual evidence</title>
    <style>{css}</style></head><body><main>
    <header><span class="brand"><em></em>QOPENBB</span><strong>SAP.DE</strong> SAP SE
    <small>XETRA &nbsp; / &nbsp; IFRS &nbsp; / &nbsp; EUR m</small><span class="stamp">{price} · {date:%d %b %Y}</span></header>
    <div class="headline"><h1>Annual cash flow</h1><span>FY2023 to FY2025</span>
    <span class="status">FCF &amp; yield withheld</span><span>{count} differences / 27 checks</span></div>
    {matrix(series)}
    <div class="foot">Δ = FMP less SAP report · Signed amounts in EUR millions · Open and close refer to fiscal year balances</div>
    {ledgers(checks)}
    <section class="record"><h2><b>07</b>Withholding reasons <small>Frozen {bundle.frozen_at:%d %b %Y %H:%M UTC}</small></h2>
    {details}<code>Bundle SHA-256 {digest}</code></section></main></body></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    raw = args.bundle.read_bytes()
    bundle = EvidenceBundle.model_validate_json(raw)
    results = evaluate(bundle)
    if results != evaluate(bundle):
        raise ValueError("Frozen evidence did not reproduce")
    write_app(args.destination, document(bundle, results, sha256(raw).hexdigest()))


if __name__ == "__main__":
    main()
