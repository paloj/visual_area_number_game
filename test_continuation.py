from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from game_core import load_session, measured_trials
from visual_game import run
from previous_runs import PreviousRuns, saved_runs
from advanced_settings import DEFAULTS


class FakeDisplay:
    width,height=1920,1080
    font=SimpleNamespace(size=lambda text:(40,24))
    def __init__(self,*args):pass
    def message(self,*args):pass
    def close(self):pass
    def trial(self,target,exposure,timeout,phase,number):
        return dict(target,trial=number,phase=phase,exposure_ms=exposure,
                    actual_exposure_ms=exposure,response=target['a']+target['b'],
                    outcome='answer',correct=True,response_ms=500)


class ContinuationTests(unittest.TestCase):
    def test_whole_screen_extension_preserves_plan(self):
        with TemporaryDirectory() as directory, patch('visual_game.Display',FakeDisplay), patch('builtins.print'):
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,
                 name='Test',timeout=5,output=directory,sampling='whole_screen',spacing=32,
                 questions=80,skip_practice=True,exposure_ms=200,no_menu=True,
                 advanced={**DEFAULTS,'text_hex':'#AABBCC','font_size':40,'calibration_min_ms':20})
            run(args)
            source=next(Path(directory).glob('*.json'))
            original=load_session(source)
            args.resume=source;args.extend=20
            args.advanced=DEFAULTS.copy()
            run(args)
            extended=load_session(next(Path(directory).glob('*_extended_*.json')))
            self.assertEqual(len(measured_trials(extended)),100)
            self.assertEqual(extended['trials'][:80],original['trials'])
            self.assertEqual(extended['screen_plan'],original['screen_plan'])
            self.assertEqual(extended['advanced'],original['advanced'])
            self.assertEqual(extended['font_size'],40)
            self.assertTrue(all(t['exposure_ms']==200 for t in extended['trials']))
            menu=PreviousRuns(None,directory);menu.runs=[(source,original)]
            menu.activate('fill');self.assertIsNone(menu.result)
            menu.activate('extend');self.assertEqual(menu.result['resume'],source)

    def test_extend_and_fill_preserve_original_and_exposure(self):
        with TemporaryDirectory() as directory, patch('visual_game.Display',FakeDisplay), patch('builtins.print'):
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,
                 name='Test',timeout=5,output=directory,sampling='adaptive',spacing=32,
                 questions=80,skip_practice=True,exposure_ms=200,no_menu=True)
            run(args)
            source=next(Path(directory).glob('*.json'))
            original_bytes=source.read_bytes()
            original=load_session(source)
            args.resume=source;args.extend=20
            run(args)
            extended=next(Path(directory).glob('*_extended_*.json'))
            s=load_session(extended)
            self.assertEqual(len(measured_trials(s)),100)
            self.assertEqual(s['trials'][:80],original['trials'])
            self.assertEqual(s['exposure_ms'],200)
            self.assertEqual(source.read_bytes(),original_bytes)
            args.resume=None;args.extend=0;args.fill_gaps=source;args.questions=40
            run(args)
            refined=next(Path(directory).glob('*_gapfill_*.json'))
            s=load_session(refined)
            self.assertEqual(s['trials'][:80],original['trials'])
            self.assertEqual(s['exposure_ms'],200)
            self.assertEqual(s['trial_budget'],120)
            self.assertGreater(len(s['trials']),80)
            self.assertTrue(all(t['sampling']=='gap_fill' for t in s['trials'][80:] if t['kind']=='peripheral'))
            self.assertEqual(source.read_bytes(),original_bytes)
            self.assertEqual(len(saved_runs(directory)),3)
            # Reports or arbitrary JSON are not selectable runs.
            (Path(directory)/'analysis.json').write_text('{}')
            self.assertEqual(len(saved_runs(directory)),3)
            menu=PreviousRuns(None,directory)
            menu.runs=[(source,original)]
            menu.activate('continue')
            self.assertIsNone(menu.result)
            menu.extra='21';menu.activate('extend')
            self.assertIn('even',menu.error)
            menu.extra='40';menu.activate('extend')
            self.assertEqual(menu.result['extend'],40)
            menu.result=None;menu.activate('fill')
            self.assertEqual(menu.result['fill_gaps'],source)
            self.assertEqual(menu.result['questions'],40)


if __name__=='__main__':unittest.main()
