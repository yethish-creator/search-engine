"""HTTP layer: validates input, calls the service, maps errors to status codes."""

from fastapi import APIRouter, HTTPException

from src.dto import ErrorResponse, PageResearchRequest, PageResearchResponse
from src.exceptions import DomainNotFoundError
from src.services import page_research_service

router = APIRouter(prefix="/api", tags=["page-research"])


@router.post(
    "/page-research",
    response_model=PageResearchResponse,
    responses={404: {"model": ErrorResponse, "description": "Company website not found"}},
    summary="Find official page research for a topic (JSON body)",
)
def post_page_research(body: PageResearchRequest) -> PageResearchResponse:
    try:
        return page_research_service.page_research(body)
    except DomainNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/health", tags=["meta"], summary="Liveness check")
def health() -> dict[str, str]:
    return {"status": "ok"}
