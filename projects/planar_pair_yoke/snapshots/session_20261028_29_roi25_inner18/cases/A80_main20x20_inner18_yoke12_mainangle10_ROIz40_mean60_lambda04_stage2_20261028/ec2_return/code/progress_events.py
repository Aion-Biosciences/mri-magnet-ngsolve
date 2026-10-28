"""Best-effort stdout telemetry only; no solver or filesystem dependency."""
import datetime,json,time,os
_last_resource=0.

def notice(event,**data):
    global _last_resource
    try:
        row=dict(progress_schema=1,event=event,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),**data)
        if time.monotonic()-_last_resource>=5:
            try:
                import psutil
                p=psutil.Process(os.getpid());t=p.cpu_times()
                row['worker_resource']=dict(pid=p.pid,RSS_bytes=p.memory_info().rss,CPU_s=t.user+t.system,sampled_utc=row['utc'])
                _last_resource=time.monotonic()
            except Exception:pass
        print(json.dumps(row,allow_nan=False),flush=True)
        return True
    except Exception:
        # A broken display/pipe must not change numerical acceptance or state.
        return False

def metrics(record,floor_T):
    if record is None:return None
    mean=record.get('mean_B_T')
    return dict(evaluation=record.get('evaluation'),measured_utc=record.get('utc'),
        mean_mT=None if mean is None else mean*1000,
        center_mT=None if record.get('center_Bmag_T') is None else record['center_Bmag_T']*1000,
        mean_violation_mT=None if mean is None or floor_T is None else max(0.,floor_T-mean)*1000,
        mean_margin_mT=None if mean is None or floor_T is None else (mean-floor_T)*1000,
        residual_RMS_ppm=record.get('residual_RMS_ppm'),total_RMS_ppm=record.get('RMS_ppm'),
        weighted_RMS_ppm=record.get('weighted_RMS_ppm'),
        residual_RMS_mT=None if mean is None or record.get('residual_RMS_ppm') is None else mean*record['residual_RMS_ppm']/1000,
        total_RMS_mT=None if mean is None or record.get('RMS_ppm') is None else mean*record['RMS_ppm']/1000,
        mean_feasible=record.get('mean_field_feasible'),strength_feasible=record.get('strength_constraints_passed'))

def evaluation(record,best,floor_T,cached=False,evaluation_count=None):
    try:
        return notice('evaluation_complete',evaluation=record.get('evaluation') if evaluation_count is None else evaluation_count,phase=record.get('phase'),cached_state=bool(cached),
            current=metrics(record,floor_T),best_feasible=metrics(best,floor_T))
    except Exception:return False
