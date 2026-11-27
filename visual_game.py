"""Run the revised visual-area game. The original numberadding.py is preserved."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import random
import re
import time

from game_core import (SCHEMA_VERSION, adaptive_layout, adaptive_pair, layout,
                       trial_budget, choose_exposure, load_session,
                       make_schedule, measured_trials, question, save_session,
                       write_heatmap, export_heatmaps, question_text, QuitGame, PauseGame)

PRACTICE_DURATIONS = [1000, 750, 500, 350, 250, 150]
PRACTICE_COUNT = 10


class Display:
    def __init__(self, windowed=False, size=None):
        import pygame
        self.pg = pygame
        pygame.init()
        pygame.key.set_repeat()
        if windowed:
            self.screen = pygame.display.set_mode(size or (1280, 900))
        else:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        self.width, self.height = self.screen.get_size()
        pygame.display.set_caption("Visual area number game")
        self.font = pygame.font.Font(None, 32)
        self.ui_font = pygame.font.Font(None, 26)
        self.clock = pygame.time.Clock()
        self.on_pause = None
        self.digit_keys = {getattr(pygame, f'K_{n}'): n for n in range(10)}
        self.digit_keys.update({getattr(pygame, f'K_KP{n}'): n for n in range(10)})
        pygame.mouse.set_visible(False)

    def events(self):
        pg = self.pg
        events = pg.event.get()
        for event in events:
            if event.type == pg.QUIT or (event.type == pg.KEYDOWN and
                                         event.key in (pg.K_ESCAPE, pg.K_q)):
                raise QuitGame
            if event.type == pg.KEYDOWN and event.key in (pg.K_p, pg.K_h):
                raise PauseGame(open_report=event.key == pg.K_h)
            # Pause and retry instead of including time spent outside the game.
            if event.type == pg.WINDOWFOCUSLOST:
                raise PauseGame
        return events

    def clear(self):
        self.screen.fill((12, 18, 28))

    def fixation(self):
        pg = self.pg
        x, y = self.width // 2, self.height // 2
        pg.draw.line(self.screen, (120, 130, 145), (x-5, y), (x+5, y), 1)
        pg.draw.line(self.screen, (120, 130, 145), (x, y-5), (x, y+5), 1)

    def release_keys(self):
        # Drain pending presses and require release before another screen/trial.
        while True:
            self.events()
            if not any(self.pg.key.get_pressed()):
                return
            self.clock.tick(240)

    def message(self, lines):
        while True:
            try:
                return self._message(lines)
            except PauseGame as pause:
                if self.on_pause is None:
                    raise
                self.on_pause(pause.open_report)

    def _message(self, lines):
        self.release_keys()
        self.clear()
        for i, line in enumerate(lines):
            surface = self.ui_font.render(line, True, (225, 232, 243))
            self.screen.blit(surface, surface.get_rect(
                center=(self.width // 2, self.height // 2 + (i-len(lines)/2)*34)))
        self.pg.display.flip()
        while True:
            if any(e.type == self.pg.KEYDOWN and e.key == self.pg.K_SPACE
                   for e in self.events()):
                self.release_keys()
                return
            self.clock.tick(120)

    def trial(self, target, exposure_ms, timeout_ms, phase, number):
        while True:
            try:
                return self._trial(target, exposure_ms, timeout_ms, phase, number)
            except PauseGame as pause:
                if self.on_pause is None:
                    raise
                self.on_pause(pause.open_report)

    def _trial(self, target, exposure_ms, timeout_ms, phase, number):
        pg = self.pg
        self.release_keys()
        self.clear()
        self.fixation()
        pg.display.flip()
        end = time.perf_counter() + .5
        while time.perf_counter() < end:
            self.events()  # Responses before onset are ignored.
            self.clock.tick(240)
        self.release_keys()
        shown_question = question_text(target)
        text = self.font.render(shown_question, True, (245, 245, 245))
        self.clear()
        if target["kind"] == "peripheral":
            self.fixation()
        self.screen.blit(text, text.get_rect(center=(target["x"], target["y"])))
        pg.display.flip()
        onset = time.perf_counter()
        response, outcome, rt = None, None, None
        actual = None
        while True:
            now = time.perf_counter()
            elapsed = (now-onset)*1000
            if actual is None and elapsed >= exposure_ms:
                self.clear()
                self.fixation()
                pg.display.flip()
                actual = (time.perf_counter()-onset)*1000
            for event in self.events():
                if event.type != pg.KEYDOWN or outcome is not None:
                    continue
                if elapsed >= timeout_ms:
                    continue
                if event.key in self.digit_keys:
                    response = self.digit_keys[event.key]
                    outcome = "answer"
                elif event.key == pg.K_SPACE:
                    outcome = "unsure"
                else:
                    continue
                rt = (time.perf_counter()-onset)*1000
            if outcome is None and elapsed >= timeout_ms:
                outcome, rt = "timeout", timeout_ms
            # Keep exposure fixed even if the player answers early.
            if actual is not None and outcome is not None:
                break
            self.clock.tick(240)
        return dict(trial=number, phase=phase, **target, exposure_ms=exposure_ms,
                    question_text=shown_question,
                    actual_exposure_ms=round(actual, 3), response=response,
                    outcome=outcome, correct=outcome == "answer" and
                    response == target["a"]+target["b"], response_ms=round(rt, 3))

    def close(self):
        self.pg.mouse.set_visible(True)
        self.pg.quit()


def practice(display, session, path):
    blocks = []
    rng = random.Random()
    for duration in PRACTICE_DURATIONS:
        rows = [r for r in session["trials"]
                if r["phase"] == "practice" and r["exposure_ms"] == duration]
        if len(rows) < PRACTICE_COUNT:
            display.message([f"Central practice: {duration} ms exposure",
                             "Keep looking at the center. Answer with 0-9. Z means zero.",
                             "Space during a question = couldn't tell. Q or Esc = save and exit.",
                             "Press Space to begin."])
        while len(rows) < PRACTICE_COUNT:
            a, b = question(rng, allow_zero=session.get("question_pool", "legacy") != "nonzero")
            columns, rows_count = layout(session)
            target = dict(kind="center", cell=rows_count//2*columns+columns//2,
                          x=display.width//2, y=display.height//2, a=a, b=b,
                          zero_symbol=session.get('zero_symbol','0'))
            row = display.trial(target, duration, session["timeout_ms"],
                                "practice", len(session["trials"])+1)
            rows.append(row)
            session["trials"].append(row)
            save_session(path, session)
        blocks.append(dict(exposure_ms=duration, count=len(rows),
                           correct=sum(r["correct"] for r in rows)))
        if blocks[-1]["correct"] < 9:
            break
    session["practice_blocks"] = blocks
    session["exposure_ms"] = choose_exposure(blocks)
    if session["exposure_ms"] is None:
        session["status"] = "practice_incomplete"
        save_session(path, session)
        display.message(["Practice did not reach 9/10 correct at 1000 ms.",
                         "No measured test has started. Results have been saved.",
                         "Start a new session to try again. Press Space to exit."])
        return False
    save_session(path, session)
    return True


def run(args):
    session = load_session(args.resume) if args.resume else None
    display = None
    path = Path(args.resume) if args.resume else None
    try:
        display = Display(args.windowed, (session["width"], session["height"])
                          if session and args.windowed else None)
        if session:
            if (display.width, display.height) != (session["width"], session["height"]):
                raise ValueError("Resume requires the original display resolution")
            if session["status"] == "practice_incomplete":
                raise ValueError("This session did not pass practice. Start a new session.")
        else:
            if not getattr(args, "no_menu", False):
                from start_menu import StartMenu
                settings = StartMenu(display, args).show()
                if settings is None:
                    return
                for key, value in settings.items():
                    setattr(args, key, value)
            seed = args.seed if args.seed is not None else random.SystemRandom().randrange(2**32)
            sizes = [display.font.size(question_text(dict(a=a,b=b,zero_symbol='Z')))
                     for a in range(10) for b in range(10-a)]
            if args.sampling == "adaptive":
                geometry = adaptive_layout(display.width, display.height,
                                           max(s[0] for s in sizes), max(s[1] for s in sizes),
                                           args.spacing)
                schedule = []
            else:
                geometry = {}
                schedule = make_schedule(display.width, display.height,
                                         max(s[0] for s in sizes), max(s[1] for s in sizes),
                                         args.repeats, seed, args.grid, allow_zero=True, zero_symbol='Z')
            session = dict(schema_version=SCHEMA_VERSION, player=args.name,
                           created_at=datetime.now(timezone.utc).isoformat(),
                           width=display.width, height=display.height,
                           grid=args.grid, repeats=args.repeats, seed=seed,
                           font_size=32, fixation_ms=500, timeout_ms=args.timeout * 1000,
                           exposure_ms=(args.exposure_ms or 150) if args.skip_practice else None,
                           practice_skipped=args.skip_practice,
                           status="measurement" if args.skip_practice else "practice", schedule=schedule,
                           sampling=args.sampling, **geometry,
                           adaptive_version=2, question_pool="zero_z", zero_symbol="Z",
                           trial_budget=args.questions if args.sampling == "adaptive" else len(schedule),
                           trials=[])
            safe_name = re.sub(r'[^A-Za-z0-9_-]', '_', args.name)[:60] or "player"
            path = Path(args.output) / (safe_name + "_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".json")
            save_session(path, session)
        from pause_menu import pause_session
        display.on_pause = lambda open_report=False: pause_session(display, session, path, open_report)
        if len(measured_trials(session)) == trial_budget(session) or session["status"] == "no_peripheral_success":
            print("Session already ended:", write_heatmap(path, session))
            return
        display.message(["Visual area number game",
                         "Keep your eyes on the center, including for peripheral questions.",
                         "Answer the addition with 0-9. Space = couldn't tell.",
                         "Z represents zero: Z+4 = 4, Z+Z = 0. Use the normal 0 key.",
                         "P pauses. H opens your heatmap. Q or Esc saves and exits.",
                         "Switching away from the game pauses it automatically.",
                         "Use the same screen, seating distance and posture when resuming.",
                         "Press Space to continue."])
        if session["exposure_ms"] is None and not practice(display, session, path):
            return
        session["status"] = "measurement"
        save_session(path, session)
        adaptive = session.get("sampling") == "adaptive"
        description = (f'Starting {session["spacing"]} pixels from center, then expanding after successes.'
                       if adaptive else f'{session["grid"]} x {session["grid"]} grid.')
        display.message([f'Exposure fixed at {session["exposure_ms"]} ms for this session.',
                         description,
                         f'Up to {trial_budget(session)} measured questions; save and stop whenever needed.',
                         "Questions alternate center, then peripheral. Breaks every 48 questions.",
                         "Press Space to begin or resume."])
        start = len(measured_trials(session))
        no_success = False
        for index in range(start, trial_budget(session)):
            if index > start and index % 48 == 0:
                write_heatmap(path, session)
                recent_center = [r for r in measured_trials(session)[-48:] if r["kind"] == "center"]
                acc = sum(r["correct"] for r in recent_center) / len(recent_center)
                display.message([f'Break: {index}/{trial_budget(session)} questions recorded.',
                                 f'Recent center accuracy: {acc:.0%}.',
                                 "Consider a longer break if keeping focus is difficult." if acc < .8 else "Rest your eyes before continuing.",
                                 "Progress and a partial heatmap are saved.",
                                 "Press Space when ready, or Q to save and exit."])
            if adaptive and index == len(session["schedule"]):
                pair = adaptive_pair(session)
                if not pair:
                    no_success = not any(r["correct"] for r in measured_trials(session)
                                         if r["kind"] == "peripheral")
                    break
                session["schedule"].extend(pair)
                save_session(path, session)  # Preserve the next pair across interruption.
            row = display.trial(session["schedule"][index], session["exposure_ms"],
                                session["timeout_ms"], "measurement", len(session["trials"])+1)
            session["trials"].append(row)
            save_session(path, session)
        session["status"] = "no_peripheral_success" if no_success else "complete"
        save_session(path, session)
        write_heatmap(path, session)
        if no_success:
            display.message(["No peripheral successes in 24 nearby attempts. Results saved.",
                             "The transition is not resolved with these settings.",
                             "Try a new session with closer spacing or a different exposure setup.",
                             "Press Space to exit."])
        else:
            display.message(["Session complete. Results and heatmap saved.",
                             "Press Space to exit."])
    except QuitGame:
        if session and path:
            if session["status"] not in ("complete", "practice_incomplete", "no_peripheral_success"):
                session["status"] = "paused"
            save_session(path, session)
    finally:
        if display:
            display.close()
        if session and path and path.exists():
            print("Session:", path.resolve())
            svg, png = export_heatmaps(path, session)
            print("Heatmap:", svg.resolve())
            print("PNG:", png.resolve())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="player")
    parser.add_argument("--grid", type=int, default=9, help="Uniform mode only: odd grid size, default 9")
    parser.add_argument("--repeats", type=int, default=10, help="Maximum answers per location (minimum 3 in adaptive mode)")
    parser.add_argument("--sampling", choices=("adaptive", "uniform"), default="adaptive",
                        help="Start near center and expand (default), or use the original balanced grid")
    parser.add_argument("--spacing", type=int, default=32, help="Pixels between adaptive sampling locations (default 32)")
    parser.add_argument("--questions", type=int, default=1600, help="Adaptive mode: even measured-question budget, including center trials")
    parser.add_argument("--timeout", type=float, default=5, help="Response deadline from onset, in seconds (minimum 2)")
    parser.add_argument("--skip-practice", action="store_true",
                        help="Start measurement directly, using 150 ms unless --exposure-ms is supplied")
    parser.add_argument("--exposure-ms", type=int,
                        help="Fixed exposure with --skip-practice, in milliseconds")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--output", default=str(Path(__file__).parent / "saves"))
    parser.add_argument("--windowed", action="store_true")
    parser.add_argument("--no-menu", action="store_true", help="Start directly with command-line settings")
    parser.add_argument("--resume", type=Path, help="Resume a new-format JSON session")
    parser.add_argument("--report", type=Path, help="Generate an SVG from a new-format JSON session without opening the game")
    args = parser.parse_args()
    if args.report:
        for report in export_heatmaps(args.report, load_session(args.report)):
            print(report.resolve())
        return
    if args.grid < 3 or args.grid % 2 == 0 or args.repeats < 1:
        parser.error("--grid must be odd and at least 3; --repeats must be positive")
    if not args.resume and args.sampling == "adaptive" and (args.repeats < 3 or args.spacing < 1):
        parser.error("Adaptive sampling requires --repeats of at least 3 and positive --spacing")
    if args.questions < 2 or args.questions % 2:
        parser.error("--questions must be a positive even number")
    if not 2 <= args.timeout <= 60:
        parser.error("--timeout must be between 2 and 60 seconds")
    if args.resume and (args.skip_practice or args.exposure_ms is not None):
        parser.error("Resume uses saved practice and exposure settings; start a new session to skip practice")
    if args.exposure_ms is not None and not args.skip_practice:
        parser.error("--exposure-ms requires --skip-practice")
    if args.exposure_ms is not None and not 1 <= args.exposure_ms <= args.timeout * 1000:
        parser.error("--exposure-ms must be positive and no longer than the response timeout")
    try:
        run(args)
    except (ValueError, OSError, ImportError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
