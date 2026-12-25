"""Telling internal trials apart from real usage.

Applied when a record is CREATED, not when a report is read. The list of test
numbers can change at any time; filtering at report time would make the same
report give different figures next month without anyone touching the data.
"""

from collections.abc import Collection


def is_test_number(whatsapp: str, test_numbers: Collection[str]) -> bool:
    """An internal number used for trying things out, not a real participant."""
    return whatsapp in test_numbers
