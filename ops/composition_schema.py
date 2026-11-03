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


PATTERN_COLUMNS = {
    'venture_id': 'INTEGER', 'pattern_type': 'TEXT', 'kind': 'TEXT',
    'segment': 'TEXT', 'channel': 'TEXT', 'feature_set': "TEXT DEFAULT '{}'",
    'outcome_metric': '', 'sample_size': 'INTEGER DEFAULT 0',
    'confidence': 'REAL DEFAULT 0', 'opportunity_id': 'INTEGER', 'sign': 'INTEGER',
    'created_at': 'REAL', 'record_family': 'TEXT',
    'metric_name': 'TEXT', 'metric_value': 'REAL',
}


def ensure_pattern_schema(op):
    """Preserve two producers' IDs and raw data, separating names from values.

    Revenue's outcome_metric was a name; Venture's was a value. A sample-count
    floor is not a statistical significance test or proof of customer benefit.
    """
    with op.db:
        op.db.execute('CREATE TABLE IF NOT EXISTS winning_patterns(id INTEGER PRIMARY KEY)')
        columns = {r['name'] for r in op.db.execute('PRAGMA table_info(winning_patterns)')}
        for name, declaration in PATTERN_COLUMNS.items():
            if name not in columns:
                op.db.execute(f'ALTER TABLE winning_patterns ADD COLUMN {name} {declaration}')
        op.db.execute("UPDATE winning_patterns SET record_family='revenue',metric_name=COALESCE(metric_name,CAST(outcome_metric AS TEXT)) WHERE record_family IS NULL AND kind IS NOT NULL AND pattern_type IS NULL")
        op.db.execute("UPDATE winning_patterns SET record_family='venture',metric_value=COALESCE(metric_value,CAST(outcome_metric AS REAL)) WHERE record_family IS NULL AND pattern_type IS NOT NULL AND kind IS NULL AND typeof(outcome_metric) IN ('integer','real')")
