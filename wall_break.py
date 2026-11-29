"""Visible-board game rules, independent from the exploratory test sampler."""
import random
import math
from game_core import layout, measured_trials, adaptive_targets


REVIVE_AFTER_MISSES = 5


def board_layout(width,height,text_width,text_height,requested_spacing):
    spacing=max(requested_spacing,text_width+16,text_height+16,48)
    columns=int(width//spacing);rows=int((height-80)//spacing)
    columns-=1-columns%2;rows-=1-rows%2
    if min(columns,rows)<3:raise ValueError('Screen is too small for the Wall Break board.')
    return dict(columns=columns,rows=rows,spacing=spacing,
                grid_left=width/2-columns*spacing/2,grid_top=height/2-rows*spacing/2)


def neighboring_cells(cell,columns,rows):
    row,column=divmod(cell,columns)
    return {new_row*columns+new_column
            for new_row in range(max(0,row-1),min(rows,row+2))
            for new_column in range(max(0,column-1),min(columns,column+2))
            if new_row!=row or new_column!=column}


def board_details(session):
    columns,rows=layout(session);middle=rows//2*columns+columns//2
    cleared={middle};stack=[];mistakes={};attempts=0
    undo_enabled=session.get('wall_break_version',2)>=2
    revival_enabled=session.get('wall_break_version',2)>=3
    for index,record in enumerate(measured_trials(session)):
        if record['kind']=='center':
            if undo_enabled and index>=session.get('wall_undo_after_answers',0) and not record['correct'] and stack:
                cleared.discard(stack.pop())
        else:
            attempts+=1;cell=record['cell']
            if record['correct']:
                if cell not in cleared:cleared.add(cell);stack.append(cell)
            else:
                mistakes[cell]=mistakes.get(cell,0)+1
                if (revival_enabled and
                    index>=session.get('wall_revival_after_answers',0) and
                    mistakes[cell]%REVIVE_AFTER_MISSES==0):
                    revived=neighboring_cells(cell,columns,rows)&cleared-{middle}
                    cleared-=revived
                    stack[:]=[cleared_cell for cleared_cell in stack
                              if cleared_cell in cleared]
    frontier=set()
    for cell in cleared:
        r,c=divmod(cell,columns)
        frontier.update(nr*columns+nc for nr in range(max(0,r-1),min(rows,r+2))
                        for nc in range(max(0,c-1),min(columns,c+2)))
    return cleared,frontier-cleared,attempts,stack,mistakes


def board_state(session):
    return board_details(session)[:3]


def annotate_result(session,row):
    if row['kind']=='center' and not row['correct'] and session.get('wall_break_version',2)>=2:
        stack=board_details(session)[3]
        if stack:row['wall_undo_cell']=stack[-1]
    elif (row['kind']=='peripheral' and not row['correct'] and
          session.get('wall_break_version',2)>=3):
        cleared,_,_,_,mistakes=board_details(session)
        if ((mistakes.get(row['cell'],0)+1)%REVIVE_AFTER_MISSES==0 and
            len(measured_trials(session))>=session.get('wall_revival_after_answers',0)):
            columns,rows=layout(session);middle=rows//2*columns+columns//2
            row['wall_revive_cells']=sorted(
                neighboring_cells(row['cell'],columns,rows)&cleared-{middle})


def repair_pending_target(session):
    """A penalty may close access to the already scheduled peripheral cell."""
    index=len(measured_trials(session))
    if index>=len(session['schedule']):return
    target=session['schedule'][index]
    if target['kind']!='peripheral' or target['cell'] in board_state(session)[1]:return
    replacement=next_pair(session)
    if replacement:
        updated=dict(target,**{k:replacement[1][k] for k in ('cell','x','y')})
        updated['wall_retargeted_from']=target['cell']
        session['schedule'][index]=updated


def square_colors(mistakes,available):
    base=(24,37,49) if available else (20,27,36)
    border=(71,132,147) if available else (49,60,73)
    strength=mistakes/(mistakes+3) if mistakes else 0
    def blend(a,b):return tuple(round(x+(y-x)*strength) for x,y in zip(a,b))
    return blend(base,(180,35,42)),blend(border,(255,70,75))


def next_pair(session):
    cleared,frontier,count=board_state(session)
    if not frontier:return []
    rng=random.Random(f'{session["seed"]}:wall_break:{count}')
    previous=[r['cell'] for r in measured_trials(session) if r['kind']=='peripheral'][-2:]
    candidates=frontier-set(previous) or frontier
    candidates=sorted(candidates)
    columns,rows=layout(session)
    distances=[math.hypot(c//columns-rows//2,c%columns-columns//2) for c in candidates]
    nearest,farthest=min(distances),max(distances)
    # A mild 1.0–1.5 weighting keeps every available direction in play.
    weights=[1+.5*(farthest-d)/(farthest-nearest) if farthest>nearest else 1 for d in distances]
    chosen=rng.choices(candidates,weights=weights,k=1)[0]
    return adaptive_targets(session,chosen,'wall_break',rng,count)


def draw_board(display,session):
    pg=display.pg;columns,rows=layout(session);step=session['spacing']
    cleared,frontier,attempts,_,mistakes=board_details(session)
    for cell in range(columns*rows):
        if cell in cleared:continue
        r,c=divmod(cell,columns)
        box=pg.Rect(round(session['grid_left']+c*step+2),round(session['grid_top']+r*step+2),step-4,step-4)
        fill,border=square_colors(mistakes.get(cell,0),cell in frontier)
        pg.draw.rect(display.screen,fill,box,border_radius=3)
        pg.draw.rect(display.screen,border,box,1,border_radius=3)
    total=columns*rows-1;score=len(cleared)-1
    label=f'WALL BREAK   {score}/{total} cleared ({score/total:.0%})   {attempts} attempts   P: pause'
    surface=display.ui_font.render(label,True,(210,226,235))
    display.screen.blit(surface,surface.get_rect(midtop=(display.width//2,8)))
