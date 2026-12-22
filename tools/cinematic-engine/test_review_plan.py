import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from review_plan import plan,diff_paths,LANE

class ReviewPlanTests(unittest.TestCase):
    def test_explicit_nonrender_only(self):
        self.assertFalse(plan(['CHANGELOG.md','tools/cinematic-engine/verify_rife_cpu_source.py'])['render'])
    def test_renderer_and_unknown_are_conservative(self):
        for path in ('tools/cinematic-engine/plate.py','tools/cinematic-engine/batch.py','.github/workflows/cinematic-r134.yml','new-asset.png','docs/cinematic-engine/unknown.md'):
            self.assertTrue(plan(['CHANGELOG.md',path])['render'])
    def test_missing_empty_invalid_and_manual_render(self):
        for paths in (None,[],[''],['a\0b']):
            self.assertTrue(plan(paths)['render'])
        self.assertTrue(plan(['CHANGELOG.md'],event='workflow_dispatch')['render'])
        self.assertTrue(plan(['CHANGELOG.md'],ref='refs/heads/main')['render'])
    def test_actual_git_history_and_rename(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):return subprocess.check_output(['git','-C',d,*args],stderr=subprocess.DEVNULL,text=True).strip()
            git('init','-q');git('config','user.name','Review test');git('config','user.email','test@example.invalid')
            (root/'renderer.py').write_text('renderer',encoding='utf-8')
            git('add','.');git('commit','-qm','base');base=git('rev-parse','HEAD')
            (root/'CHANGELOG.md').write_text('evidence',encoding='utf-8')
            git('add','.');git('commit','-qm','evidence');head=git('rev-parse','HEAD')
            self.assertEqual(diff_paths(root,base,head),['CHANGELOG.md'])
            self.assertFalse(plan(diff_paths(root,base,head))['render'])
            git('mv','renderer.py','docs-renamed.md');git('commit','-qm','rename');new=git('rev-parse','HEAD')
            self.assertEqual(set(diff_paths(root,head,new)),{'renderer.py','docs-renamed.md'})
            self.assertTrue(plan(diff_paths(root,head,new))['render'])
            for before,after in (('0'*40,new),(new,head),(new,new),('invalid',new),('f'*40,new)):
                self.assertIsNone(diff_paths(root,before,after))

if __name__=='__main__':unittest.main()
