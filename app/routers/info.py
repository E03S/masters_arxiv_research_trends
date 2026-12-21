from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["info"])


class Info(BaseModel):
    name: str
    version: str
    description: str
    executable_experiments: list[str]
    importable_experiments: list[str]


@router.get("/info", response_model=Info)
def info():
    return Info(name="arXiv Research API", version="1.1.0",
                description="Dataset and citation graph analysis with persistent experiment results",
                executable_experiments=["dataset_analysis"],
                importable_experiments=["classification", "topic_modeling", "emergence_detection",
                                        "forecasting", "drift_analysis"])
