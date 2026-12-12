"""Publish an immutable three-issuer review from QOpenBB's captured annual evidence."""

import argparse
import json
import os
import subprocess
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from qopenbb_data.modeling.service.issuer_bootstrap import installed_issuer_methods
import sap_replay
import sap_workspace
from source_receipts import verify_sources

HERE = Path(__file__).resolve().parent
GUIDE = HERE.parents[1] / "docs" / "annual-cash-flow.md"
METHODS = ("issuer_annual_fcf@1", "issuer_equity_fcf_yield@1", "issuer_fcf_valuation@1")
LISTINGS = {
    "SAP.DE": ("listing:sap-de", "ifrs", "EUR", "XETRA", "12-31"),
    "META": ("listing:meta", "us_gaap", "USD", "NASDAQ", "12-31"),
    "MSFT": ("listing:msft", "us_gaap", "USD", "NASDAQ", "06-30"),
}


def guide():
    source = GUIDE.read_bytes()
    _, bindings = installed_issuer_methods()
    for method in METHODS:
        if tuple(method.split("@")) not in bindings or f"`{method}`".encode() not in source:
            raise ValueError(f"Undocumented or unregistered method {method}")
    html = subprocess.run(["node", str(HERE / "render_method.mjs")], input=source,
                          capture_output=True, check=True).stdout
    return source, html


def capture(directory, origin, cutoff):
    import us_review

    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    for symbol in LISTINGS:
        bundle = (sap_replay.capture(origin, cutoff) if symbol == "SAP.DE"
                  else us_review.capture(symbol, origin, cutoff))
        (directory / f"{symbol}.json").write_text(bundle.model_dump_json(), encoding="utf-8")


def project(directory, symbol, cutoff, receipts):
    import us_review

    raw = (directory / f"{symbol}.json").read_bytes()
    bundle = EvidenceBundle.model_validate_json(raw)
    listing, = bundle.listings
    identifier, standard, currency, exchange, end = LISTINGS[symbol]
    if (listing.symbol, listing.listing_id, listing.accounting_standard, listing.reporting_currency,
        listing.exchange, bundle.cutoff_for(identifier).observation_date) != (
            symbol, identifier, standard, currency, exchange, cutoff):
        raise ValueError(f"Listing or cutoff mismatch for {symbol}")
    years = list(range(listing.fiscal_year_end.year - 2, listing.fiscal_year_end.year + 1))
    ends = [f"{year}-{end}" for year in years]
    if symbol == "SAP.DE":
        view = sap_workspace.snapshot(raw)
        view.update(symbol=symbol, name="SAP SE", standard="IFRS", exchange=exchange,
                    years=list(sap_replay.YEARS), periodEnds=[f"{y}-12-31" for y in sap_replay.YEARS])
    else:
        view = us_review.snapshot(raw, symbol)
        verify_sources(receipts, symbol, view)
    expected = dict(symbol=symbol, issuer=identifier, exchange=exchange, unit=f"{currency} m",
                    standard="IFRS" if standard == "ifrs" else "US GAAP", years=years,
                    periodEnds=ends, digest=sha256(raw).hexdigest())
    if any(view.get(k) != v for k, v in expected.items()) or str(listing.fiscal_year_end) != ends[-1]:
        raise ValueError(f"Projected statement identity mismatch for {symbol}")
    return view


def publish(directory, target, cutoff, receipts):
    source, html = guide()
    method = sha256(source).hexdigest()
    data = dict(version=2, methods=METHODS, guide=method, renderedGuide=sha256(html).hexdigest(), cutoff=cutoff.isoformat(),
                reviews=[project(directory, symbol, cutoff, receipts) for symbol in LISTINGS])
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    key = sha256(payload.encode()).hexdigest()
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target) as tmp:
        stage = Path(tmp)
        files = {f"review-{key}.json": json.dumps(dict(payload=payload, sha256=key)).encode(),
                 f"{method}.md": source, f"{method}.html": html}
        for name, content in files.items():
            (stage / name).write_bytes(content)
        subprocess.run(["node", str(HERE / "check_review.mjs"), str(stage / f"review-{key}.json")], check=True)
        for name, content in files.items():
            if (target / name).exists() and (target / name).read_bytes() != content:
                raise ValueError("An existing review has conflicting content")
            os.replace(stage / name, target / name)
        (stage / "active").write_text(key)
        os.replace(stage / "active", target / "active")
    return key


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--cutoff", required=True, type=date.fromisoformat)
    parser.add_argument("--capture-from")
    parser.add_argument("--receipts", type=Path)
    args = parser.parse_args()
    if args.capture_from:
        capture(args.directory, args.capture_from, args.cutoff)
    print(publish(args.directory, args.target, args.cutoff, args.receipts or args.directory))
