from ..domain.models import Actor, PolicyDocument


def retrieve_policy(
    actor: Actor, policies: list[PolicyDocument], query: str
) -> list[PolicyDocument]:
    query_terms = set(query.lower().split())
    matches = []
    for policy in policies:
        if policy.tenant_id != actor.tenant_id:
            continue
        haystack = f"{policy.title} {policy.body}".lower()
        if any(term in haystack for term in query_terms):
            matches.append(policy)
    return matches
