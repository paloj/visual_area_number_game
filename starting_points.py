"""Named, independent snapshots of saved game progress."""
import copy
import json
import random
import uuid
from datetime import datetime, timezone
from pathlib import Path

from game_core import load_session, measured_trials, session_problem, trial_budget


def starting_point_directory(directory):
    return Path(directory) / 'starting_points'


def snapshot_session(session, question):
    rows = measured_trials(session)
    if not session.get('exposure_ms'):
        raise ValueError('The game must have a completed exposure setting.')
    if not isinstance(question, int) or not 0 <= question <= len(rows):
        raise ValueError(f'Choose a question number from 0 to {len(rows)}.')
    if len(session.get('schedule', [])) < question:
        raise ValueError('The saved schedule does not contain that question.')
    snapshot = copy.deepcopy(session)
    if question == 0:
        snapshot['trials'] = [r for r in snapshot['trials'] if r.get('phase') != 'measurement']
    else:
        seen = 0
        end = 0
        for end, row in enumerate(snapshot['trials'], 1):
            if row.get('phase') == 'measurement':
                seen += 1
                if seen == question:
                    break
        snapshot['trials'] = snapshot['trials'][:end]
    snapshot['statistics_start_index'] = min(
        snapshot.get('statistics_start_index', 0), len(snapshot['trials']))
    snapshot.pop('pending_timing_warning',None)
    snapshot.pop('timing_warning_state',None)
    exposure_changes=snapshot.get('exposure_changes',[])
    for change in reversed(exposure_changes):
        if change['after_trial']>len(snapshot['trials']):
            snapshot['exposure_ms']=change['before']
            from timing import exposure_plan
            snapshot['exposure_plan']=exposure_plan(change['before'],snapshot.get('display_settings',{}))
    if exposure_changes:
        snapshot['exposure_changes']=[c for c in exposure_changes if c['after_trial']<=len(snapshot['trials'])]
    changes = snapshot.get('timing_changes', [])
    for change in reversed(changes):
        if change.get('after_measured_answers', 0) > question:
            snapshot.setdefault('advanced', {}).update(change['before'])
    if changes:
        snapshot['timing_changes'] = [
            change for change in changes if change.get('after_measured_answers', 0) <= question]
        advanced = snapshot['advanced']
        snapshot['fixation_ms'] = advanced.get('delay_ms', 500) if advanced.get('delay_mode') == 'fixed' else None
    grid_changes=snapshot.get('wall_grid_changes',[])
    rewound=False
    for change in reversed(grid_changes):
        if change['after_measured_answers']>question:
            snapshot.update(change['before'])
            rewound=True
    if grid_changes:
        snapshot['wall_grid_changes']=[change for change in grid_changes
                                       if change['after_measured_answers']<=question]
    if snapshot.get('sampling') in ('adaptive', 'wall_break'):
        snapshot['schedule'] = snapshot['schedule'][:question + question % 2]
        if question % 2 and len(snapshot['schedule']) != question + 1:
            raise ValueError('The saved game has no pending peripheral question.')
        if rewound and question%2:
            from wall_break import resized_schedule
            snapshot['schedule']=resized_schedule(snapshot)
    snapshot['status'] = 'paused'
    if snapshot.get('sampling') == 'wall_break':
        from wall_break import board_complete
        if board_complete(snapshot):
            raise ValueError('The board is already cleared at that question.')
    return snapshot


def save_starting_point(directory, source_path, question, name):
    name = name.strip()
    if not name or len(name) > 80:
        raise ValueError('Enter a starting point name of up to 80 characters.')
    source_path = Path(source_path)
    session = load_session(source_path)
    if question is None:
        question = len(measured_trials(session))
    snapshot = snapshot_session(session, question)
    folder = starting_point_directory(directory)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (uuid.uuid4().hex + '.json')
    data = dict(version=1, name=name, source=source_path.name, question=question,
                saved_at=datetime.now(timezone.utc).isoformat(), session=snapshot)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
    return path


def load_starting_point(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if (not isinstance(data, dict) or data.get('version') != 1 or
            not isinstance(data.get('name'), str) or
            not isinstance(data.get('session'), dict)):
        raise ValueError('Invalid starting point file.')
    session = data['session']
    if session.get('schema_version') != 1 or not isinstance(session.get('trials'), list):
        raise ValueError('Unsupported starting point session.')
    return data


def saved_starting_points(directory):
    folder = starting_point_directory(directory)
    result = []
    for path in folder.glob('*.json'):
        try:
            result.append((path, load_starting_point(path)))
        except (OSError, ValueError, UnicodeError) as error:
            result.append((path, dict(name=path.name, error=str(error))))
    return sorted(result, key=lambda item: item[0].stat().st_mtime, reverse=True)


def new_session_from_starting_point(data, include_history=True):
    session = copy.deepcopy(data['session'])
    count = len(measured_trials(session))
    old_point = session.get('starting_point', {})
    end = len(session['trials'])
    origins = []
    for segment in old_point.get('history_origins', []):
        if origins and origins[-1]['end'] >= end:
            break
        origins.append(dict(end=min(segment['end'], end), created_at=segment['created_at']))
    if end and (not origins or origins[-1]['end'] < end):
        origins.append(dict(end=end, created_at=session.get('created_at')))
    if not include_history:
        session['statistics_start_index'] = len(session['trials'])
    session['starting_point'] = dict(name=data['name'], source=data.get('source'),
                                     question=data['question'], include_history=include_history,
                                     loaded_at=datetime.now(timezone.utc).isoformat(),
                                     history_origins=origins)
    session['created_at'] = session['starting_point']['loaded_at']
    session['status'] = 'paused'
    session['pauses'] = []
    if session.get('sampling') == 'wall_break':
        session.update(wall_active_play_seconds=0.0, wall_pause_count=0,
                       wall_play_pauses=[], wall_play_time_complete=(count == 0))
    else:
        budget = old_point.get('base_question_budget', trial_budget(session))
        if not isinstance(budget, int) or budget < 1:
            raise ValueError('The starting point has no valid question budget.')
        session['starting_point']['base_question_budget'] = budget
        session['trial_budget'] = count + budget
        schedule = session['schedule']
        required = count + budget
        if session.get('sampling') == 'whole_screen':
            from sampling_modes import whole_screen_schedule
            missing = required - len(schedule)
            if missing > 0:
                schedule.extend(whole_screen_schedule(
                    session['width'], session['height'], session['screen_plan'],
                    missing + missing % 2, session['seed'], len(schedule) // 2))
        elif session.get('sampling') not in ('adaptive', 'wall_break'):
            if len(schedule) % 2 or not schedule:
                raise ValueError('This saved game has an incomplete uniform schedule.')
            original = copy.deepcopy(schedule)
            while len(schedule) < required:
                pair_index = len(schedule) // 2
                pair_count = len(original) // 2
                cycle, offset = divmod(pair_index, pair_count)
                order = list(range(pair_count))
                rng = random.Random(f"{session['seed']}:starting_point_uniform:{cycle}")
                rng.shuffle(order)
                for target in original[2 * order[offset]:2 * order[offset] + 2]:
                    target = copy.deepcopy(target)
                    target.update(session_problem(session, rng, pair_index, target['kind']))
                    schedule.append(target)
    return session


class StartingPointMenu:
    def __init__(self, display, directory):
        self.display = display
        self.points = saved_starting_points(directory)
        self.selected = 0
        self.include_history = True
        self.error = ''
        self.result = None
        self.back = False
        self.closed = False
        self.boxes = {}

    def start(self):
        if not self.points:
            self.error = 'No starting points found.'
            return
        path, point = self.points[self.selected]
        if point.get('error'):
            self.error = 'Cannot load this starting point: ' + point['error']
            return
        try:
            point = load_starting_point(path)
            new_session_from_starting_point(point, self.include_history)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.error = 'Cannot load this starting point: ' + str(error)
            return
        self.result = dict(starting_point=path, include_history=self.include_history,
                           resume=None, extend=0, fill_gaps=None)

    def draw(self):
        d, pg = self.display, self.display.pg
        s = d.px
        d.clear()
        width = min(s(820), d.width-s(40))
        left, top = (d.width-width)//2, max(s(10), (d.height-s(680))//2)
        def label(text, x, y, color=(225,232,243), available=None):
            limit = width if available is None else available
            while text and d.ui_font.size(text)[0] > limit:
                text = text[:-1]
            d.screen.blit(d.ui_font.render(text, True, color), (x,y))
        label('LOAD STARTING POINT',left,top)
        label('Select a point and choose whether to include its answer history.',left,top+s(35),(160,178,200))
        self.boxes = {}
        offset = (self.selected//6)*6
        for index, (_, point) in enumerate(self.points[offset:offset+6], offset):
            box = pg.Rect(left,top+s(80)+(index-offset)*s(55),width,s(49))
            self.boxes[index] = box
            pg.draw.rect(d.screen,(35,90,105) if index==self.selected else (29,42,60),box,border_radius=s(5))
            label(point['name'],box.x+s(12),box.y+s(6),available=width-s(24))
            detail = ('Invalid starting point' if point.get('error') else
                      f"{point.get('source','Saved game')} | Question {point.get('question','?')}")
            label(detail,box.x+s(12),box.y+s(28),(160,178,200),width-s(24))
        if not self.points:
            label('No starting points yet. Save one from Previous runs.',left,top+s(100))
        self.history_box = pg.Rect(left,top+s(435),width,s(45))
        pg.draw.rect(d.screen,(35,75,100),self.history_box,border_radius=s(5))
        label('Answer history: '+('Include previous answers' if self.include_history else 'New answers only'),
              left+s(12),top+s(447),available=width-s(24))
        label('Progress and settings are kept; play time starts fresh.',left,top+s(495),(160,178,200))
        self.back_box = pg.Rect(left,top+s(600),s(160),s(40))
        self.start_box = pg.Rect(left+width-s(220),top+s(600),s(220),s(40))
        pg.draw.rect(d.screen,(66,55,65),self.back_box,border_radius=s(5))
        pg.draw.rect(d.screen,(38,121,111) if self.points else (33,39,48),self.start_box,border_radius=s(5))
        label('Back',self.back_box.x+s(18),self.back_box.y+s(10))
        label('Load  [Enter]',self.start_box.x+s(18),self.start_box.y+s(10))
        label(self.error or 'Up/down: select. Space: toggle history. Enter: load.',
              left,top+s(650),(255,160,140) if self.error else (160,178,200))
        pg.display.flip()

    def handle(self, event):
        pg = self.display.pg
        if event.type == pg.QUIT:
            self.back = self.closed = True
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            if self.back_box.collidepoint(event.pos):
                self.back = True
            elif self.start_box.collidepoint(event.pos):
                self.start()
            elif self.history_box.collidepoint(event.pos):
                self.include_history = not self.include_history
            else:
                for index, box in self.boxes.items():
                    if box.collidepoint(event.pos):
                        self.selected = index
                        self.error = ''
                        break
        elif event.type == pg.MOUSEWHEEL and self.points:
            self.selected = max(0, min(len(self.points)-1, self.selected-event.y))
        elif event.type == pg.KEYDOWN:
            if event.key == pg.K_ESCAPE:
                self.back = True
            elif event.key in (pg.K_UP, pg.K_DOWN) and self.points:
                self.selected = max(0, min(len(self.points)-1,
                    self.selected+(-1 if event.key == pg.K_UP else 1)))
                self.error = ''
            elif event.key == pg.K_SPACE:
                self.include_history = not self.include_history
            elif event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                self.start()

    def show(self):
        while not self.back and self.result is None:
            self.draw()
            for event in self.display.pg.event.get():
                self.handle(event)
            self.display.clock.tick(60)
        return self.result
