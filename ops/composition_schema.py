"""Additive compatibility for legacy research and adversary attack records.

Both APIs historically used 'attacks'. Keep row IDs and existing data while
adding each producer's columns; readers must filter by their record family.

If the existing table declares a column NOT NULL for the OTHER family's
data (e.g. research's hypothesis_id NOT NULL breaking adversary inserts),
the table is rebuilt losslessly: same ids, same rows, relaxed nullability.
"""

# The union of both producers' columns. Only 'id' is NOT NULL; every
# record-family column must accept NULL because each family leaves the
# other's empty.
COLUMNS = {'hypothesis_id': 'INTEGER', 'attack_type': 'TEXT',
           'description': "TEXT DEFAULT ''",
           'status': "TEXT DEFAULT 'unresolved'",
           'adversary_id': 'INTEGER', 'target': 'TEXT', 'method': 'TEXT',
           'hidden': 'INTEGER DEFAULT 0', 'created_at': 'REAL'}


def ensure_attack_schema(op):
    op.db.execute('CREATE TABLE IF NOT EXISTS attacks(id INTEGER PRIMARY KEY)')
    existing = {r['name'] for r in op.db.execute(
        'PRAGMA table_info(attacks)')}
    for name, ddl in COLUMNS.items():
        if name not in existing:
            op.db.execute(f'ALTER TABLE attacks ADD COLUMN {name} {ddl}')

    # Relax family-specific NOT NULL constraints by rebuilding the table
    # when needed — ALTER TABLE cannot drop a NOT NULL in SQLite.
    info = {r['name']: r for r in op.db.execute(
        'PRAGMA table_info(attacks)')}
    needs_rebuild = any(info[c]['notnull'] for c in COLUMNS)
    if needs_rebuild:
        cols = [r['name'] for r in op.db.execute(
            'PRAGMA table_info(attacks)') if r['name'] != 'id']
        collist = ','.join(cols)
        # Rebuild WITH each column's declared type/default — bare names
        # would silently strip DEFAULTs like status='unresolved'.
        defs = ','.join(f'{c} {COLUMNS[c]}' for c in cols)
        op.db.executescript(f'''
            CREATE TABLE attacks_mig(id INTEGER PRIMARY KEY,{defs});
            INSERT INTO attacks_mig(id,{collist})
              SELECT id,{collist} FROM attacks;
            DROP TABLE attacks;
            ALTER TABLE attacks_mig RENAME TO attacks;
        ''')
    op.db.commit()
