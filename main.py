#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
from discovery.storage import Store
from discovery.providers import import_backlinks, PROVIDERS
from discovery.web import Fetcher
from discovery.pipeline import discover, analyze
from discovery.exporting import render


def main():
    p = argparse.ArgumentParser(description='Public backlink discovery; candidates require manual review')
    p.add_argument('--db', default='.runtime/discovery.sqlite3')
    p.add_argument('--config', default='config/local.json')
    sub = p.add_subparsers(dest='command', required=True)
    d = sub.add_parser('discover')
    d.add_argument('--keyword', default='')
    d.add_argument('--competitor')
    d.add_argument('--seed', action='append', default=[])
    i = sub.add_parser('import')
    i.add_argument('--provider', choices=PROVIDERS, required=True)
    i.add_argument('--file', type=Path, required=True)
    a = sub.add_parser('analyze')
    a.add_argument('--keyword', default='')
    a.add_argument('--limit', type=int, default=30)
    a.add_argument('--report', default='.runtime/report.json')
    e = sub.add_parser('export')
    e.add_argument('--format', choices=['csv','json','markdown'], required=True)
    e.add_argument('--output', type=Path)
    args = p.parse_args()
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    store = Store(args.db)
    config = json.loads(Path(args.config).read_text()) if Path(args.config).exists() else {}
    try:
        if args.command == 'import':
            result = {'imported': import_backlinks(store,args.provider,args.file)}
        elif args.command == 'discover':
            result = discover(store,Fetcher(config),config,args.keyword,args.competitor,args.seed)
        elif args.command == 'analyze':
            if args.limit < 1:
                p.error('--limit must be positive')
            result = analyze(store,Fetcher(config),args.keyword or config.get('keyword',''),args.limit)
            report = Path(args.report)
            report.parent.mkdir(parents=True,exist_ok=True)
            report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
            report.with_suffix('.md').write_text('# Candidate review report\n\n```json\n'+json.dumps({k:v for k,v in result.items() if k!='top20'},ensure_ascii=False,indent=2)+'\n```\n\n## Top 20\n\n'+render(result['top20'],'markdown')+'\n')
        else:
            output = render(store.rows('SELECT * FROM candidates ORDER BY score DESC,domain,submit_url'),args.format)
            if args.output:
                args.output.parent.mkdir(parents=True,exist_ok=True)
                args.output.write_text(output,encoding='utf-8')
            else:
                print(output)
            return
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError,OSError) as exc:
        p.exit(1,str(exc)+'\n')
    finally:
        store.db.close()


if __name__ == '__main__':
    main()
