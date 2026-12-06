import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from review_migration import init,locations,inventory,prepare,recover,PAGE

class MigrationTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name);self.scene='test-scene';self.root=init(self.p/'sandbox');self.dest,self.tx=locations(self.root,self.scene);self.newdir=self.p/'new'
        self.make(self.dest,b'old');self.make(self.newdir,b'new');self.old=inventory(self.dest,self.scene);self.new=inventory(self.newdir,self.scene)
        self.queue=self.p/'queue.json';self.ap={'sceneId':self.scene,'approved':True,'mediaSHA256':self.new['wallpaper.webm']};self.queue.write_text(json.dumps({'scenes':[{'id':self.scene,'state':'approved-test','finalApproved':True,'validation':{'sha256':self.new['wallpaper.webm']}}]}))
    def make(self,p,data):
        p.mkdir();(p/'wallpaper.webm').write_bytes(data);(p/'poster.webp').write_bytes(b'poster');(p/'index.html').write_bytes(PAGE);(p/'opsis-wallpaper.json').write_text(json.dumps({'WallpaperId':self.scene}))
    def prep(self):return prepare(self.root,self.scene,self.newdir,self.old,self.new,self.queue,self.ap)
    def finish(self,**kw):return recover(self.root,self.scene,self.old,self.new,self.queue,self.ap,**kw)
    def crash(self,phase,rollback=False):
        args=[str(self.root),self.scene,self.old,self.new,str(self.queue),self.ap]
        code="import os,json,sys;from review_migration import recover;recover(*json.loads(sys.argv[1]),rollback=json.loads(sys.argv[2]),checkpoint=lambda p:os._exit(77) if p==sys.argv[3] else None)"
        p=subprocess.run([sys.executable,'-c',code,json.dumps(args),json.dumps(rollback),phase],cwd=Path(__file__).parent,timeout=15);self.assertEqual(p.returncode,77)
    def test_commit_idempotent(self):
        self.prep();self.assertEqual(self.finish()['state'],'committed');self.assertEqual(self.finish()['state'],'committed');self.assertEqual(inventory(self.dest,self.scene),self.new);self.assertEqual(inventory(self.tx/'previous',self.scene),self.old)
    def test_rollback_idempotent(self):
        self.prep();self.finish();self.finish(rollback=True);self.finish(rollback=True);self.assertEqual(inventory(self.dest,self.scene),self.old);self.assertEqual(inventory(self.tx/'candidate',self.scene),self.new)
    def test_crash_after_backup_resume(self):
        self.prep();self.crash('previous-retained');self.assertFalse(self.dest.exists());self.finish();self.assertEqual(inventory(self.dest,self.scene),self.new)
    def test_crash_after_backup_rollback(self):
        self.prep();self.crash('previous-retained');self.finish(rollback=True);self.assertEqual(inventory(self.dest,self.scene),self.old)
    def test_crash_after_publish(self):
        self.prep();self.crash('candidate-published');self.assertEqual(self.finish()['state'],'committed')
    def test_crash_during_rollback(self):
        self.prep();self.finish();self.crash('new-retained',True);self.finish(rollback=True);self.assertEqual(inventory(self.dest,self.scene),self.old)
    def test_revocation_after_backup(self):
        self.prep();self.crash('previous-retained');self.ap['approved']=False
        with self.assertRaises(ValueError):self.finish()
        self.finish(rollback=True);self.assertEqual(inventory(self.dest,self.scene),self.old)
    def test_tamper(self):
        self.prep();(self.tx/'candidate/wallpaper.webm').write_bytes(b'tampered')
        with self.assertRaises(ValueError):self.finish()
        self.assertEqual(inventory(self.dest,self.scene),self.old)
    def test_receipt_tamper(self):
        self.prep();p=self.tx/'receipt.json';d=json.loads(p.read_text());d['old']=self.new;p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'receipt'):self.finish()
    def test_incomplete(self):
        self.prep();(self.tx/'receipt.json').unlink()
        with self.assertRaisesRegex(ValueError,'incomplete'):self.finish()
    def test_live_rejected(self):
        (self.root/'Opsis.exe').write_bytes(b'fixture')
        with self.assertRaises(ValueError):self.prep()
    def test_existing_transaction(self):
        self.prep()
        with self.assertRaises(FileExistsError):self.prep()
    def test_no_unknown_dest_overwrite(self):
        self.prep();self.crash('previous-retained');self.make(self.dest,b'unknown')
        with self.assertRaises(ValueError):self.finish()
        self.assertEqual((self.dest/'wallpaper.webm').read_bytes(),b'unknown')
    def test_wrong_old(self):
        self.old=self.new.copy()
        with self.assertRaises(ValueError):self.prep()
    def test_link(self):
        p=self.newdir/'poster.webp';p.unlink()
        try:p.symlink_to(self.dest/'poster.webp')
        except OSError:self.skipTest('symlink not available')
        with self.assertRaises(ValueError):self.prep()

if __name__=='__main__':unittest.main(verbosity=2)
