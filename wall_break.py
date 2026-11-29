"""Visible-board game rules, independent from the exploratory test sampler."""
import random
import math
from game_core import layout, measured_trials, adaptive_targets
from advanced_settings import rgb


DIFFICULTIES = {
    'easy': dict(hits_to_break=1,revival_misses=5),
    'medium': dict(hits_to_break=2,revival_misses=3),
    'hard': dict(hits_to_break=5,revival_misses=1),
}


def rules(session):
    return session.get('wall_rules',DIFFICULTIES[session.get('wall_difficulty','easy')])


def rule_summary(difficulty):
    rule=DIFFICULTIES[difficulty]
    return f'{rule["hits_to_break"]} correct to break; {rule["revival_misses"]} wrong to revive neighbors.'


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


def board_details(session,include_waits=False,include_damage=False):
    columns,rows=layout(session);middle=rows//2*columns+columns//2
    cleared={middle};stack=[];mistakes={};attempts=0
    undo_enabled=session.get('wall_break_version',2)>=2
    revival_enabled=session.get('wall_break_version',2)>=3
    available=neighboring_cells(middle,columns,rows)
    waits={};tried=set()
    damage={};rule=rules(session)
    for index,record in enumerate(measured_trials(session)):
        if include_waits:
            before=cleared.copy()
            if record['kind']=='peripheral':
                for candidate in available-tried:
                    waits[candidate]=waits.get(candidate,0)+1
                tried.add(record['cell'])
                waits.pop(record['cell'],None)
        if record['kind']=='center':
            if undo_enabled and index>=session.get('wall_undo_after_answers',0) and not record['correct'] and stack:
                restored=stack.pop()
                cleared.discard(restored);damage.pop(restored,None)
        else:
            attempts+=1;cell=record['cell']
            if record['correct']:
                if cell not in cleared:
                    damage[cell]=damage.get(cell,0)+1
                    if damage[cell]>=rule['hits_to_break']:
                        cleared.add(cell);stack.append(cell)
            else:
                mistakes[cell]=mistakes.get(cell,0)+1
                if (revival_enabled and
                    index>=session.get('wall_revival_after_answers',0) and
                    mistakes[cell]%rule['revival_misses']==0):
                    revived=neighboring_cells(cell,columns,rows)&cleared-{middle}
                    cleared-=revived
                    for restored in revived:damage.pop(restored,None)
                    stack[:]=[cleared_cell for cleared_cell in stack
                              if cleared_cell in cleared]
        if include_waits and cleared!=before:
            available=set().union(*(neighboring_cells(c,columns,rows) for c in cleared))-cleared
    frontier=set()
    for cell in cleared:
        r,c=divmod(cell,columns)
        frontier.update(nr*columns+nc for nr in range(max(0,r-1),min(rows,r+2))
                        for nc in range(max(0,c-1),min(columns,c+2)))
    result=cleared,frontier-cleared,attempts,stack,mistakes
    if include_waits:result=(*result,waits)
    if include_damage:result=(*result,damage)
    return result


def board_state(session):
    return board_details(session)[:3]


def annotate_result(session,row):
    if row['kind']=='peripheral' and row['correct']:
        cleared,_,_,_,_,damage=board_details(session,include_damage=True)
        row['wall_broke']=row['cell'] not in cleared and damage.get(row['cell'],0)+1>=rules(session)['hits_to_break']
    if row['kind']=='center' and not row['correct'] and session.get('wall_break_version',2)>=2:
        stack=board_details(session)[3]
        if stack:row['wall_undo_cell']=stack[-1]
    elif (row['kind']=='peripheral' and not row['correct'] and
          session.get('wall_break_version',2)>=3):
        cleared,_,_,_,mistakes=board_details(session)
        if ((mistakes.get(row['cell'],0)+1)%rules(session)['revival_misses']==0 and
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
    cleared,frontier,count,_,_,waits=board_details(session,include_waits=True)
    if not frontier:return []
    rng=random.Random(f'{session["seed"]}:wall_break:{count}')
    history=[r['cell'] for r in measured_trials(session) if r['kind']=='peripheral']
    previous=history[-2:]
    candidates=frontier-set(previous) or frontier
    candidates=sorted(candidates)
    columns,rows=layout(session)
    distances=[math.hypot(c//columns-rows//2,c%columns-columns//2) for c in candidates]
    nearest,farthest=min(distances),max(distances)
    # A mild 1.0–1.5 weighting keeps every available direction in play.
    weights=[1+.5*(farthest-d)/(farthest-nearest) if farthest>nearest else 1 for d in distances]
    # Gently favor the less-used side of the last 40 peripheral trials.
    # The center column is neutral; no side or available square is excluded.
    def side(cell):
        column=cell%columns
        return (column>columns//2)-(column<columns//2)
    imbalance=sum(side(cell) for cell in history[-40:])
    boost=1+.5*min(abs(imbalance)/20,1)
    # Waiting counts only opportunities while a square was available, including
    # earlier sessions. Near-center untouched squares get strong, growing priority.
    tried=set(history)
    weights=[weight*((4*(1+waits.get(cell,0)/12)**2) if distance<=4
                     else (1.25+.35/distance)*(1+waits.get(cell,0)/40))
             if cell not in tried else weight
             for cell,distance,weight in zip(candidates,distances,weights)]
    # Once nearby squares have waited 60 opportunities, randomly serve that
    # overdue group first. This prevents an unlucky square waiting indefinitely.
    overdue=[i for i,(cell,distance) in enumerate(zip(candidates,distances))
             if distance<=4 and cell not in tried and waits.get(cell,0)>=60]
    if overdue:
        candidates=[candidates[i] for i in overdue]
        weights=[weights[i] for i in overdue]
    # Choose the lateral side independently of how many squares it has left.
    # Center-column targets retain their share of the weighted candidate pool.
    groups={direction:[i for i,cell in enumerate(candidates) if side(cell)==direction]
            for direction in (-1,0,1)}
    lateral=[direction for direction in (-1,1) if groups[direction]]
    if lateral:
        directions=list(lateral)
        side_weights=[boost if direction*imbalance<0 else 1 for direction in lateral]
        if groups[0]:
            axis_weight=sum(weights[i] for i in groups[0])
            lateral_weight=sum(weights[i] for direction in lateral for i in groups[direction])
            directions.append(0)
            side_weights.append(sum(side_weights)*axis_weight/lateral_weight)
        direction=rng.choices(directions,weights=side_weights,k=1)[0]
    else:
        direction=0
    indices=groups[direction]
    chosen=rng.choices([candidates[i] for i in indices],
                       weights=[weights[i] for i in indices],k=1)[0]
    return adaptive_targets(session,chosen,'wall_break',rng,count)


def draw_cracks(pg,surface,box,hits,color=(205,226,230)):
    # Fixed geometry avoids visual flicker and random-number consumption.
    paths=[[(.15,.08),(.38,.30),(.30,.48),(.53,.62)],
           [(.53,.62),(.70,.48),(.86,.55),(.96,.40)],
           [(.30,.48),(.14,.62),(.22,.82),(.08,.94)],
           [(.53,.62),(.61,.78),(.51,.91),(.62,.98)]]
    for path in paths[:hits]:
        points=[(round(box.x+x*box.width),round(box.y+y*box.height)) for x,y in path]
        pg.draw.lines(surface,(9,14,20),False,points,4)
        pg.draw.lines(surface,color,False,points,2)


def draw_board(display,session):
    pg=display.pg;columns,rows=layout(session);step=session['spacing']
    crack_color=rgb(display.advanced['wall_crack_hex'])
    cleared,frontier,attempts,_,mistakes,damage=board_details(session,include_damage=True)
    for cell in range(columns*rows):
        if cell in cleared:continue
        r,c=divmod(cell,columns)
        box=pg.Rect(round(session['grid_left']+c*step+2),round(session['grid_top']+r*step+2),step-4,step-4)
        fill,border=square_colors(mistakes.get(cell,0),cell in frontier)
        pg.draw.rect(display.screen,fill,box,border_radius=3)
        pg.draw.rect(display.screen,border,box,1,border_radius=3)
        if damage.get(cell,0):draw_cracks(pg,display.screen,box,damage[cell],crack_color)
    total=columns*rows-1;score=len(cleared)-1
    label=f'WALL BREAK / {session.get("wall_difficulty","easy").upper()}   {score}/{total} cleared ({score/total:.0%})   {attempts} attempts   P: pause'
    surface=display.ui_font.render(label,True,(210,226,235))
    display.screen.blit(surface,surface.get_rect(midtop=(display.width//2,8)))
