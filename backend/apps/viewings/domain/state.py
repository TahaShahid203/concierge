"""The viewing-request state machine: the only legal moves, in one place."""

from apps.viewings.domain.enums import ViewingRequestStatus as S

TRANSITIONS: dict[S, frozenset[S]] = {
    S.AWAITING_STAFF: frozenset({S.OFFERS_SENT, S.CANCELLED, S.EXPIRED}),
    S.OFFERS_SENT: frozenset({S.AWAITING_LEAD_CONFIRM, S.AWAITING_STAFF, S.CANCELLED, S.EXPIRED}),
    S.AWAITING_LEAD_CONFIRM: frozenset({S.CONFIRMED, S.AWAITING_STAFF, S.CANCELLED, S.EXPIRED}),
    S.CONFIRMED: frozenset({S.CANCELLED}),
    S.CANCELLED: frozenset(),
    S.EXPIRED: frozenset(),
}


class IllegalTransition(Exception):
    def __init__(self, current: str, target: str) -> None:
        super().__init__(f"Cannot move a viewing request from {current} to {target}")


def assert_transition(current: str, target: str) -> None:
    if S(target) not in TRANSITIONS[S(current)]:
        raise IllegalTransition(current, target)
