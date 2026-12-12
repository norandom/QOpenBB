"""Re-read each issuer's original full-year column and check all published comparisons."""
import hashlib
import html
import subprocess
import re
import tomllib
from pathlib import Path

REPORTS = Path(__file__).resolve().parents[1] / "issuer-anchors"
keys = {
    "net_income": "^Net income$",
    "reported_operating_cash_flow": "^Net cash (from operations|provided by operating activities)$",
    "noncash_deferred_tax": "^Deferred income taxes$",
    "noncash_stock_compensation": "^(Stock-based compensation expense|Share-based compensation)$",
    "acquisitions": "^Acquisition",
    "ppe_purchases": "^(Additions to|Purchases of) property and equipment$",
    "da": "^Depreciation",
}


def money(text):
    return int(re.sub(r"[^0-9]", "", text)) * (-1 if "(" in text else 1)


def msft_pages(path):
    body = re.search(r'<article[^>]*id="cash-flows-statements".*?</article>', path.read_text(), re.S | re.I)[0]
    for row in re.findall(r"<tr\b.*?</tr>", body, re.S | re.I):
        cells = [html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", "", c))).strip() for c in
                 re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S | re.I)]
        cells = [v for v in cells if v]
        if len(cells) > 1:
            yield cells[0], cells[1]


def meta_pages(path, page):
    text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(path), "-"],
                          capture_output=True, check=True, text=True, timeout=15).stdout
    if "Twelve Months Ended" not in text or "Unaudited" not in text:
        raise ValueError("Missing full-year release heading")
    for line in text.splitlines():
        pieces = re.split(r"\s{2,}", line.strip())
        if len(pieces) > 4:
            nums = re.findall(r"\(?[0-9][0-9,]*\)?", line)
            if len(nums) == 4:
                yield pieces[0], nums[2]



def verify_sources(root: Path, symbol: str, review: dict):
    microsoft = symbol == "MSFT"
    directory = REPORTS / ("microsoft" if microsoft else "meta")
    for index, year in enumerate(review["years"]):
        report = tomllib.loads((directory / f"fy{year}.comparison.toml").read_text())
        raw = root / (f"msft{year % 100}.html" if microsoft else f"meta{year % 100}.pdf")
        if hashlib.sha256(raw.read_bytes()).hexdigest() != report["sha256"]:
            raise ValueError(f"{symbol} FY{year} source digest changed")
        amounts = {}
        for label, amount in msft_pages(raw) if microsoft else meta_pages(raw, report["page"]):
            for key, pattern in keys.items():
                if re.match(pattern, label, re.I):
                    if key in amounts:
                        raise ValueError(f"Ambiguous source for {key}")
                    amounts[key] = money(amount)
        if amounts != report["amounts"] or set(amounts) != set(keys):
            raise ValueError(f"{symbol} FY{year} source comparison changed")
        for line in review["lines"]:
            point = line["points"][index]
            if point["report"] != amounts[line["id"]] or point["url"] != report["url"]:
                raise ValueError(f"{symbol} FY{year} comparison differs from receipt")
