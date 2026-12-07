"""Peripheral starting-difficulty calibration, excluded from measured results.

Heuristic thresholds, not a validated visual threshold measurement.
"""
from game_core import session_problem, stimulus_sizes
import math
import random
from game_core import layout, session_question, save_session
from timing import calibration_durations, exposure_plan
from advanced_settings import DEFAULT_KEY_BINDINGS, key_label

DURATIONS = [150, 250, 350, 500, 750, 1000]
MAX_REJECTED_PAIRS = 8


def timing_interrupted(session):
    return (session.get('exposure_ms') is None and
            session.get('calibration',{}).get('failure_reason')=='unstable_trial_timing')


def recover_timing_interruption(session):
    """Allow pre-retry-version timing failures to continue without erasing answers."""
    if not timing_interrupted(session):return
    state=session['calibration']
    if state['stage']=='failed':
        blocks=state.get('blocks',[])
        previous=blocks[-1] if blocks else None
        confirming=previous and (previous['stage']=='confirm' or not previous['passed'] or
                                  previous['exposure_ms']==state['duration'])
        state['stage']='confirm' if confirming else 'search'
        state['recovered_timing_failure']=True
    state.pop('failure_reason',None)
    session['status']='practice'


def block_progress(session,block_id):
    """Accept whole center/peripheral pairs; retain rejected attempts for audit.

    Replacing a pair preserves fixation alternation even when the peripheral
    presentation was faulty. A lone saved center is completed after resume.
    """
    attempts=[r for r in session['trials'] if r.get('calibration_block')==block_id]
    accepted=[];rejected=0
    for i in range(0,len(attempts)-1,2):
        pair=attempts[i:i+2]
        bad=session.get('display_settings',{}).get('sync_verified') and any(r.get('timing_reliable') is False for r in pair)
        for row in pair:
            row.setdefault('calibration_slot',i//2)
            row['calibration_accepted']=not bad
            if bad:row['calibration_exclusion']='timing_fault_in_pair'
        if bad:rejected+=1
        else:accepted.extend(pair)
    pending=attempts[-1:] if len(attempts)%2 else []
    if pending:pending[0].setdefault('calibration_slot',len(attempts)//2)
    return accepted,pending,rejected


def passed(rows):
    center = [r for r in rows if r['kind'] == 'center']
    peripheral = [r for r in rows if r['kind'] == 'peripheral']
    return (bool(center) and bool(peripheral)
            and sum(r['correct'] for r in center) >= math.ceil(.875*len(center))
            and sum(r['correct'] for r in peripheral) >= math.ceil(.75*len(peripheral)))


def refine_duration(state, timing):
    lower,upper=state.get('failed_lower'),state.get('last_pass')
    if lower is None or upper is None:return None
    resolution=(max(5,timing.get('frame_ms') or 0) if state.get('fine_tuning')
                else max(25,2*(timing.get('frame_ms') or 0)))
    if upper-lower<=resolution+1e-6:return None
    candidate=exposure_plan((lower+upper)/2,timing)['planned_exposure_ms']
    if not lower<candidate<upper:return None
    state['durations']=sorted(set(state['durations']+[candidate]))
    return candidate


def calibrate(display, session, path):
    recover_timing_interruption(session)
    state = session.setdefault('calibration', dict(stage='search', duration=500,
                               last_pass=None, blocks=[]))
    if 'durations' not in state:
        advanced=session.get('advanced',{})
        state['durations']=(calibration_durations(session.get('display_settings',{}),
                            advanced.get('calibration_min_ms',150),advanced.get('minimum_frames',2))
                            if session.get('calibration_version',2)>=3 else DURATIONS.copy())
        if not state['blocks']:
            state['duration']=min(state['durations'],key=lambda value:abs(value-500))
    if 'radius_px' not in state:
        sizes = stimulus_sizes(display.font,session.get('advanced',{}))
        state['radius_px'] = min(session.get('advanced',{}).get('calibration_radius_px',96), display.width//2-max(w for w,h in sizes)//2-8,
                                 display.height//2-max(h for w,h in sizes)//2-8)
        if state['radius_px'] < 16:
            raise ValueError('Screen is too small for peripheral calibration.')
    save_session(path, session)
    while state['stage'] not in ('done', 'failed', 'offer_fine'):
        durations=state['durations']
        stage, duration = state['stage'], state['duration']
        block_id = len(state['blocks'])
        count = 32 if stage == 'confirm' else 16
        rows,pending,rejected = block_progress(session,block_id)
        initial_rejected=rejected
        save_session(path,session)
        display.message([f'Peripheral calibration: {duration:.2f} ms ({stage})',
                         f'Questions alternate center and {state["radius_px"]} pixels away in eight directions.',
                         'Keep looking at the center. Do not follow the flashes with your eyes.',
                         'Answer with 1-9; Space means you could not tell.',
                         f"Esc saves calibration and returns to the main menu. {key_label(getattr(display,'key_bindings',DEFAULT_KEY_BINDINGS),'pause')} opens the pause menu.",
                         f'{count-len(rows)-len(pending)} questions remaining in this block. Press Space to begin.'])
        directions = list(range(8))
        random.Random(f'{session["seed"]}:calibration:{block_id}').shuffle(directions)
        while len(rows) < count:
            used_slots={r['calibration_slot'] for r in rows}
            slot=pending[0].get('calibration_slot',len(rows)//2) if pending else next(i for i in range(count//2) if i not in used_slots)
            index=slot*2+len(pending)
            practice_index = sum(t['phase']=='practice' for t in session['trials'])
            a,b = session_question(session, random.Random(), practice_index, 'practice')
            kind = 'center' if index%2 == 0 else 'peripheral'
            angle = directions[(index//2)%8]*math.pi/4
            radius = state['radius_px'] if kind=='peripheral' else 0
            columns, height = layout(session)
            target = dict(kind=kind, cell=height//2*columns+columns//2,
                          x=display.width//2+round(radius*math.cos(angle)),
                          y=display.height//2+round(radius*math.sin(angle)),
                          a=a,b=b,zero_symbol=session.get('zero_symbol','Z'))
            target.update(session_problem(session,random.Random(),practice_index,'practice'))
            row = display.trial(target,duration,session['timeout_ms'],'practice',len(session['trials'])+1)
            row['calibration_block'] = block_id
            row['calibration_slot'] = slot
            session['trials'].append(row)
            rows,pending,rejected=block_progress(session,block_id)
            save_session(path,session)
            if rejected-initial_rejected>=MAX_REJECTED_PAIRS:
                state['timing_pause_count']=state.get('timing_pause_count',0)+1
                session['status']='paused'
                save_session(path,session)
                display.message(['Calibration saved: repeated display timing interruptions.',
                                 f'{len(rows)} clean answers retained in this block; faulty pairs were excluded.',
                                 'Close heavy background tasks, then use Previous runs > Continue.',
                                 'Exposure has not been selected. Press Space to exit.'])
                return False
        success = passed(rows)
        state['blocks'].append(dict(stage=stage,exposure_ms=duration,count=count,passed=success,
            rejected_pairs=rejected,
            center_correct=sum(r['correct'] for r in rows if r['kind']=='center'),
            peripheral_correct=sum(r['correct'] for r in rows if r['kind']=='peripheral')))
        position = durations.index(duration)
        if stage=='confirm':
            if success:
                state['last_pass']=duration
                if session.get('calibration_version',2)>=5 and not state.get('fine_tuning'):
                    state['stage']='offer_fine'
                else:
                    state['stage']='done';session['exposure_ms']=duration
            elif position<len(durations)-1:
                if session.get('calibration_version',2)>=5:state['failed_lower']=duration
                state['duration']=durations[position+1]
            else:state['stage']='failed'
        elif session.get('calibration_version',2)>=4:
            if success:state['last_pass']=duration
            else:state['failed_lower']=duration
            candidate=refine_duration(state,session.get('display_settings',{}))
            if candidate is not None:state['duration']=candidate
            elif state.get('failed_lower') is not None and state['last_pass'] is not None:
                state['stage']='confirm';state['duration']=state['last_pass']
            elif success:
                if position==0:state['stage']='confirm'
                else:state['duration']=durations[position-1]
            elif position<len(durations)-1:state['duration']=durations[position+1]
            else:state['stage']='failed'
        elif success:
            if state.get('lengthening') or position==0:
                state['stage']='confirm'
            else:
                state['last_pass']=duration
                state['duration']=durations[position-1]
        elif state['last_pass'] is not None:
            state['stage']='confirm';state['duration']=state['last_pass']
        elif position<len(durations)-1:
            state['lengthening']=True;state['duration']=durations[position+1]
        else:state['stage']='failed'
        save_session(path,session)
    if state['stage']=='failed':
        session['status']='practice_incomplete'
        save_session(path,session)
        display.message(['Calibration stopped because presentation timing became unstable.' if state.get('failure_reason') else
                         'Peripheral calibration did not reach the required accuracy at the longest duration.',
                         'No measured test has started. Calibration answers have been saved.',
                         'You can start a new run with a manually chosen exposure. Space to exit.'])
        return False
    if state['stage']=='offer_fine':
        timing=session.get('display_settings',{})
        fine_state={**state,'fine_tuning':True}
        candidate=refine_duration(fine_state,timing) if timing.get('sync_verified') else None
        choose=getattr(display,'choose_fine_calibration',None)
        refine=choose(state['duration'],candidate,timing) if choose else False
        if refine and candidate is not None:
            state.update(fine_tuning=True,stage='search',duration=candidate,durations=fine_state['durations'])
            save_session(path,session)
            return calibrate(display,session,path)
        state['stage']='done';state['fine_tuning_declined']=True
        session['exposure_ms']=state['duration']
        save_session(path,session)
    from player_settings import remember_calibrated_exposure
    remembered=remember_calibrated_exposure(display,session,path)
    display.message([f'Calibration confirmed: {session["exposure_ms"]:.2f} ms.',
                     'This duration will stay fixed throughout your test.',
                     ('Saved as the fixed-exposure default for this monitor.' if remembered else
                      'Monitor could not be identified; this exposure cannot be saved as a default.'),
                     'Calibration answers are excluded from the heatmap. Press Space to continue.'])
    return True
