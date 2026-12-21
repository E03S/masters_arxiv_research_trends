"""add extensible experiment metadata without losing existing results"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("experiments", sa.Column("experiment_type", sa.String(32), nullable=False,
                                          server_default="dataset_analysis"))
    op.add_column("experiments", sa.Column("model", sa.String(100), nullable=True))
    op.add_column("experiments", sa.Column("dataset", sa.String(200), nullable=False,
                                          server_default="legacy-unspecified"))
    op.create_index("ix_experiments_experiment_type", "experiments", ["experiment_type"])
    op.create_index("ix_experiments_model", "experiments", ["model"])
    # Batch mode keeps this migration compatible with SQLite test databases.
    with op.batch_alter_table("experiments") as batch:
        batch.alter_column("experiment_type", existing_type=sa.String(32), server_default=None)
        batch.alter_column("dataset", existing_type=sa.String(200), server_default=None)


def downgrade():
    op.drop_index("ix_experiments_model", table_name="experiments")
    op.drop_index("ix_experiments_experiment_type", table_name="experiments")
    with op.batch_alter_table("experiments") as batch:
        batch.drop_column("dataset")
        batch.drop_column("model")
        batch.drop_column("experiment_type")
