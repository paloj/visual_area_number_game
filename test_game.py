import csv
import random
from collections import Counter
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest.mock import patch

from game_core import (make_schedule, choose_exposure, save_session,
                       load_session, cell_stats, write_heatmap, adaptive_layout,
                       adaptive_pair, question, question_text, export_heatmaps, QuitGame)


class SamplingTests(unittest.TestCase):
    def test_zero_notation_and_numeric_answers(self):
        self.assertEqual(question_text(dict(a=0,b=0,zero_symbol='Z')),'Z+Z')
        self.assertEqual(question_text(dict(a=0,b=4,zero_symbol='Z')),'Z+4')
        self.assertEqual(question_text(dict(a=4,b=0,zero_symbol='Z')),'4+Z')
        self.assertEqual(question_text(dict(a=0,b=4)),'0+4')
        schedule=make_schedule(1920,1080,40,24,2,42,allow_zero=True,zero_symbol='Z')
        self.assertTrue(any(t['a']==0 or t['b']==0 for t in schedule))
        self.assertTrue(all(t['a']+t['b'] <= 9 and t['zero_symbol']=='Z' for t in schedule))

    def test_questions_exclude_zero_and_cover_all_single_digit_totals(self):
        rng = random.Random(42)
        questions = [question(rng) for _ in range(2000)]
        self.assertTrue(all(a > 0 and b > 0 and a+b <= 9 for a,b in questions))
        self.assertEqual({a+b for a,b in questions}, set(range(2, 10)))
        legacy = [question(rng, allow_zero=True) for _ in range(200)]
        self.assertTrue(any(a == 0 or b == 0 for a,b in legacy))

    def test_balanced_alternation_and_bounds(self):
        for grid in (5, 9, 11):
            schedule = make_schedule(3440, 1440, 60, 32, 10, 42, grid)
            self.assertEqual(len(schedule), 2 * (grid**2-1) * 10)
            for index, target in enumerate(schedule):
                self.assertLessEqual(target['a']+target['b'], 9)
                if index % 2 == 0:
                    self.assertEqual(target['kind'], 'center')
                    self.assertEqual((target['x'], target['y']), (1720, 720))
                else:
                    self.assertEqual(target['kind'], 'peripheral')
                    row, col = divmod(target['cell'], grid)
                    self.assertGreaterEqual(target['x']-30, col*3440/grid)
                    self.assertLessEqual(target['x']+30, (col+1)*3440/grid)
                    self.assertGreaterEqual(target['y']-16, row*1440/grid)
                    self.assertLessEqual(target['y']+16, (row+1)*1440/grid)
            pass_length = 2*(grid**2-1)
            for offset in range(0, len(schedule), pass_length):
                counts = Counter(t['cell'] for t in schedule[offset:offset+pass_length]
                                 if t['kind'] == 'peripheral')
                self.assertEqual(len(counts), grid**2-1)
                self.assertEqual(set(counts.values()), {1})

    def test_seed_and_invalid_configuration(self):
        self.assertEqual(make_schedule(1920, 1080, 60, 32, 2, 42),
                         make_schedule(1920, 1080, 60, 32, 2, 42))
        for args in ((1920, 1080, 60, 32, 0, 42, 9),
                     (1920, 1080, 60, 32, 2, 42, 8),
                     (300, 200, 60, 32, 2, 42, 9)):
            with self.assertRaises(ValueError):
                make_schedule(*args)

    def test_practice_selection(self):
        self.assertEqual(choose_exposure([
            dict(exposure_ms=500, count=10, correct=10),
            dict(exposure_ms=350, count=10, correct=9),
            dict(exposure_ms=250, count=10, correct=8)]), 350)
        self.assertIsNone(choose_exposure([dict(exposure_ms=1000, count=10, correct=8)]))


class AdaptiveTests(unittest.TestCase):
    def session(self):
        return dict(schema_version=1, width=3440, height=1440, grid=9,
                    **adaptive_layout(3440, 1440, 40, 24, 48), repeats=10,
                    seed=42, sampling='adaptive', trial_budget=1600,
                    player='Synthetic test', exposure_ms=150, schedule=[], trials=[])

    def answer_pair(self, session, pair, correct):
        session['schedule'].extend(pair)
        for target in pair:
            session['trials'].append(dict(target, phase='measurement',
                                         correct=target['kind']=='center' or correct,
                                         response_ms=900, exposure_ms=150))

    def test_all_fail_stays_near_center_and_stops(self):
        session = self.session()
        counts = Counter()
        for _ in range(24):
            pair = adaptive_pair(session)
            self.assertEqual(len(pair), 2)
            target = pair[1]
            self.assertLessEqual(abs(target['x']-1720), 48)
            self.assertLessEqual(abs(target['y']-720), 48)
            counts[target['cell']] += 1
            self.answer_pair(session, pair, False)
        self.assertEqual(len(counts), 8)
        self.assertEqual(set(counts.values()), {3})
        self.assertEqual(adaptive_pair(session), [])

    def test_expansion_follows_successes_and_preserves_bounds(self):
        session = self.session()
        for i in range(100):
            pair = adaptive_pair(session)
            target = pair[1]
            self.assertEqual((pair[0]['x'], pair[0]['y']), (1720, 720))
            self.assertGreaterEqual(target['x']-20, 0)
            self.assertLessEqual(target['x']+20, 3440)
            self.assertGreaterEqual(target['y']-12, 0)
            self.assertLessEqual(target['y']+12, 1440)
            if i < 24:
                # Success only to the left: don't assume matching rightward reach.
                self.assertLessEqual(target['x'], 1720+48)
            self.answer_pair(session, pair, target['x'] < 1720)
        peripheral = [r for r in session['trials'] if r['kind']=='peripheral']
        self.assertTrue(any(r['x'] < 1720-48 for r in peripheral[:24]))
        self.assertEqual(peripheral[24]['sampling'], 'wide_probe')
        self.assertTrue(all(s['n'] <= 10 for c,s in cell_stats(session).items()
                            if c != session['columns']*session['rows']//2))

    def test_saved_next_pair_and_detail_report(self):
        session = self.session()
        for _ in range(12):
            self.answer_pair(session, adaptive_pair(session), True)
        expected = adaptive_pair(session)
        # Persist a generated but unanswered pair, as the application does.
        session['schedule'].extend(expected)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'adaptive.json'
            save_session(path, session)
            restored = load_session(path)
            self.assertEqual(restored['schedule'][-2:], expected)
            self.assertEqual(adaptive_pair(restored), expected)
            report = write_heatmap(path, restored)
            ET.parse(report)
            self.assertIn('Central detail', report.read_text(encoding='utf-8'))
            self.assertIn('Partial', report.read_text(encoding='utf-8'))

    def test_invalid_spacing(self):
        with self.assertRaises(ValueError):
            adaptive_layout(1920, 1080, 40, 24, 10)

    def test_local_progression_never_teleports_even_after_24_answers(self):
        session = self.session()
        session.update(adaptive_layout(3440,1440,40,24,32),
                       adaptive_version=2, question_pool='nonzero')
        for _ in range(100):
            pair = adaptive_pair(session)
            self.assertTrue(pair)
            target = pair[1]
            self.assertEqual(target['sampling'], 'frontier')
            self.assertTrue(all(t['a'] > 0 and t['b'] > 0 for t in pair))
            # Every target must neighbor fixation or a genuinely successful site.
            anchors = [(1720,720)]
            stats = cell_stats(session)
            for record in session['trials']:
                stat = stats[record['cell']]
                if record['kind']=='peripheral' and stat['successes'] >= 3 and stat['accuracy'] >= .75:
                    anchors.append((record['x'],record['y']))
            self.assertTrue(any(max(abs(target['x']-x),abs(target['y']-y)) <= 32
                                for x,y in anchors))
            self.answer_pair(session, pair, True)

    def test_two_successes_do_not_open_outer_locations(self):
        session = self.session()
        session.update(adaptive_version=2, question_pool='nonzero')
        for _ in range(16):
            pair = adaptive_pair(session)
            self.assertLessEqual(max(abs(pair[1]['x']-1720),abs(pair[1]['y']-720)),48)
            self.answer_pair(session,pair,True)
        # All eight neighbors now have only two successes each.
        pair = adaptive_pair(session)
        self.assertLessEqual(max(abs(pair[1]['x']-1720),abs(pair[1]['y']-720)),48)

    def test_local_exhaustion_stops_instead_of_falling_back_to_wide_probes(self):
        session = self.session()
        session.update(adaptive_version=2, question_pool='nonzero')
        for _ in range(24):
            pair = adaptive_pair(session)
            self.answer_pair(session,pair,False)
        self.assertEqual(adaptive_pair(session),[])


class StorageTests(unittest.TestCase):
    def test_pause_saved_then_restores_phase_or_exits(self):
        from pause_menu import pause_session
        for action in ('resume','quit'):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as directory:
                path = Path(directory)/'pause.json'
                session = dict(schema_version=1,status='measurement',trials=[])
                def show(open_report):
                    saved = load_session(path)
                    self.assertEqual(saved['status'],'paused')
                    self.assertEqual(saved['trials'],[])
                    return action
                with patch('pause_menu.PauseMenu') as menu:
                    menu.return_value.show.side_effect = show
                    if action == 'quit':
                        with self.assertRaises(QuitGame):
                            pause_session(None,session,path)
                    else:
                        pause_session(None,session,path)
                saved = load_session(path)
                self.assertEqual(saved['status'],'paused' if action=='quit' else 'measurement')
                self.assertEqual(len(saved['pauses']),1)
                self.assertEqual('resumed_at' in saved['pauses'][0],action=='resume')

    def test_game_pause_and_resume_keeps_schedule_and_exposure(self):
        self.check_game_resume('uniform')

    def test_adaptive_game_pause_and_resume(self):
        self.check_game_resume('adaptive')

    def test_skip_practice_and_resume_preserve_selected_exposure(self):
        self.check_game_resume('adaptive', skip_practice=True, exposure_ms=250)

    def test_skip_practice_defaults_to_150_ms(self):
        self.check_game_resume('adaptive', skip_practice=True)

    def check_game_resume(self, sampling, skip_practice=False, exposure_ms=None):
        from visual_game import run, QuitGame
        practice_count = 0 if skip_practice else 60
        expected_exposure = (exposure_ms or 150) if skip_practice else 150

        class FakeDisplay:
            width, height = 1920, 1080
            font = SimpleNamespace(size=lambda text: (60, 32))
            calls = 0
            stop_after = practice_count + 3

            def __init__(self, *args):
                pass

            def message(self, lines):
                pass

            def close(self):
                pass

            def trial(self, target, exposure, timeout, phase, number):
                if self.calls == self.stop_after:
                    raise QuitGame
                self.calls += 1
                return dict(target, trial=number, phase=phase, exposure_ms=exposure,
                            actual_exposure_ms=exposure, response=target['a']+target['b'],
                            outcome='answer', correct=True, response_ms=300)

        with tempfile.TemporaryDirectory() as directory:
            args = SimpleNamespace(resume=None, windowed=True, seed=42, repeats=3 if sampling == 'adaptive' else 1,
                                   grid=3, name='Integration', timeout=5, output=directory,
                                   sampling=sampling, spacing=48, questions=40,
                                   skip_practice=skip_practice, exposure_ms=exposure_ms, no_menu=True)
            with patch('visual_game.Display', FakeDisplay), patch('builtins.print'):
                run(args)
                path = next(Path(directory).glob('*.json'))
                paused = load_session(path)
                self.assertEqual(paused['status'], 'paused')
                self.assertEqual(len(paused['trials']), practice_count+3)
                self.assertEqual(paused['exposure_ms'], expected_exposure)
                args.resume = path
                args.skip_practice, args.exposure_ms = False, None
                FakeDisplay.stop_after = 1000
                run(args)
                finished = load_session(path)
            self.assertEqual(finished['status'], 'complete')
            self.assertEqual(finished['schedule'][:len(paused['schedule'])], paused['schedule'])
            self.assertEqual(finished['trials'][:practice_count+3], paused['trials'])
            self.assertEqual(len(finished['trials']), practice_count+(40 if sampling == 'adaptive' else 16))
            self.assertEqual(sum(t['phase']=='practice' for t in finished['trials']),practice_count)
            self.assertEqual(finished['practice_skipped'],skip_practice)
            for trial, target in zip(finished['trials'][practice_count:], finished['schedule']):
                self.assertEqual(trial['exposure_ms'], expected_exposure)
                self.assertEqual((trial['x'], trial['y']), (target['x'], target['y']))
            self.assertTrue(all(t['a'] >= 0 and t['b'] >= 0 and t['a']+t['b'] <= 9
                                and t['zero_symbol']=='Z' for t in finished['trials']))
            self.assertEqual(finished['question_pool'],'zero_z')

    def test_roundtrip_partial_results_and_resume_position(self):
        schedule = make_schedule(1920, 1080, 60, 32, 2, 42)
        session = dict(schema_version=1, player='A & B', grid=9, repeats=2,
                       width=1920, height=1080, exposure_ms=350,
                       schedule=schedule, trials=[])
        session['trials'].append(dict(schedule[0], phase='practice', correct=False,
                                      response_ms=500))
        for i, target in enumerate(schedule[:4]):
            session['trials'].append(dict(target, phase='measurement', correct=i != 3,
                                          response_ms=1200 if i != 3 else 5000))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'session.json'
            save_session(path, session)
            loaded = load_session(path)
            self.assertEqual(loaded, session)
            self.assertEqual(loaded['schedule'][4], schedule[4])
            stats = cell_stats(loaded)
            self.assertEqual(stats[40]['n'], 2)  # practice excluded
            self.assertEqual(stats[schedule[3]['cell']]['accuracy'], 0)
            self.assertIsNone(stats[schedule[3]['cell']]['response_ms'])
            with path.with_suffix('.csv').open() as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 5)
            report = write_heatmap(path, loaded)
            ET.parse(report)
            text = report.read_text(encoding='utf-8')
            self.assertIn('Partial', text)
            self.assertIn('A &amp; B', text)
            svg,png = export_heatmaps(path,loaded)
            self.assertEqual(svg,report)
            self.assertTrue(png.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
            # The schedule survives another save, including unplayed positions.
            save_session(path, loaded)
            self.assertEqual(load_session(path)['schedule'], schedule)


if __name__ == '__main__':
    unittest.main()
