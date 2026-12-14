import json

import httpx
import pytest

from cot_research.datasets.download import SECDownloader, SourceError


def test_cached_source_hash_is_checked(tmp_path):
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(200, content=b"original")
    downloader = SECDownloader(tmp_path, client=httpx.Client(transport=httpx.MockTransport(handler)))
    destination = tmp_path / "source.html"
    assert downloader.fetch("https://www.sec.gov/source", destination) == b"original"
    assert downloader.fetch("https://www.sec.gov/source", destination) == b"original"
    assert len(requests) == 1
    destination.write_bytes(b"altered")
    with pytest.raises(SourceError, match="hash changed"):
        downloader.fetch("https://www.sec.gov/source", destination)



@pytest.mark.parametrize("accepted,allowed", [("2026-07-01T03:59:59Z",True),("2026-07-01T04:00:00Z",False)])
def test_filing_cutoff_uses_eastern_time(tmp_path,config,accepted,allowed):
    recent = {"form":["10-K"],"reportDate":["2025-12-31"],"acceptanceDateTime":[accepted],
              "accessionNumber":["0000000001-26-000001"],"primaryDocument":["filing.htm"],"filingDate":["2026-06-30"]}
    class FixtureDownloader(SECDownloader):
        def fetch(self,url,destination):
            value = {"name":"Test company","filings":{"recent":recent}} if "submissions" in url else {}
            destination.parent.mkdir(parents=True,exist_ok=True)
            destination.write_text(json.dumps(value))
    downloader = FixtureDownloader(tmp_path)
    company={"ticker":"TEST","cik":1,"split":"development"}
    if allowed:
        assert downloader.company(company,config)["period"] == "2025-12-31"
    else:
        with pytest.raises(SourceError,match="No eligible"):
            downloader.company(company,config)

