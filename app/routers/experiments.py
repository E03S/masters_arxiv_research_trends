from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from app.config import Settings, get_settings
from app.database import DB
from app.security import User
from app.schemas.experiment import ExperimentCreate, ExperimentRead, ExternalExperimentCreate
from app.repositories import experiments as repo
from app.services import experiments as service

router = APIRouter(prefix="/experiments", tags=["experiments"])


@router.post("", response_model=ExperimentRead, status_code=201)
def create(config: ExperimentCreate, db: DB, settings: Annotated[Settings, Depends(get_settings)]):
    try:
        return service.run(db, settings.data_dir, config, settings.dataset_version)
    except service.DatasetUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/results", response_model=ExperimentRead, status_code=201)
def import_result(body: ExternalExperimentCreate, user: User, db: DB):
    return service.import_result(db, body)


@router.get("", response_model=list[ExperimentRead])
def history(db: DB, limit: Annotated[int, Query(gt=0, le=100)] = 20,
            offset: Annotated[int, Query(ge=0)] = 0,
            category: Annotated[str | None, Query(max_length=32)] = None,
            status: Annotated[str | None, Query(max_length=20)] = None,
            experiment_type: Annotated[str | None, Query(max_length=32)] = None,
            model: Annotated[str | None, Query(max_length=100)] = None):
    return repo.list_rows(db, limit=limit, offset=offset, category=category, status=status,
                          experiment_type=experiment_type, model=model)


@router.get("/{experiment_id}", response_model=ExperimentRead)
def detail(experiment_id: int, db: DB):
    row = repo.get(db, experiment_id)
    if row is None:
        raise HTTPException(404, "Experiment not found")
    return row


@router.delete("/{experiment_id}", status_code=204, response_class=Response)
def remove(experiment_id: int, user: User, db: DB):
    row = repo.get(db, experiment_id)
    if row is None:
        raise HTTPException(404, "Experiment not found")
    repo.delete(db, row)
    return Response(status_code=204)
