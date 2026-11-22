import json
import re
from .storage import domain, url, now

SUBMIT = re.compile(r'\b(submit|add (?:a |your )?(?:tool|product)|suggest (?:a )?website|list your startup|contribute)\b', re.I)
CATEGORIES = [
    ('AI Tools Directory', r'ai (?:tools?|agents?).{0,40}directory|directory.{0,40}ai tools?'),
    ('SaaS Directory', r'saas directory'), ('Startup Directory', r'startup directory'),
    ('Forum', r'\bforum\b'), ('Community', r'\bcommunity\b'),
    ('Guest Post', r'guest post|write for us'), ('Paid Placement', r'sponsored placement|paid placement'),
    ('Product Submission', r'submit.{0,20}product'), ('Editorial Mention', r'editorial|reviewed by')]


def discover(store, fetcher, config, keyword='', competitor=None, seeds=()):
    if competitor:
        d = domain(competitor if '://' in competitor else 'https://' + competitor)
        store.db.execute('INSERT OR IGNORE INTO competitors VALUES(?,?,?)', (d, 'user-input', now()))
    found, errors = 0, []
    for seed in list(config.get('seeds', [])) + list(seeds):
        try:
            page = fetcher.fetch(seed)
            for href, label, _ in page.links:
                try:
                    if domain(href) == domain(seed) or not keyword or keyword.lower() not in label.lower():
                        continue
                    cur = store.db.execute('INSERT OR IGNORE INTO competitors VALUES(?,?,?)', (domain(href), seed, now()))
                    found += cur.rowcount
                except ValueError:
                    continue
        except Exception as exc:
            errors.append({'url': seed, 'error': str(exc)})
    store.db.commit()
    return {'new_competitors': found, 'errors': errors}


def classify(page, keyword):
    text = page.text.lower()
    category = next((c for c, pattern in CATEGORIES if re.search(pattern, text)), 'Other')
    relevance = 'High' if keyword and keyword.lower() in text else 'Unknown'
    risk = bool(re.search(r'buy backlinks|link farm|guaranteed.{0,15}(?:rank|dofollow)|casino backlinks', text))
    return category, relevance, risk


def analyze(store, fetcher, keyword='', limit=30):
    new, errors, checked = 0, [], 0
    groups = store.rows('SELECT DISTINCT domain,source_url FROM backlinks ORDER BY domain,source_url LIMIT ?', (limit,))
    for row in groups:
        stamp = now()
        try:
            page = fetcher.fetch(row['source_url'])
            category, relevance, risk = classify(page, keyword)
            entries = {}
            for href, label, _ in page.links:
                if SUBMIT.search(label):
                    try:
                        normalized = url(href)
                        # Third-party forms require manual review, and never earn trust points.
                        entries[normalized] = domain(normalized) == row['domain']
                    except ValueError:
                        pass
            if not entries:
                entries['Unknown'] = False
            for submit, same_host in entries.items():
                cost, verified, submit_evidence = 'Unknown', False, None
                if submit != 'Unknown':
                    try:
                        submission = fetcher.fetch(submit)
                        verified = same_host
                        submit_evidence = submit
                        st = submission.text.lower()
                        if re.search(r'free (?:submission|listing)|submit (?:for free|your .{0,25}for free)', st):
                            cost = 'Free'
                        elif re.search(r'paid (?:submission|listing)|submission fee|listing fee', st):
                            cost = 'Paid'
                        risk = risk or bool(re.search(r'buy backlinks|link farm|guaranteed.{0,15}dofollow', st))
                    except Exception as exc:
                        errors.append({'url': submit, 'error': str(exc)})
                substantive = len(page.text.split()) >= 100
                editorial = bool(re.search(r'editorial review|review each submission|manually reviewed', page.text, re.I))
                score = max(0, min(100, 10 + 20*(relevance == 'High') + 15*verified + 10*(cost == 'Free') + 10*substantive + 15*editorial + 20*verified - 60*risk))
                details = json.dumps(dict(risk=risk, accessible=True, submit_verified=verified,
                    editorial_review='Observed' if editorial else 'Unknown',
                    substantive_content=substantive, submit_evidence_url=submit_evidence,
                    note='Heuristic opportunity score; not SEO authority'), ensure_ascii=False)
                prior = store.rows('SELECT id FROM candidates WHERE domain=? AND submit_url=?', (row['domain'], submit))
                store.db.execute('''INSERT INTO candidates(domain,source_url,submit_url,category,cost,relevance,score,confidence,evidence_url,checked_at,details)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(domain,submit_url) DO UPDATE SET
                    category=excluded.category,cost=excluded.cost,relevance=excluded.relevance,score=excluded.score,
                    confidence=excluded.confidence,evidence_url=excluded.evidence_url,checked_at=excluded.checked_at,details=excluded.details''',
                    (row['domain'],row['source_url'],submit,category,cost,relevance,score,'Medium' if verified else 'Low',row['source_url'],stamp,details))
                cid = store.rows('SELECT id FROM candidates WHERE domain=? AND submit_url=?', (row['domain'],submit))[0]['id']
                store.db.execute('INSERT OR IGNORE INTO candidate_sources SELECT ?,id FROM backlinks WHERE domain=?', (cid,row['domain']))
                new += not prior
            checked += 1
            store.db.execute('INSERT INTO checks(source_url,checked_at,outcome) VALUES(?,?,?)', (row['source_url'],stamp,'ok'))
        except Exception as exc:
            errors.append({'url': row['source_url'], 'error': str(exc)})
            store.db.execute('INSERT INTO checks(source_url,checked_at,outcome) VALUES(?,?,?)', (row['source_url'],stamp,str(exc)))
        store.db.commit()
    candidates = store.rows('SELECT * FROM candidates ORDER BY score DESC,domain,submit_url')
    analyzed_domains = {domain(r['source_url']) for r in groups}
    competitors = {r['competitor'] for r in store.rows('SELECT domain,competitor FROM backlinks') if r['domain'] in analyzed_domains}
    return dict(competitors_analyzed=len(competitors), referring_domains=len(analyzed_domains),
        pages_checked=checked, new_candidates=new, free_opportunities=sum(c['cost']=='Free' for c in candidates),
        needs_manual_review=[c['id'] for c in candidates if c['status']=='Pending Review'],
        high_risk=[c['id'] for c in candidates if json.loads(c['details'])['risk']],
        top20=[c for c in candidates if not json.loads(c['details'])['risk']][:20], errors=errors,
        coverage='Imported CSV only; no complete Ahrefs/API coverage. Candidate lists are cumulative; new_candidates is per run.')
