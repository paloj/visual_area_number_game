"""Shared menu palette and card treatment, independent of stimulus colors."""
BG = (12, 18, 28)
PANEL = (29, 42, 60)
INK = (225, 232, 243)
MUTED = (160, 178, 200)
TEAL = (65, 210, 190)
PRIMARY = (38, 121, 111)
DISABLED = (19, 27, 38)


def card(display, rect, *, selected=False, primary=False, enabled=True):
    pg = display.pg
    color = PRIMARY if primary and enabled else PANEL if enabled else DISABLED
    radius = display.px(7)
    pg.draw.rect(display.screen, color, rect, border_radius=radius)
    if selected and enabled:
        pg.draw.rect(display.screen, TEAL, rect, max(1, display.px(2)), border_radius=radius)
