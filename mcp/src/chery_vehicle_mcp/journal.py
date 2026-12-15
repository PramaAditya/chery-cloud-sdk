"""Private local command journal. It never stores tokens or control passwords."""
from contextlib import closing
from pathlib import Path
import json
import os
import sqlite3
import time
import uuid

from .config import AdapterError

ACTIVE = ('prepared', 'accepted', 'pending', 'intermediate', 'uncertain', 'requires_vehicle_confirmation')

class Journal:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with closing(self.connect()) as db:
            db.execute('CREATE TABLE IF NOT EXISTS operations (id TEXT PRIMARY KEY, profile TEXT NOT NULL, account TEXT NOT NULL, vehicle TEXT NOT NULL, action TEXT NOT NULL, request_id TEXT, intent TEXT NOT NULL, status TEXT NOT NULL, ticket TEXT, details TEXT NOT NULL, created REAL NOT NULL)')
            db.execute('CREATE UNIQUE INDEX IF NOT EXISTS request_once ON operations(profile, request_id) WHERE request_id IS NOT NULL')
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS active_vehicle ON operations(profile, vehicle) WHERE status IN ('prepared','accepted','pending','intermediate','uncertain','requires_vehicle_confirmation')")
            db.commit()
        os.chmod(self.path, 0o600)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA synchronous=FULL')
        return db

    def reserve(self, profile, account, vehicle, action, request_id, intent):
        with closing(self.connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            if request_id:
                old = db.execute('SELECT * FROM operations WHERE profile=? AND request_id=?', (profile, request_id)).fetchone()
                if old:
                    if old['account'] != account or old['intent'] != intent:
                        raise AdapterError('request_conflict', '同一个 request_id 不能用于不同账号、车辆或控制参数。')
                    return dict(old), False
            pending = db.execute('SELECT id FROM operations WHERE profile=? AND vehicle=? AND status IN (?,?,?,?,?,?)', (profile, vehicle, *ACTIVE)).fetchone()
            if pending:
                raise AdapterError('unresolved_operation', '该车已有未确认指令，请查询 list_operations 和 get_operation。')
            identifier = 'op_' + uuid.uuid4().hex
            db.execute('INSERT INTO operations VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       (identifier, profile, account, vehicle, action, request_id, intent, 'prepared', None, '{}', time.time()))
            db.commit()
            return self.get(identifier), True

    def get(self, identifier):
        with closing(self.connect()) as db:
            value = db.execute('SELECT * FROM operations WHERE id=?', (identifier,)).fetchone()
            if not value: raise AdapterError('operation_not_found', '没有找到该本地操作记录。')
            return dict(value)

    def update(self, identifier, status, *, ticket=None, details=None):
        with closing(self.connect()) as db:
            if ticket is None:
                db.execute('UPDATE operations SET status=?,details=? WHERE id=?', (status, json.dumps(details or {}, ensure_ascii=False), identifier))
            else:
                db.execute('UPDATE operations SET status=?,ticket=?,details=? WHERE id=?', (status, json.dumps(ticket), json.dumps(details or {}, ensure_ascii=False), identifier))
            db.commit()
        return self.get(identifier)

    def rows(self, profile, account):
        with closing(self.connect()) as db:
            return [dict(v) for v in db.execute('SELECT * FROM operations WHERE profile=? AND account=? ORDER BY created DESC LIMIT 50', (profile, account))]
