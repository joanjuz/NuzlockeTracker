"""Central state of one run. Each module holds one responsibility; ``core`` joins them."""
from .core import TrackerService

__all__ = ['TrackerService']
