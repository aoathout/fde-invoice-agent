"""Seeded synthetic placeholders.

Milestone M0 replaces this with a vendor master, purchase orders, receipts, and
labeled exceptions. Anything this module returns is fake and marked as such.
"""

import random
from dataclasses import dataclass

from invoice_agent.constants import SYNTHETIC_MARKER

PLACEHOLDER_VENDOR_NAME = f"{SYNTHETIC_MARKER} VENDOR PLACEHOLDER"
VENDOR_ID_PREFIX = "synthetic-vendor"
VENDOR_NUMBER_LOWER = 1000
VENDOR_NUMBER_UPPER = 9999


@dataclass(frozen=True)
class SyntheticVendor:
    """A fake vendor row. `synthetic` is always true."""

    vendor_id: str
    name: str
    synthetic: bool


def placeholder_vendor(seed: int) -> SyntheticVendor:
    """Return the same vendor for the same seed."""

    generator = random.Random(seed)
    number = generator.randint(VENDOR_NUMBER_LOWER, VENDOR_NUMBER_UPPER)
    return SyntheticVendor(
        vendor_id=f"{VENDOR_ID_PREFIX}-{number}",
        name=PLACEHOLDER_VENDOR_NAME,
        synthetic=True,
    )
