from .models import Actor, Order, PolicyDocument, Role

ACTORS = {
    "alice": Actor("alice", "tenant-a", Role.CUSTOMER),
    "sam": Actor("sam", "tenant-a", Role.SUPPORT),
    "sv": Actor("supervisor-a", "tenant-a", Role.SUPERVISOR),
    "bob": Actor("bob", "tenant-b", Role.CUSTOMER),
}

ORDERS = {
    "A-100": Order("A-100", "tenant-a", "alice", "delivered", 240, 0),
    "A-101": Order("A-101", "tenant-a", "alice", "pending", 80, 0),
    "B-200": Order("B-200", "tenant-b", "bob", "delivered", 300, 50),
}

POLICIES = [
    PolicyDocument(
        "POL-REFUND-1",
        "tenant-a",
        "Refund policy",
        "Delivered orders may receive a partial refund within policy limits. "
        "Amounts over 100 synthetic units require supervisor approval.",
    ),
    PolicyDocument(
        "POL-REFUND-2",
        "tenant-b",
        "Refund policy",
        "Delivered orders may receive a partial refund. "
        "Amounts over 100 synthetic units require supervisor approval.",
    ),
]
