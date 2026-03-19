from alembic import op
import sqlalchemy as sa
import sqlmodel # Asegúrate de que esto esté importado si usas AutoString
from typing import Union, Sequence

# revision identifiers, used by Alembic.
revision: str = 'b24dc416cfa5'
down_revision: Union[str, Sequence[str], None] = '4fd1272850bb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. RENOMBRADO SEGURO (Mantiene los datos y evita el error de Not Null)
    op.alter_column('device_configs', 'device_source', new_column_name='node_source')
    op.alter_column('schedule_trials', 'device_source', new_column_name='node_source')

    # 2. GESTIÓN DE ÍNDICES
    op.drop_index('ix_device_configs_device_source', table_name='device_configs')
    op.create_index(op.f('ix_device_configs_node_source'), 'device_configs', ['node_source'], unique=False)

    # 3. ELIMINACIÓN DE COLUMNAS OBSOLETAS (Las que ya no usas por el nuevo modelo)
    # Estas sí se borran porque entiendo que ya no las necesitas en la tabla plana
    columns_to_drop = [
        'formula', 'min_val', 'device_id', 'float_mode', 'scale', 
        'modbus_register', 'signed', 'max_val', 'bits', 'type', 
        'ip', 'swap_words', 'interval', 'count'
    ]
    for col in columns_to_drop:
        op.drop_column('device_configs', col)


def downgrade() -> None:
    """Downgrade schema."""
    # 1. REVERTIR RENOMBRADO
    op.alter_column('device_configs', 'node_source', new_column_name='device_source')
    op.alter_column('schedule_trials', 'node_source', new_column_name='device_source')

    # 2. REVERTIR ÍNDICES
    op.drop_index('ix_device_configs_node_source', table_name='device_configs')
    op.create_index('ix_device_configs_device_source', 'device_configs', ['device_source'], unique=False)

    # 3. RESTAURAR COLUMNAS (Aviso: Los datos borrados en el upgrade no se recuperan automáticamente)
    # Se añaden de nuevo con nullable=True para que el downgrade no falle
    op.add_column('device_configs', sa.Column('count', sa.INTEGER(), nullable=True))
    op.add_column('device_configs', sa.Column('interval', sa.FLOAT(), nullable=True))
    op.add_column('device_configs', sa.Column('swap_words', sa.BOOLEAN(), nullable=True))
    op.add_column('device_configs', sa.Column('ip', sa.VARCHAR(), nullable=True))
    op.add_column('device_configs', sa.Column('type', sa.INTEGER(), nullable=True))
    op.add_column('device_configs', sa.Column('bits', sa.INTEGER(), nullable=True))
    op.add_column('device_configs', sa.Column('max_val', sa.FLOAT(), nullable=True))
    op.add_column('device_configs', sa.Column('signed', sa.BOOLEAN(), nullable=True))
    op.add_column('device_configs', sa.Column('modbus_register', sa.INTEGER(), nullable=True))
    op.add_column('device_configs', sa.Column('scale', sa.FLOAT(), nullable=True))
    op.add_column('device_configs', sa.Column('float_mode', sa.BOOLEAN(), nullable=True))
    op.add_column('device_configs', sa.Column('device_id', sa.INTEGER(), nullable=True))
    op.add_column('device_configs', sa.Column('min_val', sa.FLOAT(), nullable=True))
    op.add_column('device_configs', sa.Column('formula', sa.VARCHAR(), nullable=True))