"""Cached, rate-limited downloads from official SEC endpoints."""
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx

from cot_research.storage import digest, now, read_json, write_json


class SourceError(RuntimeError):
    pass


class SECDownloader:
    def __init__(self, root: Path, user_agent: str = "Henry Huang COTResearch/0.1 (personal research)", client=None):
        self.root = root
        self.client = client or httpx.Client(headers={"User-Agent": user_agent}, timeout=40, follow_redirects=False)
        self.last_request = 0.0

    def fetch(self, url: str, destination: Path) -> bytes:
        if urlparse(url).hostname not in {"www.sec.gov", "data.sec.gov"} or urlparse(url).scheme != "https":
            raise SourceError("Only official SEC HTTPS sources are supported.")
        if destination.exists():
            body = destination.read_bytes()
        else:
            for attempt in range(3):
                time.sleep(max(0, 0.25 - (time.monotonic() - self.last_request)))
                try:
                    response = self.client.get(url)
                except httpx.HTTPError:
                    if attempt == 2:
                        raise SourceError("SEC connection failed after bounded retries.") from None
                    time.sleep(1 + attempt)
                    continue
                self.last_request = time.monotonic()
                if response.status_code in {429, 500, 502, 503, 504} and attempt < 2:
                    time.sleep(1 + attempt)
                    continue
                if not response.is_success:
                    raise SourceError(f"SEC returned HTTP {response.status_code}; source was not cached.")
                body = response.content
                if len(body) > 40_000_000:
                    raise SourceError("SEC response exceeds the 40 MB document limit.")
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(body)
                break
        metadata = destination.with_suffix(destination.suffix + ".source.json")
        if metadata.exists() and read_json(metadata)["sha256"] != digest(body):
            raise SourceError("Cached source hash changed; inspect it before continuing.")
        if not metadata.exists():
            write_json(metadata, {"url": url, "recorded_at": now(), "sha256": digest(body), "bytes": len(body)})
        return body

    def company(self, company: dict, config: dict) -> dict:
        folder = self.root / "data/raw" / company["ticker"]
        cik = company["cik"]
        self.fetch(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", folder / "submissions.json")
        submissions = read_json(folder / "submissions.json")
        recent = submissions["filings"]["recent"]
        cutoff = datetime.fromisoformat(config["filing_cutoff"]).replace(tzinfo=ZoneInfo("America/New_York"))
        from datetime import timedelta
        cutoff += timedelta(days=1)
        candidates = []
        for index, form in enumerate(recent["form"]):
            report = recent["reportDate"][index]
            accepted = datetime.fromisoformat(recent["acceptanceDateTime"][index].replace("Z", "+00:00"))
            if form == "10-K" and config["fiscal_year_start"] <= report <= config["fiscal_year_end"] and accepted < cutoff:
                candidates.append(index)
        if not candidates:
            raise SourceError(f"No eligible annual filing found for {company['ticker']} in recent submissions.")
        index = max(candidates, key=lambda i: recent["reportDate"][i])
        accession, document = recent["accessionNumber"][index], recent["primaryDocument"][index]
        if "/" in document or ".." in document:
            raise SourceError("Unexpected primary-document path.")
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{document}"
        self.fetch(url, folder / "filing.html")
        self.fetch(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", folder / "companyfacts.json")
        record = {**company, "issuer": submissions["name"], "accession": accession, "url": url,
                  "filing_date": recent["filingDate"][index], "period": recent["reportDate"][index],
                  "accepted_at": recent["acceptanceDateTime"][index], "form": "10-K",
                  "html_sha256": digest((folder / "filing.html").read_bytes()),
                  "amendments": [recent["accessionNumber"][i] for i, f in enumerate(recent["form"])
                                 if f == "10-K/A" and recent["reportDate"][i] == recent["reportDate"][index]
                                 and recent["filingDate"][i] <= config["filing_cutoff"]]}
        if record["amendments"]:
            raise SourceError(f"{company['ticker']} has an amendment; manual version selection is required.")
        write_json(folder / "filing.json", record)
        return record
