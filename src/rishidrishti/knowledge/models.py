"""Source and citation records. Integrity is enforced structurally, not by convention.

Hard invariants (validated on construction, tested in tests/test_knowledge_phase3.py):
  * Sanskrit / transliteration / translation text can only be stored on a citation that has a
    `locator` (chapter/verse/section). No locator -> no quoted text.
  * A citation may be marked `verified` only if it has a locator AND at least one text field.
  * A source may be marked `verified` only if it records a concrete edition.
  * (Registry level) a verified citation must reference a verified source.
This project ships NO scripture text. Verification is done by a human against a physical or
digital edition; the tooling only records and enforces it.
"""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Verification(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"


class LiteratureType(str, Enum):
    HOROSCOPIC = "horoscopic"  # predictive Jyotisha (hora)
    SIDDHANTA = "siddhanta"  # mathematical astronomy
    SECONDARY = "secondary"  # modern / unspecified secondary literature
    OTHER = "other"


class LegalStatus(str, Enum):
    UNKNOWN = "unknown"
    PUBLIC_DOMAIN = "public_domain"
    LICENSED = "licensed"
    COPYRIGHTED_NOT_BUNDLED = "copyrighted_not_bundled"


class Edition(BaseModel):
    model_config = ConfigDict(frozen=True)
    translator_or_editor: str
    publisher: str
    year: int
    notes: str = ""


class Source(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    title: str
    literature_type: LiteratureType
    attributed_author: str | None
    attribution_note: str  # uncertainty about authorship / date, stated plainly
    edition: Edition | None = None
    legal_status: LegalStatus = LegalStatus.UNKNOWN
    verification: Verification = Verification.UNVERIFIED
    description: str = ""

    @model_validator(mode="after")
    def _verified_needs_edition(self):
        if self.verification is Verification.VERIFIED and self.edition is None:
            raise ValueError(f"source '{self.id}' cannot be verified without a recorded edition")
        return self


class Citation(BaseModel):
    model_config = ConfigDict(frozen=True)
    source_id: str
    locator: str | None = None  # e.g. "ch. 36, v. 12" - only if actually checked
    sanskrit: str | None = None
    transliteration: str | None = None
    literal_translation: str | None = None
    interpretive_translation: str | None = None
    attribution_confidence: str = "none"  # none | low | medium | high
    verification: Verification = Verification.UNVERIFIED
    alternative_interpretations: list[str] = Field(default_factory=list)

    @property
    def has_text(self) -> bool:
        return any((self.sanskrit, self.transliteration, self.literal_translation,
                    self.interpretive_translation))

    @model_validator(mode="after")
    def _no_text_without_locator(self):
        if self.has_text and not self.locator:
            raise ValueError("quoted text requires a verifiable locator (chapter/verse/section)")
        if self.verification is Verification.VERIFIED and not (self.locator and self.has_text):
            raise ValueError("a verified citation needs both a locator and quoted/translated text")
        return self
