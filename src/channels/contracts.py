"""Transport identities are established by the authenticated provider, never by model text."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Inbound:
    channel: str
    message_id: str
    sender: str
    conversation: str
    text: str
    group: bool = False
    mentioned: bool = False


class DeliveryError(Exception):
    """A known failure category determines whether another send is safe."""

    def __init__(self, category: str, *, retryable: bool = False, ambiguous: bool = False):
        super().__init__(category)
        self.category, self.retryable, self.ambiguous = category, retryable, ambiguous
