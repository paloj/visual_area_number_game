import unittest
from types import SimpleNamespace
from unittest.mock import patch
from timing import display_metadata,assess_refresh,exposure_plan


def backend(rate=144,vsync=True,driver='x11'):
    return SimpleNamespace(error=RuntimeError,__file__='missing/pygame/__init__.py',
        version=SimpleNamespace(ver='2.5.8'),get_sdl_version=lambda:(2,32,10),
        display=SimpleNamespace(get_driver=lambda:driver,get_window_size=lambda:(1920,1080),
            get_desktop_sizes=lambda:[(3840,2160),(1920,1080)],
            get_current_refresh_rate=lambda:rate,is_vsync=lambda:vsync))


class RefreshDetectionTests(unittest.TestCase):
    def test_public_api_supports_all_platform_backends_without_a_dll(self):
        for driver in ('windows','x11','wayland','cocoa'):
            with self.subTest(driver=driver),patch('timing.monitor_identity',return_value=None),patch('timing.Path.exists',return_value=False):
                metadata=display_metadata(backend(driver=driver))
                self.assertEqual(metadata['refresh_hz'],144)
                self.assertTrue(metadata['renderer_vsync'])
                check=assess_refresh([1000/144]*30,metadata['refresh_hz'],True,metadata['renderer_vsync'])
                self.assertTrue(check['sync_verified'])
                self.assertIsNotNone(exposure_plan(20,check)['exposure_frames'])

    def test_unknown_refresh_and_disabled_vsync_do_not_claim_verification(self):
        for rate,vsync in ((0,True),(-1,True),(float('nan'),True),(144,False)):
            with patch('timing.monitor_identity',return_value=None),patch('timing.Path.exists',return_value=False):
                metadata=display_metadata(backend(rate,vsync))
            self.assertFalse(assess_refresh([1000/144]*30,metadata['refresh_hz'],True,metadata['renderer_vsync'])['sync_verified'])

    def test_unavailable_apis_leave_diagnostic_fallback(self):
        pg=backend()
        def fail():raise RuntimeError('not supported')
        pg.display.get_current_refresh_rate=fail
        pg.display.is_vsync=fail
        with patch('timing.monitor_identity',return_value=None),patch('timing.Path.exists',return_value=False):
            result=display_metadata(pg)
        self.assertIsNone(result['refresh_hz'])
        self.assertIsNone(result['renderer_vsync'])
        self.assertIn('not supported',result['metadata_error'])
