"""Sampling, durable session storage, and reports; no display dependency."""
import csv
import html
import json
import math
import os
from pathlib import Path
import random
import statistics
import time

SCHEMA_VERSION = 1
GRID = 9


class QuitGame(Exception):
    pass


class ReturnToMenu(QuitGame):
    pass


class PauseGame(Exception):
    def __init__(self, open_report=False):
        self.open_report = open_report


FIELDS = ["trial", "phase", "kind", "cell", "x", "y", "a", "b", "operation", "sampling", "zero_symbol", "question_text",
          "exposure_ms", "actual_exposure_ms", "rendered_font_size", "response", "outcome",
          "correct", "response_ms", "planned_exposure_ms", "exposure_frames", "software_exposure_ms",
          "timing_mode", "timing_reliable", "timing_flags", "max_present_interval_ms", "onset_interval_ms",
          "display_check_index", "input_poll_bound_ms", "calibration_block", "calibration_slot", "calibration_accepted", "calibration_exclusion",
          "wall_undo_cell", "wall_retargeted_from", "input_source", "controller_name", "controller_bindings"]


def question(rng, allow_zero=False):
    """Balance totals; new sessions require adding two nonzero operands."""
    total = rng.randrange(10) if allow_zero else rng.randrange(2, 10)
    a = rng.randrange(total + 1) if allow_zero else rng.randrange(1, total)
    return a, total - a


def question_text(target):
    zero = target.get('zero_symbol', '0')
    return {'+':'+','-':'−','*':'×','/':'÷'}[target.get('operation','+')].join(zero if value == 0 else str(value) for value in (target['a'],target['b']))


def question_answer(target):
    a,b=target['a'],target['b']
    op=target.get('operation','+')
    return {'+':lambda:a+b,'-':lambda:a-b,'*':lambda:a*b,'/':lambda:a//b}[op]()


def session_problem(session, rng, index, stream):
    operations=session.get('advanced',{}).get('operations','+')
    a,b=session_question(session,rng,index,stream)
    if operations=='+':return dict(a=a,b=b,operation='+')
    # Answer-first blocks preserve 1–9 balance independently for each stream.
    a,b=answer_first_question(session['seed'],index,stream)
    total=a+b
    block,offset=divmod(index,len(operations))
    order=list(operations)
    random.Random(f"{session['seed']}:{stream}:{block}:operations_v1").shuffle(order)
    op=order[offset]
    local=random.Random(f"{session['seed']}:{stream}:{index}:operands_v1")
    if op=='-':
        b=0 if a==0 or b==0 else local.randint(1,9)
        a=total+b
    elif op=='*':
        a=local.choice([n for n in range(1,10) if total%n==0]);b=total//a
    elif op=='/':
        b=local.randint(1,9);a=total*b
    return dict(a=a,b=b,operation=op)


def stimulus_sizes(font, settings):
    operations=settings.get('operations','+')
    candidates=[]
    for op in operations:
        for total in range(1,10):
            for b in range(10):
                if op=='+':a=total-b
                elif op=='-':a=total+b
                elif op=='*':
                    if not b or total%b:continue
                    a=total//b
                else:
                    if not b:continue
                    a=total*b
                if a<0:continue
                candidates.append(font.size(question_text(dict(a=a,b=b,operation=op,zero_symbol='Z'))))
    return candidates


def balanced_question(seed, index, stream):
    """Two single-Z questions per shuffled ten; never Z+Z.

    Separate deterministic streams keep practice, center and peripheral balanced
    independently, including after resume. Nonzero ordered pairs are equiprobable.
    """
    block, offset = divmod(index, 10)
    rng = random.Random(f'{seed}:{stream}:{block}:balanced_z_v1')
    slots = [True]*2 + [False]*8
    rng.shuffle(slots)
    pairs = [(a,b) for a in range(1,9) for b in range(1,10-a)]
    questions = []
    for zero in slots:
        if zero:
            n = rng.randrange(1,10)
            questions.append((0,n) if rng.randrange(2) else (n,0))
        else:
            questions.append(rng.choice(pairs))
    return questions[offset]


def session_question(session, rng, index, stream):
    if session.get('question_pool') == 'answer_balanced_z_v2':
        return answer_first_question(session['seed'],index,stream)
    if session.get('question_pool') == 'balanced_z_v1':
        return balanced_question(session['seed'],index,stream)
    return question(rng,allow_zero=session.get('question_pool','legacy') != 'nonzero')


def answer_first_question(seed, index, stream):
    """Choose balanced totals first, then their operands; exactly 20% single-Z.

    A shuffled 45-question block contains five of each answer 1-9. Its five
    answer-1 slots must use Z; four other randomly selected slots also use Z.
    Streams are independent and reproducible across saves and resumes.
    """
    block,offset=divmod(index,45)
    rng=random.Random(f'{seed}:{stream}:{block}:answer_balanced_z_v2')
    answers=list(range(1,10))*5
    rng.shuffle(answers)
    zero_slots={i for i,total in enumerate(answers) if total==1}
    zero_slots.update(rng.sample([i for i,total in enumerate(answers) if total>1],4))
    questions=[]
    for i,total in enumerate(answers):
        if i in zero_slots:
            a=0 if rng.randrange(2) else total
        else:
            a=rng.randrange(1,total)
        questions.append((a,total-a))
    return questions[offset]


def make_schedule(width, height, text_width, text_height, repeats, seed, grid=GRID,
                  allow_zero=False, zero_symbol='0', question_pool=None):
    """Positions are text centers. Each pass visits every peripheral cell once."""
    if grid < 3 or grid % 2 == 0:
        raise ValueError("Grid size must be an odd number of at least 3")
    if repeats < 1:
        raise ValueError("Answers per region must be positive")
    if width / grid < text_width + 16 or height / grid < text_height + 16:
        raise ValueError("Window is too small for the grid and question font")
    rng = random.Random(seed)
    schedule = []
    for _ in range(repeats):
        cells = [c for c in range(grid * grid) if c != grid * grid // 2]
        rng.shuffle(cells)
        for cell in cells:
            for kind in ("center", "peripheral"):
                target = grid * grid // 2 if kind == "center" else cell
                row, col = divmod(target, grid)
                if kind == "center":
                    x, y = width // 2, height // 2
                else:
                    x = rng.randint(math.ceil(col * width / grid + text_width / 2 + 8),
                                    math.floor((col + 1) * width / grid - text_width / 2 - 8))
                    y = rng.randint(math.ceil(row * height / grid + text_height / 2 + 8),
                                    math.floor((row + 1) * height / grid - text_height / 2 - 8))
                if question_pool == 'answer_balanced_z_v2':
                    a,b = answer_first_question(seed,len(schedule)//2,kind)
                elif question_pool == 'balanced_z_v1':
                    a,b = balanced_question(seed,len(schedule)//2,kind)
                else:
                    a, b = question(rng, allow_zero=allow_zero)
                schedule.append(dict(kind=kind, cell=target, x=x, y=y, a=a, b=b,
                                     zero_symbol=zero_symbol))
    return schedule


def choose_exposure(blocks):
    """Fastest practice block with >=90% correct; None if none passed."""
    passed = [b["exposure_ms"] for b in blocks
              if b["correct"] >= math.ceil(b["count"] * .9)]
    return min(passed) if passed else None


def layout(session):
    """Legacy sessions use a square grid; adaptive sessions use square pixel cells."""
    return session.get("columns", session["grid"]), session.get("rows", session["grid"])


def trial_budget(session):
    if session.get('sampling')=='wall_break':return None
    return session.get("trial_budget", len(session["schedule"]))


def progress_text(session):
    n=len(reported_measured_trials(session));budget=trial_budget(session)
    if budget is not None:
        budget-=len(measured_trials(session))-n
    return f'{n} questions recorded' if budget is None else f'{n} / {budget} measured answers'


def adaptive_layout(width, height, text_width, text_height, spacing):
    if spacing < max(text_width / 2, text_height / 2) + 8:
        raise ValueError("Spacing is too small to separate the question from the center marker")
    columns = int((width-text_width-16) // spacing) + 1
    rows = int((height-text_height-16) // spacing) + 1
    columns -= 1 - columns % 2
    rows -= 1 - rows % 2
    if min(columns, rows) < 3:
        raise ValueError("Window is too small for off-center sampling")
    return dict(columns=columns, rows=rows, spacing=spacing,
                grid_left=width/2-columns*spacing/2,
                grid_top=height/2-rows*spacing/2)


def adaptive_pair(session):
    """Version 2 expands only from reliable neighbors, with no distant probes.

    Preserve version 1 rules when resuming older sessions.
    """
    local_only = session.get("adaptive_version", 1) >= 2
    columns, rows = layout(session)
    middle = rows//2 * columns + columns//2
    stats = cell_stats(session)
    peripheral_count = sum(v["n"] for c, v in stats.items() if c != middle)
    if session.get('adaptive_version',1)<8 and peripheral_count >= 24 and not any(v["successes"] for c, v in stats.items() if c != middle):
        return []
    rng = random.Random(session["seed"] + peripheral_count * 104729)
    if session.get('adaptive_version',1) >= 3:
        selection = choose_frontier_v3(session,stats,rng)
        if selection is None:
            return []
        chosen,sampling = selection
        return adaptive_targets(session,chosen,sampling,rng,peripheral_count)
    candidates = set()
    for cell, stat in stats.items():
        if cell != middle:
            if local_only:
                if stat["successes"] < 3 or stat["accuracy"] < .75:
                    continue
            elif stat["successes"] < 2:
                continue
        row, col = divmod(cell, columns)
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                nr, nc = row+dr, col+dc
                if 0 <= nr < rows and 0 <= nc < columns:
                    candidate = nr*columns+nc
                    data = stats[candidate]
                    if candidate != middle and data["n"] < session["repeats"] and not (
                            data["n"] >= 3 and data["successes"] == 0):
                        candidates.add(candidate)
    if local_only and not candidates:
        return []
    wide = not local_only and peripheral_count >= 24 and (peripheral_count-24) % 10 == 0
    if wide or not candidates:
        candidates = {c for c, v in stats.items()
                      if c != middle and v["n"] < session["repeats"]}
        if not candidates:
            return []
        minimum = min(stats[c]["n"] for c in candidates)
        candidates = {c for c in candidates if stats[c]["n"] == minimum}
        chosen = rng.choice(sorted(candidates))
        sampling = "wide_probe"
    else:
        # Prefer under-sampled frontier cells, then those closest to fixation.
        def priority(c):
            row, col = divmod(c, columns)
            return stats[c]["n"], (row-rows//2)**2+(col-columns//2)**2
        best = min(priority(c) for c in candidates)
        chosen = rng.choice(sorted(c for c in candidates if priority(c) == best))
        sampling = "frontier"
    return adaptive_targets(session,chosen,sampling,rng,peripheral_count)


def adaptive_targets(session, chosen, sampling, rng, peripheral_count):
    columns,rows = layout(session)
    middle = rows//2*columns+columns//2
    pair = []
    for kind, cell in (("center", middle), ("peripheral", chosen)):
        row, col = divmod(cell, columns)
        x = round(session["width"]/2 + (col-columns//2)*session["spacing"])
        y = round(session["height"]/2 + (row-rows//2)*session["spacing"])
        a, b = session_question(session,rng,peripheral_count,kind)
        pair.append(dict(kind=kind, cell=cell, x=x, y=y, a=a, b=b,
                         zero_symbol=session.get('zero_symbol','0'),
                         sampling="baseline" if kind == "center" else sampling))
    return pair


def bounded_failure_region(stats, columns, rows, repeats):
    """Connected observations support short probes; legacy isolated outliers do not."""
    middle=rows//2*columns+columns//2
    def around(cell, radius):
        r,c=divmod(cell,columns)
        return {y*columns+x for y in range(max(0,r-radius),min(rows,r+radius+1))
                for x in range(max(0,c-radius),min(columns,c+radius+1))}
    measured={c for c,v in stats.items() if v['n']} | {middle}
    connected={middle};pending=[middle];safe=set()
    while pending:
        nearby=around(pending.pop(),4);safe.update(nearby)
        added=(nearby & measured)-connected
        connected.update(added);pending.extend(sorted(added))
    failed={c for c in connected-{middle} if stats[c]['n']>=2 and stats[c]['accuracy']<.5}
    probes=set();edges=set()
    for cell in sorted(failed):
        # Two observations allow two-cell steps; more evidence permits up to four.
        radius=min(4,2+(stats[cell]['n']-2)//2)
        ring=around(cell,1)-{cell}
        edges.update(c for c in ring if c!=middle and stats[c]['n']<min(3,repeats))
        probes.update(c for c in around(cell,radius)-around(cell,1) if c!=middle and
                      (stats[c]['n']==0 or stats[c]['n']==1))
    return probes,edges,safe


def choose_frontier_v3(session, stats, rng):
    """60% outward/confirmation, 30% uncertain edges, 10% interior checks.

    Empty categories fall back to other useful work. New locations must neighbor
    fixation or a site with >=2 successes and >=75% accuracy. Direction balancing
    spreads exploration without imposing a contour or making distant jumps.
    """
    columns,rows = layout(session)
    policy=dict(weights=[8,7,4,1],gap_target=3,success_threshold=2,gap_tolerance=.25)
    if session.get('adaptive_version',1)>=5:
        from sampling_modes import expansion_policy
        policy=expansion_policy(session.get('expansion_pace','balanced'),session.get('sampling_preference','balanced'))
    middle = rows//2*columns+columns//2
    def neighbors(cell):
        row,col = divmod(cell,columns)
        return {r*columns+c for r in range(max(0,row-1),min(rows,row+2))
                for c in range(max(0,col-1),min(columns,col+2)) if (r,c)!=(row,col)}
    def distance(cell):
        row,col=divmod(cell,columns)
        return (row-rows//2)**2+(col-columns//2)**2
    def sector(cell):
        row,col=divmod(cell,columns)
        return int((math.atan2(row-rows//2,col-columns//2)+math.pi/8)%(2*math.pi)/(math.pi/4))
    efficient=session.get('adaptive_version',1)>=6 and session.get('sampling_mode')!='fill_gaps'
    supported=set()
    settled=set()
    if efficient:
        # Local evidence accelerates exploration, never supplies missing results.
        good={c for c,v in stats.items() if v['n'] and v['accuracy']>=.9}
        for c,v in stats.items():
            if not v['n'] or c==middle:continue
            nearby=neighbors(c)
            good_nearby=nearby & good
            if len(good_nearby)>=3 and sum(stats[k]['successes'] for k in good_nearby)>=5 and not any(
                    stats[k]['n'] and stats[k]['accuracy']<.75 for k in nearby):
                supported.add(c)
                if v['accuracy']==1 or (v['n']>=5 and v['accuracy']>=.8):settled.add(c)
    qualified={c for c,v in stats.items() if c != middle and v['successes']>=policy['success_threshold'] and v['accuracy']>=.75}
    if efficient and session.get('expansion_pace','balanced')!='slow':
        qualified.update(c for c in supported if stats[c]['accuracy']==1)
    records=[r for r in measured_trials(session) if r['kind']=='peripheral']
    central=[r for r in measured_trials(session) if r['kind']=='center']
    recent=records[-32:]
    rapid=(session.get('adaptive_version',1)>=7 and efficient and
           session.get('expansion_pace','balanced')!='slow' and len(recent)==32 and
           sum(r['correct'] for r in recent)>=31 and
           len(central)>=16 and sum(r['correct'] for r in central[-16:])>=15)
    discovery=set()
    if rapid:
        # Bounded coarse discovery from measured successes. Never infer skipped data.
        failures={c for c,v in stats.items() if v['n'] and v['accuracy']<.75}
        for anchor in qualified:
            if stats[anchor]['successes']<2 or stats[anchor]['accuracy']<.9:continue
            ar,ac=divmod(anchor,columns)
            if any(max(abs(ar-f//columns),abs(ac-f%columns))<=2 for f in failures):continue
            for dr in (-1,0,1):
                for dc in (-1,0,1):
                    if dr==dc==0:continue
                    nr,nc=ar+2*dr,ac+2*dc
                    if not(0<=nr<rows and 0<=nc<columns):continue
                    candidate=nr*columns+nc
                    if stats[candidate]['n'] and not (stats[candidate]['n']==1 and stats[candidate]['accuracy']==1):continue
                    if distance(candidate)<=distance(anchor):continue
                    if any(max(abs(nr-f//columns),abs(nc-f%columns))<=1 for f in failures):continue
                    discovery.add(candidate)
    opened=set()
    for c in qualified | {middle}:
        opened.update(neighbors(c))
    eligible={c for c in opened if c != middle and stats[c]['n']<session['repeats']
              and not (stats[c]['n']>=3 and stats[c]['successes']==0)}
    outward={c for c in eligible if stats[c]['n']==0 or
             (stats[c]['successes']==stats[c]['n'] and c not in qualified and stats[c]['n']<policy['success_threshold'])}
    uncertain={c for c in eligible if stats[c]['n'] and stats[c]['successes']<stats[c]['n'] and c not in settled}
    interior=eligible & qualified
    if efficient:interior-=settled
    groups={'outward':outward,'edge_repeat':uncertain,'interior_check':interior,'discovery':discovery}
    probes=set()
    if session.get('adaptive_version',1)==8 and session.get('sampling_mode')!='fill_gaps':
        failed={c for c,v in stats.items() if c!=middle and v['n']>=2 and v['successes']==0}
        if failed:
            # Failures are observations at points, not walls. Alternate local
            # searches beyond a patch with wider searches for disconnected islands.
            boundaries={direction:min(distance(c) for c in failed if sector(c)==direction)
                        for direction in {sector(c) for c in failed}}
            probes={c for c,v in stats.items() if c!=middle and
                    (not v['n'] or (v['n']==1 and v['successes']==1)) and
                    sector(c) in boundaries and distance(c)>boundaries[sector(c)]}
            local_region=set()
            for f in failed:
                fr,fc=divmod(f,columns)
                local_region.update(r*columns+c for r in range(max(0,fr-4),min(rows,fr+5))
                                    for c in range(max(0,fc-4),min(columns,fc+5)))
            near=probes & local_region
            if near and rng.random()<.75:probes=near
    failure_edges=set();safe_region=None
    if session.get('adaptive_version',1)>=9 and session.get('sampling_mode')!='fill_gaps':
        probes,failure_edges,safe_region=bounded_failure_region(stats,columns,rows,session['repeats'])
    groups['beyond_failure']=probes
    groups['failure_edge']=failure_edges
    if session.get('adaptive_version',1)>=4:
        tested={c for c,v in stats.items() if v['n']} | {middle}
        footprint=set(session.get('refinement_footprint',tested))
        inside=coverage_interior(footprint,columns,rows)
        adjacent=set().union(*(neighbors(c) for c in tested))
        def gap_target(c):
            target=min(policy['gap_target'],session['repeats'])
            if efficient and stats[c]['n'] and stats[c]['accuracy']==1:
                target=min(target,2 if c not in supported or session.get('sampling_preference')=='repeats' else 1)
            if efficient and c in settled and stats[c]['accuracy']<1:target=stats[c]['n']
            return target
        gaps={c for c in inside & adjacent if c != middle and stats[c]['n']<gap_target(c)}
        groups['gap_fill']=gaps
        slot=len(records)%20
        if session.get('adaptive_version',1)>=8:
            slots=list(range(20))
            random.Random(f'{session["seed"]}:tasks:{len(records)//20}').shuffle(slots)
            slot=slots[slot]
        out,fill,edge,_=policy['weights']
        wanted='outward' if slot<out else 'gap_fill' if slot<out+fill else 'edge_repeat' if slot<out+fill+edge else 'interior_check'
        missing=sum(stats[c]['n']==0 for c in inside if c!=middle)
        if rapid:
            # Discover the extent first; retain regular gap measurements. Once
            # accuracy falls, the normal gap/edge policy automatically takes over.
            wanted='discovery' if slot<14 else 'gap_fill' if slot<18 else 'edge_repeat'
        if not rapid and wanted=='outward' and gaps and missing>max(8,len(tested)*policy['gap_tolerance']):
            wanted='gap_fill'
        order=(wanted,'gap_fill','outward','edge_repeat','interior_check')
        if efficient:
            # An empty edge-repeat slot should explore rather than top up easy cells.
            order=(wanted,'outward','gap_fill','edge_repeat','interior_check')
        if session.get('sampling_mode')=='fill_gaps':
            order=('gap_fill',)
        elif session.get('adaptive_version',1)>=8 and slot in (18,19) and probes:
            order=('beyond_failure',)+tuple(order)
        elif probes and not any(groups[name] for name in order):
            order=('beyond_failure',)+tuple(order)
    else:
        slot=len(records)%10
        wanted='outward' if slot<6 else 'edge_repeat' if slot<9 else 'interior_check'
        order=(wanted,'outward','edge_repeat','interior_check')
    if failure_edges and session.get('sampling_mode')!='fill_gaps':
        if slot==18 or not any(groups[name] for name in order):
            order=('failure_edge',)+tuple(name for name in order if name!='failure_edge')
    if safe_region is not None:
        groups={name:cells & safe_region for name,cells in groups.items()}
    if session.get('adaptive_version',1)>=8 and session.get('sampling_mode')!='fill_gaps':
        def quadrant(c):
            r,c=divmod(c,columns)
            return 2*(r>=rows//2)+(c>=columns//2)
        active_names=list(dict.fromkeys(order))
        # Reserved exploration slots may cross a failed patch. Spatial cooldown
        # still applies, but successful areas cannot consume these slots instead.
        if order[0] in ('beyond_failure','failure_edge') and groups[order[0]]:
            active_names=[order[0]]
        available=set().union(*(groups[name] for name in active_names))
        represented={quadrant(c) for c in available}
        # Do not force exploration across known failures. Revisit actual measured
        # positions in otherwise absent regions, with the normal repeat ceiling.
        checks={c for c,v in stats.items() if c!=middle and 0<v['n']<session['repeats']
                and quadrant(c) not in represented} if active_names not in (['beyond_failure'],['failure_edge']) else set()
        if safe_region is not None:checks &= safe_region
        groups['regional_check']=checks
        order=tuple(active_names)+('regional_check',)
        available|=checks
        recent_cells=[r['cell'] for r in records[-24:]]
        if available and recent_cells:
            # Avoid consecutive identical or neighboring targets when possible.
            def far_from_recent(c):
                r,col=divmod(c,columns)
                return all(max(abs(r-p//columns),abs(col-p%columns))>2 for p in recent_cells[-2:])
            spaced={c for c in available if far_from_recent(c)}
            if spaced:available=spaced
            else:
                different=available-{recent_cells[-1]}
                if different:available=different
            if len(recent_cells)>=2 and quadrant(recent_cells[-1])==quadrant(recent_cells[-2]):
                other={c for c in available if quadrant(c)!=quadrant(recent_cells[-1])}
                if other:available=other
        regions=sorted({quadrant(c) for c in available})
        if regions:
            counts={q:sum(quadrant(c)==q for c in recent_cells) for q in regions}
            region=rng.choices(regions,weights=[1/(1+counts[q])**2 for q in regions],k=1)[0]
            for name in order:groups[name]=groups[name] & {c for c in available if quadrant(c)==region}
    category=next((name for name in order if groups[name]),None)
    if category is None:
        return None
    candidates=groups[category]
    if category in ('outward','discovery'):
        counts=[0]*8
        for record in records:
            if record.get('sampling') in ('outward','discovery'):
                counts[sector(record['cell'])]+=1
        # Give every viable direction opportunities; then favor the outermost site.
        def priority(c):
            return counts[sector(c)],-distance(c),-stats[c]['n']
    elif category=='gap_fill':
        def priority(c):
            return stats[c]['n'],-len(neighbors(c)&tested),distance(c)
    elif category=='edge_repeat':
        def priority(c):
            return abs(stats[c]['accuracy']-.5),stats[c]['n'],-distance(c)
    elif category=='failure_edge':
        def priority(c):
            return stats[c]['n'],
    elif category=='beyond_failure':
        def priority(c):
            # Confirm isolated successes so they can open their own neighbors.
            return (-stats[c]['n'], -stats[c]['successes']) if session.get('adaptive_version',1)>=9 else (-stats[c]['successes'],)
    elif category=='regional_check':
        def priority(c):
            return stats[c]['n'],abs(stats[c]['accuracy']-.5),-distance(c)
    else:
        def priority(c):
            return (stats[c]['n'],-distance(c)) if efficient else (distance(c),stats[c]['n'])
    best=min(priority(c) for c in candidates)
    chosen=rng.choice(sorted(c for c in candidates if priority(c)==best))
    return chosen,category


def coverage_interior(footprint, columns, rows):
    """Sampling candidates between observed points, not estimated results.

    Row/column spans preserve concavities better than filling the entire bounding
    rectangle. Callers additionally require adjacency to an actually tested site.
    """
    row_spans={}
    col_spans={}
    for cell in footprint:
        r,c=divmod(cell,columns)
        if not 0<=r<rows:
            continue
        low,high=row_spans.get(r,(c,c));row_spans[r]=(min(low,c),max(high,c))
        low,high=col_spans.get(c,(r,r));col_spans[c]=(min(low,r),max(high,r))
    inside=set(footprint)
    for r,(low,high) in row_spans.items():
        inside.update(r*columns+c for c in range(low,high+1))
    for c,(low,high) in col_spans.items():
        inside.update(r*columns+c for r in range(low,high+1))
    return inside


def replace_file(source, target, attempts=40, delay=0.05):
    """os.replace that rides out brief locks.

    On Windows the replace fails with PermissionError while another process (the
    live dashboard server, a browser, an indexer or antivirus) has the target open.
    Such locks last milliseconds, so retry before giving up.
    """
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay)


_csv_failures=set()


def save_session(path, session):
    # Barrier for pause, calibration, reports, debug edits and shutdown. An older
    # queued snapshot must never overwrite this newer synchronous commit.
    from background_save import flush_saves
    flush_saves()
    return _write_session(path,session)


def _write_session(path, session):
    """Commit authoritative JSON; a failed derived CSV must not discard progress."""
    import tempfile
    from session_lock import acquire_session_path
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    acquire_session_path(path)
    def write_atomic(destination,write):
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',newline='',
                    dir=destination.parent,prefix=destination.name+'.',suffix='.tmp',delete=False) as stream:
                temporary=Path(stream.name)
                write(stream);stream.flush();os.fsync(stream.fileno())
            replace_file(temporary,destination)
        finally:
            if temporary is not None:
                try:temporary.unlink(missing_ok=True)
                except OSError:pass
    write_atomic(path,lambda stream:json.dump(session,stream,indent=2))
    def write_csv(stream):
        writer=csv.DictWriter(stream,fieldnames=FIELDS,extrasaction='ignore')
        writer.writeheader();writer.writerows(reported_trials(session))
    key=path.resolve()
    try:write_atomic(path.with_suffix('.csv'),write_csv)
    except OSError as error:
        message=f'Progress saved to {path.name}, but CSV export failed: {error}'
        if key not in _csv_failures:print(message)
        _csv_failures.add(key)
        return message
    _csv_failures.discard(key)
    return None


def validate_session_structure(session):
    """Reject malformed containers and unsafe numbers without rewriting historical saves."""
    if not isinstance(session,dict):raise ValueError('expected a JSON object')
    if session.get('schema_version')!=SCHEMA_VERSION:raise ValueError('unsupported schema version')
    def number(value,name,positive=False,integer=False):
        try:finite=type(value) in (int,float) and math.isfinite(value)
        except OverflowError:finite=False
        if not finite:
            raise ValueError(f'{name} must be a finite number')
        if integer and type(value) is not int:raise ValueError(f'{name} must be an integer')
        if positive and value<=0:raise ValueError(f'{name} must be positive')
    for key in ('width','height','grid','columns','rows','spacing'):
        if key in session:number(session[key],key,positive=True,integer=True)
    for key in ('exposure_ms','timeout_ms','trial_budget'):
        if session.get(key) is not None:number(session[key],key,positive=True)
    for key in ('advanced','display_settings','calibration','starting_point'):
        if key in session and not isinstance(session[key],dict):raise ValueError(f'{key} must be an object')
    for key in ('trials','schedule'):
        if key not in session:continue  # Old/minimal records are also used by storage tools.
        if not isinstance(session[key],list):raise ValueError(f'{key} must be a list')
        for index,row in enumerate(session[key]):
            name=f'{key}[{index}]'
            if not isinstance(row,dict):raise ValueError(f'{name} must be an object')
            for field in ('x','y','a','b','cell','response_ms','exposure_ms','actual_exposure_ms','planned_exposure_ms'):
                if row.get(field) is not None:number(row[field],f'{name}.{field}')
            if 'cell' in row and (type(row['cell']) is not int or row['cell']<0):
                raise ValueError(f'{name}.cell must be a nonnegative integer')
            if 'kind' in row and row['kind'] not in ('center','peripheral'):
                raise ValueError(f'{name}.kind is invalid')
            if 'correct' in row and type(row['correct']) is not bool:
                raise ValueError(f'{name}.correct must be true or false')
    return session


def load_session(path):
    path=Path(path)
    try:
        return validate_session_structure(json.loads(path.read_text(encoding='utf-8')))
    except (ValueError,UnicodeError) as error:
        raise ValueError(f'Invalid session {path.name}: {error}') from error


def measured_trials(session):
    return [r for r in session["trials"] if r["phase"] == "measurement"]


def reported_trials(session):
    return session['trials'][session.get('statistics_start_index', 0):]


def reported_measured_trials(session):
    return [r for r in reported_trials(session) if r['phase'] == 'measurement']


def cell_stats(session, reporting=False):
    columns, row_count = layout(session)
    grouped = {}
    for record in (reported_measured_trials(session) if reporting else measured_trials(session)):
        if reporting and session.get('sampling')=='wall_break' and session.get('wall_grid_changes'):
            from wall_break import report_cell
            cell=report_cell(session,record)
        else:cell=record["cell"]
        if cell is not None:grouped.setdefault(cell, []).append(record)
    cells = {}
    for cell in range(columns * row_count):
        rows = grouped.get(cell, [])
        correct = [r for r in rows if r["correct"]]
        cells[cell] = dict(n=len(rows), timing_flagged=sum(r.get('timing_reliable') is False for r in rows),
                           successes=len(correct), accuracy=len(correct) / len(rows) if rows else None,
                           response_ms=statistics.median(r["response_ms"] for r in correct)
                           if correct else None)
    return cells


def write_heatmap(path, session):
    """Standalone SVG: discrete measured cells, without spatial interpolation."""
    columns, rows = layout(session)
    middle = rows//2 * columns + columns//2
    map_width = 550
    map_height = map_width * session["height"] / session["width"]
    wall=session.get('sampling')=='wall_break'
    adaptive = session.get("sampling") in ('adaptive','wall_break')
    scale = map_width / session["width"]
    step_x = session["spacing"] * scale if adaptive else map_width / columns
    step_y = session["spacing"] * scale if adaptive else map_height / rows
    offset_x = session["grid_left"] * scale if adaptive else 0
    offset_y = session["grid_top"] * scale if adaptive else 0
    bottom = 125 + map_height
    canvas_height = bottom + (650 if adaptive else 110)
    stats = cell_stats(session, reporting=True)
    n = len(measured_trials(session))
    complete = n == trial_budget(session) or session.get("status") == "complete"
    status = "Complete" if complete else "Partial"
    if adaptive and complete:
        status = "Sampling finished (partial screen coverage)"
    if wall:
        from wall_break import board_state
        cleared,_,_=board_state(session)
        status='Board cleared' if len(cleared)==columns*rows else 'Partial game'
    if session.get("status") == "no_peripheral_success":
        status = "Partial - no nearby successes"
    title = html.escape(str(session["player"]))
    if wall:title+=' — Wall Break / '+html.escape(session.get('wall_difficulty','easy').title())+' (visible-board game)'
    exposure = session.get("exposure_ms")
    pad = 48  # margin on every side; the viewBox-only root lets browsers scale and center the report
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-pad} {-pad} {1800+2*pad} {canvas_height+2*pad}" style="background:#101827">',
             f'<rect x="{-pad}" y="{-pad}" width="{1800+2*pad}" height="{canvas_height+2*pad}" fill="#101827"/>',
             '<g font-family="Arial,sans-serif" fill="#edf2fa">',
             f'<text x="28" y="36" font-size="24">{title} — {status} results</text>',
             f'<text x="28" y="65" font-size="15">{progress_text(session)} · requested exposure {exposure or "not selected"} ms</text>']
    flagged=sum(r.get('timing_reliable') is False for r in reported_measured_trials(session))
    unknown=sum('timing_reliable' not in r for r in reported_measured_trials(session))
    timing=session.get('display_settings',{})
    planned=session.get('exposure_plan',{}).get('planned_exposure_ms')
    planned_label=f'{planned:.2f} ms' if planned is not None else 'not recorded'
    parts.append(f'<text x="28" y="85" font-size="13" fill="#ffc18a">Timing: {flagged} flagged answers included; {unknown} unchecked. Refresh: {timing.get("refresh_hz") or "unknown"} Hz. Planned: {planned_label}. Software timestamps only.</text>')
    for panel, label in enumerate(("Accuracy", "Median correct response", "Coverage")):
        left = 28 + panel * 590
        parts.append(f'<text x="{left}" y="105" font-size="20">{label}</text>')
        for cell, stat in stats.items():
            row, col = divmod(cell, columns)
            x, y = left + offset_x + col * step_x, 125 + offset_y + row * step_y
            fill, value = "#293446", "—"
            if cell == middle:
                value = "Center"
            elif stat["n"]:
                if panel == 0:
                    acc = stat["accuracy"]
                    fill = f'rgb({int(175 * (1-acc)+25)},{int(65+105*acc)},100)'
                    value = f'{acc:.0%}'
                elif panel == 1 and stat["response_ms"] is not None:
                    value = f'{stat["response_ms"]/1000:.2f} s'
                    strength = min(stat["response_ms"] / 3000, 1)
                    fill = f'rgb({int(35+130*strength)},80,{int(175-65*strength)})'
                elif panel == 2:
                    target = (sum(t['cell']==cell and t['kind']=='peripheral' for t in session['schedule'])
                              if session.get('sampling')=='whole_screen' else session['repeats'])
                    value = f'{stat["n"]}/{target}'
                    strength = min(stat["n"] / max(1,target), 1)
                    fill = f'rgb(30,{int(65+100*strength)},{int(85+105*strength)})'
            gap = 1 if adaptive else 3
            accuracy_label = f'{stat["accuracy"]:.0%}' if stat["n"] else "untested"
            parts.append(f'<g><title>Row {row+1}, column {col+1}: {accuracy_label}; n={stat["n"]}; timing flagged={stat["timing_flagged"]}; median correct response {stat["response_ms"]} ms</title>')
            parts.append(f'<rect x="{x}" y="{y}" width="{max(.1,step_x-gap)}" height="{max(.1,step_y-gap)}" rx="1" fill="{fill}"/>')
            if not adaptive:
                parts.append(f'<text x="{x+(step_x-3)/2}" y="{y+step_y*.45}" text-anchor="middle" font-size="{min(14,min(step_x,step_y)*.3)}">{value}</text>')
            if not adaptive and panel != 2 and cell != middle and stat["n"]:
                suffix = "*" if stat["n"] < 10 else ""
                parts.append(f'<text x="{x+(step_x-3)/2}" y="{y+step_y*.80}" text-anchor="middle" font-size="{min(10,min(step_x,step_y)*.23)}">n={stat["n"]}{suffix}</text>')
            parts.append('</g>')
        caption = ("Red: lower accuracy. Green: higher accuracy.",
                   "Blue: faster. Purple: slower (scale 0–3 s).",
                   "Brighter: more answers. Hover a location for counts.")[panel]
        parts.append(f'<text x="{left}" y="{bottom+28}" font-size="13">{caption}</text>')
    center = stats[middle]
    baseline = f'{center["accuracy"]:.0%}' if center["n"] else "—"
    parts.append(f'<text x="28" y="{bottom+58}" font-size="14">Center baseline: {baseline} across {center["n"]} answers. Gray: no estimate. * fewer than 10 answers. Practice excluded.</text>')
    parts.append(f'<text x="28" y="{bottom+84}" font-size="13">Task performance at tested screen locations. Screen aspect ratio preserved; no spatial smoothing.</text>')
    if session.get('wall_grid_changes'):
        parts.append(f'<text x="28" y="{bottom+101}" font-size="13">Box size changed: historical positions are grouped into the current grid; some fall outside it.</text>')
    if adaptive:
        parts.append(f'<text x="28" y="{bottom+119}" font-size="20">Central detail: accuracy and answer count</text>')
        explored = [max(abs(c//columns-rows//2),abs(c%columns-columns//2))
                    for c,v in stats.items() if v["n"]]
        radius = min(max(4,max(explored,default=0)+1),10,rows//2,columns//2)
        zoom_step = min(44,460/(2*radius+1))
        for dr in range(-radius, radius+1):
            for dc in range(-radius, radius+1):
                cell = (rows//2+dr)*columns+columns//2+dc
                stat = stats[cell]
                x, y = 28+(dc+radius)*zoom_step, bottom+140+(dr+radius)*zoom_step
                fill, value = "#293446", "—"
                if cell == middle:
                    value = "Center"
                elif stat["n"]:
                    acc = stat["accuracy"]
                    fill = f'rgb({int(175*(1-acc)+25)},{int(65+105*acc)},100)'
                    value = f'{acc:.0%}'
                parts.append(f'<rect x="{x}" y="{y}" width="{zoom_step-2}" height="{zoom_step-2}" fill="{fill}"/>')
                parts.append(f'<text x="{x+(zoom_step-2)/2}" y="{y+zoom_step*.42}" text-anchor="middle" font-size="{min(12,zoom_step*.3)}">{value}</text>')
                if stat["n"] and cell != middle:
                    parts.append(f'<text x="{x+(zoom_step-2)/2}" y="{y+zoom_step*.78}" text-anchor="middle" font-size="{min(10,zoom_step*.24)}">n={stat["n"]}</text>')
        parts.append(f'<text x="530" y="{bottom+160}" font-size="15">Locations are {session["spacing"]} pixels apart. Gray means untested, not failed.</text>')
        if wall:
            from wall_break import board_state
            cleared,_,_=board_state(session)
            attempts=sum(r['kind']=='peripheral' for r in reported_measured_trials(session))
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Wall Break: {len(cleared)-1}/{columns*rows-1} squares cleared in {attempts} off-center attempts.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Visible-board game results; not directly comparable to hidden-grid tests. No probes beyond uncleared walls.</text>')
            from wall_timer import play_stats_text
            parts.append(f'<text x="530" y="{bottom+245}" font-size="15">{html.escape(play_stats_text(session))}</text>')
        elif session.get("adaptive_version", 1) >= 9:
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Failure probes advance 2-4 grid cells; neighboring repeats trace failed-patch edges.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Untested gaps remain unknown. Accuracy reflects the task and settings used.</text>')
        elif session.get("adaptive_version", 1) >= 8:
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Recent-region balancing and local spacing reduce predictable clusters; task order is randomized.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Regional rechecks preserve uncertainty outside the active frontier.</text>')
        elif session.get("adaptive_version", 1) >= 7:
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Sustained high accuracy favors discovery with bounded two-grid-step probes from successful locations.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Discovery maps are coarse: gaps remain unknown. Lower accuracy restores gap and edge refinement.</text>')
        elif session.get("adaptive_version", 1) >= 6:
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Successful local neighborhoods open outward sooner; settled inner locations stop receiving routine repeats.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Untested gaps are still measured; uncertain locations are revisited. Exposure and spacing stay fixed.</text>')
        elif session.get("adaptive_version", 1) >= 5:
            from sampling_modes import expansion_policy
            pace=session.get('expansion_pace','balanced');preference=session.get('sampling_preference','balanced')
            target=expansion_policy(pace,preference)['gap_target']
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Expansion pace: {pace}; sampling preference: {preference}. No interpolation of missing results.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Expansion slows when holes accumulate. Fixed exposure; gap target: {target} answers per location.</text>')
        elif session.get("adaptive_version", 1) >= 4:
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Gap filling measures missing locations between paths; gray still means unknown, never interpolated.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Expansion slows when holes accumulate. Exposure stays fixed; each filled location targets three answers.</text>')
        elif session.get("adaptive_version", 1) >= 3:
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Outward exploration: 60%; uncertain-edge repeats: 30%; interior checks: 10%, when available.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Two successes and at least 75% accuracy open neighbors. No distant probes; exposure stays fixed.</text>')
        elif session.get("adaptive_version", 1) >= 2:
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Three successes and at least 75% accuracy open neighboring locations. No distant probes.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Untested areas beyond the frontier remain unknown. Counts vary; small samples remain uncertain.</text>')
        else:
            parts.append(f'<text x="530" y="{bottom+190}" font-size="15">Two successes open neighboring locations. Three failures without a success stop local expansion there.</text>')
            parts.append(f'<text x="530" y="{bottom+220}" font-size="15">Occasional wider probes check outside the frontier. Counts vary; small samples remain uncertain.</text>')
        parts.append(f'<text x="530" y="{bottom+250}" font-size="15">Colored tiles represent tested locations, not proof that every point within a tile performs the same.</text>')
    parts.append('</g></svg>')
    output = Path(path).with_suffix(".svg")
    output.write_text("\n".join(parts), encoding="utf-8")
    return output


def export_heatmaps(path, session):
    """Generate the browser report and a portable PNG of the same report."""
    import resvg_py
    svg = write_heatmap(path, session)
    png = svg.with_suffix('.png')
    png.write_bytes(resvg_py.svg_to_bytes(svg_path=str(svg)))
    return svg, png
