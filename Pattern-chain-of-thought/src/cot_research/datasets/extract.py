"""Extract source-displayed cash-flow contributions, preserving taxonomy signs separately."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from bs4 import BeautifulSoup

from cot_research.datasets.download import SourceError
from cot_research.storage import digest, read_json, write_json


def local(tag) -> str:
    return (tag.name or "").split(":")[-1].lower()


def numeric(fact, displayed: bool) -> Decimal:
    text = re.sub(r"[\s,$()\u2212]", "", fact.get_text()).replace("−", "-")
    if text in {"—", "–", "-", ""}:
        if text == "":
            raise SourceError("Empty financial fact cannot be interpreted as zero.")
        value = Decimal(0)  # Explicit source dash, not an absent fact.
    else:
        value = abs(Decimal(text)) * (Decimal(10) ** int(fact.get("scale", "0")))
    if displayed:
        cell = fact.find_parent(["td", "th"])
        view = cell.get_text(" ", strip=True) if cell else fact.get_text()
        preceding = cell.find_previous_sibling(["td", "th"]) if cell else None
        negative = "(" in view or view.strip().startswith(("-", "−")) or (preceding is not None and preceding.get_text(strip=True) == "(")
    else:
        negative = fact.get("sign") == "-"
    return -value if negative else value


def extract_case(root: Path, ticker: str) -> dict:
    folder = root / "data/raw" / ticker
    filing = read_json(folder / "filing.json")
    html = (folder / "filing.html").read_bytes()
    if digest(html) != filing["html_sha256"]:
        raise SourceError("Filing content differs from its recorded hash.")
    soup = BeautifulSoup(html, "html.parser")
    contexts = {}
    for context in soup.find_all(lambda t: local(t) == "context"):
        if context.find(lambda t: local(t) in {"explicitmember", "typedmember"}):
            continue
        start = context.find(lambda t: local(t) == "startdate")
        end = context.find(lambda t: local(t) == "enddate")
        if start and end:
            start_date, end_date = start.get_text(strip=True), end.get_text(strip=True)
            if 300 <= (date.fromisoformat(end_date) - date.fromisoformat(start_date)).days <= 380:
                contexts[context.get("id")] = (start_date, end_date)
    candidates = []
    for table in soup.find_all("table"):
        names = {x.get("name", "").split(":")[-1] for x in table.find_all(lambda t: local(t) == "nonfraction")}
        if "NetCashProvidedByUsedInOperatingActivities" in names and names & {"NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"}:
            candidates.append(table)
    if not candidates:
        raise SourceError(f"No supported cash-flow statement table found for {ticker}.")
    table = min(candidates, key=lambda t: len(str(t)))
    annual_ends = sorted({contexts[x.get("contextref")][1] for x in table.find_all(lambda t: local(t) == "nonfraction")
                         if x.get("contextref") in contexts and contexts[x.get("contextref")][1] <= filing["period"]}, reverse=True)
    if len(annual_ends) < 2 or annual_ends[0] != filing["period"]:
        raise SourceError("Two comparable annual periods could not be established.")
    current, prior = annual_ends[:2]
    rows, collecting = [], False
    for row in table.find_all("tr"):
        facts = [x for x in row.find_all(lambda t: local(t) == "nonfraction") if x.get("contextref") in contexts
                 and contexts[x.get("contextref")][1] in {current, prior}]
        if not facts:
            continue
        tagname = facts[0].get("name", "").split(":")[-1]
        if tagname in {"NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"} and not collecting:
            collecting = True
        if not collecting:
            continue
        cells = row.find_all(["td", "th"], recursive=False)
        labels = []
        for cell in cells:
            if cell.find(lambda t: local(t) == "nonfraction"):
                break
            labels.append(cell.get_text(" ", strip=True))
        label = re.sub(r"\s+", " ", " ".join(labels)).strip(" $()") or tagname
        values, taxonomy, locators = {}, {}, {}
        for fact in facts:
            period = contexts[fact.get("contextref")][1]
            if period in values:
                continue
            if "usd" not in fact.get("unitref", "").lower():
                continue
            try:
                values[period] = str(numeric(fact, True) / 1_000_000)
                taxonomy[period] = str(numeric(fact, False))
            except InvalidOperation:
                raise SourceError("Unsupported numeric formatting in statement.") from None
            locators[period] = fact.get("id", "")
        if current not in values or prior not in values:
            raise SourceError(f"Missing comparable tagged value for {ticker}: {label}. Manual extraction required.")
        rows.append({"label": label, "tag": facts[0].get("name"), "values": values,
                     "taxonomy_values_usd": taxonomy, "source_ids": locators})
        if tagname == "NetCashProvidedByUsedInOperatingActivities":
            break
    if len(rows) < 3 or rows[-1]["tag"].split(":")[-1] != "NetCashProvidedByUsedInOperatingActivities":
        raise SourceError("Incomplete operating cash-flow bridge.")
    residuals = {p: str(Decimal(rows[-1]["values"][p]) - sum((Decimal(r["values"][p]) for r in rows[:-1]), Decimal(0)))
                 for p in [current, prior]}
    if any(abs(Decimal(v)) > Decimal("2") for v in residuals.values()):
        raise SourceError(f"{ticker}: bridge residuals {residuals}; inspect subtotals/signs before benchmark creation.")
    # Cross-check standardized totals against SEC companyfacts from the exact accession and annual period.
    companyfacts = read_json(folder / "companyfacts.json")["facts"].get("us-gaap", {})
    checked = []
    for row in (rows[0], rows[-1]):
        tag = row["tag"].split(":")[-1]
        units = companyfacts.get(tag, {}).get("units", {}).get("USD", [])
        for p in [current, prior]:
            matching = [x for x in units if x.get("accn") == filing["accession"] and x.get("end") == p
                        and x.get("start") and 300 <= (date.fromisoformat(p)-date.fromisoformat(x["start"])).days <= 380]
            if not matching or not any(Decimal(str(x["val"])) == Decimal(row["taxonomy_values_usd"][p]) for x in matching):
                raise SourceError(f"{ticker}: exact-accession SEC fact cross-check failed for {tag} {p}.")
            checked.append(f"{tag}:{p}")
    notes = []
    for paragraph in soup.find_all("p"):
        text = re.sub(r"\s+", " ", paragraph.get_text(" ", strip=True))
        if 180 <= len(text) <= 900 and re.search(r"operating (?:activities|cash)|cash (?:provided|generated|used).*operat", text, re.I):
            if text not in [n["text"] for n in notes]:
                notes.append({"id": f"{ticker}-N{len(notes)+1}", "text": text, "source_id": paragraph.get("id", "")})
        if len(notes) == 2:
            break
    evidence_id = f"{ticker}-CF"
    case = {"ticker": ticker, "split": filing["split"], "period": current, "prior_period": prior,
            "unit": "USD millions", "filing": filing, "rows": rows, "notes": notes,
            "evidence_id": evidence_id, "bridge_residuals": residuals, "source_crosschecks": checked,
            "reference_review": "automated cross-check of original iXBRL totals and exact-accession SEC facts; no qualified financial review"}
    write_json(root / "data/processed" / f"{ticker}.json", case)
    return case
