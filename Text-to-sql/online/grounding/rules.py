"""Initial Olist scope and clarification rules for questions before retrieval."""

import re


RULES = (
    (r"\b(net profit|gross profit|profit margin|profit|inventory levels?|stock levels?|refunds?)\b", (),
     "unsupported", "unsupported_metric", "The Olist reporting data does not support that metric."),
    (r"\b(customer (?:identifiers?|ids?)|customer_unique_id|customer_id|payment records?|review text|review comments)\b", (),
     "denied", "access_denied", "The requested individual records are unavailable in the approved reporting context."),
    (r"\b(item sales|merchandise sales|sales value|revenue|repeat customers|repeat buyers)\b", ("delivery",),
     "denied", "access_denied", "The requested metric is unavailable to this reporting profile."),
    (r"\b(late[ -]delivery|delayed orders|seller punctuality|on[ -]time delivery|delivery rate)\b", ("sales",),
     "denied", "access_denied", "The requested metric is unavailable to this reporting profile."),
)


def early_outcome(question: str, profile: str, *, clarified=False) -> tuple[str, str, str] | None:
    for pattern, profiles, status, reason, message in RULES:
        if (not profiles or profile in profiles) and re.search(pattern, question, re.IGNORECASE):
            return status, reason, message

    if clarified:
        return None

    relative_period = re.search(r"\b(last quarter|last month|this quarter|this month|last year|this year|year to date)\b",
                                question, re.IGNORECASE)
    explicit_year = re.search(r"\b(?:19|20)\d{2}\b", question)
    if relative_period and not explicit_year:
        return "clarification", "ambiguous_date", "Which dates in the historical dataset should I use, and which metric should I calculate?"
    if re.search(r"\bhow much did (?:we|the business) make\b", question, re.IGNORECASE):
        return "clarification", "ambiguous_metric", "Which metric should I use to measure earnings?"
    return None
