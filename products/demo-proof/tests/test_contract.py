import copy, json, os, tempfile, unittest
from pathlib import Path
from demo_proof.manifest import clean, read, Error
from demo_proof.evidence import seal, review
from demo_proof.bundle import build, verify
from demo_proof.compare import compare

def sample():
    return dict(schema_version=1,project_id='demo',name='Test <script>',target_commit='1'*40,environment='Linux',evidence=[dict(id='log1',kind='log',file='run.txt',caption='trace',declared_commit='1'*40,sha256='')],checks=[dict(id='start',title='Start',method='manual',expected='OK',observed='OK',declared_result='pass',evidence_ids=['log1'])])

class Contracts(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.src=self.root/'src';self.src.mkdir()
        self.file=self.src/'run.txt';self.file.write_text('Hello <script>')
        self.data=clean(sample())
    def test_reject_bad_inputs(self):
        for edit in (lambda d:d['evidence'][0].update(file='../outside.txt'),lambda d:d['evidence'][0].update(file='C:/outside'),lambda d:d['checks'][0].update(evidence_ids=['missing']),lambda d:d['checks'].append(d['checks'][0]),lambda d:d.update(schema_version=True)):
            with self.subTest(edit=edit):
                value=sample();edit(value)
                with self.assertRaises(Error):clean(value)
    def test_reject_duplicate_json_keys(self):
        with self.assertRaises(Error):read(b'{"name":"a","name":"b"}')
    def test_missing_registration_is_unverified(self):
        self.assertEqual(review(self.data,self.src)[0]['checks'][0]['result'],'unverified')
    def test_pinned_evidence_and_replacement(self):
        d=seal(self.data,self.src)
        self.assertEqual(review(d,self.src)[0]['checks'][0]['result'],'pass')
        self.file.write_text('replaced')
        v=review(d,self.src)[0]
        self.assertEqual(v['checks'][0]['result'],'unverified')
        self.assertIn('changed',v['evidence'][0]['issues'])
        self.file.unlink()
        self.assertIn('missing',review(d,self.src)[0]['evidence'][0]['issues'])
    def test_version_mismatch_distinct(self):
        d=seal(self.data,self.src);d['target_commit']='2'*40
        self.assertEqual(review(d,self.src)[0]['evidence'][0]['issues'],['version'])
    def test_symlink(self):
        self.file.unlink()
        target=self.root/'outside.txt';target.write_text('private')
        try:self.file.symlink_to(target)
        except OSError:self.skipTest('symlinks unavailable')
        with self.assertRaises(Error):seal(self.data,self.src)
    def test_bilingual_delivery_and_tamper(self):
        d=seal(self.data,self.src); p=self.root/'out'
        report, archive=build(d,self.src,p)
        self.assertTrue(archive.is_file())
        a=(p/'index.html').read_text(encoding='utf-8');b=(p/'index.en.html').read_text(encoding='utf-8')
        self.assertIn('index.en.html',a);self.assertIn('index.html',b)
        self.assertNotIn('<script>',a);self.assertIn('&lt;script&gt;',a)
        self.assertEqual(verify(p),[])
        (p/'index.html').write_text('bad')
        self.assertIn('index.html',verify(p))
        with self.assertRaises(Error):build(d,self.src,p)
    def test_compare_id_and_evidence(self):
        old=review(seal(self.data,self.src),self.src)[0]
        new=copy.deepcopy(old);new['checks'][0]['title']='Other title'
        self.assertNotIn('added',compare(old,new)[0]['changes'])
        new['evidence'][0]['sha256']='a'*64
        self.assertIn('evidence',compare(old,new)[0]['changes'])
if __name__=='__main__':unittest.main()
