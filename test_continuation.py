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
    def test_starting_point_preserves_board_and_separates_statistics(self):
        from game_core import save_session, reported_measured_trials, cell_stats
        from live_dashboard import snapshot
        from results_analysis import build_data
        from starting_points import save_starting_point, load_starting_point, new_session_from_starting_point
        from test_wall_break import session, answer
        from wall_break import next_pair, board_state
        with TemporaryDirectory() as directory:
            original=session()
            original.update(trial_budget=None,created_at='2026-01-01',wall_active_play_seconds=123,
                            wall_pause_count=2,wall_play_time_complete=True)
            for _ in range(5):answer(original,next_pair(original),True)
            source=Path(directory)/'source.json'
            save_session(source,original)
            original_bytes=source.read_bytes()
            point=save_starting_point(directory,source,5,'Mid game')
            self.assertEqual(point.parent,Path(directory)/'starting_points')
            self.assertEqual(source.read_bytes(),original_bytes)
            data=load_starting_point(point)
            expected=dict(original,trials=original['trials'][:5])
            self.assertEqual(board_state(data['session']),board_state(expected))
            self.assertEqual(data['session']['schedule'],original['schedule'][:6])
            with_history=new_session_from_starting_point(data)
            fresh=new_session_from_starting_point(data,False)
            self.assertEqual(board_state(with_history),board_state(fresh))
            self.assertEqual(len(reported_measured_trials(with_history)),5)
            self.assertEqual(len(reported_measured_trials(fresh)),0)
            self.assertEqual(fresh['wall_active_play_seconds'],0)
            self.assertEqual(fresh['wall_pause_count'],0)
            self.assertFalse(fresh['wall_play_time_complete'])
            self.assertEqual(sum(v['n'] for v in cell_stats(fresh,reporting=True).values()),0)
            self.assertEqual(snapshot(fresh)['recorded'],0)
            fork=Path(directory)/'fork.json';save_session(fork,fresh)
            self.assertEqual(len(next(r for r in build_data(directory) if r['file']=='fork.json')['trials']),0)
            self.assertEqual(len(fork.with_suffix('.csv').read_text(encoding='utf-8').splitlines()),1)
            inherited=Path(directory)/'inherited.json';save_session(inherited,with_history)
            reports={r['file']:r for r in build_data(directory)}
            self.assertEqual([r['id'] for r in reports['source.json']['trials'][:5]],
                             [r['id'] for r in reports['inherited.json']['trials']])
            self.assertEqual(source.read_bytes(),original_bytes)

    def test_starting_point_restores_pacing_at_selected_question(self):
        from starting_points import snapshot_session
        from test_wall_break import session, answer
        from wall_break import next_pair
        s=session()
        for _ in range(3):answer(s,next_pair(s),True)
        s['advanced']=dict(delay_mode='fixed',delay_ms=900)
        s['timing_changes']=[
            dict(after_measured_answers=2,before=dict(delay_mode='auto',delay_ms=500),
                 after=dict(delay_mode='fixed',delay_ms=600)),
            dict(after_measured_answers=4,before=dict(delay_mode='fixed',delay_ms=600),
                 after=dict(delay_mode='fixed',delay_ms=900))]
        early=snapshot_session(s,3)
        self.assertEqual(early['advanced']['delay_ms'],600)
        self.assertEqual(early['fixation_ms'],600)
        self.assertEqual(len(early['timing_changes']),1)
        self.assertEqual(s['advanced']['delay_ms'],900)

    def test_starting_point_loads_finite_run_with_full_new_budget(self):
        from starting_points import save_starting_point, load_starting_point, new_session_from_starting_point
        for mode in ('adaptive','whole_screen','uniform'):
            with self.subTest(mode=mode),TemporaryDirectory() as directory, \
                    patch('visual_game.Display',FakeDisplay),patch('builtins.print'), \
                    patch('advanced_settings.live_features_active',return_value=False):
                args=SimpleNamespace(resume=None,windowed=True,seed=42,
                    repeats=1 if mode=='uniform' else 3,grid=3 if mode=='uniform' else 9,
                    name='Test',timeout=5,output=directory,sampling=mode,spacing=32,
                    questions=16,skip_practice=True,exposure_ms=200,no_menu=True)
                run(args)
                source=next(Path(directory).glob('*.json'))
                original=load_session(source)
                saved=source.read_bytes()
                point=save_starting_point(directory,source,3,'Earlier')
                restored=new_session_from_starting_point(load_starting_point(point),False)
                self.assertEqual(restored['trial_budget'],19)
                self.assertEqual(len(measured_trials(restored)),3)
                self.assertEqual(restored['schedule'][3],original['schedule'][3])
                args.starting_point=point;args.include_history=False
                run(args)
                output=load_session(next(Path(directory).glob('*_from_point_*.json')))
                self.assertEqual(len(measured_trials(output)),19)
                self.assertEqual(len(output['trials'][output['statistics_start_index']:]),16)
                self.assertEqual(source.read_bytes(),saved)

    def test_starting_point_ui_and_current_snapshot(self):
        from starting_points import StartingPointMenu, load_starting_point
        from game_core import save_session
        from test_wall_break import session, answer
        from wall_break import next_pair
        with TemporaryDirectory() as directory:
            s=session()
            answer(s,next_pair(s),True)
            source=Path(directory)/'game.json';save_session(source,s)
            menu=PreviousRuns(None,directory)
            menu.select_run(0);menu.choose_action('save')
            menu.point_name='Favorite';menu.point_question='current'
            menu.start_selected()
            self.assertIn('saved',menu.error)
            picker=StartingPointMenu(None,directory)
            self.assertEqual(picker.points[0][1]['name'],'Favorite')
            self.assertEqual(load_starting_point(picker.points[0][0])['question'],2)
            picker.include_history=False;picker.start()
            self.assertFalse(picker.result['include_history'])
            self.assertIsNone(picker.result['resume'])

    def test_wall_starting_point_plays_pending_question_in_new_file(self):
        from game_core import QuitGame, save_session, reported_measured_trials
        from starting_points import save_starting_point
        from test_wall_break import session, answer
        from wall_break import next_pair, board_state
        class AHandful(FakeDisplay):
            width,height=800,600
            def trial(self,target,exposure,timeout,phase,number):
                if number>8:raise QuitGame
                return super().trial(target,exposure,timeout,phase,number)
        with TemporaryDirectory() as directory:
            s=session()
            s.update(timeout_ms=5000,trial_budget=None,practice_skipped=True,
                     advanced={**DEFAULTS,'auto_pause_every':2})
            for _ in range(4):answer(s,next_pair(s),True)
            source=Path(directory)/'source.json';save_session(source,s)
            before=source.read_bytes()
            point=save_starting_point(directory,source,5,'Pending')
            expected=s['schedule'][5]
            args=SimpleNamespace(resume=None,starting_point=point,include_history=False,
                                 windowed=True,output=directory,no_menu=True)
            with patch('visual_game.Display',AHandful),patch('builtins.print'), \
                    patch('advanced_settings.live_features_active',return_value=False):
                run(args)
            fork=load_session(next(Path(directory).glob('*_from_point_*.json')))
            self.assertEqual(len(reported_measured_trials(fork)),3)
            self.assertEqual(fork['trials'][5]['cell'],expected['cell'])
            self.assertEqual(board_state(fork),board_state(dict(s,trials=fork['trials'])))
            self.assertEqual([p['completed_trials'] for p in fork['wall_play_pauses']], [7])
            self.assertEqual(before,source.read_bytes())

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
