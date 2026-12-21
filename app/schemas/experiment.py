from datetime import datetime
from typing import Annotated, Literal
import json
from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


class ExperimentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=32)
    start_year: int | None = Field(default=None, ge=1991, le=2100)
    end_year: int | None = Field(default=None, ge=1991, le=2100)
    source: Literal["all", "core", "snowball"] = "core"

    @model_validator(mode="after")
    def check_years(self):
        if self.start_year is not None and self.end_year is not None and self.start_year > self.end_year:
            raise ValueError("start_year must not exceed end_year")
        return self


class DatasetMetrics(BaseModel):
    papers: int
    citation_edges: int
    papers_with_citation_count: int
    mean_citations: float | None
    papers_by_year: dict[str, int]
    papers_by_category: dict[str, int]
    largest_weak_component: int
    isolated_papers: int


class ExperimentBaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    status: Literal["completed"]
    category: str | None
    model: str | None
    dataset: str
    created_at: datetime


ExternalType = Literal["classification", "topic_modeling", "emergence_detection", "forecasting", "drift_analysis"]


class DatasetExperimentRead(ExperimentBaseRead):
    experiment_type: Literal["dataset_analysis"]
    config: ExperimentCreate
    metrics: DatasetMetrics


class ExternalExperimentRead(ExperimentBaseRead):
    experiment_type: ExternalType
    config: dict[str, JsonValue]
    metrics: dict[str, JsonValue]


ExperimentRead = Annotated[DatasetExperimentRead | ExternalExperimentRead, Field(discriminator="experiment_type")]


class ExternalExperimentCreate(BaseModel):
    """Import actual results calculated by a separate research script or notebook."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    experiment_type: ExternalType
    model: str = Field(min_length=1, max_length=100)
    dataset: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=32)
    config: dict[str, JsonValue]
    metrics: dict[str, JsonValue] = Field(min_length=1)

    @model_validator(mode="after")
    def valid_json(self):
        # PostgreSQL JSON cannot store non-finite floating point values.
        json.dumps({"config": self.config, "metrics": self.metrics}, allow_nan=False)
        return self
