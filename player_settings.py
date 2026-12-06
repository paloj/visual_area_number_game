"""Small local preferences, separate from immutable session settings."""
import json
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
    if 'key_bindings' in data:
        try:result['key_bindings']=validate_key_bindings(data['key_bindings'])
        except (ValueError,TypeError,AttributeError):pass
    # Individually valid values can still conflict, such as text matching the background.
    try:validate({**DEFAULTS,**{k:v for k,v in result.items() if k in DEFAULTS}})
    except ValueError:result={k:v for k,v in result.items() if k not in DEFAULTS}
    return result


def load_key_bindings(path):
    return load_preferences(path).get('key_bindings',dict(DEFAULT_KEY_BINDINGS))


def save_preferences(path,name,advanced,key_bindings=None,app=None,spacing=None):
    """Save preferences; app settings already on disk are kept unless new ones are supplied."""
    if path is None:return
    app=validate_app_settings(app) if app is not None else load_app_settings(path)
    data=dict(version=1,name=name.strip()[:40] or 'player',
              **{key:advanced.get(key,DEFAULTS[key]) for key in ADVANCED_FIELDS},
              key_bindings=validate_key_bindings(key_bindings or DEFAULT_KEY_BINDINGS),**app)
    if spacing is None:spacing=load_preferences(path).get('spacing')
    if type(spacing) is int and spacing>0:data['spacing']=spacing
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data,indent=2),encoding='utf-8')
    replace_file(temporary,path)

