"""Request and response shapes for the page-research API."""

from pydantic import BaseModel, Field


class PageResearchRequest(BaseModel):
    company: str = Field(min_length=1, description='Company name, e.g. "IBM"', examples=["IBM"])
    topic: str = Field(min_length=1, description='What to research, e.g. "machine learning"',
                       examples=["artificial intelligence"])
    domain: str | None = Field(None, description="Company site, to skip auto-detection",
                               examples=["ibm.com"])
    limit: int = Field(10, ge=1, le=50, description="Maximum number of links")
    fallback: bool = Field(True, description="Use trusted research sites if the company site comes up short")


class PageResearchLink(BaseModel):
    title: str
    url: str
    site: str = Field(description="Domain the link belongs to")
    hits: int = Field(description="How many of the search phrasings returned this page")


class PageResearchResponse(BaseModel):
    company: str
    domain: str
    topic: str
    official: list[PageResearchLink]
    trusted: list[PageResearchLink]


class ErrorResponse(BaseModel):
    detail: str
