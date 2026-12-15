"""Private transactional state. Never write orders/PII to the GitHub catalogue.

The singleton row deliberately serializes this small team's stock and order
transactions. PostgreSQL row locking and SQLite BEGIN IMMEDIATE prevent lost
updates across gunicorn workers. A revision guards stale browser edits.
"""
from copy import deepcopy
import json
import os
from contextlib import contextmanager
from pathlib import Path
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, Text, select, func, cast
from sqlalchemy.exc import IntegrityError

metadata = MetaData()
state_table = Table('baron_private_v1', metadata, Column('id', Integer, primary_key=True),
                    Column('payload', Text, nullable=False))
backup_table = Table('baron_state_backups', metadata, Column('id', Integer, primary_key=True),
                     Column('payload', Text, nullable=False))
_engines = {}


def engine():
    url = os.environ.get('DATABASE_URL', '')
    if not url:
        if os.environ.get('RENDER'):
            raise ValueError('Configurá DATABASE_URL PostgreSQL para pedidos e inventario persistentes')
        path = Path(__file__).parent / 'instance' / 'baron.sqlite3'
        path.parent.mkdir(exist_ok=True)
        url = 'sqlite:///' + str(path)
    if url.startswith(('postgres://', 'postgresql://')):
        url = 'postgresql+psycopg://' + url.split('://', 1)[1]
    if url not in _engines:
        eng = create_engine(url, pool_pre_ping=True, **({'connect_args': {'timeout': 30}} if url.startswith('sqlite:') else {}))
        with eng.begin() as connection:
            if eng.dialect.name=='postgresql':
                # Serialize additive DDL across gunicorn workers during first rollout.
                connection.exec_driver_sql('SELECT pg_advisory_xact_lock(70421983)')
            metadata.create_all(connection)
        try:
            with eng.begin() as conn:
                conn.execute(state_table.insert().values(id=1, payload=json.dumps({
                    'schema': 1, 'sequence': 0, 'orders': {}, 'lots': {}, 'reservations': [],
                    'movements': [], 'preferences': {}, 'audit': [], 'config': None})))
        except IntegrityError:
            pass  # Another worker initialized the singleton.
        _engines[url] = eng
    return _engines[url]


@contextmanager
def transaction():
    eng = engine()
    with eng.connect() as conn:
        if eng.dialect.name == 'sqlite':
            conn.exec_driver_sql('BEGIN IMMEDIATE')
        else:
            conn.begin()
        try:
            payload = conn.execute(select(state_table.c.payload).where(state_table.c.id == 1).with_for_update()).scalar_one()
            state = json.loads(payload)
            if state.get('schema',1)<3:
                # Backup and additive migration share the same commit/rollback.
                conn.execute(backup_table.insert().values(payload=payload))
                state.setdefault('users',{})
                state['schema']=3
            if not state.get('workflow_history_v1'):
                from monthly_balance import migrate_history
                if state['orders']:
                    conn.execute(backup_table.insert().values(payload=payload))
                migrate_history(state)
                state['workflow_history_v1']=True
            if not state.get('workflow_ready_v1'):
                from production_progress import sync_ready
                if state['orders']:
                    conn.execute(backup_table.insert().values(payload=payload))
                sync_ready(state)
                state['workflow_ready_v1']=True
            before_stock={k:deepcopy(state.get(k,{})) for k in ("lots","component_lots")}
            yield state
            from stock_audit import record_changes
            record_changes(state,before_stock)
            encoded=json.dumps(state, ensure_ascii=False, allow_nan=False)
            if encoded != payload:
                conn.execute(state_table.update().where(state_table.c.id == 1).values(payload=encoded))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise


def authorization_snapshot():
    """Read only the authorization fields, without locking or transferring orders."""
    eng=engine()
    keys=('users','legacy_users_imported','schema')
    if eng.dialect.name=='postgresql':
        from sqlalchemy.dialects.postgresql import JSONB
        fields=[func.jsonb_extract_path_text(cast(state_table.c.payload,JSONB),key) for key in keys]
    else:
        fields=[func.json_extract(state_table.c.payload,'$.'+key) for key in keys]
    with eng.connect() as conn:
        row=conn.execute(select(*fields).where(state_table.c.id==1)).one()
    return {key:json.loads(value) if isinstance(value,str) and key in ('users','schema') else value
            for key,value in zip(keys,row)}
