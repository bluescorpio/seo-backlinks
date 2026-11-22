"""Providers return records with source_url, target_url, competitor and metrics."""
import csv
import json
import io
from typing import Protocol
from .storage import url, domain, now


class Provider(Protocol):
    def records(self, path): ...


class AhrefsCSV:
    def records(self, path):
        raw = path.read_bytes()
        text = raw.decode('utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig')
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=',\t;')
        reader = csv.DictReader(io.StringIO(text), dialect=dialect)
        for line, row in enumerate(reader, 2):
            r = {k.strip().lower(): v for k, v in row.items() if k}
            source = r.get('referring page url') or r.get('source_url')
            target = r.get('target url') or r.get('target_url')
            if not source or not target:
                raise ValueError(f'Row {line}: requires Referring page URL and Target URL (page-level export)')
            yield dict(source_url=url(source), target_url=url(target), competitor=domain(target),
                       metrics=json.dumps(row, ensure_ascii=False))


class AhrefsOfficialAPI:
    def records(self, path=None):
        raise RuntimeError('Ahrefs API is not enabled. Account entitlement and an official API adapter are required; use a licensed CSV export.')


PROVIDERS = {'ahrefs': AhrefsCSV, 'ahrefs-api': AhrefsOfficialAPI}


def import_backlinks(store, provider, path):
    records = list(PROVIDERS[provider]().records(path))  # Validate before any writes.
    before = store.db.total_changes
    with store.db:
        for r in records:
            store.db.execute('''INSERT OR IGNORE INTO backlinks
                (domain,source_url,target_url,competitor,provider,metrics,imported_at) VALUES(?,?,?,?,?,?,?)''',
                (domain(r['source_url']), r['source_url'], r['target_url'], r['competitor'], provider, r['metrics'], now()))
    return store.db.total_changes - before
