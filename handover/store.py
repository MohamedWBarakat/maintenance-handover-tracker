"""SQLite transactions, optimistic concurrency and a hash-linked application audit log."""
import csv
from datetime import datetime, timezone
import hashlib
from io import StringIO
import json
from pathlib import Path
import sqlite3

from .rules import DEMO_CLOCK, FIELDS, flags, timestamp, validate


class ConflictError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


class Store:
    def __init__(self, path, seed=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript('''
            CREATE TABLE IF NOT EXISTS orders (
              id TEXT PRIMARY KEY, title TEXT NOT NULL, site TEXT NOT NULL, asset TEXT NOT NULL,
              status TEXT NOT NULL, priority INTEGER NOT NULL, owner TEXT NOT NULL,
              due_at TEXT NOT NULL, evidence TEXT NOT NULL, note TEXT NOT NULL,
              updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS events (
              sequence INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL,
              action TEXT NOT NULL, actor TEXT NOT NULL, effective_at TEXT NOT NULL,
              recorded_at TEXT NOT NULL, before_json TEXT NOT NULL, after_json TEXT NOT NULL,
              change_note TEXT NOT NULL, previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
              BEGIN SELECT RAISE(ABORT, 'Audit events are append-only'); END;
            CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
              BEGIN SELECT RAISE(ABORT, 'Audit events are append-only'); END;
            ''')
            if seed and con.execute('SELECT COUNT(*) FROM orders').fetchone()[0] == 0:
                for row in seed:
                    clean = validate(row, enforce_close=False)
                    clean.update(updated_at=timestamp(row['updated_at']).isoformat(), version=1)
                    self._insert(con, clean)
                    self._event(con, clean['id'], 'Imported demo fixture', 'Demo generator',
                                DEMO_CLOCK, {}, clean, 'Demonstration record; not an employer record.')

    def connect(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute('PRAGMA foreign_keys=ON')
        return con

    def _insert(self, con, item):
        names = list(FIELDS) + ['updated_at', 'version']
        con.execute(f'INSERT INTO orders ({",".join(names)}) VALUES ({",".join("?" for _ in names)})',
                    [item[name] for name in names])

    def _event(self, con, order_id, action, actor, effective_at, before, after, note):
        latest = con.execute('SELECT event_hash FROM events ORDER BY sequence DESC LIMIT 1').fetchone()
        previous = latest['event_hash'] if latest else '0' * 64
        value = {'order_id': order_id, 'action': action, 'actor': actor,
                 'effective_at': effective_at, 'recorded_at': datetime.now(timezone.utc).isoformat(),
                 'before_json': canonical(before), 'after_json': canonical(after),
                 'change_note': note, 'previous_hash': previous}
        digest = hashlib.sha256(canonical(value).encode()).hexdigest()
        value['event_hash'] = digest
        con.execute(f'INSERT INTO events ({",".join(value)}) VALUES ({",".join("?" for _ in value)})',
                    list(value.values()))

    def snapshot(self, as_of=DEMO_CLOCK):
        clock = timestamp(as_of)
        with self.connect() as con:
            orders = [dict(row) for row in con.execute('SELECT * FROM orders ORDER BY priority, due_at, id')]
        for item in orders:
            item['flags'] = flags(item, clock)
        return {'as_of': clock.isoformat(), 'orders': orders,
                'summary': {'total': len(orders), 'active': sum(o['status'] != 'Closed' for o in orders),
                            'flagged': sum(bool(o['flags']) for o in orders),
                            'missing_owner': sum(not o['owner'] for o in orders),
                            'closed': sum(o['status'] == 'Closed' for o in orders)},
                'audit': self.verify_audit(),
                'provenance': 'Purpose-built demonstration records. No OPG, customer or employee records.'}

    def history(self, order_id=None):
        with self.connect() as con:
            sql = 'SELECT * FROM events' + (' WHERE order_id=?' if order_id else '') + ' ORDER BY sequence DESC'
            rows = [dict(r) for r in con.execute(sql, (order_id,) if order_id else ())]
        for row in rows:
            row['before'] = json.loads(row.pop('before_json'))
            row['after'] = json.loads(row.pop('after_json'))
        return rows

    def verify_audit(self):
        previous, checked = '0' * 64, 0
        with self.connect() as con:
            for row in con.execute('SELECT * FROM events ORDER BY sequence'):
                item = dict(row)
                sequence, digest = item.pop('sequence'), item.pop('event_hash')
                expected = hashlib.sha256(canonical(item).encode()).hexdigest()
                if item['previous_hash'] != previous or digest != expected:
                    return {'valid': False, 'checked': checked, 'failed_sequence': sequence}
                previous, checked = digest, checked + 1
        return {'valid': True, 'checked': checked, 'last_hash': previous}

    def update(self, order_id, patch, expected_version, actor, change_note='', as_of=DEMO_CLOCK):
        if type(expected_version) is not int:
            raise ValueError('An integer expected_version is required.')
        if not isinstance(patch, dict) or set(patch) - set(FIELDS[1:]):
            raise ValueError('Patch contains unsupported fields.')
        if not isinstance(actor, str):
            raise ValueError('Reviewer must be text.')
        actor = actor.strip()
        if not actor or len(actor) > 100:
            raise ValueError('Enter a reviewer name or team, up to 100 characters.')
        if not isinstance(change_note, str) or len(change_note) > 1200:
            raise ValueError('Change note must be at most 1200 characters.')
        clock = timestamp(as_of).isoformat()
        with self.connect() as con:
            con.execute('BEGIN IMMEDIATE')
            old_row = con.execute('SELECT * FROM orders WHERE id=?', (order_id,)).fetchone()
            if old_row is None:
                raise ValueError('Record was not found.')
            old = dict(old_row)
            if old['version'] != expected_version:
                raise ConflictError('This record changed in another view. Refresh it before saving.')
            if timestamp(clock) < timestamp(old['updated_at']):
                raise ValueError('The analysis clock predates this record. Advance the clock before editing.')
            item = validate({**old, **patch})
            if old['status'] == 'Closed' and item['status'] != 'Closed' and not change_note.strip():
                raise ValueError('Reopening a closed record requires a change note.')
            if all(item[name] == old[name] for name in FIELDS):
                return old
            item.update(updated_at=clock, version=old['version'] + 1)
            fields = list(FIELDS[1:]) + ['updated_at', 'version']
            con.execute(f'UPDATE orders SET {",".join(name + "=?" for name in fields)} WHERE id=?',
                        [item[name] for name in fields] + [order_id])
            self._event(con, order_id, 'Updated record', actor, clock, old, item, change_note.strip())
        return item

    def preview_import(self, text):
        reader = csv.DictReader(StringIO(text.lstrip('\ufeff')))
        if reader.fieldnames != list(FIELDS):
            raise ValueError('CSV columns must be ' + ', '.join(FIELDS))
        with self.connect() as con:
            existing = {r[0] for r in con.execute('SELECT id FROM orders')}
        valid, rejected, seen = [], [], set()
        for line, row in enumerate(reader, start=2):
            try:
                if line > 5001:
                    raise ValueError('Import at most 5,000 records at a time.')
                if None in row or any(v is None for v in row.values()):
                    raise ValueError('Wrong number of CSV values.')
                item = validate(row)
                if item['id'] in existing or item['id'] in seen:
                    raise ValueError('Record ID already exists or is repeated in this file.')
                seen.add(item['id'])
                valid.append(item)
            except ValueError as exc:
                rejected.append({'line': line, 'id': row.get('id', ''), 'reason': str(exc)})
        return {'accepted': valid, 'rejected': rejected,
                'sha256': hashlib.sha256(text.encode()).hexdigest()}

    def commit_import(self, text, expected_sha, actor, as_of=DEMO_CLOCK):
        if hashlib.sha256(text.encode()).hexdigest() != expected_sha:
            raise ValueError('The file changed after preview. Preview it again.')
        if not isinstance(actor, str):
            raise ValueError('Reviewer must be text.')
        actor = actor.strip()
        if not actor or len(actor) > 100:
            raise ValueError('Enter a reviewer name or team, up to 100 characters.')
        clock = timestamp(as_of).isoformat()
        preview = self.preview_import(text)
        inserted = 0
        with self.connect() as con:
            con.execute('BEGIN IMMEDIATE')
            for clean in preview['accepted']:
                if con.execute('SELECT 1 FROM orders WHERE id=?', (clean['id'],)).fetchone():
                    continue
                clean.update(updated_at=clock, version=1)
                self._insert(con, clean)
                self._event(con, clean['id'], 'Imported CSV record', actor, clock, {}, clean,
                            'Import SHA-256: ' + expected_sha)
                inserted += 1
        return {'inserted': inserted, 'rejected': preview['rejected'], 'sha256': expected_sha}

    def handover(self, as_of=DEMO_CLOCK):
        data = self.snapshot(as_of)
        lines = ['# Maintenance handover', '', 'Analysis clock: ' + data['as_of'],
                 'Source: independent demonstration records.',
                 f"Records requiring attention: {data['summary']['flagged']} of {data['summary']['total']}", '']
        for item in data['orders']:
            if item['flags']:
                lines += [f"## {item['id']}: {item['title']}",
                          f"Site: {item['site']}; asset: {item['asset']}; status: {item['status']}",
                          f"Owner: {item['owner'] or 'Unassigned'}; due: {item['due_at']}",
                          'Checks: ' + '; '.join(f['title'] for f in item['flags']),
                          'Evidence reference: ' + (item['evidence'] or 'Missing'), '']
        lines += ['Audit chain valid: ' + str(data['audit']['valid']),
                  'This summary is generated from stored fields and explicit rules, without an LLM.']
        return '\n'.join(lines)
