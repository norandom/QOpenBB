"""Count requests entering the isolated, single-worker data API during browser journeys."""

import json
from pathlib import Path


def test_reader_counts_only_registered_requests(tmp_path):
    target = tmp_path / "counts.json"
    counter = AcquisitionCounts(target)
    assert json.loads(target.read_text()) == {"fmp": 0, "fred": 0}
    for path in (
        "/readyz",
        "/api/v1/equity/search",
        "/api/v1/equity/profile",
        "/api/v1/economy/fred_series",
        "/api/v1/equity/price/historical",
    ):
        counter.record({"type": "http", "path": path, "query_string": b"private_input"})
    assert json.loads(target.read_text()) == {"fmp": 3, "fred": 1}
    assert [target] == list(tmp_path.iterdir())


class AcquisitionCounts:
    """Track attempted acquisitions, including failures, without retaining URLs."""

    def __init__(self, path: Path):
        self.path = path
        self.counts = {"fmp": 0, "fred": 0}
        self._publish()

    def _publish(self) -> None:
        pending = self.path.with_suffix(".pending")
        pending.write_text(json.dumps(self.counts))
        pending.replace(self.path)

    def record(self, scope: dict) -> None:
        if scope["type"] != "http":
            return
        routes = {
            "/api/v1/equity/search": "fmp",
            "/api/v1/equity/profile": "fmp",
            "/api/v1/equity/price/historical": "fmp",
            "/api/v1/economy/fred_series": "fred",
        }
        if provider := routes.get(scope["path"]):
            self.counts[provider] += 1
            self._publish()


def create_app():
    """Mount only in the disposable annual-review overlay with a private counter directory."""
    from review_api import create_app as review

    application = review()
    counters = AcquisitionCounts(Path("/counts/reads.json"))

    async def counted(scope, receive, send):
        counters.record(scope)
        await application(scope, receive, send)

    return counted
