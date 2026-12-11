import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from app import create_application
from handover.rules import DEMO_CLOCK, validate
from handover.store import ConflictError, Store

ROOT=Path(__file__).resolve().parents[1]


class HandoverTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'test.sqlite3'
        seed=json.loads((ROOT/'data/demo_records.json').read_text())
        self.store=Store(self.path,seed)

    def tearDown(self):
        self.temp.cleanup()

    def get(self,id):
        return next(r for r in self.store.snapshot()['orders'] if r['id']==id)

    def test_fixture_flags_are_explained(self):
        snapshot=self.store.snapshot()
        self.assertEqual(snapshot['summary']['total'],15)
        self.assertEqual(snapshot['summary']['flagged'],8)
        self.assertEqual(snapshot['summary']['missing_owner'],4)
        self.assertIn('future',[f['code'] for f in self.get('WO-1051')['flags']])

    def test_cannot_close_without_owner_and_reference(self):
        before=self.store.verify_audit()['checked']
        with self.assertRaisesRegex(ValueError,'owner and an evidence'):
            self.store.update('WO-1042',{'status':'Closed'},1,'Reviewer')
        self.assertEqual(self.get('WO-1042')['status'],'Open')
        self.assertEqual(self.store.verify_audit()['checked'],before)

    def test_valid_close_is_persistent_and_has_before_after(self):
        result=self.store.update('WO-1042',{'owner':'Facilities lead','status':'Closed','evidence':'DEMO-REVIEW-42'},1,'Reviewer')
        self.assertEqual(result['version'],2)
        self.assertEqual(self.get('WO-1042')['status'],'Closed')
        event=self.store.history('WO-1042')[0]
        self.assertEqual(event['before']['status'],'Open')
        self.assertEqual(event['after']['status'],'Closed')
        self.assertTrue(self.store.verify_audit()['valid'])

    def test_stale_edit_cannot_overwrite_newer_change(self):
        self.store.update('WO-1042',{'owner':'Facilities lead'},1,'Reviewer')
        with self.assertRaises(ConflictError):
            self.store.update('WO-1042',{'owner':'Other reviewer'},1,'Reviewer')
        self.assertEqual(self.get('WO-1042')['owner'],'Facilities lead')

    def test_reopening_requires_a_change_reason(self):
        with self.assertRaisesRegex(ValueError,'change note'):
            self.store.update('WO-1048',{'status':'Open'},1,'Reviewer')
        self.store.update('WO-1048',{'status':'Open'},1,'Reviewer','Reference needs a follow-up review.')
        self.assertEqual(self.get('WO-1048')['status'],'Open')

    def test_audit_events_cannot_be_updated_or_deleted(self):
        with self.store.connect() as con:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("UPDATE events SET actor='Changed' WHERE sequence=1")
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute('DELETE FROM events WHERE sequence=1')

    def test_chain_detects_an_out_of_band_change(self):
        with self.store.connect() as con:
            con.execute('DROP TRIGGER events_no_update')
            con.execute("UPDATE events SET actor='Changed' WHERE sequence=1")
        self.assertFalse(self.store.verify_audit()['valid'])

    def test_preview_quarantines_invalid_rows(self):
        text=(ROOT/'data/import_example.csv').read_text()
        preview=self.store.preview_import(text)
        self.assertEqual(len(preview['accepted']),2)
        self.assertEqual(len(preview['rejected']),2)
        self.assertEqual(self.store.snapshot()['summary']['total'],15)

    def test_import_replay_does_not_duplicate_records(self):
        text=(ROOT/'data/import_example.csv').read_text()
        digest=self.store.preview_import(text)['sha256']
        first=self.store.commit_import(text,digest,'Reviewer')
        second=self.store.commit_import(text,digest,'Reviewer')
        self.assertEqual(first['inserted'],2)
        self.assertEqual(second['inserted'],0)
        self.assertEqual(self.store.snapshot()['summary']['total'],17)

    def test_import_quarantines_every_row_above_the_5000_record_limit(self):
        import csv
        from io import StringIO
        from handover.rules import FIELDS

        stream = StringIO(newline='')
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        template = {name: self.get('WO-1042')[name] for name in FIELDS}
        for index in range(5001):
            writer.writerow({**template, 'id': f'WO-LIMIT-{index:05d}'})
        preview = self.store.preview_import(stream.getvalue())
        self.assertEqual(len(preview['accepted']), 5000)
        self.assertEqual(len(preview['rejected']), 1)
        self.assertIn('5,000 records', preview['rejected'][0]['reason'])
        self.assertEqual(self.store.snapshot()['summary']['total'], 15)

    def test_changed_import_is_rejected(self):
        text=(ROOT/'data/import_example.csv').read_text()
        digest=self.store.preview_import(text)['sha256']
        with self.assertRaisesRegex(ValueError,'changed after preview'):
            self.store.commit_import(text+'\n',digest,'Reviewer')

    def test_null_fields_cannot_become_fake_evidence(self):
        with self.assertRaises(ValueError):
            self.store.update('WO-1042',{'status':'Closed','owner':None,'evidence':None},1,'Reviewer')

    def test_noop_does_not_create_a_second_event(self):
        before=self.store.verify_audit()['checked']
        row=self.get('WO-1042')
        self.store.update(row['id'],{'owner':row['owner']},row['version'],'Reviewer')
        self.assertEqual(self.store.verify_audit()['checked'],before)

    def test_exports_contain_evidence_and_neutralize_spreadsheet_formulas(self):
        self.store.update('WO-1042',{'title':'=SUM(1,2)'},1,'Reviewer')
        app=create_application(self.path)
        csv=app('GET','/api/export',{},None).body.decode()
        self.assertIn("'=SUM(1,2)",csv)
        handover=self.store.handover()
        self.assertIn('WO-1042',handover)
        self.assertIn('Owner: Unassigned',handover)


if __name__=='__main__':
    unittest.main()
