import json
import tempfile
import unittest
from pathlib import Path
from discovery.storage import Store, url
from discovery.providers import import_backlinks, AhrefsOfficialAPI
from discovery.pipeline import analyze, discover
from discovery.web import Page, Fetcher
from discovery.exporting import render


class FakeWeb:
    def fetch(self, address):
        if address.endswith('/submit'):
            return Page('<p>Free submission. Manually reviewed.</p>',address)
        return Page('<p>AI Agents directory. Editorial review. '+('Useful tools. '*110)+'</p><a href="/submit">Add Tool</a>',address)


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name)/'test.sqlite3')

    def tearDown(self):
        self.store.db.close()
        self.tmp.cleanup()

    def test_import_analyze_dedupe_export(self):
        fixture = Path(__file__).parent/'fixtures/ahrefs.csv'
        self.assertEqual(import_backlinks(self.store,'ahrefs',fixture),2)
        self.assertEqual(import_backlinks(self.store,'ahrefs',fixture),0)
        report = analyze(self.store,FakeWeb(),'AI Agents')
        self.assertEqual(report['new_candidates'],1)
        self.assertEqual(report['competitors_analyzed'],2)
        self.assertEqual(report['free_opportunities'],1)
        self.assertEqual(analyze(self.store,FakeWeb(),'AI Agents')['new_candidates'],0)
        rows = self.store.rows('SELECT * FROM candidates')
        self.assertEqual(rows[0]['status'],'Pending Review')
        self.assertEqual(rows[0]['submit_url'],'https://directory.example/submit')
        self.assertEqual(rows[0]['category'],'AI Tools Directory')
        self.assertEqual(len(self.store.rows('SELECT * FROM candidate_sources')),2)
        self.assertEqual(len(json.loads(render(rows,'json'))),1)
        self.assertIn('domain,source_url',render(rows,'csv'))
        self.assertIn('Pending Review',render(rows,'markdown'))

    def test_unknown_and_risk(self):
        import_backlinks(self.store,'ahrefs',Path(__file__).parent/'fixtures/ahrefs.csv')
        class Risk:
            def fetch(self,address):
                return Page('<p>Buy backlinks guaranteed dofollow</p>',address)
        report = analyze(self.store,Risk(),'AI Agents')
        row = self.store.rows('SELECT * FROM candidates')[0]
        self.assertEqual(row['submit_url'],'Unknown')
        self.assertEqual(row['cost'],'Unknown')
        self.assertEqual(row['score'],0)
        self.assertTrue(report['high_risk'])
        self.assertFalse(report['top20'])

    def test_access_defaults_closed(self):
        with self.assertRaisesRegex(ValueError,'Terms approval'):
            Fetcher({}).fetch('https://example.com/')
        with self.assertRaises(ValueError):
            url('javascript:alert(1)')
        with self.assertRaises(RuntimeError):
            AhrefsOfficialAPI().records()

    def test_discovery_preserves_provenance(self):
        class Seeds:
            def fetch(self,address):
                return Page('<a href="https://agent.example/">AI Agents assistant</a>',address)
        cfg = {'seeds':['https://seed.example/list']}
        self.assertEqual(discover(self.store,Seeds(),cfg,'AI Agents')['new_competitors'],1)
        self.assertEqual(discover(self.store,Seeds(),cfg,'AI Agents')['new_competitors'],0)
        self.assertEqual(self.store.rows('SELECT * FROM competitors')[0]['source_url'],cfg['seeds'][0])

    def test_import_atomic_validation(self):
        bad = Path(self.tmp.name)/'bad.csv'
        bad.write_text('source_url,target_url\nhttps://ok.example/,https://target.example/\njavascript:bad,https://target.example/\n')
        with self.assertRaises(ValueError):
            import_backlinks(self.store,'ahrefs',bad)
        self.assertEqual(self.store.rows('SELECT * FROM backlinks'),[])

    def test_robots_redirect_and_budget(self):
        from unittest.mock import patch
        import urllib.error
        class Stub(Fetcher):
            def __init__(self):
                super().__init__({})
                self.calls = []
            def request(self, address):
                self.calls.append(address)
                if address.endswith('/robots.txt'):
                    return 'User-agent: *\nDisallow: /private'
                if address.endswith('/redirect'):
                    raise urllib.error.HTTPError(address,302,'redirect',{'Location':'https://other.example/private'},None)
                return '<p>public</p>'
        stub = Stub()
        with self.assertRaisesRegex(ValueError,'robots'):
            stub.fetch('https://directory.example/private')
        self.assertNotIn('https://directory.example/private',stub.calls)
        with self.assertRaisesRegex(ValueError,'robots'):
            stub.fetch('https://directory.example/redirect')
        self.assertIn('https://other.example/robots.txt',stub.calls)
        fetcher = Fetcher({'approved_hosts':{'directory.example':{'terms_url':'https://directory.example/terms','terms_reviewed_at':'2026-11-22'}},'max_requests':0})
        with patch('socket.getaddrinfo',return_value=[(2,1,6,'',('8.8.8.8',443))]):
            with self.assertRaisesRegex(ValueError,'budget'):
                fetcher.request('https://directory.example/')
        with patch('socket.getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]):
            with self.assertRaisesRegex(ValueError,'Non-public'):
                fetcher.request('https://directory.example/')

    def test_unreachable_submit_is_unknown_cost(self):
        import_backlinks(self.store,'ahrefs',Path(__file__).parent/'fixtures/ahrefs.csv')
        class Blocked:
            def fetch(self,address):
                if address.endswith('/submit'):
                    raise ValueError('access denied')
                return Page('<a href="/submit">Submit</a><p>Free trial</p>',address)
        result = analyze(self.store,Blocked())
        row = self.store.rows('SELECT * FROM candidates')[0]
        self.assertEqual(row['cost'],'Unknown')
        self.assertFalse(json.loads(row['details'])['submit_verified'])
        self.assertTrue(result['errors'])
