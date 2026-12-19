import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from app import SAMPLE, create_app


class Workflow(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.client = TestClient(create_app(Path(folder.name) / 'test.db'))
        self.addCleanup(self.client.close)

    def ingest(self, events):
        return self.client.post('/events', json=events).json()['created']

    def test_replay(self):
        self.assertEqual(self.ingest(SAMPLE[::-1]), 1)
        self.assertEqual(self.ingest(SAMPLE), 0)
        self.assertEqual(self.client.get('/tickets').json()[0]['queue'], 'Identity')

    def test_reset(self):
        events = SAMPLE + [dict(SAMPLE[0], result='success', at='2026-03-02T11:03:00Z')]
        self.assertEqual(self.ingest(events), 0)

    def test_boundary(self):
        events = SAMPLE[:-1]
        self.assertEqual(self.ingest(events+[dict(SAMPLE[-1], at='2026-03-02T11:05:01Z')]), 0)
        self.assertEqual(self.ingest(events+[dict(SAMPLE[-1], at='2026-03-02T11:05:00Z')]), 1)

    def test_malformed(self):
        for data in ([], [dict(SAMPLE[0], at='2026-01-01T00:00:00')], [{'bad': 1}]):
            self.assertEqual(self.client.post('/events', json=data).status_code, 422)

    def test_human_review(self):
        for title, queue in [('VPN connection timeout','Connectivity'), ('Broken laptop screen','Devices'),
                             ('Something strange', 'Review')]:
            row = self.client.post('/tickets', json={'title': title}).json()
            self.assertEqual(row['queue'], queue)

    def test_conflict_and_closure(self):
        self.ingest(SAMPLE)
        def change(state, ticket=1):
            return self.client.post(f'/tickets/{ticket}/advance', params={'state': state})
        self.assertEqual(change('Open', 100).status_code, 404)
        self.assertEqual(change('Open').json()['state'], 'In review')
        self.assertEqual(change('Open').status_code, 409)
        self.assertEqual(change('In review').json()['state'], 'Resolved')
        self.assertEqual(change('Open').status_code, 409)
