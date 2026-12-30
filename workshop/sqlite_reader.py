"""Short-lived reader for a small, self-contained SQLite file supplied as bytes."""
import base64
import json
import sqlite3
import sys
from contextlib import closing

MAX_FILE = 2_000_000


def check(ok, message):
    if not ok:
        raise ValueError(message)


def quoted(name):
    check(0 < len(name) <= 120 and name.isprintable(), 'Unsupported SQLite identifier.')
    return '"' + name.replace('"', '""') + '"'


def read(db, request):
    data = base64.b64decode(request['file'], validate=True)
    check(len(data) <= MAX_FILE and data.startswith(b'SQLite format 3\0'), 'Select a SQLite file up to 2 MB.')
    check(data[18:20] == b'\1\1', 'Export a standalone SQLite file without WAL first.')
    check(hasattr(db, 'deserialize') and hasattr(db, 'setconfig') and
          hasattr(sqlite3, 'SQLITE_DBCONFIG_TRUSTED_SCHEMA'), 'SQLite import needs Python 3.12+ with defensive SQLite support.')
    db.deserialize(data)
    db.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
    for option in ('TRUSTED_SCHEMA', 'ENABLE_VIEW', 'ENABLE_TRIGGER', 'ENABLE_LOAD_EXTENSION', 'DQS_DML'):
        db.setconfig(getattr(sqlite3, 'SQLITE_DBCONFIG_' + option), False)
    db.execute('PRAGMA query_only=ON')
    db.execute('PRAGMA temp_store=MEMORY')
    # Check storage integrity without evaluating application-defined CHECK expressions.
    db.execute('PRAGMA ignore_check_constraints=ON')
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
    db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 64)
    db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
    budget = iter(range(2000))
    db.set_progress_handler(lambda: next(budget, None) is None, 1000)
    tables = {}
    for kind, name, sql in db.execute('SELECT type,name,sql FROM main.sqlite_schema LIMIT 65'):
        if kind == 'index' and sql is None:
            continue
        check(kind == 'table' and sql and sql.upper().startswith('CREATE TABLE '),
              'Use plain SQLite tables without views, triggers, virtual tables or custom indexes.')
        if name.startswith('sqlite_'):
            continue
        info = list(db.execute('PRAGMA main.table_xinfo(' + quoted(name) + ')'))
        check(info and all(c[6] == 0 for c in info), 'Generated or hidden columns are unsupported.')
        for c in info:
            quoted(c[1])
        tables[name] = [c[1] for c in info]
    check(tables and db.execute('SELECT count(*) FROM main.sqlite_schema').fetchone()[0] <= 64,
          'Use a database with tables and at most 64 schema entries.')
    check(db.execute('PRAGMA main.quick_check(1)').fetchone() == ('ok',),
          'SQLite integrity check failed. Export a fresh copy.')
    if request['action'] == 'schema':
        return tables
    table, mapping = request['table'], request['mapping']
    check(table in tables and all(c in tables[table] for c in mapping.values()),
          'Choose columns from the selected table.')

    # Only allow direct column reads during extraction.
    def authorize(op, target, column, schema, origin):
        allowed = op == sqlite3.SQLITE_SELECT or (
            op == sqlite3.SQLITE_READ and schema == 'main' and target == table and
            column in mapping.values() and origin is None)
        return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY

    db.set_authorizer(authorize)
    columns = ','.join(map(quoted, mapping.values()))
    query = 'SELECT ' + columns + ' FROM main.' + quoted(table) + ' NOT INDEXED LIMIT 5001'
    rows = []
    for values in db.execute(query):
        check(len(rows) < 5000, 'Select a table with at most 5,000 rows.')
        check(all(v is None or isinstance(v, str) and len(v) <= 120 for v in values),
              'Map text columns only, at most 120 characters per field.')
        rows.append({key: value or '' for key, value in zip(mapping, values)})
    return rows


if __name__ == '__main__':
    try:
        with closing(sqlite3.connect(':memory:')) as connection:
            result = dict(value=read(connection, json.load(sys.stdin.buffer)))
    except ValueError as exc:
        result = dict(error=str(exc))
    except (sqlite3.Error, KeyError, TypeError, AttributeError):
        result = dict(error='Unreadable or unsupported SQLite database. Try a plain CSV export.')
    print(json.dumps(result))
