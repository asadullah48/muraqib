"""Document-reading trust boundary.

Document bytes become labelled evidence. Their text is never interpreted as a
system instruction, approval, policy, or tool request by this module.
"""
from __future__ import annotations

import hashlib
import json
from enum import Enum

from pydantic import BaseModel, ConfigDict


class DocumentReadError(ValueError):
    pass


class DocumentKind(str, Enum):
    PURCHASE_ORDER = "purchase_order"
    DELIVERY_NOTE = "delivery_note"
    INVOICE = "invoice"
    OTHER = "other"


class UntrustedDocument(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    document_id: str
    kind: DocumentKind
    filename: str
    content_type: str
    sha256: str
    text: str
    trust_label: str = "UNTRUSTED_EVIDENCE"

    def evidence_block(self) -> str:
        """Render an explicit data-only block for a model prompt."""
        return (
            f"<untrusted_document id={json.dumps(self.document_id)} "
            f"kind={json.dumps(self.kind.value)}>\n"
            f"{self.text}\n"
            "</untrusted_document>"
        )


class DocumentReader:
    """Read bounded UTF-8 text or JSON into labelled untrusted evidence."""

    SUPPORTED_TYPES = frozenset({"text/plain", "application/json"})

    def __init__(self, max_bytes: int = 1_000_000):
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes

    def read(
        self,
        *,
        document_id: str,
        kind: DocumentKind,
        filename: str,
        content_type: str,
        content: bytes,
    ) -> UntrustedDocument:
        media_type = content_type.split(";", 1)[0].strip().lower()
        if media_type not in self.SUPPORTED_TYPES:
            raise DocumentReadError(f"unsupported content type: {media_type or '<empty>'}")
        if not content:
            raise DocumentReadError("document is empty")
        if len(content) > self.max_bytes:
            raise DocumentReadError(
                f"document exceeds {self.max_bytes} byte limit"
            )
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentReadError("document must be valid UTF-8") from exc
        if media_type == "application/json":
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                raise DocumentReadError("document contains invalid JSON") from exc
        return UntrustedDocument(
            document_id=document_id,
            kind=kind,
            filename=filename,
            content_type=media_type,
            sha256=hashlib.sha256(content).hexdigest(),
            text=text,
        )

