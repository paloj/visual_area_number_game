import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from visual_game import finish_run


class ShutdownTests(unittest.TestCase):
    @patch('builtins.print')
    @patch('visual_game.save_session',side_effect=OSError('disk full'))
    def test_save_failure_still_closes_worker_and_display(self,save,output):
        d=Mock();worker=Mock();worker.is_alive.return_value=False
        with self.assertRaisesRegex(OSError,'disk full'):
            finish_run(d,{'trials':[]},Path('run.json'),Mock(),worker)
        worker.terminate.assert_called_once();worker.join.assert_called_once();d.close.assert_called_once()
        finish_run(d,{'trials':[]},Path('run.json'),Mock(),worker,already_failing=True)

    @patch('builtins.print')
    def test_worker_failure_does_not_skip_display_cleanup(self,output):
        d=Mock();worker=Mock();worker.terminate.side_effect=OSError('failed')
        worker.is_alive.side_effect=OSError('unknown')
        with self.assertRaisesRegex(OSError,'failed'):finish_run(d,None,None,None,worker)
        d.close.assert_called_once()

    @patch('builtins.print')
    @patch('results_analysis.write_dashboard')
    @patch('visual_game.export_heatmaps',side_effect=OSError('PNG failed'))
    @patch('visual_game.load_session',return_value={'trials':[],'status':'paused'})
    def test_export_failure_still_refreshes_dashboard_from_committed_data(self,load,export,dashboard,output):
        d=Mock()
        finish_run(d,{'trials':[{'unsaved':True}]},Path('run.json'),None,None)
        self.assertEqual(export.call_args.args[1],load.return_value)
        dashboard.assert_called_once();d.close.assert_called_once()
