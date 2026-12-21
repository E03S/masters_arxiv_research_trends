from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.experiment import Experiment


def create(db: Session, *, name: str, category: str | None, config: dict, metrics: dict,
           experiment_type: str, model: str | None, dataset: str):
    row = Experiment(name=name, category=category, config=config, metrics=metrics, status="completed",
                     experiment_type=experiment_type, model=model, dataset=dataset)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get(db: Session, experiment_id: int):
    return db.get(Experiment, experiment_id)


def list_rows(db: Session, *, limit: int, offset: int, category: str | None, status: str | None, experiment_type: str | None = None, model: str | None = None):
    query = select(Experiment)
    if category is not None:
        query = query.where(Experiment.category == category)
    if status is not None:
        query = query.where(Experiment.status == status)
    if experiment_type is not None:
        query = query.where(Experiment.experiment_type == experiment_type)
    if model is not None:
        query = query.where(Experiment.model == model)
    return list(db.scalars(query.order_by(Experiment.id.asc()).offset(offset).limit(limit)))


def delete(db: Session, row: Experiment):
    db.delete(row)
    db.commit()
