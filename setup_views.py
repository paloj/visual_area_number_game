"""Two-step setup presentation. Test settings remain owned by StartMenu."""
import math
from advanced_settings import DEFAULTS
from sampling_modes import PREFERENCE_LABELS,PACE_LABELS
from wall_break import rule_summary

from menu_theme import BG, PANEL, INK, MUTED, TEAL, card
TITLES={'adaptive':'Visual Area Benchmark','wall_break':'Wall Break','whole_screen':'Whole screen'}
DESCRIPTIONS={
 'adaptive':'Map where you can recognize and solve brief questions with a more controlled test.',
 'wall_break':'Clear the board with correct answers. For a more controlled heatmap, choose Visual Area Benchmark.',
 'whole_screen':'Sample locations across the screen to build a broad visual-area map.'}
TAGS={'adaptive':'MAIN TEST','wall_break':'GAME MODE','whole_screen':'COVERAGE TEST'}


def text(d,words,x,y,width,color=INK,font=None):
    """Wrap copy instead of shrinking it to unreadable sizes."""
    font=font or d.ui_font;line='';step=font.get_linesize()
    for word in words.split():
        candidate=(line+' '+word).strip()
        if line and font.size(candidate)[0]>width:
            d.screen.blit(font.render(line,True,color),(x,y));y+=step;line=word
        else:line=candidate
    if line:d.screen.blit(font.render(line,True,color),(x,y));y+=step
    return y


def mode_icon(d,mode,rect):
    pg=d.pg;cx,cy=rect.center;unit=min(rect.width,rect.height)/5
    if mode=='wall_break':
        for row in range(4):
            for col in range(4):
                if row in (1,2) and col in (1,2):continue
                box=pg.Rect(round(cx+(col-2)*unit),round(cy+(row-2)*unit),round(unit*.85),round(unit*.85))
                pg.draw.rect(d.screen,(115,158,183),box,border_radius=max(1,d.px(4)))
                if (row,col) in ((0,0),(2,3),(3,1)):
                    points=[(box.left+box.width*.7,box.top),(box.centerx,box.centery),(box.left+box.width*.7,box.bottom-1)]
                    pg.draw.lines(d.screen,BG,False,points,max(1,d.px(2)))
    elif mode=='whole_screen':
        for row in range(5):
            for col in range(5):pg.draw.circle(d.screen,TEAL,(round(cx+(col-2)*unit),round(cy+(row-2)*unit)),max(2,round(unit*.12)))
    else:
        pg.draw.circle(d.screen,TEAL,(cx,cy),max(3,round(unit*.22)))
        for i in range(8):
            a=i*math.pi/4
            p=(cx+math.cos(a)*unit,cy+math.sin(a)*unit)
            q=(cx+math.cos(a)*unit*2,cy+math.sin(a)*unit*2)
            pg.draw.line(d.screen,TEAL,p,q,max(1,d.px(2)))
            pg.draw.circle(d.screen,TEAL,(round(q[0]),round(q[1])),max(2,d.px(3)))


def mode_preview(d,mode,rect):
    """Illustrate the play area without presenting invented measurement results."""
    pg=d.pg;s=d.px
    pg.draw.rect(d.screen,BG,rect,border_radius=s(6))
    cx,cy=rect.center
    if mode=='wall_break':
        unit=min(rect.width/9,rect.height/5)
        x0=cx-unit*4.5;y0=cy-unit*2.5
        for row in range(5):
            for col in range(9):
                if (row,col) in ((1,4),(2,3),(2,4),(2,5),(3,4)):continue
                tile=pg.Rect(round(x0+col*unit+1),round(y0+row*unit+1),round(unit-3),round(unit-3))
                pg.draw.rect(d.screen,(55,83,104),tile,border_radius=s(2))
                if (row,col) in ((1,3),(1,5),(3,3)):
                    pg.draw.lines(d.screen,(20,30,42),False,
                        [(tile.centerx,tile.top),(tile.centerx-s(3),tile.centery),(tile.centerx+s(2),tile.bottom-1)],max(1,s(2)))
        target=(round(cx+2*unit),cy)
    else:
        if mode=='whole_screen':
            points=[(x/8,y/6) for x in range(1,8) for y in range(1,6)]
        else:
            points=[(.5,.3),(.4,.4),(.6,.4),(.35,.5),(.65,.5),(.4,.6),(.6,.6),(.5,.7)]
        for x,y in points:
            pg.draw.circle(d.screen,(48,79,94),(round(rect.x+rect.width*x),round(rect.y+rect.height*y)),max(1,s(2)))
        target=(round(rect.x+rect.width*.72),round(rect.y+rect.height*.3))
    pg.draw.line(d.screen,TEAL,(cx-s(4),cy),(cx+s(4),cy),max(1,s(1)))
    pg.draw.line(d.screen,TEAL,(cx,cy-s(4)),(cx,cy+s(4)),max(1,s(1)))
    sample=d.ui_font.render('3+4',True,INK)
    d.screen.blit(sample,sample.get_rect(center=target))


def draw_setup(menu):
    d=menu.display;pg=d.pg;s=d.px
    d.screen.fill(BG)
    width=min(s(900),d.width-s(40));left=(d.width-width)//2;top=max(s(8),(d.height-s(700))//2)
    zero=pg.Rect(0,0,0,0)
    menu.boxes={};menu.controls={};menu.mode_buttons={};menu.suggestion_boxes={}
    for key in ('toggle','start','quit','load_point','history','advanced_button','reset_exposure','advanced_toggle'):
        setattr(menu,key,zero.copy())
    def label(words,x,y,w=width,color=INK,font=None):return text(d,words,x,y,w,color,font)
    def button(words,box,primary=False):
        card(d,box,primary=primary)
        label(words,box.x+s(14),box.y+s(10),box.width-s(28))
    menu.quit=pg.Rect(left,top+s(640),s(140),s(44));button('Back',menu.quit)
    menu.start=pg.Rect(left+width-s(220),top+s(640),s(220),s(44))
    if menu.screen=='modes':
        label('01 / Choose your mode',left,top,color=TEAL,font=d.title_font)
        card_width=(width-s(32))//3
        for i,mode in enumerate(TITLES):
            box=pg.Rect(left+i*(card_width+s(16)),top+s(100),card_width,s(380));menu.mode_buttons[mode]=box
            enabled=mode in menu.visible_modes() and not menu.mode_problem(mode)
            pg.draw.rect(d.screen,PANEL if enabled else (19,27,38),box,border_radius=s(12))
            if mode==menu.mode:pg.draw.rect(d.screen,TEAL,box,2,border_radius=s(12))
            mode_icon(d,mode,pg.Rect(box.x+s(32),box.y+s(28),box.width-s(64),s(155)))
            label(TAGS[mode],box.x+s(18),box.y+s(200),box.width-s(36),TEAL if enabled else MUTED,d.small_font)
            y=label(TITLES[mode],box.x+s(18),box.y+s(230),box.width-s(36),INK if enabled else MUTED)
            label(DESCRIPTIONS[mode],box.x+s(18),y+s(12),box.width-s(36),MUTED,d.small_font)
        label('Choose a mode, then continue to its settings.',left,top+s(515),color=MUTED)
        button('Continue',menu.start,True)
        label(menu.error or 'Left / Right: choose mode | Enter: continue | Esc: main menu',left,top+s(594),color=(255,160,140) if menu.error else MUTED,font=d.small_font)
        pg.display.flip();return
    wall=menu.mode=='wall_break'
    if menu.active not in dict(menu.visible_fields()):menu.active='name'
    label('02 / Set up run',left,top,color=TEAL)
    label(TITLES.get(menu.mode,'Set up run'),left,top+s(38),font=d.title_font)
    note=('More controlled measurement with hidden target locations.' if menu.mode=='adaptive' else
          'Visible tiles and feedback guide attention. Use Visual Area Benchmark for more controlled measurement.' if wall else DESCRIPTIONS['whole_screen'])
    label(note,left,top+s(84),color=MUTED,font=d.small_font)
    form_width=(width-s(40))//2
    def field(key,title,y,field_width=None):
        label(title,left,y,form_width,MUTED,d.small_font)
        box=pg.Rect(left,y+s(25),field_width or form_width,s(42));menu.boxes[key]=box
        pg.draw.rect(d.screen,PANEL,box,border_radius=s(6))
        if menu.active==key:pg.draw.rect(d.screen,(90,185,215),box,2,border_radius=s(6))
        value=menu.values[key]
        if d.ui_font.size(value)[0]>box.width-s(24):
            while value and d.ui_font.size(value+'...')[0]>box.width-s(24):value=value[:-1]
            value+='...'
        label(value,box.x+s(12),box.y+s(10),box.width-s(24))
    field('name','Player',top+s(145))
    field('exposure','Exposure (ms)',top+s(225),form_width-s(130))
    menu.toggle=pg.Rect(left+form_width-s(120),top+s(250),s(120),s(42))
    button('Fixed >' if menu.skip_practice else 'Calibrate',menu.toggle)
    if wall:
        label('Difficulty',left,top+s(305),form_width,MUTED,d.small_font)
        box=pg.Rect(left,top+s(330),form_width,s(42));menu.controls['wall_difficulty']=box
        button(menu.wall_difficulty.title()+'   >',box)
        label(rule_summary(menu.wall_difficulty),left,top+s(378),width,MUTED,d.small_font)
    else:field('questions','Measured questions',top+s(305))
    preview=pg.Rect(left+form_width+s(40),top+s(145),form_width,s(227))
    pg.draw.rect(d.screen,PANEL,preview,border_radius=s(10))
    label('LAYOUT PREVIEW',preview.x+s(16),preview.y+s(12),form_width-s(32),MUTED,d.small_font)
    mode_preview(d,menu.mode,pg.Rect(preview.x+s(16),preview.y+s(45),preview.width-s(32),s(145)))
    label('Illustration',preview.x+s(16),preview.bottom-s(26),form_width-s(32),MUTED,d.small_font)
    menu.advanced_toggle=pg.Rect(left,top+s(400),width,s(42))
    custom=any(menu.advanced[k]!=v for k,v in DEFAULTS.items()) or menu.preference!='balanced' or menu.pace!='balanced' or menu.values['spacing']!='32'
    button(('v  ' if menu.advanced_open else '>  ')+'Advanced settings',menu.advanced_toggle)
    label('Custom settings active' if custom else 'Defaults',left+width-s(240),top+s(413),s(225),MUTED,d.small_font)
    if menu.advanced_open:
        field('spacing','Wall box size (px)' if wall else 'Neighbor spacing (px)',top+s(460))
        if wall:
            try:
                from stimulus_preview import draw_square_preview
                draw_square_preview(d,pg.Rect(preview.x,top+s(455),form_width,s(110)),menu.advanced,int(menu.values['spacing']))
            except ValueError:pass
        else:
            for j,(key,value) in enumerate((('preference','Coverage: '+PREFERENCE_LABELS[menu.preference]),('pace','Expansion: '+PACE_LABELS[menu.pace]))):
                if key=='pace' and menu.mode!='adaptive':continue
                box=pg.Rect(preview.x,top+s(460+j*48),form_width,s(40));menu.controls[key]=box;button(value+' >',box)
        menu.advanced_button=pg.Rect(left,top+s(542),s(210),s(40));button('Customize...',menu.advanced_button)
        menu.load_point=pg.Rect(left+s(225),top+s(542),s(210),s(40));button('Load starting point',menu.load_point)
        menu.reset_exposure=pg.Rect(preview.x,top+s(565),form_width,s(32))
        button('Reset exposure to default',menu.reset_exposure)
        suggestion=menu.size_suggestion()
        if suggestion and not menu.error:
            for i,(key,title) in enumerate((('apply',f"Use {suggestion['font_size']} px text"),('keep',f"Keep {menu.advanced['font_size']} px text"))):
                box=pg.Rect(left+i*s(225),top+s(591),s(210),s(32));menu.suggestion_boxes[key]=box
                button(title,box)
    if menu.error:label(menu.error,left,top+s(604),width,(255,160,140),d.small_font)
    button('Start run',menu.start,True)
    label('Tab: fields | Ctrl+P: exposure | Ctrl+G: advanced | Enter: start | Esc: modes',left,top+s(692),width,MUTED,d.small_font)
    pg.display.flip()
