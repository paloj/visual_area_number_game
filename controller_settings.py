"""Direct gamepad bindings, staged until Customize is applied."""
from input_actions import DEFAULT_CONTROLLER_BINDINGS,validate_controller_bindings,BINDABLE,LABELS
from menu_theme import BG,INK,MUTED,TEAL,card

class ControllerBindingsMenu:
    def __init__(self,display,bindings):
        self.display=display;self.bindings=dict(bindings);self.waiting=None;self.result=None;self.back=False;self.closed=False;self.notice='Start pauses; Back / Select opens the dashboard. These controls are reserved.'
        self.buttons={}

    def draw(self):
        d=self.display;s=d.px;pg=d.pg;d.screen.fill(BG)
        left=(d.width-s(900))//2;top=max(s(8),(d.height-s(620))//2)
        d.screen.blit(d.title_font.render('Controller bindings',True,TEAL),(left,top))
        name=d.inputs.name
        while name and d.ui_font.size(name)[0]>s(880):name=name[:-1]
        d.screen.blit(d.ui_font.render(name,True,MUTED),(left,top+s(40)))
        self.buttons={}
        for i,(action,token) in enumerate(self.bindings.items()):
            box=pg.Rect(left+(i%2)*s(460),top+s(100)+(i//2)*s(66),s(440),s(54));self.buttons[action]=box
            card(d,box,selected=self.waiting==action or getattr(self,'_controller_focus',None)==('buttons',action))
            title='Answer '+action.split('_')[1] if action.startswith('answer_') else 'Unsure'
            d.screen.blit(d.small_font.render(title,True,MUTED),(box.x+s(12),box.y+s(6)))
            d.screen.blit(d.ui_font.render('Press a button...' if self.waiting==action else LABELS.get(token,token.replace('_',' ').title()),True,INK),(box.x+s(12),box.y+s(27)))
        for i,(action,title) in enumerate((('apply','Apply'),('defaults','Reset controller'),('cancel','Cancel'))):
            box=pg.Rect(left+i*s(305),top+s(505),s(285),s(42));self.buttons[action]=box;card(d,box,primary=action=='apply',selected=getattr(self,'_controller_focus',None)==('buttons',action))
            d.screen.blit(d.ui_font.render(title,True,INK),(box.x+s(12),box.y+s(10)))
        d.screen.blit(d.small_font.render(self.notice,True,MUTED),(left,top+s(570)))
        pg.display.flip()

    def assign(self,token):
        if token not in BINDABLE:self.notice='Start and Back / Select are reserved. Choose another button.';return
        old=self.bindings[self.waiting]
        other=next((a for a,t in self.bindings.items() if t==token),None)
        if other:self.bindings[other]=old
        self.bindings[self.waiting]=token;self.waiting=None
        self.notice='Binding updated. Existing assignments are swapped to avoid conflicts.'

    def handle(self,e):
        pg=self.display.pg
        if e.type==pg.QUIT:self.closed=True;self.back=True
        elif self.waiting:
            if getattr(e,'input_action',None)=='bind':
                if e.controller_token in ('back','start'):
                    self.waiting=None;self.notice='Binding unchanged.'
                else:self.assign(e.controller_token)
            elif e.type==pg.KEYDOWN and e.key==pg.K_ESCAPE:self.waiting=None
        elif e.type==pg.KEYDOWN:
            from controller_navigation import move,focus,controls
            if e.key==pg.K_ESCAPE:self.back=True
            elif e.key in (pg.K_UP,pg.K_DOWN,pg.K_LEFT,pg.K_RIGHT):
                move(self,{pg.K_UP:'up',pg.K_DOWN:'down',pg.K_LEFT:'left',pg.K_RIGHT:'right'}[e.key])
            elif e.key==pg.K_TAB:
                current=focus(self);items=controls(self)
                index=next(i for i,(k,_) in enumerate(items) if k==current[0])
                self._controller_focus=items[(index+(-1 if getattr(e,'mod',0)&pg.KMOD_SHIFT else 1))%len(items)][0]
            elif e.key in (pg.K_RETURN,pg.K_KP_ENTER):
                current=focus(self)
                if current:self.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=current[1].center))
        elif e.type==pg.MOUSEBUTTONDOWN and e.button==1:
            action=next((a for a,b in self.buttons.items() if b.collidepoint(e.pos)),None)
            if action=='apply':self.result=validate_controller_bindings(self.bindings)
            elif action=='defaults':self.bindings=dict(DEFAULT_CONTROLLER_BINDINGS)
            elif action=='cancel':self.back=True
            elif action:
                self.waiting=action;self.notice='Press a button or trigger. Back / Select cancels capture.'

    def show(self):
        d=self.display
        while not self.back and self.result is None:
            self.draw()
            events=d.inputs.events(d.pg.event.get(),'capture',d.key_bindings) if self.waiting else d.menu_events(self)
            for e in events:self.handle(e)
            d.clock.tick(60)
        return self.result
