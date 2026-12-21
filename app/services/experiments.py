from collections import Counter
from pathlib import Path
import math
import pandas as pd
from sqlalchemy.orm import Session
from app.schemas.experiment import DatasetMetrics, ExperimentCreate, ExternalExperimentCreate
from app.repositories import experiments as repo
from dataset_report import components


class DatasetUnavailable(Exception):
    pass


def analyze(data_dir: Path, config: ExperimentCreate) -> DatasetMetrics:
    """Use the same metadata/edge format and weak-component algorithm as the CLI report."""
    try:
        meta = pd.read_csv(data_dir / "papers_meta.csv", dtype={"id": str})
        edges = pd.read_csv(data_dir / "edges.csv", dtype=str)
        required = {"id", "published", "primary_category", "citation_count"}
        if not required.issubset(meta.columns) or not {"src", "dst"}.issubset(edges.columns):
            raise ValueError("Missing required columns")
    except (OSError, ValueError, UnicodeError) as exc:
        raise DatasetUnavailable("Dataset missing or invalid; provide papers_meta.csv and edges.csv") from exc

    meta = meta.dropna(subset=["id"]).drop_duplicates("id").copy()
    if "source" in meta:
        meta["source"] = meta["source"].fillna("core")
    else:
        meta["source"] = "core"
    meta["year"] = pd.to_datetime(meta["published"], utc=True, errors="coerce", format="mixed").dt.year
    if config.source != "all":
        meta = meta[meta["source"] == config.source]
    if config.category is not None:
        meta = meta[meta["primary_category"] == config.category]
    if config.start_year is not None:
        meta = meta[meta["year"] >= config.start_year]
    if config.end_year is not None:
        meta = meta[meta["year"] <= config.end_year]
    ids = set(meta["id"])
    # Induced subgraph: both citing and cited publication must belong to the selection.
    edges = edges[edges["src"].isin(ids) & edges["dst"].isin(ids)].drop_duplicates()
    touched = set(edges["src"]) | set(edges["dst"])
    sizes = components(edges) if not edges.empty else []
    largest_component = max(sizes, default=1 if ids else 0)
    citations = pd.to_numeric(meta["citation_count"], errors="coerce").dropna()
    citations = citations[citations.map(math.isfinite) & (citations >= 0)]
    years = Counter(str(int(y)) for y in meta["year"].dropna())
    categories = Counter(str(c) for c in meta["primary_category"].dropna())
    return DatasetMetrics(
        papers=len(meta),
        citation_edges=len(edges),
        papers_with_citation_count=len(citations),
        mean_citations=float(citations.mean()) if len(citations) else None,
        papers_by_year=dict(sorted(years.items())),
        papers_by_category=dict(sorted(categories.items())),
        largest_weak_component=largest_component,
        isolated_papers=len(ids - touched),
    )


def run(db: Session, data_dir: Path, config: ExperimentCreate, dataset: str):
    metrics = analyze(data_dir, config)
    return repo.create(
        db,
        name=config.name,
        category=config.category,
        config=config.model_dump(mode="json"),
        metrics=metrics.model_dump(mode="json"),
        experiment_type="dataset_analysis",
        model=None,
        dataset=dataset,
    )


def import_result(db: Session, body: ExternalExperimentCreate):
    return repo.create(
        db,
        name=body.name,
        category=body.category,
        config=body.config,
        metrics=body.metrics,
        experiment_type=body.experiment_type,
        model=body.model,
        dataset=body.dataset,
    )
