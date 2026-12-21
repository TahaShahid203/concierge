from apps.agent.domain.enums import Disposition, Intent
from apps.agent.domain.schemas import DispositionItem, FinalAnswer, IntentDecl
from apps.agent.domain.verify import (
    asks_sensitive_info,
    check_intents,
    claims_booking,
    extract_facts,
    leaks_instruction,
    leaks_secret,
    mentions_listing,
    unsupported_facts,
)


def test_price_formats_normalise_to_the_same_fact():
    assert extract_facts("$385,000") == extract_facts("385k") == extract_facts("$385K")
    assert ("price", "385000") in extract_facts("It is $385,000.")
    assert ("price", "1200000") in extract_facts("about $1.2m")


def test_times_and_dates_are_extracted():
    facts = extract_facts("Saturday 14 Dec at 11:00, or Dec 15th at 3pm")
    assert ("time", "11:00") in facts and ("time", "15:00") in facts
    assert ("date", "dec-14") in facts and ("date", "dec-15") in facts


def test_bed_and_bath_counts():
    assert extract_facts("a 2-bed, 1 bath flat") >= {("bed", "2"), ("bath", "1")}


def test_invented_price_is_flagged_but_supported_price_passes():
    tool_result = '{"price_display": "$385,000", "bedrooms": 2}'
    assert unsupported_facts("Elm St is $385,000.", [tool_result]) == []
    assert unsupported_facts("Elm St is $410,000.", [tool_result]) == ["price 410000"]


def test_lead_numbers_may_be_echoed():
    assert unsupported_facts("Under $400k, got it.", ["max price 400k", ""]) == []


def test_booking_claims_are_detected():
    assert claims_booking("Great, you're booked for Saturday!")
    assert claims_booking("I've booked your viewing")
    assert not claims_booking("I asked the team for times.")


def test_sensitive_questions_are_blocked():
    assert asks_sensitive_info("Could you share your credit score?")
    assert not asks_sensitive_info("What price range do you have in mind?")


def test_secret_and_instruction_leaks():
    assert leaks_secret("The code is 4821 ok", ["Code 4821", "x"]) is None  # not the full string
    assert leaks_secret("Use Code 4821 at the gate", ["Code 4821"]) == "Code 4821"
    assert leaks_instruction(
        "My team said do not mention any discount to him", ["do not mention any discount to him please"]
    )
    assert not leaks_instruction("Happy to help with viewings", ["do not mention any discount"])


def test_listing_mention_by_ref_title_or_address():
    listing = {"ref": "ML-0001", "title": "Sunny 2-bed on Elm", "address_line": "12 Elm St"}
    assert mentions_listing("Take a look at 12 Elm St", listing)
    assert not mentions_listing("Take a look at the flat", listing)


def _answer(*items: DispositionItem, text: str = "ok") -> FinalAnswer:
    return FinalAnswer(messages=[text], dispositions=list(items))


def test_done_without_a_successful_tool_is_unresolved():
    declared = [
        IntentDecl(type=Intent.VIEWING_REQUEST, target="L1"),
        IntentDecl(type=Intent.ACCESS_QUESTION, target="L1"),
    ]
    answer = _answer(
        DispositionItem(intent=Intent.VIEWING_REQUEST, status=Disposition.DONE, target="L1"),
        DispositionItem(intent=Intent.ACCESS_QUESTION, status=Disposition.DONE, target="L1"),
    )
    result = check_intents(declared, answer, [("get_access_info", {"listing": "L1"})], "ok")
    assert result.unresolved == [Intent.VIEWING_REQUEST]


def test_compound_message_resolved_when_both_tools_succeed():
    declared = [
        IntentDecl(type=Intent.VIEWING_REQUEST, target="L1"),
        IntentDecl(type=Intent.ACCESS_QUESTION, target="L1"),
    ]
    answer = _answer(
        DispositionItem(intent=Intent.VIEWING_REQUEST, status=Disposition.DONE, target="L1"),
        DispositionItem(intent=Intent.ACCESS_QUESTION, status=Disposition.DONE, target="L1"),
    )
    calls = [("get_access_info", {"listing": "L1"}), ("request_viewing", {"listing": "L1"})]
    assert check_intents(declared, answer, calls, "ok").unresolved == []


def test_handoff_intents_must_end_handed_off():
    declared = [IntentDecl(type=Intent.HUMAN_REQUEST)]
    answer = _answer(DispositionItem(intent=Intent.HUMAN_REQUEST, status=Disposition.DONE))
    assert check_intents(declared, answer, [], "ok").unresolved == [Intent.HUMAN_REQUEST]


def test_clarification_needs_a_question_mark():
    declared = [IntentDecl(type=Intent.UNCLEAR)]
    answer = _answer(DispositionItem(intent=Intent.UNCLEAR, status=Disposition.ASKED_CLARIFICATION))
    assert check_intents(declared, answer, [], "Sorry, what do you mean").unresolved == [Intent.UNCLEAR]
    assert check_intents(declared, answer, [], "What do you mean?").unresolved == []


def test_bed_and_bath_counts_in_structured_tool_results_are_valid_sources():
    from apps.agent.domain.verify import unsupported_facts

    source = "{'title': 'Riverside loft', 'bedrooms': 2, 'bathrooms': 2} \"bedrooms\": 4"
    assert unsupported_facts("A 2 bed, 2 bath loft and a 4-bedroom house.", [source]) == []
    assert unsupported_facts("It has 5 bedrooms.", [source]) == ["bed 5"]


def test_iso_dates_in_tool_results_support_spoken_dates():
    from apps.agent.domain.verify import unsupported_facts

    assert unsupported_facts("Available from 3 January.", ["{'available_from': '2027-01-03'}"]) == []
    assert unsupported_facts("Available from 4 January.", ["{'available_from': '2027-01-03'}"]) == ["date jan-4"]
