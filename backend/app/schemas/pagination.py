"""One response format for every list that can grow: a page of items plus the total.

Offset pagination (limit/offset): the lists are small (about 100 exercises, tens of
plans and sessions) and change rarely, so the simpler offset form is enough; the
reasons are in docs/api/strategy.md ("Pagination").
"""

from dataclasses import dataclass
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

T = TypeVar("T")


@dataclass(frozen=True)
class PageParams:
    limit: int = DEFAULT_PAGE_SIZE
    offset: int = 0


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int = Field(ge=0, description="Number of items that match the filters (all pages)")
    limit: int = Field(ge=1, le=MAX_PAGE_SIZE, description="Page size that was used")
    offset: int = Field(ge=0, description="Number of items skipped before this page")
