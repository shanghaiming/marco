"""Common API response schemas."""
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageMeta(BaseModel):
    total: int = Field(..., ge=0, description="Total items matching the query")
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)
    has_more: bool


class Paginated(BaseModel, Generic[T]):
    items: list[T]
    meta: PageMeta
