import csv
import io
import json
FIELDS = 'domain source_url submit_url category cost link_attribute relevance score confidence status evidence_url checked_at'.split()


def render(rows, format):
    rows = [{k: r[k] for k in FIELDS} for r in rows]
    if format == 'json':
        return json.dumps(rows, ensure_ascii=False, indent=2)
    if format == 'csv':
        out = io.StringIO(newline='')
        writer = csv.DictWriter(out, FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "'"+str(v) if str(v).startswith(('=', '+', '-', '@')) else v for k,v in row.items()})
        return out.getvalue()
    def cell(v):
        return str(v).replace('|', '\\|').replace('\n', ' ').replace('<', '&lt;').replace('>', '&gt;')
    return '\n'.join(['| '+' | '.join(FIELDS)+' |', '| '+' | '.join(['---']*len(FIELDS))+' |'] + ['| '+' | '.join(cell(r[k]) for k in FIELDS)+' |' for r in rows])
