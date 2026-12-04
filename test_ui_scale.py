import unittest

from advanced_settings import DEFAULTS, validate
from interface_settings import validate_app_settings
from results_analysis import compatibility
from ui_scale import (DESIGN_SIZE, MIN_SCALE, auto_scale, available_scale_choices, resolve_scale,
                      scaled, suggested_stimulus)


class ScaleRuleTests(unittest.TestCase):
    def test_screens_up_to_1440p_keep_the_original_pixels(self):
        for size in [(1024,768),(1280,720),(1280,800),(1366,768),(1280,900),(1920,1080),(1920,1200),
                     (2560,1440),(3440,1440),(5120,1440),(2560,1600)]:
            with self.subTest(size=size):
                self.assertEqual(auto_scale(*size),1.0)

    def test_taller_screens_scale_in_quarter_steps_relative_to_1440p(self):
        expected={(3840,2160):1.5,(5120,2880):2.0,(6016,3384):2.25,(7680,4320):3.0,(15360,8640):4.0}
        for size,scale in expected.items():
            with self.subTest(size=size):
                self.assertEqual(auto_scale(*size),scale)

    def test_small_screens_shrink_until_the_menus_fit(self):
        for width,height in [(1024,600),(800,600),(640,480),(1280,640)]:
            with self.subTest(size=(width,height)):
                scale=auto_scale(width,height)
                self.assertTrue(MIN_SCALE<=scale<1)
                self.assertLessEqual(scale*DESIGN_SIZE[0],width)
                self.assertLessEqual(scale*DESIGN_SIZE[1],height)

    def test_manual_choice_is_never_larger_than_what_fits(self):
        self.assertEqual(resolve_scale('150',1920,1080),1.5)
        self.assertEqual(resolve_scale('400',1920,1080),1.5)
        self.assertEqual(resolve_scale('100',3840,2160),1.0)
        self.assertEqual(resolve_scale('auto',3840,2160),1.5)
        self.assertEqual(resolve_scale('not a number',3840,2160),1.5)
        self.assertEqual(resolve_scale('50',640,480),MIN_SCALE)

    def test_menu_size_choices_never_repeat_the_maximum_the_screen_can_show(self):
        self.assertEqual(available_scale_choices(2560,1440),
                         ('auto','50','75','100','125','150','175','200'))
        self.assertEqual(available_scale_choices(640,480),('auto','50'))
        for size in [(1024,600),(1920,1080),(2560,1440),(3840,2160),(7680,4320)]:
            with self.subTest(size=size):
                shown=[resolve_scale(choice,*size) for choice in available_scale_choices(*size)[1:]]
                self.assertEqual(shown,sorted(set(shown)))

    def test_scaled_values_stay_visible(self):
        self.assertEqual(scaled(26,2),52)
        self.assertEqual(scaled(1,.5),1)
        self.assertEqual(scaled(0,2),0)

    def test_stimulus_suggestions_only_for_screens_taller_than_legacy_sizes(self):
        for size in [(1280,720),(1920,1080),(1920,1200),(2560,1440),(3440,1440)]:
            self.assertIsNone(suggested_stimulus(*size))
        self.assertEqual(suggested_stimulus(3840,2160),
                         dict(font_size=48,spacing=48,calibration_radius_px=144,fixation_size_px=8))
        # Even 8K suggestions stay inside what the settings accept.
        validate({k:v for k,v in suggested_stimulus(7680,4320).items() if k in DEFAULTS})


class SettingsCompatibilityTests(unittest.TestCase):
    def test_fixation_size_limits_and_legacy_default(self):
        self.assertEqual(validate({})['fixation_size_px'],5)
        self.assertEqual(validate({'font_size':256})['font_size'],256)
        for key,value in (('font_size',257),('fixation_size_px',1),('fixation_size_px',201)):
            with self.subTest(key=key),self.assertRaises(ValueError):validate({key:value})

    def test_default_fixation_keeps_legacy_comparison_keys(self):
        legacy=compatibility(dict(advanced={k:v for k,v in DEFAULTS.items() if k!='fixation_size_px'}))
        self.assertEqual(compatibility(dict(advanced=dict(DEFAULTS))),legacy)
        self.assertNotEqual(compatibility(dict(advanced={**DEFAULTS,'fixation_size_px':10})),legacy)

    def test_menu_size_and_suggestion_preferences_are_validated(self):
        app=validate_app_settings(dict(ui_scale='150',size_suggestion_seen='3840x2160'))
        self.assertEqual((app['ui_scale'],app['size_suggestion_seen']),('150','3840x2160'))
        app=validate_app_settings(dict(ui_scale='huge',size_suggestion_seen=5))
        self.assertEqual((app['ui_scale'],app['size_suggestion_seen']),('auto',''))


if __name__=='__main__':unittest.main()
