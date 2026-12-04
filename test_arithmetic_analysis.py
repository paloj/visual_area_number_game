import random
import tempfile
import unittest
from pathlib import Path
from game_core import session_problem, question_answer, question_text, answer_first_question
from advanced_settings import validate
from results_analysis import compatibility, write_dashboard, build_data
import json

class ArithmeticTests(unittest.TestCase):
    def test_report_preserves_complete_partial_and_unknown_play_timers(self):
        with tempfile.TemporaryDirectory() as d:
            base=dict(schema_version=1,player='Test',schedule=[],width=800,height=600,
                      grid=3,sampling='wall_break',status='complete',wall_active_play_seconds=60,
                      trials=[dict(phase='measurement',kind='peripheral',cell=c,x=10,y=10,
                                   a=2,b=3,correct=True) for c in range(9) if c!=4])
            for name,extra in [('complete',dict(wall_play_time_complete=True)),
                               ('partial',dict(wall_play_time_complete=False)),('unknown',{})]:
                Path(d,name+'.json').write_text(json.dumps({**base,**extra}),encoding='utf-8')
            runs={r['file']:r for r in build_data(d)}
            self.assertTrue(runs['complete.json']['time_complete'])
            self.assertFalse(runs['partial.json']['time_complete'])
            self.assertFalse(runs['unknown.json']['time_complete'])
            self.assertTrue(all(r['cleared']==8 for r in runs.values()))

    def test_report_creates_a_reusable_current_game_view(self):
        with tempfile.TemporaryDirectory() as d:
            report=write_dashboard(d).read_text(encoding='utf-8')
            live=Path(d,'live_current.html').read_text(encoding='utf-8')
            for page in ('overview','runs','compare','live','data'):
                self.assertIn(f'data-page="{page}"',report)
            self.assertIn('data-live="heatmap"',report)
            self.assertNotIn('__HUB_PREFS__',report)
            self.assertIn('"detail_level": "detailed"',report)
            self.assertNotIn('__CURRENT_TOKEN__',live)
            self.assertIn('http://127.0.0.1:',live)
            self.assertIn("resultsFile='results_analysis.html'",live)

    def test_hub_carries_saved_app_preferences_and_wall_break_progress(self):
        from player_settings import save_preferences
        from advanced_settings import DEFAULTS
        with tempfile.TemporaryDirectory() as d:
            save_preferences(Path(d)/'player_settings.json','Anna',DEFAULTS,None,
                             dict(live_features='off',streaming_tools=True,detail_level='research'))
            Path(d,'run.json').write_text(json.dumps(dict(schema_version=1,seed=1,created_at='today',player='Anna',
                schedule=[],width=800,height=600,grid=9,sampling='wall_break',trials=[])),encoding='utf-8')
            self.assertIn('cleared',build_data(d)[0])
            report=write_dashboard(Path(d),Path(d)/'custom.html').read_text(encoding='utf-8')
            self.assertIn('"live_features": "off"',report)
            self.assertIn('"detail_level": "research"',report)
            self.assertIn("resultsFile='custom.html'",Path(d,'live_current.html').read_text(encoding='utf-8'))

    def test_dashboard_selects_requested_run_instead_of_latest(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, patch('results_analysis.build_data',return_value=[
                {'file':'latest.json'},{'file':'current.json'}]):
            report=write_dashboard(d,selected_run=Path(d)/'current.json').read_text(encoding='utf-8')
            self.assertIn('new Set(runs.length?[1]:[])',report)
            self.assertNotIn('__SELECTED_RUN__',report)

    def test_balanced_answers_and_exact_integer_operations(self):
        for ops in ('+','-','*','/','+-*/'):
            session=dict(seed=42,question_pool='answer_balanced_z_v2',advanced={'operations':ops})
            questions=[session_problem(session,random.Random(),i,'peripheral') for i in range(450)]
            answers=[question_answer(q) for q in questions]
            self.assertEqual({n:answers.count(n) for n in range(1,10)},{n:50 for n in range(1,10)})
            for i,q in enumerate(questions):
                self.assertEqual(q,session_problem(session,random.Random(),i,'peripheral'))
                self.assertFalse(q['a']==q['b']==0)
                if q['operation']=='/':self.assertEqual(q['a']%q['b'],0)
            self.assertLessEqual(sum(q['a']==0 or q['b']==0 for q in questions),90)
    def test_legacy_addition_and_rendering(self):
        s=dict(seed=4,question_pool='answer_balanced_z_v2')
        for i in range(90):
            q=session_problem(s,random.Random(),i,'center')
            self.assertEqual((q['a'],q['b']),answer_first_question(4,i,'center'))
        self.assertEqual(question_text(dict(a=18,b=3,operation='/')),'18÷3')
        self.assertEqual(question_answer(dict(a=2,b=3)),5)
        with self.assertRaises(ValueError):validate({'operations':''})
    def test_dashboard_filter_and_safe_embedding(self):
        with tempfile.TemporaryDirectory() as d:
            s=dict(schema_version=1,seed=1,created_at='today',player='</script><script>alert(1)</script>',
                   schedule=[],width=800,height=600,grid=9,trials=[dict(trial=1,phase='measurement',kind='peripheral',cell=1,x=5,y=5,a=6,b=2,operation='/',correct=True,response_ms=50),dict(phase='practice')])
            Path(d,'run.json').write_text(json.dumps(s),encoding='utf-8')
            data=build_data(d)
            self.assertEqual(len(data[0]['trials']),1)
            self.assertEqual(data[0]['trials'][0]['answer'],3)
            self.assertNotEqual(compatibility(s),compatibility({**s,'exposure_ms':200}))
            report=write_dashboard(d).read_text(encoding='utf-8')
            self.assertNotIn(s['player'],report)
            self.assertNotIn('__RUN_DATA__',report)

if __name__=='__main__':unittest.main()
