"""Query parameters limit and offset, shared by every paginated list endpoint."""

from typing import Annotated

from fastapi import Depends, Query

from app.schemas.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, PageParams


def page_params(
    limit: Annotated[
        int, Query(ge=1, le=MAX_PAGE_SIZE, description=f"Page size, 1–{MAX_PAGE_SIZE}")
    ] = DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0, description="Number of items to skip")] = 0,
) -> PageParams:
    return PageParams(limit=limit, offset=offset)


PageParamsDep = Annotated[PageParams, Depends(page_params)]
