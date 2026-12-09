from typing import Annotated, Literal

import re

from pydantic import BaseModel, Field, HttpUrl, field_validator


class Contact(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    links: list[str] = Field(default_factory=list)


class Experience(BaseModel):
    employer: str = ""
    title: str = ""
    start: str = ""
    end: str = ""
    bullets: list[str] = Field(default_factory=list)


class Education(BaseModel):
    school: str = ""
    credential: str = ""
    year: str = ""
    highlights: list[Annotated[str, Field(max_length=4000)]] = Field(default_factory=list, max_length=20)


class CustomSection(BaseModel):
    id: str = Field(pattern=r'^custom-[a-z0-9-]{1,60}$')
    title: str = Field(min_length=1, max_length=100)
    items: list[Annotated[str, Field(max_length=4000)]] = Field(default_factory=list, max_length=50)


class Profile(BaseModel):
    contact: Contact = Field(default_factory=Contact)
    summary: str = ""
    skills: list[str] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    years_experience: float = 0
    custom_sections: list[CustomSection] = Field(default_factory=list, max_length=20)


class JobExtract(BaseModel):
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    min_years: float = 0
    seniority: str = ""


class SkillMark(BaseModel):
    name: str
    present: bool
    quote: str = ""
    source: Literal["", "work", "skills"] = ""


class FitResult(BaseModel):
    score: int
    coverage: float
    suitable: bool
    required: list[SkillMark]
    preferred: list[SkillMark] = Field(default_factory=list)
    matched_preferred: list[str] = Field(default_factory=list)
    years_shown: float | None = None
    years_needed: float | None = None
    years_score: float | None = None


class SkillQuote(BaseModel):
    skill: str = ""
    quote: str = ""


class ScreenResult(BaseModel):
    required: list[SkillQuote] = Field(default_factory=list)
    preferred: list[SkillQuote] = Field(default_factory=list)


class TailoredDraft(BaseModel):
    summary: str = ""
    skills: list[str] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)


class CvDocument(BaseModel):
    contact: Contact
    summary: str
    skills: list[str]
    experience: list[Experience]
    education: list[Education]
    custom_sections: list[CustomSection] = Field(default_factory=list, max_length=20)


class LearningResource(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    url: str

    @field_validator("url")
    @classmethod
    def safe_url(cls, value: str) -> str:
        parsed = HttpUrl(value)
        if parsed.scheme != "https" or parsed.username or parsed.password:
            raise ValueError("Learning links must use HTTPS without embedded credentials.")
        return str(parsed)


class GapItem(BaseModel):
    skill: str
    severity: Literal["major", "minor"] = "major"
    why_it_matters: str
    practice: str
    project: str
    learn: list[str] = Field(default_factory=list, max_length=6)
    verify: str = ""
    resources: list[LearningResource] = Field(default_factory=list, max_length=4)


class GapReport(BaseModel):
    summary: str = ""
    gaps: list[GapItem] = Field(default_factory=list)


class ResumeDesign(BaseModel):
    template: Literal['classic', 'modern', 'creative', 'minimal'] = 'classic'
    accent: str = Field(default='#245747', pattern=r'^#[0-9a-fA-F]{6}$')
    palette: Literal['custom', 'forest', 'navy', 'plum', 'terracotta', 'slate', 'teal'] = 'custom'
    font: Literal['serif', 'sans', 'editorial', 'humanist', 'book', 'geometric', 'mono'] = 'serif'
    photo_size: Literal['small', 'medium', 'large'] = 'medium'
    photo_shape: Literal['round', 'square', 'rounded', 'portrait'] = 'round'
    text_size: Literal['small', 'medium', 'large'] = 'medium'
    spacing: Literal['compact', 'comfortable', 'airy'] = 'comfortable'
    show_photo: bool = True
    company_logos: dict[str, str] = Field(default_factory=dict)
    sections: list[str] = Field(max_length=24,
        default_factory=lambda: ['summary', 'experience', 'skills', 'education'])

    @field_validator('sections')
    @classmethod
    def all_sections(cls, value):
        if len(set(value)) != len(value):
            raise ValueError('Include each section at most once.')
        if any(name not in ('summary', 'experience', 'skills', 'education') and not re.fullmatch(r'custom-[a-z0-9-]{1,60}', name) for name in value):
            raise ValueError('Unknown section.')
        return value


    @field_validator('company_logos')
    @classmethod
    def safe_logos(cls, value):
        from app.services.editor_images import validate_logos
        return validate_logos(value)


class CitedParagraph(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    evidence_ids: list[str] = Field(default_factory=list, max_length=30)


class ApplicationInsightsDraft(BaseModel):
    letter: list[CitedParagraph] = Field(min_length=3, max_length=12)
    verdict: str = Field(min_length=1, max_length=1800)
    risks: list[str] = Field(default_factory=list, max_length=12)
    next_round: str = Field(min_length=1, max_length=1200)


class InsightsVerification(BaseModel):
    supported: bool
    positive_letter: bool
    honest_review: bool
    reasons: list[str] = Field(default_factory=list, max_length=15)


class InsightEdit(BaseModel):
    text: str = Field(min_length=1, max_length=16000)
    expected_revision: str = Field(min_length=1, max_length=64)


class ReviewOnlyDraft(BaseModel):
    verdict: str = Field(min_length=1, max_length=1800)
    risks: list[str] = Field(default_factory=list, max_length=12)
    next_round: str = Field(min_length=1, max_length=1200)


class LetterOnlyDraft(BaseModel):
    letter: list[CitedParagraph] = Field(min_length=3, max_length=12)
