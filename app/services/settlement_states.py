PENDING = "PENDING"
CONFIRMED = "CONFIRMED"
REJECTED = "REJECTED"

ALLOWED_TRANSITIONS = {
    PENDING: {CONFIRMED, REJECTED},
}

def can_transition(current: str, new: str) -> bool:
    """Return True if transitioning from current status to new status is allowed.

    Allowed transitions:
        - PENDING -> CONFIRMED
        - PENDING -> REJECTED

    Everything else (including same -> same, and any transition out of
    CONFIRMED or REJECTED) is not allowed and must return False.
    """
    allowed_next = ALLOWED_TRANSITIONS.get(current, set())
    return new in allowed_next
