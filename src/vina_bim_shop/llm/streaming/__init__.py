"""Consumer and writer contracts for customer feature update events."""

from .offline_writer import OfflineWriterContract
from .online_writer import OnlineWriterContract

__all__ = ["OfflineWriterContract", "OnlineWriterContract"]
