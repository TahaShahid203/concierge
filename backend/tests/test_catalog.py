import pytest
from django.core.management import call_command

from apps.catalog import services as catalog
from apps.catalog.embeddings import HashEmbedder
from apps.catalog.models import Chunk, Document

pytestmark = pytest.mark.django_db


def test_chunking_keeps_sentences_together_and_respects_the_limit():
    text = "First sentence here. " * 30
    chunks = catalog.chunk_text(text, limit=100)
    assert len(chunks) > 3 and all(len(c) <= 130 for c in chunks)


def test_hash_embedder_is_deterministic_unit_length_and_groups_similar_text():
    e = HashEmbedder()
    a, b, c = e.embed(["quiet garden flat", "quiet garden flat", "harbor penthouse terrace"])
    assert a == b and abs(sum(x * x for x in a) - 1) < 1e-6
    sim = lambda u, v: sum(x * y for x, y in zip(u, v, strict=True))  # noqa: E731
    assert sim(a, a) > sim(a, c)


def test_structured_filters_are_exact_not_fuzzy(listing, listing2):
    """The reason listing facts are SQL and not RAG: '$390k' must exclude the $392k flat."""
    found = catalog.search_listings(catalog.SearchFilters(max_price=390_000, bedrooms_min=2))
    assert [x.ref for x in found] == ["ML-0001"]
    assert catalog.search_listings(catalog.SearchFilters(max_price=100_000)) == []


def test_filters_by_area_type_and_features(listing, listing2, area):
    assert len(catalog.search_listings(catalog.SearchFilters(areas=(area.slug,)))) == 2
    assert [x.ref for x in catalog.search_listings(catalog.SearchFilters(features=("garden",)))] == ["ML-0002"]
    assert catalog.search_listings(catalog.SearchFilters(property_type="HOUSE")) == []
    assert catalog.SearchFilters().is_empty()


def test_semantic_ranking_happens_inside_the_filtered_set(listing, listing2):
    catalog.index_listing(listing)
    catalog.index_listing(listing2)
    ranked = catalog.search_listings(
        catalog.SearchFilters(bedrooms_min=2, text_query="bright corner flat balcony park")
    )
    assert ranked[0].ref == "ML-0001"


def test_document_search_returns_nothing_when_nothing_is_relevant(db):
    doc = Document.objects.create(kind="FAQ", title="Fees", body="Buyers pay no fee to the agency. Legal fees apply.")
    assert catalog.index_document(doc) >= 1
    assert catalog.search_chunks("agency fee for buyers")[0]["source"] == "Fees"
    assert catalog.search_chunks("zzzz qqqq xxxx unrelated") == []  # empty = say 'I don't know', never guess


def test_sold_and_deleted_content_is_not_searchable(listing):
    catalog.index_listing(listing)
    assert catalog.search_chunks("bright corner flat", scope="LISTING_DESCRIPTION")
    listing.status = "SOLD"
    listing.save()
    assert catalog.search_chunks("bright corner flat", scope="LISTING_DESCRIPTION") == []


def test_embedding_coverage_check_refuses_when_chunks_are_missing(listing):
    with pytest.raises(RuntimeError, match="reindex"):
        catalog.assert_embedding_coverage()
    call_command("reindex")
    catalog.assert_embedding_coverage()
    assert catalog.embedding_status()["listings_missing"] == 0


def test_chunks_from_another_model_are_ignored_by_search(listing):
    catalog.index_listing(listing)
    Chunk.objects.update(embedding_model="some-other-model")
    assert catalog.search_chunks("bright corner flat") == []


def test_soft_deleting_a_document_removes_its_chunks(db):
    doc = Document.objects.create(kind="POLICY", title="Privacy", body="We never share your number.")
    catalog.index_document(doc)
    catalog.soft_delete_document(doc)
    assert not Chunk.objects.filter(document=doc).exists() and Document.objects.count() == 0


def test_seed_demo_loads_a_coherent_agency_and_is_repeatable(db):
    call_command("seed_demo")
    call_command("seed_demo")
    from apps.catalog.models import Listing
    from apps.people.models import Staff

    assert Listing.objects.count() == 15 and Staff.objects.count() == 2
    catalog.assert_embedding_coverage()


def test_prompt_files_cannot_change_without_a_version_bump():
    """CI guard from the spec: editing a prompt requires bumping its version and re-locking."""
    import json

    from apps.agent import prompts

    locked = json.loads(prompts.LOCK_FILE.read_text())
    for name, now in prompts.current_hashes().items():
        before = locked[name]
        assert before["sha256"] == now["sha256"] or before["version"] != now["version"], (
            f"{name}.md changed without a version bump; bump `version:` then run `manage.py prompt_lock`"
        )


def test_a_search_about_one_listing_also_finds_staff_written_neighbourhood_notes(listing):
    doc = Document.objects.create(
        kind="NEIGHBORHOOD",
        title="Linden Park",
        body="Linden Park is a 4-minute walk from the flat. It has a playground and a pond.",
    )
    catalog.index_document(doc)
    found = catalog.search_chunks("walk to the park playground", "NEIGHBORHOOD", listing)
    assert any("4-minute walk" in r["text"] for r in found)
