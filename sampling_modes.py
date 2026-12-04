"""Budget-aware screen coverage plans and user-facing sampling presets."""
import math
import random
from game_core import answer_first_question

PREFERENCES={'coverage':3,'balanced':5,'repeats':10}
PREFERENCE_LABELS={'coverage':'Wider coverage','balanced':'Balanced','repeats':'More repeats'}
PACE_LABELS={'slow':'Slow','balanced':'Balanced','fast':'Fast'}


def whole_screen_plan(width,height,text_width,text_height,questions,preference='balanced'):
    if questions<16 or questions%2:
        raise ValueError('Whole screen needs an even budget of at least 16 questions.')
    if preference not in PREFERENCES:
        raise ValueError('Unknown sampling preference')
    peripheral=questions//2
    target=max(8,peripheral/PREFERENCES[preference])
    max_cols=min(99,int(width//(text_width+16)))
    max_rows=min(99,int(height//(text_height+16)))
    candidates=[]
    for rows in range(3,max_rows+1,2):
        for columns in range(3,max_cols+1,2):
            count=rows*columns-1
            if count>peripheral:continue
            cost=abs(math.log(count/target))+.4*abs(math.log((columns/rows)/(width/height)))
            candidates.append((cost,count,columns,rows))
    if not candidates:
        raise ValueError('Screen is too small to fit the whole-screen plan.')
    _,count,columns,rows=min(candidates)
    return dict(columns=columns,rows=rows,planned_locations=count,
                minimum_repeats=peripheral//count,maximum_repeats=math.ceil(peripheral/count),
                margin_x=math.ceil(text_width/2+8),margin_y=math.ceil(text_height/2+8))


def whole_screen_schedule(width,height,plan,questions,seed,start_pair=0):
    columns,rows=plan['columns'],plan['rows']
    middle=rows//2*columns+columns//2
    cells=[c for c in range(rows*columns) if c!=middle]
    schedule=[]
    cycle_number=None
    for index in range(start_pair,start_pair+questions//2):
        cycle,offset=divmod(index,len(cells))
        if cycle!=cycle_number:
            ordered=cells.copy()
            random.Random(f'{seed}:whole_screen:{cycle}').shuffle(ordered)
            cycle_number=cycle
        for kind,cell in (('center',middle),('peripheral',ordered[offset])):
            row,col=divmod(cell,columns)
            x=round(plan['margin_x']+col*(width-2*plan['margin_x'])/(columns-1))
            y=round(plan['margin_y']+row*(height-2*plan['margin_y'])/(rows-1))
            if kind=='center':x,y=width//2,height//2
            a,b=answer_first_question(seed,index,kind)
            schedule.append(dict(kind=kind,cell=cell,x=x,y=y,a=a,b=b,zero_symbol='Z',
                                 sampling='baseline' if kind=='center' else 'whole_screen'))
    return schedule


def expansion_policy(pace='balanced',preference='balanced'):
    """Integer weights per 20 peripheral questions; gap safeguard remains active."""
    weights={'slow':[4,9,6,1],'balanced':[8,7,4,1],'fast':[12,3,4,1]}[pace].copy()
    if preference=='coverage':
        weights[1]+=2;weights[2]-=2
    elif preference=='repeats':
        weights[0]-=2;weights[2]+=2
    return dict(weights=weights,gap_target={'coverage':1,'balanced':3,'repeats':5}[preference],
                success_threshold={'slow':3,'balanced':2,'fast':2}[pace],
                gap_tolerance={'slow':.15,'balanced':.25,'fast':.4}[pace])


def plan_summary(mode,width,height,text_size,questions,preference,pace):
    if mode=='wall_break':
        return ('No question limit: clear the whole board, with pause/save/continue anytime.',
                'Difficulty sets hits and revival penalties; exposure stays separate. No probes.')
    if mode=='refine':
        return (f'Up to {questions} additional questions; {questions//2} peripheral trials.',
                'Select a saved run next. Its exposure and coordinates are preserved.')
    if mode=='whole_screen':
        plan=whole_screen_plan(width,height,*text_size,questions,preference)
        lo,hi=plan['minimum_repeats'],plan['maximum_repeats']
        repeat_text=str(lo) if lo==hi else f'{lo}-{hi}'
        return (f'{questions} questions: {questions//2} peripheral trials at {plan["planned_locations"]} locations.',
                f'{repeat_text} answers per location; all regions sampled, including corners.')
    policy=expansion_policy(pace,preference)
    return (f'{questions} questions: up to {questions//2} peripheral trials. Location count is adaptive.',
            f'{PACE_LABELS[pace]} expansion: opens after {policy["success_threshold"]} successes; '
            f'gaps filled to {policy["gap_target"]} answers ({PREFERENCE_LABELS[preference]}).')
