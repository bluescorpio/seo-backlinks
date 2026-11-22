import sqlite3
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit


def now():
    return datetime.now(timezone.utc).isoformat()


def url(value):
    p = urlsplit(value.strip())
    if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
        raise ValueError('Expected a public HTTP(S) URL')
    host = p.hostname.encode('idna').decode().lower().removeprefix('www.')
    if p.port and p.port not in (80, 443):
        raise ValueError('Nonstandard port')
    return urlunsplit((p.scheme, host, p.path.rstrip('/') or '/', p.query, ''))


def domain(value):
    return urlsplit(url(value)).hostname


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS competitors(domain TEXT, source_url TEXT, discovered_at TEXT,
          PRIMARY KEY(domain,source_url));
        CREATE TABLE IF NOT EXISTS backlinks(id INTEGER PRIMARY KEY, domain TEXT, source_url TEXT,
          target_url TEXT, competitor TEXT, provider TEXT, metrics TEXT, imported_at TEXT,
          UNIQUE(source_url,target_url,competitor,provider));
        CREATE TABLE IF NOT EXISTS candidates(id INTEGER PRIMARY KEY, domain TEXT, source_url TEXT,
          submit_url TEXT DEFAULT 'Unknown', category TEXT DEFAULT 'Other', cost TEXT DEFAULT 'Unknown',
          link_attribute TEXT DEFAULT 'Unknown', relevance TEXT DEFAULT 'Unknown', score INTEGER DEFAULT 0,
          confidence TEXT DEFAULT 'Low', status TEXT DEFAULT 'Pending Review', evidence_url TEXT,
          checked_at TEXT, details TEXT, UNIQUE(domain,submit_url));
        CREATE TABLE IF NOT EXISTS candidate_sources(candidate_id INTEGER REFERENCES candidates(id),
          backlink_id INTEGER REFERENCES backlinks(id), PRIMARY KEY(candidate_id,backlink_id));
        CREATE TABLE IF NOT EXISTS checks(id INTEGER PRIMARY KEY, source_url TEXT, checked_at TEXT, outcome TEXT);
        ''')

    def rows(self, sql, args=()):
        return [dict(r) for r in self.db.execute(sql, args)]
