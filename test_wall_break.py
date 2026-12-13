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
                trials=[],schedule=[],status='measurement',**board_layout(800,600,40,24,56))


def answer(s,pair,correct):
    s['schedule'].extend(pair)
    for target in pair:s['trials'].append(dict(target,phase='measurement',correct=correct if target['kind']=='peripheral' else True,response_ms=500))


class WallBreakTests(unittest.TestCase):
    def test_small_boxes_do_not_depend_on_font_size(self):
        a=board_layout(800,600,40,24,16)
        b=board_layout(800,600,300,256,16)
        self.assertEqual(a,b)
        self.assertEqual(a['spacing'],16)

    def test_debug_explosion_preserves_answers_damage_and_saved_board(self):
        import copy,random
        from game_core import adaptive_targets
        from pause_menu import PauseMenu
        s=session();s.update(wall_break_version=4,wall_difficulty='medium')
        middle=s['rows']//2*s['columns']+s['columns']//2
        distant=middle+3
        answer(s,adaptive_targets(s,distant,'wall_break',random.Random(1),0),True)
        answer(s,adaptive_targets(s,distant,'wall_break',random.Random(2),0),False)
        old=copy.deepcopy(s['trials'])
        s['schedule'].extend(next_pair(s))
        target=s['schedule'][-1]
        d=SimpleNamespace(font=SimpleNamespace(size=lambda text:(40,24)),key_bindings={},
                          configure=lambda settings:None,wall_cache=('old',None))
        with TemporaryDirectory() as directory:
            path=Path(directory)/'run.json';menu=PauseMenu(d,s,path)
            menu.apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_explode_radius='100'))
            cleared,frontier,_,stack,mistakes,damage=board_details(s,include_damage=True)
            self.assertEqual(len(cleared),9)
            self.assertEqual(stack,[])
            self.assertEqual(damage[distant],1)
            self.assertEqual(mistakes[distant],1)
            self.assertEqual(s['trials'],old)
            self.assertIs(s['schedule'][-1],target)
            self.assertIn(target['cell'],frontier)
            self.assertIsNone(d.wall_cache)
            self.assertTrue(s['wall_debug_modified'])
            self.assertFalse(s['wall_play_time_complete'])
            restored=load_session(path)
            self.assertEqual(board_details(restored,True,True),board_details(s,True,True))
            # A second correct answer still completes the previously cracked outside tile.
            answer(restored,adaptive_targets(restored,distant,'wall_break',random.Random(3),0),True)
            self.assertIn(distant,board_state(restored)[0])
            before=copy.deepcopy(s)
            for radius in ('-1','99999','500'):
                with self.assertRaises(ValueError):
                    menu.apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_explode_radius=radius))
                self.assertEqual(s,before)

    def test_resize_preserves_area_history_pending_and_resume(self):
        import copy,random
        from game_core import adaptive_targets,measured_trials,cell_stats
        from pause_menu import PauseMenu
        from starting_points import snapshot_session
        from live_dashboard import snapshot
        from results_analysis import build_data
        s=session();s['wall_break_version']=4
        columns=s['columns'];middle=s['rows']//2*columns+columns//2
        for dr in range(-2,3):
            for dc in range(-2,3):
                if dr or dc:
                    answer(s,adaptive_targets(s,middle+dr*columns+dc,'wall_break',random.Random(1),0),True)
        old=copy.deepcopy(s)
        pending=next_pair(s);s['schedule'].extend(pending)
        held=s['schedule'][len(measured_trials(s))]
        display=SimpleNamespace(font=SimpleNamespace(size=lambda text:(40,24)),key_bindings={},
                                configure=lambda settings:None,wall_cache=('old',None))
        with TemporaryDirectory() as directory:
            path=Path(directory)/'wall.json'
            menu=PauseMenu(display,s,path)
            menu.apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_spacing='72'))
            self.assertEqual(s['spacing'],72)
            self.assertEqual(s['trials'],old['trials'])
            self.assertIs(held,s['schedule'][len(measured_trials(s))])
            self.assertEqual(held['cell'],s['rows']//2*s['columns']+s['columns']//2)
            self.assertIn(s['schedule'][-1]['cell'],board_state(s)[1])
            self.assertIsNone(display.wall_cache)
            self.assertEqual(board_details(load_session(path),True,True),board_details(s,True,True))
            self.assertEqual(len(measured_trials(s)),48)
            self.assertGreater(len(board_state(s)[0]),1)
            from wall_break import cell_at_position
            old_cleared=board_state(old)[0];new_cleared=board_state(s)[0]
            old_points=set();new_points=set()
            for y in range(0,s['height'],6):
                for x in range(0,s['width'],6):
                    if cell_at_position(old,x,y) in old_cleared:old_points.add((x,y))
                    if cell_at_position(s,x,y) in new_cleared:new_points.add((x,y))
            self.assertGreater(len(old_points&new_points)/len(old_points|new_points),.55)
            self.assertEqual(snapshot(s)['recorded'],48)
            self.assertLessEqual(sum(v['n'] for v in cell_stats(s,reporting=True).values()),48)
            report=build_data(directory)[0]
            self.assertEqual(len(report['trials']),48)
            self.assertTrue(report['grid_changed'])
            early=snapshot_session(s,20)
            self.assertEqual(early['spacing'],old['spacing'])
            self.assertEqual(board_state(early),board_state(dict(old,trials=old['trials'][:20])))
            odd=snapshot_session(s,19)
            self.assertIn(odd['schedule'][19]['cell'],board_state(odd)[1])
            later=snapshot_session(s,48)
            self.assertEqual(board_state(later),board_state(s))
            before=copy.deepcopy(s)
            with patch('pause_menu.save_session',side_effect=OSError('disk error')):
                with self.assertRaises(OSError):
                    menu.apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_spacing='90'))
            self.assertEqual(s,before)
            with self.assertRaises(ValueError):
                menu.apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_spacing='10'))
            self.assertEqual(s,before)
            menu.apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_spacing='90'))
            self.assertEqual(len(s['wall_grid_changes']),2)
            self.assertEqual(board_details(load_session(path),True,True),board_details(s,True,True))
            self.assertEqual(snapshot_session(s,47)['spacing'],old['spacing'])
            def saved_then_csv_failed(path,updated):
                save_session(path,updated)
                raise OSError('CSV error')
            with patch('pause_menu.save_session',side_effect=saved_then_csv_failed):
                with self.assertRaisesRegex(OSError,'Changes saved, but CSV export failed'):
                    menu.apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_spacing='96'))
            self.assertEqual(s['spacing'],96)
            self.assertEqual(load_session(path),s)
            for target in s['schedule'][48:50]:
                s['trials'].append(dict(target,phase='measurement',correct=True,response_ms=500))
            save_session(path,s)
            self.assertEqual(board_state(load_session(path)),board_state(s))
            self.assertEqual(board_state(snapshot_session(s,50)),board_state(s))

    def test_resize_resets_cracks_and_replays_new_answers_only(self):
        import random
        from game_core import adaptive_targets
        from pause_menu import PauseMenu
        s=session();s.update(wall_break_version=4,wall_difficulty='medium',
                             wall_rules=dict(hits_to_break=2,revival_misses=3))
        columns=s['columns'];middle=s['rows']//2*columns+columns//2
        pair=adaptive_targets(s,middle+1,'wall_break',random.Random(1),0)
        answer(s,pair,True)
        self.assertEqual(board_details(s,include_damage=True)[5][middle+1],1)
        display=SimpleNamespace(font=SimpleNamespace(size=lambda text:(40,24)),key_bindings={},configure=lambda _:None)
        with TemporaryDirectory() as directory:
            menu=PauseMenu(display,s,Path(directory)/'wall.json')
            menu.apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_spacing=72))
            self.assertEqual(board_details(s,include_damage=True)[5],{})
            pair=next_pair(s);answer(s,pair,True)
            self.assertEqual(board_details(s,include_damage=True)[5][pair[1]['cell']],1)
            answer(s,pair,True)
            self.assertIn(pair[1]['cell'],board_state(s)[0])

    def test_difficulties_accumulate_hits_and_reset_only_restored_squares(self):
        from wall_break import DIFFICULTIES
        from game_core import adaptive_targets
        import random
        for difficulty,rule in DIFFICULTIES.items():
            with self.subTest(difficulty=difficulty):
                s=session();s.update(wall_break_version=4,wall_difficulty=difficulty,wall_rules=rule.copy())
                columns=s['columns'];middle=s['rows']//2*columns+columns//2
                target=middle+1;partial=middle+columns-1;failing=middle+columns
                pair=adaptive_targets(s,target,'wall_break',random.Random(1),0)
                for hit in range(rule['hits_to_break']):
                    row=dict(pair[1],correct=True)
                    annotate_result(s,row)
                    self.assertEqual(row['wall_broke'],hit==rule['hits_to_break']-1)
                    answer(s,pair,True)
                    self.assertEqual(target in board_state(s)[0],hit==rule['hits_to_break']-1)
                    if hit==0 and rule['hits_to_break']>1:
                        answer(s,pair,False)
                        self.assertEqual(board_details(s,include_damage=True)[5][target],1)
                if rule['hits_to_break']>1:
                    answer(s,adaptive_targets(s,partial,'wall_break',random.Random(1),0),True)
                fail_pair=adaptive_targets(s,failing,'wall_break',random.Random(1),0)
                for miss in range(rule['revival_misses']):
                    row=dict(fail_pair[1],correct=False);annotate_result(s,row)
                    answer(s,fail_pair,False)
                    self.assertEqual(target in board_state(s)[0],miss<rule['revival_misses']-1)
                self.assertIn(target,row['wall_revive_cells'])
                damage=board_details(s,include_damage=True)[5]
                self.assertNotIn(target,damage)
                if rule['hits_to_break']>1:self.assertEqual(damage[partial],1)
                # Rebreaking requires the full number of hits again.
                for hit in range(rule['hits_to_break']):
                    answer(s,pair,True)
                    self.assertEqual(target in board_state(s)[0],hit==rule['hits_to_break']-1)
                center=dict(pair[0],phase='measurement',correct=False,response_ms=500)
                annotate_result(s,center);s['trials'].append(center)
                self.assertEqual(center['wall_undo_cell'],target)
                self.assertNotIn(target,board_details(s,include_damage=True)[5])
                with TemporaryDirectory() as directory:
                    path=Path(directory)/'wall.json';save_session(path,s)
                    restored=load_session(path)
                    self.assertEqual(restored['wall_rules'],rule)
                    self.assertEqual(board_details(restored,True,True),board_details(s,True,True))
                    self.assertEqual(next_pair(restored),next_pair(s))

    def test_medium_run_continuation_preserves_difficulty_and_exposure(self):
        from visual_game import run
        from test_continuation import FakeDisplay
        from game_core import QuitGame
        class StopDisplay(FakeDisplay):
            limit=16
            def trial(self,*args):
                if args[-1]>self.limit:raise QuitGame
                return super().trial(*args)
        with TemporaryDirectory() as directory,patch('visual_game.Display',StopDisplay),patch('builtins.print'):
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Wall',timeout=5,
                 output=directory,sampling='wall_break',wall_difficulty='medium',spacing=32,questions=16,
                 skip_practice=True,exposure_ms=250,no_menu=True)
            run(args);path=next(Path(directory).glob('*.json'));s=load_session(path)
            self.assertEqual(s['wall_difficulty'],'medium')
            self.assertEqual(s['wall_rules'],dict(hits_to_break=2,revival_misses=3))
            args.resume=path;args.wall_difficulty='hard';StopDisplay.limit=32;run(args)
            extended=load_session(path)
            self.assertEqual(extended['wall_difficulty'],'medium')
            self.assertEqual(extended['wall_rules'],s['wall_rules'])
            self.assertEqual(extended['exposure_ms'],250)
            self.assertEqual(extended['trials'][:16],s['trials'])
            self.assertEqual(len(extended['trials']),32)
            self.assertIsNone(extended['trial_budget'])

    def test_answer_board_is_presented_before_saving(self):
        from visual_game import run
        from test_continuation import FakeDisplay
        from game_core import QuitGame
        events=[]
        class StopDisplay(FakeDisplay):
            def __init__(self,*args):
                self.pg=SimpleNamespace(display=SimpleNamespace(flip=lambda:events.append('flip')))
            def trial(self,*args):
                if args[-1]>2:raise QuitGame
                events.append('answer')
                return super().trial(*args)
            def trial_background(self,phase):pass
            def fixation(self):pass
        def save(path,session):
            if session['trials']:events.append('save')
            return save_session(path,session)
        with TemporaryDirectory() as directory,patch('visual_game.Display',StopDisplay), \
             patch('background_save.enqueue_session',side_effect=save),patch('builtins.print'), \
             patch('advanced_settings.live_features_active',return_value=False):
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Wall',timeout=5,
                 output=directory,sampling='wall_break',wall_difficulty='medium',spacing=32,questions=16,
                 skip_practice=True,exposure_ms=250,no_menu=True)
            run(args)
        for index,event in enumerate(events):
            if event=='answer':self.assertEqual(events[index:index+3],['answer','flip','save'])

    def test_timeout_feedback_finishes_before_save_starts(self):
        from visual_game import run
        from test_continuation import FakeDisplay
        from game_core import QuitGame
        events=[]
        class TimeoutDisplay(FakeDisplay):
            def trial(self,*args):
                if args[-1]>2:raise QuitGame
                row=super().trial(*args)
                row.update(outcome='timeout',response=None,correct=False)
                events.append('timeout')
                return row
            def wall_feedback(self,row):events.append('feedback')
        def save(path,s):
            if s['trials']:events.append('save')
            return save_session(path,s)
        with TemporaryDirectory() as directory,patch('visual_game.Display',TimeoutDisplay), \
             patch('background_save.enqueue_session',side_effect=save),patch('builtins.print'), \
             patch('advanced_settings.live_features_active',return_value=False):
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Wall',timeout=5,
                 output=directory,sampling='wall_break',wall_difficulty='medium',spacing=32,questions=16,
                 skip_practice=True,exposure_ms=250,no_menu=True)
            run(args)
        self.assertEqual(events.count('timeout'),2)
        for index,event in enumerate(events):
            if event=='timeout':self.assertEqual(events[index:index+3],['timeout','feedback','save'])

    def test_side_selection_is_balanced_despite_unequal_frontier_sizes(self):
        s=session();columns=s['columns'];middle=s['rows']//2*columns+columns//2
        for sparse_side in (-1,1):
            sparse=middle+sparse_side
            frontier={sparse}|{r*columns+columns//2-sparse_side*c
                              for r in range(s['rows']) for c in (1,2,3)}
            chosen=[]
            with patch('wall_break.board_details',return_value=({middle},frontier,0,[],{},{})):
                for seed in range(1000):
                    s['seed']=seed;chosen.append(next_pair(s)[1]['cell'])
            self.assertGreater(chosen.count(sparse)/len(chosen),.46)
            self.assertLess(chosen.count(sparse)/len(chosen),.54)

    def test_side_selection_handles_single_side_and_center_column(self):
        s=session();columns=s['columns'];middle=s['rows']//2*columns+columns//2
        for frontier in ({middle-1},{middle+1},{middle-columns,middle+columns}):
            with patch('wall_break.board_details',return_value=({middle},frontier,0,[],{},{})):
                self.assertIn(next_pair(s)[1]['cell'],frontier)

    def test_side_balance_gently_favors_less_used_side(self):
        from game_core import adaptive_targets
        import random
        for used_side in (-1,1):
            s=session();columns=s['columns'];middle=s['rows']//2*columns+columns//2
            for cell in (middle-1,middle+1):
                answer(s,adaptive_targets(s,cell,'wall_break',random.Random(1),0),False)
            for _ in range(20):
                answer(s,adaptive_targets(s,middle+used_side,'wall_break',random.Random(1),0),False)
            # Keep both lateral candidates out of the recent-cell exclusion.
            for cell in (middle-columns,middle+columns):
                answer(s,adaptive_targets(s,cell,'wall_break',random.Random(1),0),False)
            frontier={middle-1,middle+1}
            with patch('wall_break.board_details',return_value=({middle},frontier,22,[],{},{})):
                chosen=[]
                for seed in range(1000):
                    s['seed']=seed
                    chosen.append(next_pair(s)[1]['cell'])
            less_used=chosen.count(middle-used_side)/len(chosen)
            self.assertGreater(less_used,.55)
            self.assertLess(less_used,.65)

    def test_untried_preference_is_stronger_near_center_and_keeps_repeats(self):
        from game_core import adaptive_targets
        import random
        rates=[]
        for distance in (1,4):
            s=session();columns=s['columns'];middle=s['rows']//2*columns+columns//2
            tried=middle-distance*columns+1;untouched=middle+distance*columns+1
            for cell in (tried,middle-columns,middle+columns):
                answer(s,adaptive_targets(s,cell,'wall_break',random.Random(1),0),False)
            selections=[]
            with patch('wall_break.board_details',return_value=({middle},{tried,untouched},3,[],{},{})):
                for seed in range(1000):
                    s['seed']=seed
                    selections.append(next_pair(s)[1]['cell'])
            rate=selections.count(untouched)/len(selections)
            self.assertGreater(rate,.53)
            self.assertLess(rate,.9)
            self.assertEqual(set(selections),{tried,untouched})
            rates.append(rate)
        self.assertGreater(rates[0],rates[1]+.02)

    def test_revival_keeps_isolated_cleared_area_active(self):
        from game_core import adaptive_targets
        import random
        s=session();s['wall_break_version']=3
        columns=s['columns'];middle=s['rows']//2*columns+columns//2
        for cell in (middle+1,middle+2,middle+3):
            answer(s,adaptive_targets(s,cell,'wall_break',random.Random(1),0),True)
        for _ in range(5):
            answer(s,adaptive_targets(s,middle+columns+1,'wall_break',random.Random(1),0),False)
        cleared,frontier,_=board_state(s)
        self.assertNotIn(middle+1,cleared)
        self.assertNotIn(middle+2,cleared)
        self.assertIn(middle+3,cleared)
        self.assertIn(middle+4,frontier)

    def test_center_preference_still_reaches_outer_candidates(self):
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

    def test_waits_only_count_available_opportunities_and_survive_resume(self):
        from game_core import adaptive_targets
        import random
        s=session();columns=s['columns'];middle=s['rows']//2*columns+columns//2
        nearby=middle-columns;locked=middle-2*columns
        for _ in range(15):
            answer(s,adaptive_targets(s,middle+1,'wall_break',random.Random(1),0),False)
        waits=board_details(s,include_waits=True)[5]
        self.assertEqual(waits[nearby],15)
        self.assertNotIn(locked,waits)
        self.assertNotIn(middle+1,waits)
        with TemporaryDirectory() as directory:
            path=Path(directory)/'wall.json';save_session(path,s)
            self.assertEqual(board_details(load_session(path),True),board_details(s,True))

    def test_waiting_increases_priority_and_overdue_nearby_squares_are_served(self):
        s=session();columns=s['columns'];middle=s['rows']//2*columns+columns//2
        old=middle-columns;fresh=middle+columns
        rates=[]
        for age in (0,30,60):
            with patch('wall_break.board_details',return_value=({middle},{old,fresh},0,[],{},{old:age})):
                selected=[]
                for seed in range(500):
                    s['seed']=seed;selected.append(next_pair(s)[1]['cell'])
            rates.append(selected.count(old)/len(selected))
        self.assertGreater(rates[1],rates[0]+.3)
        self.assertEqual(rates[2],1)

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

    def test_run_finishes_only_when_board_cleared(self):
        from visual_game import run
        from test_continuation import FakeDisplay
        class SmallDisplay(FakeDisplay):width,height=320,320
        with TemporaryDirectory() as directory,patch('visual_game.Display',SmallDisplay),patch('builtins.print'),patch('start_menu.StartMenu.show',return_value=None):
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Wall',timeout=5,
                 output=directory,sampling='wall_break',spacing=32,questions=2,skip_practice=True,exposure_ms=250,no_menu=True)
            run(args);path=next(Path(directory).glob('*.json'));s=load_session(path)
            self.assertEqual(len(board_state(s)[0]),s['columns']*s['rows'])
            self.assertEqual(len(s['trials']),2*(s['columns']*s['rows']-1))
            self.assertIsNone(s['trial_budget'])
            self.assertEqual(s['status'],'complete')

    def test_old_budget_finished_board_can_continue(self):
        from visual_game import run
        from game_core import QuitGame,trial_budget
        from test_continuation import FakeDisplay
        from previous_runs import PreviousRuns
        class StopDisplay(FakeDisplay):
            def trial(self,*args):
                if args[-1]>8:raise QuitGame
                return super().trial(*args)
        with TemporaryDirectory() as directory,patch('visual_game.Display',StopDisplay),patch('builtins.print'):
            s=session();s.update(timeout_ms=5000,status='complete',trial_budget=2,practice_skipped=True)
            answer(s,next_pair(s),True)
            path=Path(directory)/'old.json';save_session(path,s)
            menu=PreviousRuns(None,directory)
            self.assertTrue(menu.availability(s,'continue')[0])
            self.assertFalse(menu.availability(s,'extend')[0])
            menu.activate('continue');self.assertEqual(menu.result['resume'],path)
            args=SimpleNamespace(resume=path,windowed=True,output=directory,no_menu=True)
            # Match the saved resolution for the fake display.
            StopDisplay.width=s['width'];StopDisplay.height=s['height']
            run(args);resumed=load_session(path)
            self.assertEqual(len(resumed['trials']),8)
            self.assertEqual(resumed['trials'][:2],s['trials'])
            self.assertEqual(resumed['legacy_trial_budget'],2)
            self.assertIsNone(trial_budget(resumed))
            self.assertEqual(resumed['status'],'paused')
