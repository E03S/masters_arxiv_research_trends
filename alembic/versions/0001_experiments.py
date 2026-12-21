"""create experiments table"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("experiments", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("name", sa.String(200), nullable=False),
                    sa.Column("status", sa.String(20), nullable=False),
                    sa.Column("category", sa.String(32), nullable=True),
                    sa.Column("config", sa.JSON(), nullable=False),
                    sa.Column("metrics", sa.JSON(), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_experiments_category", "experiments", ["category"])
    op.create_index("ix_experiments_status", "experiments", ["status"])


def downgrade():
    op.drop_index("ix_experiments_status", table_name="experiments")
    op.drop_index("ix_experiments_category", table_name="experiments")
    op.drop_table("experiments")
