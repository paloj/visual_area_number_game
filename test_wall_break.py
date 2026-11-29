import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from wall_break import board_layout,board_state,next_pair,draw_board,board_details,annotate_result,repair_pending_target,square_colors
from game_core import save_session,load_session,write_heatmap


def session():
    return dict(schema_version=1,player='Wall test',seed=42,width=800,height=600,grid=9,repeats=10,
                sampling='wall_break',trial_budget=1600,exposure_ms=250,question_pool='answer_balanced_z_v2',
                trials=[],schedule=[],status='measurement',**board_layout(800,600,40,24,32))


def answer(s,pair,correct):
    s['schedule'].extend(pair)
    for target in pair:s['trials'].append(dict(target,phase='measurement',correct=correct if target['kind']=='peripheral' else True,response_ms=500))


class WallBreakTests(unittest.TestCase):
    def test_center_preference_is_gentle_and_still_reaches_outer_candidates(self):
        import math,random
        from game_core import adaptive_targets
        s=session();columns=s['columns'];middle=s['rows']//2*columns+columns//2
        for offset in range(1,5):
            answer(s,adaptive_targets(s,middle+offset,'wall_break',random.Random(1),offset),True)
        eligible=board_state(s)[1]-{r['cell'] for r in s['trials'] if r['kind']=='peripheral'}
        def distance(c):return math.hypot(c//columns-s['rows']//2,c%columns-columns//2)
        uniform=sum(map(distance,eligible))/len(eligible)
        selections=[]
        for seed in range(2000):
            s['seed']=seed
            selections.append(next_pair(s)[1]['cell'])
        self.assertEqual(set(selections),eligible)
        average=sum(map(distance,selections))/len(selections)
        self.assertLess(average,uniform-.05)
        self.assertGreater(average,uniform*.8)

    def test_center_mistakes_undo_latest_break_in_order(self):
        s=session()
        first=next_pair(s);answer(s,first,True)
        second=next_pair(s);answer(s,second,True)
        center=dict(first[0],phase='measurement',correct=False,response_ms=500)
        annotate_result(s,center);s['trials'].append(center)
        self.assertEqual(center['wall_undo_cell'],second[1]['cell'])
        self.assertIn(first[1]['cell'],board_state(s)[0])
        self.assertNotIn(second[1]['cell'],board_state(s)[0])
        center=dict(first[0],phase='measurement',correct=False,response_ms=500)
        annotate_result(s,center);s['trials'].append(center)
        self.assertEqual(center['wall_undo_cell'],first[1]['cell'])
        self.assertEqual(len(board_state(s)[0]),1)
        # With nothing left to undo, the center remains cleared.
        s['trials'].append(dict(center))
        self.assertEqual(len(board_state(s)[0]),1)

    def test_undo_retargets_pending_question_that_is_now_behind_wall(self):
        from game_core import adaptive_targets
        import random
        s=session();columns=s['columns'];middle=s['rows']//2*columns+columns//2
        bridge=middle+1;behind=middle+2
        answer(s,adaptive_targets(s,bridge,'wall_break',random.Random(1),0),True)
        pair=adaptive_targets(s,behind,'wall_break',random.Random(1),1)
        s['schedule'].extend(pair)
        center=dict(pair[0],phase='measurement',correct=False,response_ms=500)
        annotate_result(s,center);s['trials'].append(center)
        repair_pending_target(s)
        pending=s['schedule'][len(s['trials'])]
        self.assertNotIn(behind,board_state(s)[1])
        self.assertIn(pending['cell'],board_state(s)[1])
        self.assertEqual(pending['wall_retargeted_from'],behind)
        self.assertEqual((pending['a'],pending['b']),(pair[1]['a'],pair[1]['b']))
        with TemporaryDirectory() as directory:
            path=Path(directory)/'wall.json';save_session(path,s)
            restored=load_session(path)
            self.assertEqual(board_details(restored),board_details(s))
            self.assertEqual(restored['schedule'],s['schedule'])

    def test_redness_tracks_individual_failures_and_survives_clear_and_undo(self):
        s=session();pair=next_pair(s);cell=pair[1]['cell']
        for _ in range(3):answer(s,pair,False)
        self.assertEqual(board_details(s)[4],{cell:3})
        answer(s,pair,True)
        s['trials'].append(dict(pair[0],phase='measurement',correct=False,response_ms=500))
        self.assertNotIn(cell,board_state(s)[0])
        self.assertEqual(board_details(s)[4],{cell:3})
        reds=[square_colors(n,True)[0][0] for n in range(6)]
        self.assertEqual(reds,sorted(set(reds)))

    def test_upgrade_does_not_apply_penalties_to_old_center_answers(self):
        s=session();pair=next_pair(s);answer(s,pair,True)
        s['trials'].append(dict(pair[0],phase='measurement',correct=False,response_ms=500))
        s.update(wall_break_version=2,wall_undo_after_answers=len(s['trials']))
        self.assertIn(pair[1]['cell'],board_state(s)[0])
        s['trials'].append(dict(pair[0],phase='measurement',correct=False,response_ms=500))
        self.assertNotIn(pair[1]['cell'],board_state(s)[0])

    def test_failures_never_open_frontier_even_after_repeat_limit(self):
        s=session();initial=board_state(s)[1]
        self.assertEqual(len(initial),8)
        for _ in range(100):
            pair=next_pair(s);self.assertIn(pair[1]['cell'],initial)
            answer(s,pair,False)
            self.assertEqual(board_state(s)[1],initial)
        self.assertEqual(len(board_state(s)[0]),1)

    def test_fifth_failure_revives_surrounding_cleared_squares(self):
        import random
        from game_core import adaptive_targets
        s=session();s.update(wall_break_version=3,wall_revival_after_answers=0)
        columns=s['columns'];middle=s['rows']//2*columns+columns//2
        bridge=middle+1
        answer(s,adaptive_targets(s,bridge,'wall_break',random.Random(1),0),True)
        failing_pair=adaptive_targets(s,bridge+1,'wall_break',random.Random(2),1)
        for _ in range(4):
            answer(s,failing_pair,False)
        s['trials'].append(dict(failing_pair[0],phase='measurement',correct=True,response_ms=500))
        fifth=dict(failing_pair[1],phase='measurement',correct=False,response_ms=500)
        annotate_result(s,fifth);s['trials'].append(fifth)
        self.assertEqual(fifth['wall_revive_cells'],[bridge])
        self.assertNotIn(bridge,board_state(s)[0])
        self.assertIn(middle,board_state(s)[0])

    def test_single_success_opens_neighbors_and_cleared_squares_not_retested(self):
        s=session()
        while True:
            cleared,frontier,_=board_state(s)
            pair=next_pair(s)
            if not pair:break
            self.assertIn(pair[1]['cell'],frontier)
            self.assertNotIn(pair[1]['cell'],cleared)
            self.assertEqual([t['kind'] for t in pair],['center','peripheral'])
            answer(s,pair,True)
            self.assertEqual(len(board_state(s)[0]),len(cleared)+1)
        self.assertEqual(len(board_state(s)[0]),s['columns']*s['rows'])

    def test_save_resume_preserves_board_and_next_pair(self):
        s=session()
        for i in range(15):answer(s,next_pair(s),i%3!=0)
        with TemporaryDirectory() as directory:
            path=Path(directory)/'wall.json';save_session(path,s)
            restored=load_session(path)
            self.assertEqual(board_state(restored),board_state(s))
            self.assertEqual(next_pair(restored),next_pair(s))
            report=write_heatmap(path,restored).read_text(encoding='utf-8')
            self.assertIn('Wall Break',report)
            self.assertIn('visible-board game',report)

    def test_run_and_extend_keep_wall_mode_and_board(self):
        from visual_game import run
        from test_continuation import FakeDisplay
        with TemporaryDirectory() as directory,patch('visual_game.Display',FakeDisplay),patch('builtins.print'):
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Wall',timeout=5,
                 output=directory,sampling='wall_break',spacing=32,questions=16,skip_practice=True,exposure_ms=250,no_menu=True)
            run(args);path=next(Path(directory).glob('*.json'));s=load_session(path)
            self.assertEqual(len(board_state(s)[0]),9)
            args.resume=path;args.extend=16;run(args)
            extended=load_session(next(Path(directory).glob('*_extended_*.json')))
            self.assertEqual(extended['sampling'],'wall_break')
            self.assertEqual(extended['trials'][:16],s['trials'])
            self.assertEqual(len(board_state(extended)[0]),17)
