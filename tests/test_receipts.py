from uuid import UUID

from backend.collection.receipts import receipt_digest


def test_receipt_digest_binds_source_run_and_all_listings() -> None:
    source, run, first, second = [UUID(int=i) for i in range(1, 5)]
    items = [("z", first), ("é", second)]
    expected = receipt_digest(source, run, items)
    assert receipt_digest(source, run, list(reversed(items))) == expected
    assert receipt_digest(run, source, items) != expected
    assert receipt_digest(source, run, []) != expected
    assert receipt_digest(source, run, items[:1]) != expected
    assert receipt_digest(source, run, [("z", second), ("é", first)]) != expected
    assert receipt_digest(source, run, [("Z", first), ("é", second)]) != expected
