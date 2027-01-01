"""Request and response shapes for the page-research API."""

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class SearchBy(str, Enum):
    """Where to look for pages."""

    COMPANY_DOMAIN = "company_domain"  # the company's own site, falling back to study sites
    STUDY_DOMAIN = "study_domain"      # config/research_domains.json only
    SOCIAL_DOMAIN = "social_domain"    # config/social_domains.json (Reddit, Glassdoor, ...)


class ResearchOptions(BaseModel):
    """Fields shared by the single-topic and batch requests."""

    company: str | None = Field(
        None, description='Company name, e.g. "IBM". Required for company_domain; for '
                          "social_domain it narrows company-specific sites; ignored for study_domain.",
        examples=["IBM"])
    search_by: SearchBy = Field(
        SearchBy.COMPANY_DOMAIN,
        description="company_domain: the company's site, then study sites if it comes up short. "
                    "study_domain: study sites only. social_domain: discussion sites only.")
    domain: str | None = Field(None, description="Company site, to skip auto-detection "
                                                 "(company_domain only)", examples=["ibm.com"])
    limit: int = Field(10, ge=1, le=50, description="Maximum number of links (per topic)")
    fallback: bool = Field(True, description="company_domain only: use study sites if the company "
                                             "site comes up short")

    @field_validator("search_by", mode="before")
    @classmethod
    def _normalise_search_by(cls, v):
        # Accept "company domain", "Study-Domain" etc. as well as "company_domain".
        if isinstance(v, str):
            return v.strip().lower().replace(" ", "_").replace("-", "_")
        return v

    @model_validator(mode="after")
    def _company_needed_for_company_domain(self):
        if self.search_by is SearchBy.COMPANY_DOMAIN and not (self.company or "").strip():
            raise ValueError("company is required when search_by is 'company_domain'")
        return self


class PageResearchRequest(ResearchOptions):
    topic: str = Field(min_length=1, description='What to research, e.g. "machine learning"',
                       examples=["artificial intelligence"])


class PageResearchLink(BaseModel):
    title: str
    url: str
    site: str = Field(description="Domain the link belongs to")
    hits: int = Field(description="How many of the search phrasings returned this page")


class PageResearchResponse(BaseModel):
    company: str | None
    domain: str | None = Field(description="The company's site; null unless search_by is company_domain")
    topic: str
    search_by: SearchBy = SearchBy.COMPANY_DOMAIN
    official: list[PageResearchLink] = Field(description="Company site (company_domain only)")
    trusted: list[PageResearchLink] = Field(description="Study sites: the fallback, or the main "
                                                        "result for study_domain")
    social: list[PageResearchLink] = Field(default_factory=list,
                                           description="Discussion sites (social_domain only)")


class BatchPageResearchRequest(ResearchOptions):
    topics: list[str] = Field(min_length=1, max_length=10,
                              description="Topics to research (1-10). Duplicates are ignored.",
                              examples=[["artificial intelligence", "machine learning"]])


class BatchLink(PageResearchLink):
    source: Literal["official", "trusted", "social"] = Field(
        description="'official' = the company's own site, 'trusted' = study site, "
                    "'social' = discussion site")


class BatchPageResearchResponse(BaseModel):
    company: str | None
    domain: str | None
    search_by: SearchBy = SearchBy.COMPANY_DOMAIN
    results: dict[str, list[BatchLink]] = Field(
        description="Topic -> links, official first, then trusted, then social. Keys are the "
                    "topics after whitespace cleanup.")


class ErrorResponse(BaseModel):
    detail: str
