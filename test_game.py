import csv
import os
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
                       adaptive_pair, question, question_text, balanced_question, export_heatmaps, QuitGame,
                       coverage_interior, answer_first_question)


class SamplingTests(unittest.TestCase):
    def test_answer_first_balances_totals_and_limits_z(self):
        for seed in (42,12345,3467756264):
            for stream in ('practice','center','peripheral'):
                for block in range(5):
                    pairs=[answer_first_question(seed,block*45+i,stream) for i in range(45)]
                    self.assertEqual(Counter(a+b for a,b in pairs),{n:5 for n in range(1,10)})
                    self.assertEqual(sum(a==0 or b==0 for a,b in pairs),9)
                    self.assertTrue(all(a>=0 and b>=0 and a+b>0 for a,b in pairs))

    def test_uniform_schedule_uses_answer_first_pool(self):
        schedule=make_schedule(1920,1080,40,24,2,42,9,zero_symbol='Z',
                               question_pool='answer_balanced_z_v2')
        for kind in ('center','peripheral'):
            rows=[t for t in schedule if t['kind']==kind]
            self.assertEqual([(t['a'],t['b']) for t in rows],
                             [answer_first_question(42,i,kind) for i in range(len(rows))])

    def test_balanced_z_blocks_have_no_zero_answers(self):
        for stream in ('practice','center','peripheral'):
            for block in range(20):
                pairs=[balanced_question(42,block*10+i,stream) for i in range(10)]
                self.assertEqual(sum(a==0 or b==0 for a,b in pairs),2)
                self.assertTrue(all(1 <= a+b <= 9 for a,b in pairs))
                self.assertEqual(pairs,[balanced_question(42,block*10+i,stream) for i in range(10)])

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
    def test_v9_bounded_failure_probes_and_surrounding_edges(self):
        from game_core import bounded_failure_region
        columns,rows=105,43;middle=21*columns+52;failed=middle-3
        stats={c:dict(n=0,successes=0,accuracy=None) for c in range(columns*rows)}
        stats[failed]=dict(n=2,successes=0,accuracy=0)
        outlier=23*columns+5;stats[outlier]=dict(n=2,successes=0,accuracy=0)
        probes,edges,safe=bounded_failure_region(stats,columns,rows,10)
        distance=lambda a,b:max(abs(a//columns-b//columns),abs(a%columns-b%columns))
        self.assertTrue(probes);self.assertEqual(len(edges),8)
        self.assertTrue(all(distance(c,failed)==2 for c in probes))
        self.assertNotIn(outlier,safe)
        stats[failed]['n']=6
        probes,edges,safe=bounded_failure_region(stats,columns,rows,10)
        self.assertEqual(max(distance(c,failed) for c in probes),4)
        next_failed=failed-4;stats[next_failed]=dict(n=2,successes=0,accuracy=0)
        extended,_,_=bounded_failure_region(stats,columns,rows,10)
        self.assertIn(next_failed-2,extended)
        self.assertNotIn(next_failed-5,extended)

    def test_v9_long_run_stays_bounded_and_samples_failure_edges(self):
        from game_core import bounded_failure_region
        session=self.session();session['adaptive_version']=9
        categories=Counter();furthest=0
        for i in range(300):
            stats=cell_stats(session)
            _,_,safe=bounded_failure_region(stats,session['columns'],session['rows'],session['repeats'])
            pair=adaptive_pair(session)
            self.assertTrue(pair);self.assertEqual(pair,adaptive_pair(session))
            target=pair[1];self.assertIn(target['cell'],safe)
            categories[target['sampling']]+=1
            dx,dy=target['x']-1720,target['y']-720
            furthest=max(furthest,max(abs(dx),abs(dy)))
            # A failed ring surrounded by good areas must remain crossable.
            self.answer_pair(session,pair,not 48<=max(abs(dx),abs(dy))<=144)
        self.assertGreater(categories['failure_edge'],0)
        self.assertGreater(categories['beyond_failure'],0)
        self.assertGreater(furthest,144)

    def test_v8_probes_beyond_all_failed_nearby_locations(self):
        from game_core import adaptive_targets
        session=self.session();session.update(adaptive_version=8)
        columns=session['columns'];middle=session['rows']//2*columns+columns//2
        failed={middle+dr*columns+dc for dr in (-1,0,1) for dc in (-1,0,1)}-{middle}
        for c in sorted(failed):
            for _ in range(3):self.answer_pair(session,adaptive_targets(session,c,'outward',random.Random(1),len(session['trials'])//2),False)
        # Old versions stopped here. An unmeasured island must remain discoverable.
        pair=adaptive_pair(session)
        self.assertTrue(pair);self.assertEqual(pair[1]['sampling'],'beyond_failure')
        island=pair[1]['cell']
        self.assertNotIn(island,failed)
        self.answer_pair(session,pair,True)
        self.answer_pair(session,adaptive_targets(session,island,'beyond_failure',random.Random(1),len(session['trials'])//2),True)
        selected=[]
        for _ in range(40):
            pair=adaptive_pair(session);self.assertTrue(pair)
            selected.append(pair[1])
            self.answer_pair(session,pair,True)
        r,c=divmod(island,columns)
        self.assertTrue(any(t['cell']!=island and max(abs(t['cell']//columns-r),abs(t['cell']%columns-c))<=1 for t in selected))
        stats=cell_stats(session)
        self.assertTrue(all(stats[c]['successes']==0 for c in failed if not any(t['cell']==c for t in selected)))

    def test_v8_balances_asymmetric_field_and_avoids_local_repetition(self):
        session=self.session();session.update(adaptive_version=8)
        selected=[]
        def quadrant(t):return 2*(t['y']>=720)+(t['x']>=1720)
        for i in range(220):
            pair=adaptive_pair(session);self.assertTrue(pair)
            # Same saved state must generate the same target after interruption.
            self.assertEqual(pair,adaptive_pair(session))
            target=pair[1];selected.append(target)
            dx,dy=target['x']-1720,target['y']-720
            self.answer_pair(session,pair,dx*dx+dy*dy<140**2 or (dx>0 and dy>0 and dx*dx+dy*dy<500**2))
        recent=selected[-96:]
        counts=Counter(quadrant(t) for t in recent)
        self.assertEqual(len(counts),4)
        self.assertLessEqual(max(counts.values()),36)
        self.assertTrue(all(a['cell']!=b['cell'] for a,b in zip(recent,recent[1:])))
        self.assertTrue(all(not(quadrant(a)==quadrant(b)==quadrant(c)) for a,b,c in zip(recent,recent[1:],recent[2:])))
        for row in recent:
            self.assertTrue(0<=row['x']<session['width'] and 0<=row['y']<session['height'])

    def test_v7_discovers_farther_and_keeps_gap_measurements(self):
        import math
        reaches=[]
        for version in (6,7):
            session=self.session();session.update(adaptive_version=version)
            for _ in range(160):
                stats=cell_stats(session)
                pair=adaptive_pair(session);target=pair[1]
                if target['sampling']=='discovery':
                    columns=session['columns'];r,c=divmod(target['cell'],columns)
                    anchors=[a for a,v in stats.items() if a!=session['rows']//2*columns+columns//2 and v['successes']>=2 and v['accuracy']>=.9]
                    self.assertTrue(any(max(abs(r-a//columns),abs(c-a%columns))<=2 for a in anchors))
                self.answer_pair(session,pair,True)
            peripheral=[r for r in session['trials'] if r['kind']=='peripheral']
            reaches.append(max(math.hypot(r['x']-1720,r['y']-720) for r in peripheral))
            if version==7:
                self.assertTrue(any(r['sampling']=='gap_fill' for r in peripheral))
                self.assertTrue(any(r['sampling']=='discovery' for r in peripheral))
                # A run of failures disables accelerated discovery rather than
                # inferring continued success from older answers.
                for row in peripheral[-32:]:row['correct']=False
                self.assertNotEqual(adaptive_pair(session)[1]['sampling'],'discovery')
        self.assertGreater(reaches[1],reaches[0]*1.3)

    def test_v6_moves_past_successful_neighborhood_despite_isolated_slip(self):
        import random
        from game_core import adaptive_targets
        session=self.session();session.update(adaptive_version=6)
        columns=session['columns'];middle=session['rows']//2*columns+columns//2
        inner={middle+dr*columns+dc for dr in (-1,0,1) for dc in (-1,0,1)}-{middle}
        for cell in sorted(inner):
            for i in range(5):
                pair=adaptive_targets(session,cell,'outward',random.Random(1),len(session['trials'])//2)
                self.answer_pair(session,pair,not(cell==middle+1 and i==0))
        for _ in range(40):
            pair=adaptive_pair(session)
            self.assertTrue(pair)
            self.assertNotIn(pair[1]['cell'],inner)
            before={r['cell'] for r in session['trials']}
            row,col=divmod(pair[1]['cell'],columns)
            self.assertTrue(any(max(abs(row-c//columns),abs(col-c%columns))<=1 for c in before))
            self.answer_pair(session,pair,True)

    def test_v6_keeps_uncertain_locations_in_repeat_pool(self):
        import random
        from game_core import adaptive_targets
        session=self.session();session.update(adaptive_version=6)
        columns=session['columns'];middle=session['rows']//2*columns+columns//2
        uncertain=middle+1
        for dr in (-1,0,1):
            for dc in (-1,0,1):
                cell=middle+dr*columns+dc
                if cell==middle:continue
                for i in range(4):
                    pair=adaptive_targets(session,cell,'outward',random.Random(1),len(session['trials'])//2)
                    self.answer_pair(session,pair,cell!=uncertain or i%2==0)
        found=False
        for i in range(20):
            pair=adaptive_pair(session)
            found|=pair[1]['cell']==uncertain and pair[1]['sampling']=='edge_repeat'
            self.answer_pair(session,pair,pair[1]['cell']!=uncertain or i%2==0)
        self.assertTrue(found)

    def test_v4_fills_between_paths_instead_of_only_extending_spokes(self):
        missing=[]
        for version in (3,4):
            session=self.session()
            session.update(adaptive_version=version,question_pool='balanced_z_v1')
            for _ in range(300):
                pair=adaptive_pair(session)
                self.assertTrue(pair)
                self.answer_pair(session,pair,True)
            tested={t['cell'] for t in session['trials']}
            inside=coverage_interior(tested,session['columns'],session['rows'])
            missing.append(len(inside-tested))
            if version==4:
                self.assertTrue(any(t.get('sampling')=='gap_fill' for t in session['trials']))
        self.assertLess(missing[1],missing[0]/2)

    def test_gap_only_continuation_stays_in_original_footprint(self):
        session=self.session()
        session.update(adaptive_version=4,sampling_mode='fill_gaps',question_pool='balanced_z_v1')
        columns=session['columns'];middle=session['rows']//2*columns+columns//2
        cells=[middle-2*columns,middle+2*columns,middle-2,middle+2]
        for cell in cells:
            row,col=divmod(cell,columns)
            target=dict(kind='peripheral',cell=cell,x=1720+(col-columns//2)*48,
                        y=720+(row-session['rows']//2)*48,a=2,b=3)
            center=dict(target,kind='center',cell=middle,x=1720,y=720)
            self.answer_pair(session,[center,target],True)
        session['refinement_footprint']=cells+[middle]
        original=coverage_interior(set(cells+[middle]),columns,session['rows'])
        before=len(session['trials'])
        for _ in range(100):
            pair=adaptive_pair(session)
            if not pair:break
            self.assertEqual(pair[1]['sampling'],'gap_fill')
            self.assertIn(pair[1]['cell'],original)
            self.answer_pair(session,pair,False)
        self.assertGreater(len(session['trials']),before)
        stats=cell_stats(session)
        self.assertTrue(all(stats[c]['n']==3 for c in original if c!=middle))

    def test_v3_expands_farther_with_same_successes_and_budget(self):
        import math
        reaches=[]
        for version in (2,3):
            session=self.session()
            session.update(adaptive_layout(3440,1440,40,24,32),adaptive_version=version,
                           question_pool='balanced_z_v1',zero_symbol='Z',exposure_ms=350)
            for i in range(240):
                pair=adaptive_pair(session)
                self.assertTrue(pair)
                if version==3:
                    target=pair[1]
                    stats=cell_stats(session)
                    anchors=[(1720,720)]+[(r['x'],r['y']) for r in session['trials']
                        if r['kind']=='peripheral' and stats[r['cell']]['successes']>=2
                        and stats[r['cell']]['accuracy']>=.75]
                    self.assertTrue(any(max(abs(target['x']-x),abs(target['y']-y))<=32 for x,y in anchors))
                    self.assertTrue(all(1<=t['a']+t['b']<=9 for t in pair))
                self.answer_pair(session,pair,True)
            self.assertEqual(session['exposure_ms'],350)
            periph=[r for r in session['trials'] if r['kind']=='peripheral']
            reaches.append(max(math.hypot(r['x']-1720,r['y']-720) for r in periph))
            if version==3:
                self.assertEqual(sum(r['sampling']=='interior_check' for r in periph),24)
                self.assertTrue(all(r['sampling'] in ('outward','interior_check') for r in periph))
        self.assertGreater(reaches[1],reaches[0]*2)

    def test_v3_repeats_uncertain_edges_in_reserved_slots(self):
        session=self.session()
        session.update(adaptive_version=3,question_pool='balanced_z_v1')
        pair=adaptive_pair(session)
        for i in range(6):
            self.answer_pair(session,pair,i<2)
        next_pair=adaptive_pair(session)
        self.assertEqual(next_pair[1]['sampling'],'edge_repeat')
        self.assertEqual(next_pair[1]['cell'],pair[1]['cell'])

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
        practice_count = 0 if skip_practice else 96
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
            self.assertEqual(finished['question_pool'],'answer_balanced_z_v2')
            self.assertEqual(finished['adaptive_version'],9)
            self.assertTrue(all(t['a']+t['b']>=1 for t in finished['trials']))
            for phase,kind in [('practice','center'),('measurement','center'),('measurement','peripheral')]:
                subset=[t for t in finished['trials'] if t['phase']==phase and (phase=='practice' or t['kind']==kind)]
                stream='practice' if phase=='practice' else kind
                self.assertEqual([(t['a'],t['b']) for t in subset],
                                 [answer_first_question(42,i,stream) for i in range(len(subset))])
                for start in range(0,len(subset)-44,45):
                    block=subset[start:start+45]
                    self.assertEqual(sum(t['a']==0 or t['b']==0 for t in block),9)
                    self.assertEqual(Counter(t['a']+t['b'] for t in block),{n:5 for n in range(1,10)})

    def test_roundtrip_partial_results_and_resume_position(self):
        schedule = make_schedule(1920, 1080, 60, 32, 2, 42)
        session = dict(schema_version=1, player='A & B', grid=9, repeats=2,
                       width=1920, height=1080, exposure_ms=350,
                       schedule=schedule, trials=[])
        session['trials'].append(dict(schedule[0], phase='practice', correct=False,
                                      response_ms=500))
        for i, target in enumerate(schedule[:4]):
            session['trials'].append(dict(target, phase='measurement', correct=i != 3,
                                          response_ms=1200 if i != 3 else 5000,
                                          timing_reliable=i != 3))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'session.json'
            save_session(path, session)
            loaded = load_session(path)
            self.assertEqual(loaded, session)
            self.assertEqual(loaded['schedule'][4], schedule[4])
            stats = cell_stats(loaded)
            self.assertEqual(stats[40]['n'], 2)  # practice excluded
            self.assertEqual(stats[schedule[3]['cell']]['accuracy'], 0)
            self.assertEqual(stats[schedule[3]['cell']]['timing_flagged'], 1)
            self.assertIsNone(stats[schedule[3]['cell']]['response_ms'])
            with path.with_suffix('.csv').open() as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 5)
            report = write_heatmap(path, loaded)
            ET.parse(report)
            text = report.read_text(encoding='utf-8')
            self.assertIn('Partial', text)
            self.assertIn('A &amp; B', text)
            self.assertIn('1 flagged answers included', text)
            self.assertIn('timing flagged=1', text)
            svg,png = export_heatmaps(path,loaded)
            self.assertEqual(svg,report)
            self.assertTrue(png.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
            # The schedule survives another save, including unplayed positions.
            save_session(path, loaded)
            self.assertEqual(load_session(path)['schedule'], schedule)

    def test_replace_file_retries_transient_lock(self):
        from unittest.mock import patch
        import game_core
        real = os.replace
        calls = []
        def flaky(source, target):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError(5, 'Access is denied')
            real(source, target)
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory)/'a.tmp', Path(directory)/'a.json'
            source.write_text('new')
            with patch('game_core.os.replace', side_effect=flaky), patch('game_core.time.sleep'):
                game_core.replace_file(source, target)
            self.assertEqual(target.read_text(), 'new')
            self.assertEqual(len(calls), 3)
            source.write_text('x')
            with patch('game_core.os.replace', side_effect=PermissionError), patch('game_core.time.sleep'):
                with self.assertRaises(PermissionError):
                    game_core.replace_file(source, target, attempts=3)


if __name__ == '__main__':
    unittest.main()
