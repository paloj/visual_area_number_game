"""One-time experience choice; no sessions or test settings are edited here."""
from menu_theme import BG, INK, MUTED, TEAL, card
from interface_settings import EXPERIENCE_PROFILES
from setup_views import mode_icon, text


class ExperienceMenu:
    def __init__(self, display):
        self.display=display
        self.selected='gamer'
        self.result=None
        self.cancelled=False
        self.buttons={}
        self.error=''

    def draw(self):
        d=self.display;pg=d.pg;s=d.px
        d.screen.fill(BG)
        width=min(s(860),d.width-s(40));left=(d.width-width)//2
        top=max(s(20),(d.height-s(620))//2)
        text(d,'How will you use the app?',left,top,width,TEAL,d.title_font)
        text(d,'Choose a starting point. You can change this in Customize.',left,top+s(45),width,MUTED)
        self.buttons={}
        descriptions={
            'gamer':('Wall Break','Game-focused menus and direct access to your unfinished run.'),
            'research':('Visual Area Benchmark','Measurement modes, detailed analysis, and technical settings.'),
        }
        card_width=(width-s(20))//2
        for i,profile in enumerate(EXPERIENCE_PROFILES):
            box=pg.Rect(left+i*(card_width+s(20)),top+s(105),card_width,s(300))
            self.buttons[profile]=box
            card(d,box,selected=profile==self.selected)
            mode_icon(d,'wall_break' if profile=='gamer' else 'adaptive',
                      pg.Rect(box.x+s(20),box.y+s(20),card_width-s(40),s(90)))
            text(d,profile.title(),box.x+s(22),box.y+s(130),card_width-s(44),INK,d.title_font)
            title,description=descriptions[profile]
            text(d,'Starts with '+title,box.x+s(22),box.y+s(175),card_width-s(44),TEAL)
            text(d,description,box.x+s(22),box.y+s(217),card_width-s(44),MUTED)
        text(d,'Changes menus and new-run defaults only. Saved runs keep their settings.',
             left,top+s(430),width,MUTED)
        if self.error:text(d,self.error,left,top+s(470),width,(255,160,140),d.small_font)
        for key,title,x in (('exit','Exit',left),('continue','Use '+self.selected.title(),left+width-s(260))):
            box=pg.Rect(x,top+s(525),s(260),s(44));self.buttons[key]=box
            card(d,box,primary=key=='continue')
            label=d.ui_font.render(title,True,INK);d.screen.blit(label,label.get_rect(center=box.center))
        text(d,'Left/Right: choose | Enter: continue | Esc: exit',left,top+s(590),width,MUTED,d.small_font)
        pg.display.flip()

    def handle(self,event):
        pg=self.display.pg
        if event.type==pg.QUIT:self.cancelled=True
        elif event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            key=next((k for k,b in self.buttons.items() if b.collidepoint(event.pos)),None)
            if key in EXPERIENCE_PROFILES:self.selected=key
            elif key=='continue':self.result=self.selected
            elif key=='exit':self.cancelled=True
        elif event.type==pg.KEYDOWN:
            if event.key==pg.K_ESCAPE:self.cancelled=True
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER,pg.K_SPACE):self.result=self.selected
            elif event.key in (pg.K_LEFT,pg.K_RIGHT,pg.K_UP,pg.K_DOWN,pg.K_TAB):
                self.selected=EXPERIENCE_PROFILES[1-EXPERIENCE_PROFILES.index(self.selected)]
            elif event.key in (pg.K_g,pg.K_r):self.selected='gamer' if event.key==pg.K_g else 'research'

    def show(self):
        while self.result is None and not self.cancelled:
            self.draw()
            for event in self.display.menu_events(self):
                self.handle(event)
                if self.result is not None or self.cancelled:break
            self.display.clock.tick(60)
        return None if self.cancelled else self.result
