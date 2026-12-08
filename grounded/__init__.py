"""Grounded or not: check which parts of an AI answer a reference document supports."""
from .core import check, missing_facts, overall

__all__ = ["check", "missing_facts", "overall"]
