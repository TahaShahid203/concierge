from apps.conversations.domain.enums import ConversationStatus as C

TRANSITIONS: dict[C, frozenset[C]] = {
    C.BOT_ACTIVE: frozenset({C.AWAITING_HUMAN, C.HUMAN_ACTIVE, C.CLOSED}),
    C.AWAITING_HUMAN: frozenset({C.HUMAN_ACTIVE, C.CLOSED}),
    C.HUMAN_ACTIVE: frozenset({C.BOT_ACTIVE, C.CLOSED}),
    C.CLOSED: frozenset({C.BOT_ACTIVE}),
}


class IllegalConversationTransition(Exception):
    pass


def assert_transition(current: str, target: str) -> None:
    if C(target) not in TRANSITIONS[C(current)]:
        raise IllegalConversationTransition(f"{current} -> {target}")


def bot_may_reply(status: str) -> bool:
    return C(status) == C.BOT_ACTIVE
