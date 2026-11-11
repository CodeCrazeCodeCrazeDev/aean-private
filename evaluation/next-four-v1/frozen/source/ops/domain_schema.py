"""Shared venture tables and additive migrations for both domain clients.

Existing row IDs are preserved, including references from reports/outcomes.
Legacy rows without an unambiguous owner stay unowned and cannot authorize work.
"""
import time

OPPORTUNITY_COLUMNS = {
    'venture_id': 'INTEGER', 'venture': 'TEXT', 'description': 'TEXT',
    'market_size_est': 'REAL', 'competition': 'TEXT',
    'probability': 'REAL DEFAULT 0', 'supporting_signals': "TEXT DEFAULT '[]'",
    'market_size': 'REAL', 'pain_intensity': 'REAL', 'wtp': 'REAL',
    'competition_score': 'REAL', 'feasibility': 'REAL', 'capital_req': 'REAL',
    'time_to_revenue': 'REAL', 'optionality': 'REAL', 'score': 'REAL',
    'confidence': 'REAL', 'evidence_quality': 'REAL', 'unknowns': 'TEXT',
    'status': "TEXT DEFAULT 'sensed'", 'created_at': 'REAL',
}
EXPERIMENT_COLUMNS = {
    'venture_id': 'INTEGER', 'venture': 'TEXT', 'offer_id': 'INTEGER',
    'task_id': 'INTEGER', 'hypothesis': "TEXT DEFAULT ''",
    'action': "TEXT DEFAULT ''", 'cost_cap': 'REAL DEFAULT 0',
    'baseline': 'REAL', 'stop_rule': 'TEXT', 'locked': 'INTEGER DEFAULT 0',
    'status': "TEXT DEFAULT 'preregistered'", 'created_at': 'REAL',
    'hypothesis_id': 'INTEGER', 'design': 'TEXT', 'cost': 'REAL',
    'info_gain': 'REAL', 'can_kill': 'INTEGER', 'result': 'TEXT',
    'interview_session_id': 'TEXT', 'reviewed_by': 'TEXT', 'reviewed_at': 'REAL',
}


def ensure_domain_schema(op):
    db = op.db
    with db:
        for table, columns in (('opportunities', OPPORTUNITY_COLUMNS),
                               ('experiments', EXPERIMENT_COLUMNS)):
            definitions = ','.join(f'{name} {decl}' for name, decl in columns.items())
            db.execute(f'CREATE TABLE IF NOT EXISTS {table}(id INTEGER PRIMARY KEY,{definitions})')
            existing = {r['name'] for r in db.execute(f'PRAGMA table_info({table})')}
            for name, declaration in columns.items():
                if name not in existing:
                    db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {declaration}')
            # Migrate unique text owners without guessing across duplicate names.
            for row in db.execute(f'SELECT DISTINCT venture FROM {table} WHERE venture_id IS NULL AND venture IS NOT NULL').fetchall():
                owners = db.execute('SELECT id FROM ventures WHERE name=?', (row['venture'],)).fetchall()
                if not owners:
                    vid = db.execute('INSERT INTO ventures(name,created_at) VALUES(?,?)',
                                     (row['venture'], time.time())).lastrowid
                elif len(owners) == 1:
                    vid = owners[0]['id']
                else:
                    continue
                db.execute(f'UPDATE {table} SET venture_id=? WHERE venture=? AND venture_id IS NULL', (vid, row['venture']))
            db.execute(f'UPDATE {table} SET venture=(SELECT name FROM ventures WHERE id={table}.venture_id) WHERE venture IS NULL')


def venture_id(op, name):
    rows = op.db.execute('SELECT id FROM ventures WHERE name=?', (name,)).fetchall()
    if len(rows) > 1:
        raise ValueError('ambiguous venture name; use a unique name')
    return rows[0]['id'] if rows else op.create_venture(name)
