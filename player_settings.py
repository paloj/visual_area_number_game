"""Small local preferences, separate from immutable session settings."""
import json
import os
from pathlib import Path
from advanced_settings import validate

PHYSICAL_FIELDS=('viewing_distance_cm','monitor_width_cm')


def load_preferences(path):
    if path is None:return {}
    try:
        data=json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(data,dict):return {}
    except (OSError,ValueError):return {}
    result={}
    if isinstance(data.get('name'),str):result['name']=data['name'].strip()[:40] or 'player'
    for key in PHYSICAL_FIELDS:
        if key in data:
            try:result[key]=validate({key:data[key]})[key]
            except (ValueError,TypeError):pass
    return result


def save_preferences(path,name,advanced):
    if path is None:return
    data=dict(version=1,name=name.strip()[:40] or 'player',
              **{key:advanced.get(key,'') for key in PHYSICAL_FIELDS})
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data,indent=2),encoding='utf-8')
    os.replace(temporary,path)
