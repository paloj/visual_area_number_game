"""Synthetic SDL controller events exercise native input without physical hardware."""
import os
os.environ['SDL_VIDEODRIVER']='dummy';os.environ['SDL_AUDIODRIVER']='dummy'
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from input_actions import InputActions,DEFAULT_CONTROLLER_BINDINGS,validate_controller_bindings
from advanced_settings import DEFAULT_KEY_BINDINGS,DEFAULTS,AdvancedMenu
from visual_game import Display

class Device:
    name='Test controller'
    def __init__(self,identity):self.identity=identity;self.buttons=set();self.axes={};self.closed=False
    def as_joystick(self):return self
    def get_instance_id(self):return self.identity
    def get_button(self,index):return index in self.buttons
    def get_axis(self,index):return self.axes.get(index,0)
    def quit(self):self.closed=True

class Backend:
    def __init__(self):self.devices=[Device(11),Device(22)]
    def init(self):pass
    def get_count(self):return 1
    def is_controller(self,index):return True
    def Controller(self,index):return self.devices[index]

class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.d=Display(windowed=True,size=(960,720));self.pg=self.d.pg
        self.d.inputs.close();self.backend=Backend();self.d.inputs=InputActions(self.pg,self.backend)
    def tearDown(self):self.d.close()
    def button(self,name,down=True,identity=11):
        return self.pg.event.Event(self.pg.CONTROLLERBUTTONDOWN if down else self.pg.CONTROLLERBUTTONUP,
            button=getattr(self.pg,'CONTROLLER_BUTTON_'+name.upper()),instance_id=identity)
    def actions(self,events,context='game'):
        return self.d.inputs.events(events,context,DEFAULT_KEY_BINDINGS)

    def test_direct_answers_keyboard_and_no_duplicate_joystick_events(self):
        for action,token in DEFAULT_CONTROLLER_BINDINGS.items():
            if token.endswith('trigger'):continue
            result=self.actions([self.button(token),self.button(token),self.button(token,False)])
            self.assertEqual([e.input_action for e in result],[action])
        keyboard=self.pg.event.Event(self.pg.KEYDOWN,key=self.pg.K_KP5)
        joystick=self.pg.event.Event(self.pg.JOYBUTTONDOWN,button=0,instance_id=11)
        self.assertEqual([e.input_action for e in self.actions([keyboard,joystick])],['answer_5'])
        self.assertEqual(self.actions([self.button('a',identity=22)]),[])

    def test_trigger_hysteresis_and_menu_stick_dead_zone(self):
        def axis(axis,value):return self.pg.event.Event(self.pg.CONTROLLERAXISMOTION,axis=axis,value=value,instance_id=11)
        trigger=self.pg.CONTROLLER_AXIS_TRIGGERLEFT
        result=self.actions([axis(trigger,v) for v in (0,21000,19000,14000,12000,21000)])
        self.assertEqual([e.input_action for e in result],['answer_7','answer_7'])
        result=self.actions([axis(self.pg.CONTROLLER_AXIS_LEFTX,v) for v in (3000,19000,17000,11000,5000,20000)],'menu')
        self.assertEqual([e.input_action for e in result],['right','right'])

    def test_disconnect_pauses_and_reconnect_uses_instance_id(self):
        event=self.pg.event.Event(self.pg.CONTROLLERDEVICEREMOVED,instance_id=11)
        from game_core import PauseGame
        with patch.object(self.pg.event,'get',return_value=[event]):
            with self.assertRaises(PauseGame):self.d.events()
        self.assertIsNone(self.d.inputs.active);self.assertFalse(self.d.inputs.pressed())
        self.actions([self.pg.event.Event(self.pg.CONTROLLERDEVICEADDED,device_index=1)])
        self.assertEqual(self.d.inputs.active,22)
        self.assertEqual(self.actions([self.button('a',identity=22)])[0].input_action,'answer_1')

    def test_controller_binding_swap_persistence_and_reset(self):
        from controller_settings import ControllerBindingsMenu
        from player_settings import save_preferences,load_controller_bindings
        menu=ControllerBindingsMenu(self.d,DEFAULT_CONTROLLER_BINDINGS);menu.waiting='answer_1';menu.assign('b')
        self.assertEqual(menu.bindings['answer_1'],'b');self.assertEqual(menu.bindings['answer_2'],'a')
        self.assertEqual(self.d.inputs.bindings,DEFAULT_CONTROLLER_BINDINGS) # Staged edit.
        validate_controller_bindings(menu.bindings)
        with TemporaryDirectory() as folder:
            path=Path(folder)/'prefs.json'
            save_preferences(path,'Player',DEFAULTS,controller_bindings=menu.bindings)
            save_preferences(path,'Player',DEFAULTS) # Other preference writes preserve controller settings.
            self.assertEqual(load_controller_bindings(path),menu.bindings)
        self.d.inputs.bindings=menu.bindings
        customize=AdvancedMenu(self.d,DEFAULTS);customize.reset_all_settings()
        self.assertEqual(customize.controller_bindings,DEFAULT_CONTROLLER_BINDINGS)

    def test_menu_focus_reaches_all_buttons_and_edits_fields(self):
        from start_menu import StartMenu
        from test_screen_sizes import args_for
        from controller_navigation import controls,menu_events,TextEntry
        with TemporaryDirectory() as folder:
            menu=StartMenu(self.d,args_for(folder));menu.screen='landing';menu.draw()
            self.d.inputs.last_source='controller'
            visited=set()
            for _ in range(len(controls(menu))):
                menu_events(self.d,menu,[self.d.inputs.action_event('down')]);visited.add(menu._controller_focus)
            self.assertEqual(visited,{key for key,box in controls(menu)})
            menu.screen='setup';menu.draw();menu._controller_focus=('boxes','exposure')
            with patch.object(TextEntry,'show',return_value='175'):
                menu_events(self.d,menu,[self.d.inputs.action_event('confirm')])
            self.assertEqual(menu.values['exposure'],'175')
            menu._controller_focus=('advanced_toggle',None)
            for event in menu_events(self.d,menu,[self.d.inputs.action_event('confirm')]):menu.handle(event)
            self.assertTrue(menu.advanced_open)

    def test_native_answer_records_source_without_changing_exposure(self):
        d=self.d;pg=self.pg;now=[0.0];sent=[False]
        d.advanced.update(delay_mode='fixed',delay_ms=0);d.timing=dict(sync_verified=False)
        class Clock:
            def tick(self,hz):now[0]+=1/hz
        d.clock=Clock()
        def events():
            if now[0]>=.02 and not sent[0]:sent[0]=True;return [self.button('leftshoulder')]
            return []
        with patch('visual_game.time.perf_counter',side_effect=lambda:now[0]),patch.object(pg.event,'get',side_effect=events),patch.object(pg.display,'flip'):
            row=d.trial(dict(kind='peripheral',cell=0,x=80,y=80,a=2,b=3),173,1000,'measurement',1)
        self.assertTrue(row['correct']);self.assertEqual(row['response'],5)
        self.assertEqual(row['input_source'],'controller');self.assertEqual(row['controller_name'],'Test controller')
        self.assertLessEqual(abs(row['actual_exposure_ms']-173),1)
        self.assertEqual(row['controller_bindings'],DEFAULT_CONTROLLER_BINDINGS)

    def test_button_release_gate_includes_triggers(self):
        device=self.backend.devices[0]
        device.buttons.add(self.pg.CONTROLLER_BUTTON_A);self.assertTrue(self.d.inputs.pressed())
        device.buttons.clear();device.axes[self.pg.CONTROLLER_AXIS_TRIGGERLEFT]=20000
        self.assertTrue(self.d.inputs.pressed());device.axes.clear();self.assertFalse(self.d.inputs.pressed())

    def test_controller_binding_capture_cancel_and_keyboard_navigation(self):
        from controller_settings import ControllerBindingsMenu
        menu=ControllerBindingsMenu(self.d,DEFAULT_CONTROLLER_BINDINGS);menu.draw()
        menu.handle(self.pg.event.Event(self.pg.KEYDOWN,key=self.pg.K_RETURN))
        self.assertEqual(menu.waiting,'answer_1')
        menu.handle(self.d.inputs.action_event('bind','back'))
        self.assertIsNone(menu.waiting);self.assertEqual(menu.bindings,DEFAULT_CONTROLLER_BINDINGS)
        menu._controller_focus=('buttons','apply')
        menu.handle(self.pg.event.Event(self.pg.KEYDOWN,key=self.pg.K_KP_ENTER))
        self.assertEqual(menu.result,DEFAULT_CONTROLLER_BINDINGS)

    def test_menu_transition_clears_stale_button_state(self):
        self.actions([self.button('a')],'menu')
        self.assertIn('a',self.d.inputs.held)
        self.d.prepare_menu()
        self.assertNotIn('a',self.d.inputs.held)
        self.assertEqual(self.actions([self.button('a')],'menu')[0].input_action,'confirm')

    def test_controller_focus_accesses_customization_pause_and_saved_runs(self):
        from controller_navigation import menu_events
        from pause_menu import PauseMenu
        from previous_runs import PreviousRuns
        from test_wall_break import session
        pg=self.pg
        customize=AdvancedMenu(self.d,DEFAULTS);customize.select_tab('Controls');customize.draw()
        customize._controller_focus=('buttons','controller')
        with patch.object(customize,'open_controller_bindings') as opened:
            for e in menu_events(self.d,customize,[self.d.inputs.action_event('confirm')]):customize.handle(e)
            opened.assert_called_once()
        pause=PauseMenu(self.d,dict(trials=[],schedule=[],trial_budget=40),'unused.json');pause.draw()
        pause._controller_focus=('buttons','menu')
        for e in menu_events(self.d,pause,[self.d.inputs.action_event('confirm')]):pause.handle(e)
        self.assertEqual(pause.action,'menu')
        with TemporaryDirectory() as folder:
            previous=PreviousRuns(self.d,folder);previous.runs=[(Path(folder)/f'{n}.json',session()) for n in range(10)];previous.draw()
            menu_events(self.d,previous,[self.d.inputs.action_event('tab_next')])
            self.assertEqual(previous.selected,6)
