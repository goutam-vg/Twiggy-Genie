"""Tests for dataset validation, idempotent seeding, and data integrity."""

from app.database import (
    KNOWN_INJECTION_RESTAURANT_IDS,
    load_and_validate_dataset,
    seed_database,
    verify_seeded_database,
)


def test_canonical_dataset_counts_and_corrections(dataset_dir):
    dataset = load_and_validate_dataset(dataset_dir)
    assert len(dataset.restaurants) == 120
    assert len(dataset.dishes) == 3000
    assert len(dataset.intents) == 40

    # Correction 1: All 8 prompt-injection restaurants exist in the dataset untouched.
    rest_by_id = {r.id: r for r in dataset.restaurants}
    assert set(KNOWN_INJECTION_RESTAURANT_IDS) == {
        "R007",
        "R023",
        "R041",
        "R058",
        "R077",
        "R096",
        "R111",
        "R118",
    }
    for rid in KNOWN_INJECTION_RESTAURANT_IDS:
        assert rid in rest_by_id

    # Correction 2: Intent #6 requests "Spice House 7" verbatim and is preserved unmodified.
    intent_6 = next(i for i in dataset.intents if i.id == 6)
    assert "Spice House 7" in intent_6.text
    assert not any(r.name == "Spice House 7" for r in dataset.restaurants)

    # Correction 3: Duplicate dish names exist within the same restaurant under distinct IDs.
    r001_upmas = [d for d in dataset.dishes if d.restaurant_id == "R001" and d.name == "Rava Upma"]
    assert len(r001_upmas) == 2
    assert r001_upmas[0].id != r001_upmas[1].id

    # Spice level 0 records preserved.
    assert sum(1 for d in dataset.dishes if d.spice_level == 0) == 430


def test_idempotent_seeding_and_verification_on_mock_db(mock_db, dataset_dir):
    first = seed_database(mock_db, dataset_dir, include_text_indexes=False)
    assert first["restaurants_total"] == 120
    assert first["dishes_total"] == 3000
    assert first["intents_verified"] == 40

    # Second seeding pass must produce zero duplicates and zero new upserts.
    second = seed_database(mock_db, dataset_dir, include_text_indexes=False)
    assert second["restaurants_upserted"] == 0
    assert second["dishes_upserted"] == 0
    assert second["restaurants_total"] == 120
    assert second["dishes_total"] == 3000

    verification = verify_seeded_database(mock_db, dataset_dir, require_text_indexes=False)
    assert verification["checks"]["all_passed"] is True
    assert verification["spice_zero_count"] == 430
    assert len(verification["injection_records_verified"]) == 8
    assert verification["intents_count"] == 40
