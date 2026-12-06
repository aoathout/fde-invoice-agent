"""The seeded placeholder vendor is stable and marked synthetic."""

from invoice_agent.synth import placeholder_vendor


def test_placeholder_vendor_is_stable_and_synthetic() -> None:
    first = placeholder_vendor(7)
    second = placeholder_vendor(7)
    other = placeholder_vendor(8)

    assert first == second
    assert first.vendor_id != other.vendor_id
    assert first.synthetic is True
    assert first.name.startswith("SYNTHETIC")
