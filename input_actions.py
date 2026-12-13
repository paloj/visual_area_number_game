"""Shared actions and SDL controller lifecycle; no keyboard-emulation software required."""
DEFAULT_CONTROLLER_BINDINGS=dict(zip([f'answer_{n}' for n in range(1,10)]+['unsure'],
    ['a','b','x','y','leftshoulder','rightshoulder','lefttrigger','righttrigger','leftstick','rightstick']))
BUTTON_NAMES=('a','b','x','y','back','guide','start','leftstick','rightstick','leftshoulder','rightshoulder',
              'dpad_up','dpad_down','dpad_left','dpad_right')
BINDABLE=tuple(n for n in BUTTON_NAMES if n not in ('back','guide','start'))+('lefttrigger','righttrigger')
LABELS=dict(a='South (A / Cross)',b='East (B / Circle)',x='West (X / Square)',y='North (Y / Triangle)',
    leftshoulder='Left shoulder',rightshoulder='Right shoulder',lefttrigger='Left trigger',righttrigger='Right trigger',
    leftstick='Left-stick click',rightstick='Right-stick click')


def validate_controller_bindings(value):
    if not isinstance(value,dict):raise ValueError('Controller bindings must be an object.')
    result={k:value.get(k,v) for k,v in DEFAULT_CONTROLLER_BINDINGS.items()}
    if any(v not in BINDABLE for v in result.values()):raise ValueError('Unsupported controller button.')
    if len(set(result.values()))!=len(result):raise ValueError('Each answer needs its own controller button.')
    return result


def keyboard_action(pg,event,bindings):
    if event.type!=pg.KEYDOWN:return None
    for n in range(10):
        if event.key in (getattr(pg,f'K_{n}'),getattr(pg,f'K_KP{n}')):return f'answer_{n}'
    for action,letter in bindings.items():
        if event.key==getattr(pg,'K_'+letter):return action
    return {pg.K_SPACE:'unsure',pg.K_RETURN:'confirm',pg.K_KP_ENTER:'confirm',pg.K_ESCAPE:'back',
            pg.K_UP:'up',pg.K_DOWN:'down',pg.K_LEFT:'left',pg.K_RIGHT:'right'}.get(event.key)


class InputActions:
    def __init__(self,pg,backend=None):
        self.pg=pg
        if backend is None:
            from pygame._sdl2 import controller
            backend=controller
        self.backend=backend;self.devices={};self.active=None;self.held=set();self.axis_state={}
        self.bindings=dict(DEFAULT_CONTROLLER_BINDINGS);self.last_source='keyboard';self.notice=''
        self.enabled=False
        try:
            backend.init();self.enabled=True
            for index in range(backend.get_count()):self.open(index)
        except pg.error as error:self.notice='Controller unavailable: '+str(error)

    def open(self,index):
        try:
            if not self.backend.is_controller(index):return
            device=self.backend.Controller(index);identity=device.as_joystick().get_instance_id()
            if identity in self.devices:return
            self.devices[identity]=device
            if self.active is None:self.active=identity;self.held.clear();self.axis_state.clear();self.notice=''
        except (self.pg.error,IndexError):pass

    @property
    def name(self):
        device=self.devices.get(self.active)
        return device.name if device else 'No controller connected'

    def action_event(self,action,token=None):
        # Legacy menu handlers can still consume normal key events; the action is authoritative.
        keys={'confirm':self.pg.K_RETURN,'back':self.pg.K_ESCAPE,'pause':self.pg.K_ESCAPE,
              'heatmap':self.pg.K_h,'unsure':self.pg.K_SPACE,'up':self.pg.K_UP,'down':self.pg.K_DOWN,
              'left':self.pg.K_LEFT,'right':self.pg.K_RIGHT,'tab_next':self.pg.K_TAB,'tab_previous':self.pg.K_TAB}
        key=getattr(self.pg,'K_'+action[-1]) if action.startswith('answer_') else keys.get(action,0)
        mod=self.pg.KMOD_CTRL if action.startswith('tab_') else 0
        if action=='tab_previous':mod|=self.pg.KMOD_SHIFT
        return self.pg.event.Event(self.pg.KEYDOWN,key=key,unicode='',mod=mod,input_action=action,
            input_source='controller',controller_token=token,controller_name=self.name)

    def token_action(self,token,context):
        if context=='capture':return 'bind'
        if token=='start':return 'pause'
        if context=='game':
            if token=='back':return 'heatmap'
            return next((a for a,b in self.bindings.items() if b==token),None)
        return {'a':'confirm','b':'back','dpad_up':'up','dpad_down':'down','dpad_left':'left','dpad_right':'right',
                'leftshoulder':'tab_previous','rightshoulder':'tab_next','back':'back','y':'toggle'}.get(token)

    def events(self,events,context,keys):
        pg=self.pg;output=[]
        button_map={getattr(pg,'CONTROLLER_BUTTON_'+n.upper()):n for n in BUTTON_NAMES}
        triggers={pg.CONTROLLER_AXIS_TRIGGERLEFT:'lefttrigger',pg.CONTROLLER_AXIS_TRIGGERRIGHT:'righttrigger'}
        for event in events:
            if event.type==pg.CONTROLLERDEVICEADDED:self.open(event.device_index);continue
            if event.type==pg.CONTROLLERDEVICEREMOVED:
                identity=event.instance_id
                device=self.devices.pop(identity,None)
                if device:
                    try:device.quit()
                    except pg.error:pass
                if identity==self.active:
                    self.active=next(iter(self.devices),None);self.held.clear();self.axis_state.clear()
                    self.notice='Controller disconnected. Reconnect it or use the keyboard.'
                    output.append(self.action_event('disconnect'))
                continue
            if event.type in (pg.CONTROLLERBUTTONDOWN,pg.CONTROLLERBUTTONUP,pg.CONTROLLERAXISMOTION):
                if event.instance_id!=self.active:continue
                token=None;pressed=False
                if event.type in (pg.CONTROLLERBUTTONDOWN,pg.CONTROLLERBUTTONUP):
                    token=button_map.get(event.button);pressed=event.type==pg.CONTROLLERBUTTONDOWN
                elif event.axis in triggers:
                    token=triggers[event.axis]
                    pressed=event.value>(.4 if token in self.held else .6)*32767
                elif context!='game' and event.axis in (pg.CONTROLLER_AXIS_LEFTX,pg.CONTROLLER_AXIS_LEFTY):
                    previous=self.axis_state.get(event.axis,0)
                    value=event.value
                    direction=1 if value>18000 else -1 if value< -18000 else 0 if abs(value)<10000 else previous
                    self.axis_state[event.axis]=direction
                    if direction and direction!=previous:
                        action=('right' if direction>0 else 'left') if event.axis==pg.CONTROLLER_AXIS_LEFTX else ('down' if direction>0 else 'up')
                        output.append(self.action_event(action));self.last_source='controller'
                    continue
                if token is None:continue
                was=token in self.held
                if pressed:self.held.add(token)
                else:self.held.discard(token)
                if pressed and not was:
                    self.last_source='controller';self.notice='';action=self.token_action(token,context)
                    if action:output.append(self.action_event(action,token))
                continue
            # SDL may send joystick and controller versions of the same input. Use only controller events.
            if event.type in (pg.JOYBUTTONDOWN,pg.JOYBUTTONUP,pg.JOYAXISMOTION,pg.JOYHATMOTION):continue
            if event.type==pg.KEYDOWN:
                event.input_action=keyboard_action(pg,event,keys);event.input_source='keyboard'
                self.last_source='keyboard'
            elif event.type==pg.MOUSEBUTTONDOWN:self.last_source='mouse'
            output.append(event)
        return output

    def reset_state(self):
        self.held.clear();self.axis_state.clear()
        device=self.devices.get(self.active)
        if not device:return
        try:
            self.held.update(n for n in BUTTON_NAMES if device.get_button(getattr(self.pg,'CONTROLLER_BUTTON_'+n.upper())))
            for axis,token in ((self.pg.CONTROLLER_AXIS_TRIGGERLEFT,'lefttrigger'),(self.pg.CONTROLLER_AXIS_TRIGGERRIGHT,'righttrigger')):
                if device.get_axis(axis)>13106:self.held.add(token)
        except self.pg.error:pass

    def pressed(self):
        device=self.devices.get(self.active)
        if not device:return False
        try:
            return any(device.get_button(getattr(self.pg,'CONTROLLER_BUTTON_'+n.upper())) for n in BUTTON_NAMES if n!='guide') or any(
                device.get_axis(axis)>13106 for axis in (self.pg.CONTROLLER_AXIS_TRIGGERLEFT,self.pg.CONTROLLER_AXIS_TRIGGERRIGHT))
        except self.pg.error:return False

    def close(self):
        for device in self.devices.values():
            try:device.quit()
            except self.pg.error:pass
        self.devices.clear();self.active=None
