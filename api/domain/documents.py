"""Files people may send with a message for the agent to read (spec FI-01)."""

from dataclasses import dataclass

MIN_DOCUMENT_MB, MAX_DOCUMENT_MB = 1, 20
MAX_DOCUMENTS_PER_MESSAGE = 10


@dataclass(frozen=True, slots=True)
class DocumentSettings:
    """What an admin allows for one agent. The defaults are suggestions."""

    enabled: bool = False
    max_documents: int = 3
    """Per message."""
    max_mb: int = 10
    """Per file."""

    def is_valid(self) -> bool:
        return (
            1 <= self.max_documents <= MAX_DOCUMENTS_PER_MESSAGE and MIN_DOCUMENT_MB <= self.max_mb <= MAX_DOCUMENT_MB
        )
