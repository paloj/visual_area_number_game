"""Menu and new-run starting preferences; never part of a saved test or trial record."""
from ui_scale import UI_SCALE_CHOICES

FEATURE_LABELS=dict(play='Play modes',measurement='Measurement modes',
                    analysis='Detailed analysis',technical='Technical settings')
INTERFACE_PRESETS={
    'standard':dict(play=True,measurement=True,analysis=True,technical=False),
    'play':dict(play=True,measurement=False,analysis=False,technical=False),
    'research':dict(play=False,measurement=True,analysis=True,technical=True),
}
PRESET_DETAILS=dict(standard='detailed',play='simple',research='research')
APP_DEFAULTS=dict(interface_preset='standard',feature_overrides={},
                  live_features='auto',streaming_tools=True,detail_level='detailed',
                  ui_scale='auto',size_suggestion_seen='',show_intro=True,
                  experience_profile='',quick_continue='auto')
EXPERIENCE_PROFILES=('gamer','research')
QUICK_CONTINUE_CHOICES=('auto','on','off')
LIVE_FEATURE_CHOICES=('auto','on','off')
DETAIL_LEVELS=('simple','detailed','research')


def validate_app_settings(values):
    values=values if isinstance(values,dict) else {}
    result={**APP_DEFAULTS,'feature_overrides':{}}
    for key,choices in (('interface_preset',tuple(INTERFACE_PRESETS)),
                        ('live_features',LIVE_FEATURE_CHOICES),('detail_level',DETAIL_LEVELS),
                        ('ui_scale',UI_SCALE_CHOICES),
                        ('experience_profile',('',*EXPERIENCE_PROFILES)),
                        ('quick_continue',QUICK_CONTINUE_CHOICES)):
        if values.get(key) in choices:result[key]=values[key]
    # Screen size the stimulus-size suggestion was last answered for, such as "3840x2160".
    seen=values.get('size_suggestion_seen')
    if isinstance(seen,str) and len(seen)<=20:result['size_suggestion_seen']=seen
    # Keep the existing storage key so saved sharing preferences remain compatible.
    if isinstance(values.get('streaming_tools'),bool):result['streaming_tools']=values['streaming_tools']
    if isinstance(values.get('show_intro'),bool):result['show_intro']=values['show_intro']
    overrides=values.get('feature_overrides')
    if isinstance(overrides,dict):
        result['feature_overrides']={k:v for k,v in overrides.items()
                                     if k in FEATURE_LABELS and isinstance(v,bool)}
    return result


def interface_features(app):
    app=validate_app_settings(app)
    return {**INTERFACE_PRESETS[app['interface_preset']],**app['feature_overrides']}


def select_interface_preset(app,preset):
    if preset not in INTERFACE_PRESETS:raise ValueError('Unknown interface preset')
    return {**validate_app_settings(app),'interface_preset':preset,'feature_overrides':{},
            'detail_level':PRESET_DETAILS[preset]}


def select_experience_profile(app,profile):
    """Set menu defaults; callers apply the starting mode only to new-run setup."""
    if profile not in EXPERIENCE_PROFILES:raise ValueError('Unknown experience profile')
    return {**select_interface_preset(app,'play' if profile=='gamer' else 'research'),
            'experience_profile':profile}


def starting_mode(app):
    return 'wall_break' if validate_app_settings(app)['experience_profile']=='gamer' else 'adaptive'


def quick_continue_visible(app):
    app=validate_app_settings(app)
    return app['quick_continue']=='on' or (app['quick_continue']=='auto' and app['experience_profile']=='gamer')


def live_features_active(app):
    """Live updates depend only on their own switch, never on audience or detail."""
    return validate_app_settings(app)['live_features']!='off'


def live_features_status(app):
    app=validate_app_settings(app)
    if live_features_active(app):return f'Live updates: {app["live_features"].title()} - ready'
    return 'Live updates: Off (change in Customize > Live)'
