"""Screen-aware sizes for menus and suggested stimulus sizes; pure, no pygame.

Menus are designed in pixels for a 960x720 area. Up to 1440 px of screen height
they keep exactly those pixels, so existing displays look unchanged. Taller
screens scale up in quarter steps relative to 1440p; screens that cannot hold the
design scale down. Stimulus values (question size, spacing, ...) are measurement
settings. They are only ever suggested here, never changed automatically.
"""
import math

DESIGN_SIZE = (960, 720)
REFERENCE_HEIGHT = 1440
LEGACY_MAX_HEIGHT = 1440
MIN_SCALE, MAX_SCALE = .5, 4.
UI_SCALE_CHOICES = ('auto', '50', '75', '100', '125', '150', '175', '200', '250', '300', '400')
DEFAULT_STIMULUS = dict(font_size=32, spacing=32, calibration_radius_px=96, fixation_size_px=5)


def _floor(value, step):
    return round(math.floor(value / step + 1e-9) * step, 2)


def fit_scale(width, height):
    """Largest scale at which the design area still fits the screen."""
    return min(width / DESIGN_SIZE[0], height / DESIGN_SIZE[1])


def growth_scale(height):
    """1.0 up to 1440p; screen height / 1440 in quarter steps above."""
    if height <= LEGACY_MAX_HEIGHT:
        return 1.
    return min(MAX_SCALE, round(height / REFERENCE_HEIGHT * 4) / 4)


def auto_scale(width, height):
    return max(MIN_SCALE, _floor(min(growth_scale(height), fit_scale(width, height)), .05))


def resolve_scale(setting, width, height):
    """A saved 'auto' or percentage choice, never larger than what fits the screen."""
    try:
        requested = int(setting) / 100
    except (TypeError, ValueError):
        return auto_scale(width, height)
    return max(MIN_SCALE, min(requested, _floor(fit_scale(width, height), .05)))


def scaled(value, scale):
    result = round(value * scale)
    return max(1, result) if value > 0 else result


def available_scale_choices(width, height):
    """'auto' plus every manual choice this screen can show; larger ones would only repeat the maximum."""
    limit = _floor(fit_scale(width, height), .05)
    return ('auto',) + tuple(choice for choice in UI_SCALE_CHOICES[1:]
                             if MIN_SCALE <= int(choice) / 100 <= limit)


def suggested_stimulus(width, height):
    """Question size, spacing, calibration distance and fixation size for this screen.

    Returns None when the defaults already suit it. Keeping the same share of
    the screen height is only a starting point, not a physical-size guarantee.
    """
    factor = growth_scale(height)
    if factor <= 1:
        return None
    return {key: scaled(value, factor) for key, value in DEFAULT_STIMULUS.items()}


def screen_key(width, height):
    return f'{width}x{height}'
