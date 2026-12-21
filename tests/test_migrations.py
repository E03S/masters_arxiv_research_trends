import json
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text


def test_upgrade_existing_database(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    monkeypatch.setenv('DATABASE_URL', url)
    cfg = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
    command.upgrade(cfg, '0001')
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO experiments (name,status,category,config,metrics) "
                          "VALUES (:name,'completed',NULL,:config,:metrics)"),
                     {'name': 'old record', 'config': json.dumps({'name': 'old record'}), 'metrics': '{}'})
    command.upgrade(cfg, 'head')
    command.check(cfg)
    with engine.connect() as conn:
        row = conn.execute(text('SELECT name,experiment_type,dataset FROM experiments')).one()
        assert tuple(row) == ('old record', 'dataset_analysis', 'legacy-unspecified')
    command.downgrade(cfg, '0001')
    with engine.connect() as conn:
        assert conn.execute(text('SELECT name FROM experiments')).scalar_one() == 'old record'
    engine.dispose()
