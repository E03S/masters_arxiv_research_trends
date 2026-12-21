from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import get_settings
from app.database import get_engine
from app.models.experiment import Experiment
from app.schemas.experiment import ExperimentCreate
from app.services.experiments import run


def main():
    settings = get_settings()
    name = "Initial dataset analysis"
    with Session(get_engine(settings.database_url)) as db:
        if db.scalar(select(Experiment).where(Experiment.name == name, Experiment.dataset == settings.dataset_version)) is None:
            row = run(db, settings.data_dir, ExperimentCreate(name=name, source="all"), settings.dataset_version)
            print(f"Created experiment {row.id}")
        else:
            print("Initial experiment already exists")


if __name__ == "__main__":
    main()
