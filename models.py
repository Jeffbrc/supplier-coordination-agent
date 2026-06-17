"""
Shared data models for the Supplier Coordination Agent.
"""

from dataclasses import dataclass, field


@dataclass
class ProcurementItem:
    """A single item needed for lab expansion."""
    name: str
    quantity: int
    unit: str                     # e.g. "units", "boxes", "litres"
    category: str                 # e.g. "Lab Equipment", "Lab Consumables"
    estimated_budget_chf: float
    priority: str                 # "high", "medium", "low"
    notes: str = ""


@dataclass
class SupplierContact:
    """A supplier recommended for one or more items."""
    company: str
    contact_email: str
    website: str
    items: list[str] = field(default_factory=list)   # item names they can supply
    notes: str = ""


@dataclass
class Quote:
    """A parsed quote received from a supplier."""
    supplier: str
    file: str
    unit_price_chf: float
    total_price_chf: float
    currency: str
    lead_time_days: int
    payment_terms: str
    validity_days: int
    item_description: str
    notes: str = ""
    confidence: str = "medium"
