"""Help navigation must remain read-only and preserve the surrounding menu."""
import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_screen_sizes import args_for  # Sets SDL dummy drivers before Display initialization.
from visual_game import Display
from start_menu import StartMenu
from help_menu import HelpMenu, TOPICS
from controller_navigation import menu_events


class HelpMenuTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.display = Display(windowed=True, size=(960,720))
        self.addCleanup(self.display.close)
        self.pg = self.display.pg

    def key(self, key, **extra):
        return self.pg.event.Event(self.pg.KEYDOWN, key=key, **extra)

    def click(self, box):
        return self.pg.event.Event(self.pg.MOUSEBUTTONDOWN, button=1, pos=box.center)

    def test_topics_scroll_and_return_without_changing_settings(self):
        d = self.display
        StartMenu(d, args_for(self.directory.name))
        before = copy.deepcopy((d.advanced, d.app_settings, d.key_bindings, d.inputs.bindings))
        help_menu = HelpMenu(d)
        for i in range(len(TOPICS)):
            help_menu.draw()
            help_menu.handle(self.click(help_menu.buttons[i]))
            self.assertEqual(help_menu.topic, i)
            self.assertEqual(help_menu.offset, 0)
            help_menu.draw()
            help_menu.handle(self.key(self.pg.K_END))
            self.assertEqual(help_menu.offset, help_menu.maximum)
            help_menu.handle(self.pg.event.Event(self.pg.MOUSEWHEEL, y=-100))
            self.assertEqual(help_menu.offset, help_menu.maximum)
            help_menu.handle(self.key(self.pg.K_HOME))
            self.assertEqual(help_menu.offset, 0)
        help_menu.handle(self.click(help_menu.buttons['back']))
        self.assertTrue(help_menu.done)
        self.assertFalse(help_menu.closed)
        self.assertEqual(before, (d.advanced, d.app_settings, d.key_bindings, d.inputs.bindings))
        self.assertEqual(list(Path(self.directory.name).iterdir()), [])

    def test_scroll_buttons_and_topic_keys(self):
        help_menu = HelpMenu(self.display)
        help_menu.draw()
        self.assertGreater(help_menu.maximum, 0)
        help_menu.handle(self.click(help_menu.buttons['down']))
        self.assertGreater(help_menu.offset, 0)
        help_menu.handle(self.click(help_menu.buttons['up']))
        self.assertEqual(help_menu.offset, 0)
        help_menu.handle(self.key(self.pg.K_LEFT))
        self.assertEqual(help_menu.topic, len(TOPICS)-1)
        help_menu.handle(self.key(self.pg.K_RIGHT))
        self.assertEqual(help_menu.topic, 0)
        help_menu.handle(self.key(self.pg.K_TAB, mod=self.pg.KMOD_SHIFT))
        self.assertEqual(help_menu.topic, len(TOPICS)-1)
        for key in (self.pg.K_ESCAPE, self.pg.K_RETURN, self.pg.K_KP_ENTER, self.pg.K_SPACE):
            with self.subTest(key=key):
                menu = HelpMenu(self.display)
                menu.handle(self.key(key))
                self.assertTrue(menu.done)
                self.assertFalse(menu.closed)

    def test_main_menu_opens_help_via_mouse_keyboard_and_controller(self):
        menu = StartMenu(self.display, args_for(self.directory.name))
        menu.screen = 'landing'
        before = copy.deepcopy((menu.values, menu.advanced, menu.mode, menu.app_settings))
        menu.draw()
        with patch.object(HelpMenu, 'show', return_value=False) as show:
            menu.handle(self.click(menu.landing_buttons['help']))
            menu.handle(self.key(self.pg.K_F1))
            menu.landing_selected = menu.landing_actions.index('help')
            menu.handle(self.key(self.pg.K_RETURN))
            menu._controller_focus = ('landing_buttons','help')
            for event in menu_events(self.display, menu, [self.key(self.pg.K_RETURN,
                    input_source='controller', input_action='confirm')]):
                menu.handle(event)
            self.assertEqual(show.call_count, 4)
        self.assertEqual(menu.screen, 'landing')
        self.assertFalse(menu.cancelled)
        self.assertIsNone(menu.result)
        self.assertEqual(before, (menu.values, menu.advanced, menu.mode, menu.app_settings))

    def test_controller_can_change_topic_scroll_and_back(self):
        menu = HelpMenu(self.display)
        menu.draw()
        def action(name, key, **extra):
            for event in menu_events(self.display, menu, [self.key(key,
                    input_source='controller', input_action=name, **extra)]):
                menu.handle(event)
        action('tab_next', self.pg.K_TAB, mod=self.pg.KMOD_CTRL)
        self.assertEqual(menu.topic, 1)
        menu.draw()
        menu._controller_focus = ('buttons','down')
        action('confirm', self.pg.K_RETURN)
        self.assertGreater(menu.offset, 0)
        action('back', self.pg.K_ESCAPE)
        self.assertTrue(menu.done)
        self.assertFalse(menu.closed)

    def test_closing_window_in_help_exits_main_menu(self):
        menu = StartMenu(self.display, args_for(self.directory.name))
        with patch.object(self.display, 'menu_events', return_value=[self.pg.event.Event(self.pg.QUIT)]):
            menu.activate_landing('help')
        self.assertTrue(menu.cancelled)
        self.assertIsNone(menu.result)


if __name__ == '__main__':
    unittest.main()
