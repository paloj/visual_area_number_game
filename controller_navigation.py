"""Controller focus and editable fields for existing mouse/keyboard menus."""
from menu_theme import BG,TEAL,INK,MUTED,card


def controls(menu):
    groups=('landing_buttons',) if getattr(menu,'screen',None)=='landing' else ('mode_buttons','boxes','controls','buttons','cells','actions','suggestion_boxes','point_boxes')
    result=[]
    for group in groups:
        value=getattr(menu,group,{})
        entries=value.items() if isinstance(value,dict) else enumerate(value) if isinstance(value,list) else ()
        for key,box in entries:
            if box.width and box.height:result.append(((group,key),box))
    if groups!=('landing_buttons',):
        for name in ('toggle','start','quit','load_point','advanced_button','reset_exposure','advanced_toggle','back_box','start_box','history_box','amount'):
            box=getattr(menu,name,None)
            if box is not None and box.width and box.height:result.append(((name,None),box))
    return sorted(result,key=lambda item:(item[1].y,item[1].x))


def focus(menu):
    items=controls(menu)
    if not items:return None
    key=getattr(menu,'_controller_focus',None)
    if not any(k==key for k,_ in items):key=items[0][0];menu._controller_focus=key
    return next((k,b) for k,b in items if k==key)


def draw_focus(d,menu):
    if d.inputs.last_source!='controller':return
    current=focus(menu)
    if current:
        d.pg.draw.rect(d.screen,TEAL,current[1],max(1,d.px(3)),border_radius=d.px(5))
        d.pg.display.flip()


def move(menu,action):
    current=focus(menu)
    if not current:return
    key,box=current;items=controls(menu)
    dx,dy={'left':(-1,0),'right':(1,0),'up':(0,-1),'down':(0,1)}[action]
    candidates=[]
    for k,b in items:
        x,y=b.centerx-box.centerx,b.centery-box.centery
        along=x*dx+y*dy;across=abs(x*dy-y*dx)
        if along>0:candidates.append((along+across*3,k))
    if candidates:menu._controller_focus=min(candidates,key=lambda item:item[0])[1]
    else:
        index=next(i for i,(k,_) in enumerate(items) if k==key)
        menu._controller_focus=items[(index+(-1 if action in ('left','up') else 1))%len(items)][0]


def edit_field(d,menu,key):
    group,name=key
    if group=='boxes' and isinstance(name,str) and name in getattr(menu,'values',{}):
        if name=='font_size' and menu.values.get('fit_text_to_square')=='True':return True
        allowed='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 -_.' if name=='name' else '#0123456789ABCDEF' if name.endswith('_hex') else '0123456789.'
        value=TextEntry(d,str(menu.values[name]),allowed,name.replace('_',' ').title()).show()
        if value is not None:menu.values[name]=value;menu.active=name;menu.replace=True
        return True
    if group=='amount' or group=='point_boxes':
        attr='extra' if group=='amount' else 'point_question' if name=='question' else 'point_name'
        allowed='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 -_.' if attr=='point_name' else '0123456789current'
        value=TextEntry(d,getattr(menu,attr),allowed,'Edit '+attr.replace('_',' ')).show()
        if value is not None:setattr(menu,attr,value)
        return True
    if group=='cells' and hasattr(menu,'bindings') and hasattr(menu,'assign'):
        menu.selected=name
        value=TextEntry(d,menu.bindings[name],'abcdefghijklmnopqrstuvwxyz','Keyboard binding: one letter').show()
        if value is not None:menu.assign(value)
        return True
    return False


def menu_events(d,menu,events=None):
    events=d.inputs.events(d.pg.event.get(),'menu',d.key_bindings) if events is None else events
    draw_focus(d,menu);output=[]
    for event in events:
        if getattr(event,'input_source',None)!='controller':output.append(event);continue
        action=event.input_action
        if action=='disconnect':continue
        if action in ('up','down','left','right'):move(menu,action)
        elif action=='confirm':
            current=focus(menu)
            if current and not edit_field(d,menu,current[0]):
                output.append(d.pg.event.Event(d.pg.MOUSEBUTTONDOWN,button=1,pos=current[1].center))
        elif action=='pause':
            # Start resumes from pause; elsewhere it is the standard confirm action.
            if hasattr(menu,'session') and hasattr(menu,'action'):output.append(d.pg.event.Event(d.pg.KEYDOWN,key=d.pg.K_RETURN,unicode='',mod=0))
        elif action in ('back','tab_next','tab_previous'):
            if action.startswith('tab_') and hasattr(menu,'runs'):
                menu.select_run(max(0,min(len(menu.runs)-1,menu.selected+(6 if action=='tab_next' else -6)))) if menu.runs else None
            elif action.startswith('tab_') and hasattr(menu,'points'):
                menu.selected=max(0,min(len(menu.points)-1,menu.selected+(6 if action=='tab_next' else -6)))
            elif action.startswith('tab_') and getattr(menu,'tab',None)=='History':
                menu.history_offset=max(0,min(max(0,len(menu.history_trials)-8),getattr(menu,'history_offset',0)+(8 if action=='tab_next' else -8)))
            else:output.append(event)
        # Don't activate a second control using stale rectangles from before a screen change.
        if output and getattr(output[-1],'type',None)==d.pg.MOUSEBUTTONDOWN:break
    return output


class TextEntry:
    def __init__(self,d,value,alphabet,title):
        self.d=d;self.value=value;self.title=title
        self.keys=list(dict.fromkeys(alphabet))+['Space','Delete','Clear','Apply','Cancel']
        self.selected=0

    def show(self):
        d=self.d;pg=d.pg;s=d.px
        while True:
            d.screen.fill(BG);left=(d.width-s(900))//2;top=max(s(8),(d.height-s(600))//2)
            d.screen.blit(d.title_font.render(self.title,True,TEAL),(left,top))
            value=self.value
            while value and d.ui_font.size(value)[0]>s(880):value=value[1:]
            d.screen.blit(d.ui_font.render(value or '(empty)',True,INK),(left,top+s(50)))
            boxes=[]
            for i,label in enumerate(self.keys):
                box=pg.Rect(left+(i%10)*s(90),top+s(110)+(i//10)*s(48),s(84),s(40));boxes.append(box)
                card(d,box,selected=i==self.selected)
                text=d.small_font.render(label,True,INK);d.screen.blit(text,text.get_rect(center=box.center))
            d.screen.blit(d.small_font.render('D-pad / stick: move | South: select | East / Esc: cancel | Start / Enter: apply',True,MUTED),(left,top+s(540)))
            pg.display.flip()
            for e in d.inputs.events(pg.event.get(),'menu',d.key_bindings):
                action=getattr(e,'input_action',None);controller=getattr(e,'input_source',None)=='controller'
                selected=None
                if e.type==pg.QUIT:pg.event.post(e);return None
                if e.type==pg.MOUSEBUTTONDOWN and e.button==1:selected=next((i for i,b in enumerate(boxes) if b.collidepoint(e.pos)),None)
                if e.type==pg.KEYDOWN:
                    if (controller and action=='back') or (not controller and e.key==pg.K_ESCAPE):return None
                    if (controller and action=='pause') or (not controller and e.key in (pg.K_RETURN,pg.K_KP_ENTER)):return self.value
                    direction=action if controller else {pg.K_UP:'up',pg.K_DOWN:'down',pg.K_LEFT:'left',pg.K_RIGHT:'right'}.get(e.key)
                    if direction in ('up','down','left','right'):self.selected=(self.selected+{'up':-10,'down':10,'left':-1,'right':1}[direction])%len(self.keys)
                    elif controller and action=='confirm':selected=self.selected
                    elif not controller and e.key==pg.K_BACKSPACE:self.value=self.value[:-1]
                    elif not controller and getattr(e,'unicode','') and e.unicode.isprintable():self.value=(self.value+e.unicode)[:80]
                if selected is not None:
                    label=self.keys[selected]
                    if label=='Apply':return self.value
                    if label=='Cancel':return None
                    if label=='Clear':self.value=''
                    elif label=='Delete':self.value=self.value[:-1]
                    else:self.value=(self.value+(' ' if label=='Space' else label))[:80]
            d.clock.tick(60)
