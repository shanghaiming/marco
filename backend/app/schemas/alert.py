"""Alert rule & event schemas."""
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

# Operators supported by the scanner
VALID_OPERATORS = {"gt", "lt", "gte", "lte", "crosses_above", "crosses_below"}

OP_SYMBOL = {
    "gt": ">",
    "lt": "<",
    "gte": ">=",
    "lte": "<=",
    "crosses_above": "crosses above",
    "crosses_below": "crosses below",
}


class AlertRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    indicator_code: str = Field(..., min_length=1, max_length=64)
    operator: str
    threshold: float
    enabled: bool = True
    description: str | None = None

    @model_validator(mode="after")
    def _validate_operator(self) -> "AlertRuleCreate":
        if self.operator not in VALID_OPERATORS:
            raise ValueError(
                f"operator must be one of {sorted(VALID_OPERATORS)}"
            )
        return self


class AlertRuleUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    operator: str | None = None
    threshold: float | None = None
    enabled: bool | None = None
    description: str | None = None

    @model_validator(mode="after")
    def _validate_operator(self) -> "AlertRuleUpdate":
        if (
            self.operator is not None
            and self.operator not in VALID_OPERATORS
        ):
            raise ValueError(
                f"operator must be one of {sorted(VALID_OPERATORS)}"
            )
        return self


class AlertRuleOut(BaseModel):
    id: int
    name: str
    indicator_code: str
    operator: str
    threshold: float
    enabled: bool
    description: str | None = None
    last_fired_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AlertEventOut(BaseModel):
    id: int
    rule_id: int
    fired_at: datetime
    observation_ts: datetime
    value: float
    message: str
    acknowledged: bool
    # Joined fields for convenience
    rule_name: str | None = None
    indicator_code: str | None = None
