"""Small local preferences, separate from immutable session settings."""
import json
import math
from pathlib import Path
from game_core import replace_file
from advanced_settings import (validate, DEFAULTS, validate_key_bindings, DEFAULT_KEY_BINDINGS,
                               APP_DEFAULTS, validate_app_settings)

ADVANCED_FIELDS=tuple(DEFAULTS)


def load_app_settings(path):
    """Presentation preferences, separate from test settings and results."""
    try:data=json.loads(Path(path).read_text(encoding='utf-8')) if path is not None else {}
    except (OSError,ValueError):data={}
    if isinstance(data,dict) and 'interface_preset' not in data:
        # Preserve the old effective choices once; new presets never control live updates.
        if data.get('detail_level') in ('simple','research'):
            data['feature_overrides']=dict(analysis=data['detail_level']!='simple',
                                           technical=data['detail_level']=='research')
        if (data.get('live_features','auto')=='auto' and data.get('detail_level')=='research'
                and data.get('streaming_tools') is not True):data['live_features']='off'
    return validate_app_settings({k:data.get(k) for k in APP_DEFAULTS} if isinstance(data,dict) else {})


def load_preferences(path):
    if path is None:return {}
    try:
        data=json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(data,dict):return {}
    except (OSError,ValueError):return {}
    result={}
    if type(data.get('spacing')) is int and data['spacing']>0:
        result['spacing']=data['spacing']
    if isinstance(data.get('name'),str):result['name']=data['name'].strip()[:40] or 'player'
    for key in ADVANCED_FIELDS:
        if key in data:
            try:result[key]=validate({key:data[key]})[key]
            except (ValueError,TypeError):pass
    # Migrate the former implicit 500 ms default once. Later explicit Fixed choices persist.
    if data.get('pacing_defaults_version',0)<1 and data.get('delay_mode')=='fixed' and data.get('delay_ms',500)==500:
        result['delay_mode']='auto'
    if 'key_bindings' in data:
        try:result['key_bindings']=validate_key_bindings(data['key_bindings'])
        except (ValueError,TypeError,AttributeError):pass
    # Individually valid values can still conflict, such as text matching the background.
    try:validate({**DEFAULTS,**{k:v for k,v in result.items() if k in DEFAULTS}})
    except ValueError:result={k:v for k,v in result.items() if k not in DEFAULTS}
    return result


def load_controller_bindings(path):
    from input_actions import DEFAULT_CONTROLLER_BINDINGS,validate_controller_bindings
    try:
        data=json.loads(Path(path).read_text(encoding='utf-8')) if path is not None else {}
        return validate_controller_bindings(data.get('controller_bindings',{}))
    except (OSError,ValueError,TypeError,AttributeError):return dict(DEFAULT_CONTROLLER_BINDINGS)


def load_key_bindings(path):
    return load_preferences(path).get('key_bindings',dict(DEFAULT_KEY_BINDINGS))


def load_exposure_profiles(path):
    if path is None:return {}
    try:
        data=json.loads(Path(path).read_text(encoding='utf-8'))
        profiles=data.get('exposure_profiles',{}) if isinstance(data,dict) else {}
    except (OSError,ValueError):
        return {}
    if not isinstance(profiles,dict):return {}
    result={}
    for key,profile in profiles.items():
        if not isinstance(key,str) or not isinstance(profile,dict):continue
        valid={}
        for field in ('manual_ms','calibrated_ms'):
            value=profile.get(field)
            if type(value) in (int,float) and math.isfinite(value) and 0<value<=60000:
                valid[field]=value
        if valid:result[key]=valid
    return result


def save_monitor_exposure(path, monitor_id, field, value):
    if path is None or not monitor_id:return False
    if field not in ('manual_ms','calibrated_ms'):
        raise ValueError('Unknown exposure preference.')
    if value is not None and (type(value) not in (int,float) or not math.isfinite(value) or not 0<value<=60000):
        raise ValueError('Invalid exposure preference.')
    path=Path(path)
    try:
        data=json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data,dict):raise ValueError('Invalid player preferences.')
    except (FileNotFoundError,ValueError,UnicodeError):
        data={}
    profiles=load_exposure_profiles(path)
    profile=profiles.setdefault(monitor_id,{})
    if value is None:profile.pop(field,None)
    else:profile[field]=value
    if field=='calibrated_ms':profile.pop('manual_ms',None)
    data['exposure_profiles']=profiles
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data,indent=2),encoding='utf-8')
    replace_file(temporary,path)
    return True


def remember_calibrated_exposure(display, session, path):
    timing=getattr(display,'timing',session.get('display_settings',{}))
    return save_monitor_exposure(Path(path).parent/'player_settings.json',
                                 timing.get('monitor_id'),'calibrated_ms',session['exposure_ms'])


def save_preferences(path,name,advanced,key_bindings=None,app=None,spacing=None,controller_bindings=None):
    """Save preferences; app settings already on disk are kept unless new ones are supplied."""
    if path is None:return
    app=validate_app_settings(app) if app is not None else load_app_settings(path)
    data=dict(version=1,pacing_defaults_version=1,name=name.strip()[:40] or 'player',
              **{key:advanced.get(key,DEFAULTS[key]) for key in ADVANCED_FIELDS},
              key_bindings=validate_key_bindings(key_bindings or DEFAULT_KEY_BINDINGS),**app)
    if spacing is None:spacing=load_preferences(path).get('spacing')
    if type(spacing) is int and spacing>0:data['spacing']=spacing
    from input_actions import validate_controller_bindings
    data['controller_bindings']=validate_controller_bindings(controller_bindings) if controller_bindings is not None else load_controller_bindings(path)
    profiles=load_exposure_profiles(path)
    if profiles:data['exposure_profiles']=profiles
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data,indent=2),encoding='utf-8')
    replace_file(temporary,path)

