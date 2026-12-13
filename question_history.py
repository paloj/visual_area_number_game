"""Read-only question history for the paused run."""
from game_core import question_text, question_answer
from menu_theme import INK, MUTED, TEAL, card


def history_rows(trials):
    rows=[]
    for number,t in reversed(list(enumerate(trials,1))):
        try:question=question_text(t);answer=question_answer(t)
        except (KeyError,ValueError,TypeError,ZeroDivisionError):question='Unavailable';answer='?'
        response=t.get('response')
        rows.append((number,question,answer,'No answer' if response is None else str(response),
                     'Correct' if t.get('correct') else 'Wrong',
                     {'center':'Center','peripheral':'Off-center'}.get(t.get('kind'),'?'),t.get('phase','?')))
    return rows


def draw_history(menu,left,top):
    d=menu.display;s=d.px
    rows=history_rows(menu.history_trials);offset=getattr(menu,'history_offset',0)
    def label(value,x,y,color=INK):d.screen.blit(d.small_font.render(str(value),True,color),(x,y))
    label('Newest first | Up/Down, Page Up/Down or mouse wheel: browse',left,top+s(140),MUTED)
    columns=[0,65,215,340,465,580,710]
    for x,title in zip(columns,['#','Question','Correct answer','Your answer','Result','Location','Phase']):label(title,left+s(x+10),top+s(175),MUTED)
    for i,row in enumerate(rows[offset:offset+8]):
        y=top+s(205+i*34);box=d.pg.Rect(left,y,s(900),s(30));card(d,box)
        for x,value in zip(columns,row):label(value,left+s(x+10),y+s(6),TEAL if row[4]=='Correct' else (255,170,150))
    label(f'{offset+1 if rows else 0}-{min(offset+8,len(rows))} of {len(rows)} recorded questions',left,top+s(485),MUTED)
