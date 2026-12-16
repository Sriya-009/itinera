"""Persist user-scoped live package comparisons."""
from alembic import op
import sqlalchemy as sa
revision='0013_saved_travel_packages'
down_revision='0012_conversational_planning_crm'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('saved_travel_packages',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),
        sa.Column('destination',sa.String(180),nullable=False,server_default=''),
        sa.Column('package_tier',sa.String(30),nullable=False,server_default=''),
        sa.Column('package_json',sa.Text(),nullable=False,server_default='{}'),
        sa.Column('created_at',sa.DateTime(timezone=True),server_default=sa.func.now()))
    op.create_index('ix_saved_travel_packages_user_id','saved_travel_packages',['user_id'])

def downgrade():
    op.drop_index('ix_saved_travel_packages_user_id',table_name='saved_travel_packages')
    op.drop_table('saved_travel_packages')
