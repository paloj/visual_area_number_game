"""Scrollable information cards; no effect on timed stimulus rendering."""
from menu_theme import BG, PANEL, INK, MUTED, TEAL


def draw_information(d, lines, offset=0):
    s=d.px;pg=d.pg
    d.screen.fill(BG)
    width=min(s(900),d.width-s(40));left=(d.width-width)//2
    top=max(s(20),(d.height-s(600))//2)
    body=pg.Rect(left,top+s(70),width,min(s(440),d.height-top-s(170)))
    pg.draw.rect(d.screen,PANEL,body,border_radius=s(7))
    rows=[]
    for paragraph in lines:
        line=''
        for word in str(paragraph).split():
            candidate=(line+' '+word).strip()
            if line and d.ui_font.size(candidate)[0]>width-s(40):
                rows.append(line);line=word
            else:line=candidate
        rows.append(line)
    title=rows.pop(0) if rows else 'Information'
    d.screen.blit(d.ui_font.render(title,True,TEAL),(left,top+s(20)))
    step=max(d.ui_font.get_linesize(),s(28))
    maximum=max(0,len(rows)*step-body.height+s(32))
    offset=max(0,min(offset,maximum))
    old=d.screen.get_clip();d.screen.set_clip(body.inflate(-s(24),-s(16)))
    for i,line in enumerate(rows):
        d.screen.blit(d.ui_font.render(line,True,INK),(left+s(20),body.y+s(16)+i*step-offset))
    d.screen.set_clip(old)
    hint='Space / Enter: continue' + (' | Up/Down or mouse wheel: scroll' if maximum else '')
    d.screen.blit(d.small_font.render(hint,True,MUTED),(left,body.bottom+s(18)))
    return offset
