"""Frame planning and software timing diagnostics; never a photon measurement."""
import ctypes
from ctypes import wintypes
import hashlib
import math
import os
from pathlib import Path
import statistics


def monitor_identity(pg):
    """Return a hashed Windows monitor interface ID, or None when ambiguous."""
    if os.name != 'nt':
        return None
    class MonitorInfo(ctypes.Structure):
        _fields_=[('size',wintypes.DWORD),('monitor',wintypes.RECT),('work',wintypes.RECT),
                  ('flags',wintypes.DWORD),('device',wintypes.WCHAR*32)]
    class DisplayDevice(ctypes.Structure):
        _fields_=[('size',wintypes.DWORD),('name',wintypes.WCHAR*32),
                  ('description',wintypes.WCHAR*128),('flags',wintypes.DWORD),
                  ('device_id',wintypes.WCHAR*128),('device_key',wintypes.WCHAR*128)]
    try:
        window=pg.display.get_wm_info().get('window')
        if not window:return None
        user32=ctypes.windll.user32
        user32.MonitorFromWindow.argtypes=[wintypes.HWND,wintypes.DWORD]
        user32.MonitorFromWindow.restype=wintypes.HANDLE
        user32.GetMonitorInfoW.argtypes=[wintypes.HANDLE,ctypes.POINTER(MonitorInfo)]
        user32.GetMonitorInfoW.restype=wintypes.BOOL
        user32.EnumDisplayDevicesW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,
                                             ctypes.POINTER(DisplayDevice),wintypes.DWORD]
        user32.EnumDisplayDevicesW.restype=wintypes.BOOL
        monitor=user32.MonitorFromWindow(window,0)
        info=MonitorInfo();info.size=ctypes.sizeof(info)
        if not monitor or not user32.GetMonitorInfoW(monitor,ctypes.byref(info)):
            return None
        identities=[]
        index=0
        while True:
            device=DisplayDevice();device.size=ctypes.sizeof(device)
            if not user32.EnumDisplayDevicesW(info.device,index,ctypes.byref(device),1):
                break
            if device.flags & 1 and device.device_id:
                identities.append(device.device_id.casefold())
            index+=1
        if len(identities)!=1:return None
        return hashlib.sha256(identities[0].encode('utf-8')).hexdigest()
    except (AttributeError,OSError,pg.error):
        return None


def display_metadata(pg):
    result = dict(driver=pg.display.get_driver(),pygame_version=pg.version.ver,
                  sdl_version=list(pg.get_sdl_version()),window_size=list(pg.display.get_window_size()),
                  desktop_sizes=[list(s) for s in pg.display.get_desktop_sizes()],
                  refresh_hz=None,monitor_name=None,monitor_id=monitor_identity(pg),
                  renderer=None,renderer_vsync=None)
    errors=[]
    try:
        refresh=pg.display.get_current_refresh_rate()
        result['refresh_hz']=refresh if isinstance(refresh,(int,float)) and math.isfinite(refresh) and refresh>0 else None
        result['refresh_source']='pygame.display.get_current_refresh_rate'
    except (AttributeError,OSError,pg.error) as error:
        errors.append('refresh: '+str(error))
    try:
        result['renderer_vsync']=bool(pg.display.is_vsync())
        result['vsync_source']='pygame.display.is_vsync'
    except (AttributeError,OSError,pg.error) as error:
        errors.append('vsync: '+str(error))
    if errors:result['metadata_error']='; '.join(errors)
    # Use the same SDL library as Pygame, not an unrelated system installation.
    if os.name!='nt':return result
    library=Path(pg.__file__).parent/'SDL2.dll'
    if not library.exists():return result
    class Mode(ctypes.Structure):
        _fields_=[('format',ctypes.c_uint32),('w',ctypes.c_int),('h',ctypes.c_int),
                  ('refresh_rate',ctypes.c_int),('driverdata',ctypes.c_void_p)]
    class RendererInfo(ctypes.Structure):
        _fields_=[('name',ctypes.c_char_p),('flags',ctypes.c_uint32),
                  ('num_texture_formats',ctypes.c_uint32),('texture_formats',ctypes.c_uint32*16),
                  ('max_texture_width',ctypes.c_int),('max_texture_height',ctypes.c_int)]
    try:
        from pygame._sdl2.video import Window
        window_id=Window.from_display_module().id
        sdl=ctypes.CDLL(str(library))
        sdl.SDL_GetWindowFromID.argtypes=[ctypes.c_uint32];sdl.SDL_GetWindowFromID.restype=ctypes.c_void_p
        sdl.SDL_GetWindowDisplayIndex.argtypes=[ctypes.c_void_p];sdl.SDL_GetWindowDisplayIndex.restype=ctypes.c_int
        sdl.SDL_GetCurrentDisplayMode.argtypes=[ctypes.c_int,ctypes.POINTER(Mode)]
        sdl.SDL_GetDisplayName.argtypes=[ctypes.c_int];sdl.SDL_GetDisplayName.restype=ctypes.c_char_p
        sdl.SDL_GetRenderer.argtypes=[ctypes.c_void_p];sdl.SDL_GetRenderer.restype=ctypes.c_void_p
        sdl.SDL_GetRendererInfo.argtypes=[ctypes.c_void_p,ctypes.POINTER(RendererInfo)]
        window=sdl.SDL_GetWindowFromID(window_id)
        index=sdl.SDL_GetWindowDisplayIndex(window)
        if index>=0:
            result['display_index']=index
            name=sdl.SDL_GetDisplayName(index)
            result['monitor_name']=name.decode('utf-8',errors='replace') if name else None
            mode=Mode()
            if sdl.SDL_GetCurrentDisplayMode(index,ctypes.byref(mode))==0:
                if 'refresh_source' not in result:
                    result['refresh_hz']=mode.refresh_rate if mode.refresh_rate>0 else None
                    result['refresh_source']='SDL_GetCurrentDisplayMode'
                result['display_resolution']=[mode.w,mode.h]
        renderer=sdl.SDL_GetRenderer(window)
        if renderer:
            info=RendererInfo()
            if sdl.SDL_GetRendererInfo(renderer,ctypes.byref(info))==0:
                result['renderer']=info.name.decode('utf-8',errors='replace')
                if 'vsync_source' not in result:
                    result['renderer_vsync']=bool(info.flags & 4)  # SDL_RENDERER_PRESENTVSYNC
                    result['vsync_source']='SDL_GetRendererInfo'
    except (OSError,AttributeError,ImportError,pg.error) as error:
        result['metadata_error']=str(error)
    return result


def assess_refresh(intervals_ms, refresh_hz, vsync_requested, renderer_vsync, strict=False):
    """Relaxed accepts occasional late/early timestamp pairs when median and mean match the refresh."""
    median=statistics.median(intervals_ms) if intervals_ms else None
    expected=1000/refresh_hz if refresh_hz and refresh_hz>0 else None
    if strict:
        stable=bool(expected and intervals_ms and all(abs(t-expected)<=expected*.25 for t in intervals_ms))
    else:
        stable=bool(expected and intervals_ms and abs(median-expected)<=expected*.1
                    and abs(statistics.fmean(intervals_ms)-expected)<=expected*.1)
    verified=bool(stable and vsync_requested and renderer_vsync)
    return dict(sync_verified=verified,verification='software cadence only; physical display timing unverified',
                frame_ms=expected,median_present_interval_ms=median,
                probe_intervals_ms=[round(t,4) for t in intervals_ms],
                timing_status='refresh_aligned' if verified else 'unverified')


def exposure_plan(requested_ms, timing):
    frame=timing.get('planning_frame_ms',timing.get('frame_ms'))
    if timing.get('planning_sync_verified',timing.get('sync_verified')) and frame:
        count=max(1,math.floor(requested_ms/frame+.5))
        return dict(exposure_frames=count,planned_exposure_ms=count*frame)
    return dict(exposure_frames=None,planned_exposure_ms=float(requested_ms))


def exposure_alternatives(requested_ms, timing, tolerance_ms=0.5):
    """Nearest whole-frame exposures when the request cannot be shown accurately, else None."""
    frame=timing.get('frame_ms')
    if not (timing.get('sync_verified') and frame):return None
    planned=exposure_plan(requested_ms,timing)['planned_exposure_ms']
    if abs(planned-requested_ms)<=tolerance_ms:return None
    below=math.floor(requested_ms/frame)
    return dict(planned=planned,lower=below*frame if below>=1 else None,upper=(below+1)*frame)


def trial_quality(timing, intervals, frames, actual_ms, planned_ms, onset_interval=None, strict=False):
    """Flag trials with timing problems.

    Relaxed (default) tolerates software timestamp jitter and unverified sync, and flags only
    clear failures: a skipped refresh or an exposure off by more than about a frame.
    Strict flags unverified sync and any deviation from the refresh cadence.
    """
    flags=[]
    if strict and not timing.get('sync_verified'):flags.append('refresh_sync_unverified')
    frame=timing.get('frame_ms')
    if frames and frame:
        if any(t>frame*(1.5 if strict else 2.5) for t in intervals):flags.append('missed_refresh')
        if strict:
            if any(t<frame*.5 for t in intervals):flags.append('presentation_not_refresh_aligned')
            if onset_interval is not None and abs(onset_interval-frame)>frame*.5:
                flags.append('onset_interval_unstable')
        if abs(actual_ms-planned_ms)>frame*(.5 if strict else 1.5):flags.append('exposure_duration_mismatch')
    elif abs(actual_ms-planned_ms)>(5 if strict else max(5,1.5*(frame or 0))):flags.append('software_timer_overrun')
    return dict(timing_reliable=not flags,timing_flags=flags,
                software_exposure_ms=round(actual_ms,4),
                max_present_interval_ms=round(max(intervals),4) if intervals else None,
                onset_interval_ms=round(onset_interval,4) if onset_interval is not None else None)


def calibration_durations(timing, minimum_ms=150, minimum_frames=2):
    if not timing.get('sync_verified'):return [150,250,350,500,750,1000]
    floor=max(minimum_ms,minimum_frames*timing['frame_ms'])
    values=[10,20,33,50,75,100,150,250,350,500,750,1000,floor]
    durations={exposure_plan(v,timing)['planned_exposure_ms'] for v in values if v>=floor}
    durations.add(math.ceil(floor/timing['frame_ms']-1e-9)*timing['frame_ms'])
    return sorted(v for v in durations if v>=floor-1e-6 and v<=1000+1e-6)


def persistent_deviation(session):
    """Return a warning after 10 large deviations in a fresh 20-answer window."""
    state=session.get('timing_warning_state',{})
    rows=session['trials'][state.get('window_start',0):]
    rows=[r for r in rows if isinstance(r.get('actual_exposure_ms'),(int,float))
          and isinstance(r.get('planned_exposure_ms'),(int,float))][-20:]
    if len(rows)<20:return None
    bad=[r for r in rows if abs(r['actual_exposure_ms']-r['planned_exposure_ms'])
         >=max(20,.15*r['planned_exposure_ms'])]
    if len(bad)<10:return None
    severity=statistics.median(abs(r['actual_exposure_ms']-r['planned_exposure_ms']) for r in bad)
    # Acknowledging a warning suppresses similar errors, but not a doubling in severity.
    if severity<2*state.get('acknowledged_ms',0):return None
    return dict(count=len(bad),severity_ms=severity,
                requested_ms=statistics.mean(r.get('exposure_ms',r['planned_exposure_ms']) for r in rows),
                planned_ms=statistics.mean(r['planned_exposure_ms'] for r in rows),
                actual_ms=statistics.mean(r['actual_exposure_ms'] for r in rows))


def check_persistent_timing(display,session,path):
    from game_core import save_session
    warning=persistent_deviation(session)
    if warning is None or not getattr(display,'on_pause',None):return
    session['pending_timing_warning']=warning
    save_session(path,session)
    display.on_pause()
    session.pop('pending_timing_warning',None)
    session['timing_warning_state']=dict(window_start=len(session['trials']),
                                        acknowledged_ms=warning['severity_ms'])
    save_session(path,session)
