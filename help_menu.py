"""Read-only help, separate from setup and timed gameplay."""
from menu_theme import BG, PANEL, INK, MUTED, TEAL, card


TOPICS = (
    ('How to play', (
        'Answer brief arithmetic questions to map your performance across the screen.',
        'Measured questions alternate between the fixed screen center and other locations. Exposure is how long a question is visible; the response timeout is the time allowed to answer.',
        'Use number keys, your customized keyboard bindings, or a connected controller. Space means you could not tell. Z represents zero; new runs have integer answers from 1 to 9.',
        'Visual Area Benchmark builds a map outward from successful regions, revisits uncertain areas, and probes beyond failures. Whole screen samples across the display.',
        'Wall Break is the game mode: clear tiles with correct answers. Difficulty changes the hits needed and revival penalties; exposure is a separate setting.',
        'Pause to save, open Results & analysis, or return to the menu. Saved runs lets you resume a game. Customize controls timing, appearance, input bindings, and the Gamer / Research experience.',
    )),
    ('Reading results', (
        'A heatmap shows answer accuracy at tested screen locations under the settings used for that run. It combines recognizing the question, solving it, and entering the answer.',
        'Untested locations are unknown. A few answers give a rough estimate; repeats provide more evidence. Colored tiles do not mean every point inside them was tested.',
        'A difficult location does not establish that all locations beyond it are difficult. The map can contain gaps and separate successful regions; it need not form a circle.',
        'Wall Break makes targets more predictable through visible tiles and feedback. Choose Visual Area Benchmark for a more controlled heatmap with hidden target locations and repeated sampling.',
        'Compare runs with matching exposure, question types, screen geometry, text size, and input settings. Inspect sample counts and response times as well as accuracy.',
        'Timing flags are extra information and are included in heatmaps by default. Software timing describes display updates, not a physical measurement of light from the monitor.',
    )),
    ('Eye movement', (
        'You may move your eyes freely. Keeping your gaze on the center is not required, and looking toward a question is a valid way to play.',
        'Every other measured question appears at the fixed screen center. This brings the task back to the center regularly. The center marker is a reference point, not a fixation requirement.',
        'Exposure determines how long the question remains visible. You can look toward it if you have time. Staying near the center may be a useful strategy, but the app does not enforce it.',
        'The app does not track your eyes. Recorded answers cannot show whether you looked directly at a question or understood it without looking toward it.',
        'The heatmap therefore describes task performance with your chosen strategy and settings. It is not a map of measured gaze or a clinical visual-field test; difficult regions do not diagnose blind spots.',
        'This applies to both the benchmark and Wall Break. A more controlled task does not imply verified eye position. The reference stays at the screen center in the current app.',
    )),
)


class HelpMenu:
    def __init__(self, display):
        self.display = display
        self.topic = 0
        self.offset = 0
        self.maximum = 0
        self.page_size = 1
        self.buttons = {}
        self.done = False
        self.closed = False

    def select_topic(self, index):
        self.topic = index % len(TOPICS)
        self.offset = 0
        self.maximum = 0

    def draw(self):
        d = self.display
        pg, s = d.pg, d.px
        d.screen.fill(BG)
        width = min(s(860), d.width-s(40))
        left, top = (d.width-width)//2, max(s(20), (d.height-s(620))//2)
        d.screen.blit(d.title_font.render('Help', True, TEAL), (left, top))
        self.buttons = {}
        tab_width = (width-s(20))//len(TOPICS)
        for i, (title, _) in enumerate(TOPICS):
            box = pg.Rect(left+i*(tab_width+s(10)), top+s(55), tab_width, s(44))
            self.buttons[i] = box
            card(d, box, selected=i == self.topic)
            label = d.ui_font.render(title, True, INK)
            d.screen.blit(label, label.get_rect(center=box.center))
        body = pg.Rect(left, top+s(115), width, s(390))
        pg.draw.rect(d.screen, PANEL, body, border_radius=s(7))
        rows = []
        for paragraph in TOPICS[self.topic][1]:
            line = ''
            for word in paragraph.split():
                candidate = (line+' '+word).strip()
                if line and d.ui_font.size(candidate)[0] > width-s(40):
                    rows.append(line)
                    line = word
                else:
                    line = candidate
            rows.extend((line, ''))
        rows.pop()  # No blank line after the last paragraph.
        step = max(d.ui_font.get_linesize(), s(26))
        self.page_size = max(1, (body.height-s(32))//step)
        self.maximum = max(0, len(rows)-self.page_size)
        self.offset = max(0, min(self.offset, self.maximum))
        for i, line in enumerate(rows[self.offset:self.offset+self.page_size]):
            d.screen.blit(d.ui_font.render(line, True, INK),
                          (left+s(20), body.y+s(16)+i*step))
        for key, title, x, enabled in (
                ('back', 'Back', left, True),
                ('up', 'Scroll up', left+width-s(290), self.offset > 0),
                ('down', 'Scroll down', left+width-s(140), self.offset < self.maximum)):
            box = pg.Rect(x, top+s(525), s(140), s(44))
            self.buttons[key] = box
            card(d, box, enabled=enabled)
            label = d.ui_font.render(title, True, INK if enabled else MUTED)
            d.screen.blit(label, label.get_rect(center=box.center))
        hint = 'Left/Right: topic | Up/Down / wheel: scroll | Enter / Esc: back'
        d.screen.blit(d.small_font.render(hint, True, MUTED), (left, top+s(587)))
        pg.display.flip()

    def handle(self, event):
        pg = self.display.pg
        if event.type == pg.QUIT:
            self.closed = self.done = True
        elif event.type == pg.MOUSEWHEEL:
            self.offset -= event.y*3
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            key = next((k for k, box in self.buttons.items() if box.collidepoint(event.pos)), None)
            if isinstance(key, int):
                self.select_topic(key)
            elif key == 'back':
                self.done = True
            elif key in ('up', 'down'):
                self.offset += -self.page_size if key == 'up' else self.page_size
        elif event.type == pg.KEYDOWN:
            if event.key in (pg.K_ESCAPE, pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                self.done = True
            elif event.key in (pg.K_LEFT, pg.K_RIGHT, pg.K_TAB):
                previous = event.key == pg.K_LEFT or (event.key == pg.K_TAB and getattr(event, 'mod', 0) & pg.KMOD_SHIFT)
                self.select_topic(self.topic+(-1 if previous else 1))
            elif event.key in (pg.K_UP, pg.K_DOWN, pg.K_PAGEUP, pg.K_PAGEDOWN, pg.K_HOME, pg.K_END):
                self.offset += {pg.K_UP: -1, pg.K_DOWN: 1, pg.K_PAGEUP: -self.page_size,
                                pg.K_PAGEDOWN: self.page_size, pg.K_HOME: -self.maximum,
                                pg.K_END: self.maximum}[event.key]
        self.offset = max(0, min(self.offset, self.maximum))

    def show(self):
        while not self.done:
            self.draw()
            for event in self.display.menu_events(self):
                self.handle(event)
                if self.done:
                    break
            self.display.clock.tick(60)
        return self.closed
