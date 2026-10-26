"""Additive compatibility for legacy research and adversary attack records.

Both APIs historically used 'attacks'. Keep row IDs and existing data while
adding each producer's columns; readers must filter by their record family.
"""


def ensure_attack_schema(op):
    columns={'hypothesis_id':'INTEGER','attack_type':'TEXT','description':"TEXT DEFAULT ''",
        'status':"TEXT DEFAULT 'unresolved'",'adversary_id':'INTEGER','target':'TEXT','method':'TEXT',
        'hidden':'INTEGER DEFAULT 0','created_at':'REAL'}
    op.db.execute('CREATE TABLE IF NOT EXISTS attacks(id INTEGER PRIMARY KEY)')
    existing={r['name'] for r in op.db.execute('PRAGMA table_info(attacks)')}
    for name,ddl in columns.items():
        if name not in existing:op.db.execute(f'ALTER TABLE attacks ADD COLUMN {name} {ddl}')
    op.db.commit()
