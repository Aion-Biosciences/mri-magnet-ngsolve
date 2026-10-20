"""Durable, fail-closed lifecycle for a single optimization run."""
from pathlib import Path
import json,math,copy,traceback
import numpy as np
from shape_safety import coefficient_thickness,ShapeSafetyError

def json_value(value):
    if isinstance(value,np.ndarray):return json_value(value.tolist())
    if isinstance(value,np.generic):return json_value(value.item())
    if isinstance(value,float) and not math.isfinite(value):return str(value)
    if isinstance(value,dict):return {str(k):json_value(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [json_value(v) for v in value]
    return value

def write_json(path,value):
    path=Path(path);temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(json_value(value),indent=2,allow_nan=False),encoding='utf-8');temp.replace(path)

class RunRecorder:
    def __init__(self,directory,u49,M49,method,radius_mm=40.,H_mm=25.,initial_thickness_mm=5.):
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=False)
        self.radius_mm=radius_mm;self.H_mm=H_mm;self.initial_thickness_mm=float(initial_thickness_mm);self.back_z_mm=-self.initial_thickness_mm;self.u49=np.asarray(u49);self.M49=np.asarray(M49);self.current=None
        self.last_valid=None;self.best_valid=None;self.best_feasible=None;self.fatal_error=None;self.failed_candidate=None;self.count=0
        self.base={'run_id':self.directory.name,'method':method,'physical_thickness_constraint':'t>=0 mm, unchanged','stop_policy':'Any zero/roundoff-ambiguous or negative thickness candidate terminates the entire run as FAILED. No clipping, penalty continuation, or success conversion.','best_valid_definition':'Lowest J among successfully solved positive-thickness supported shapes, including finite-difference probes.','best_feasible_definition':'Lowest J among valid shapes also satisfying gradient<=1e-10 T/m.','last_valid_definition':'Last successfully solved supported shape; feasibility is recorded separately.'}
        write_json(self.directory/'status.json',{**self.base,'status':'RUNNING','optimizer_success':False})

    def prepare(self,p,phase):
        self.raise_if_failed();values=np.asarray(p,float);self.count+=1
        self.current={'evaluation_index':self.count,'phase':phase,'p_mm':values.tolist()}
        check=coefficient_thickness(values,self.M49,self.u49,R=self.radius_mm,back_z_mm=self.back_z_mm);self.current['thickness_check']=check
        if values.shape==(10,) and np.isfinite(values).all():
            self.current['profile']={'r_mm':(self.radius_mm*self.u49).tolist(),'front_z_mm':(self.M49@values).tolist(),'back_z_mm':self.back_z_mm,'ROI_center_H_mm':self.H_mm}
        if check['action']!='solve':
            error=ShapeSafetyError(check);self.fail(error);raise error
        return check

    def raise_if_failed(self):
        if self.fatal_error is not None:raise self.fatal_error

    def snapshot(self,name,value):
        write_json(self.directory/(name+'.json'),value)
        if value and 'profile' in value:
            profile=value['profile'];front=np.asarray(profile['front_z_mm'])
            np.savetxt(self.directory/(name+'_profile.csv'),np.c_[profile['r_mm'],front,front-profile['back_z_mm']],delimiter=',',header='r_mm,front_z_mm,thickness_mm',comments='',fmt='%.17g')

    def valid(self,metrics):
        self.raise_if_failed()
        if not all(np.isfinite(metrics[k]) for k in ['J','rms_ppm','center_T','gradient_T_m']) or metrics['center_T']<=0:raise ValueError('Nonfinite objective/field or nonpositive normalization')
        record=copy.deepcopy(self.current);record['metrics']=copy.deepcopy(metrics);record['physical_constraints_satisfied']=bool(metrics['gradient_T_m']<=1e-10)
        self.last_valid=record
        if self.best_valid is None or metrics['J']<self.best_valid['metrics']['J']:self.best_valid=copy.deepcopy(record)
        if record['physical_constraints_satisfied'] and (self.best_feasible is None or metrics['J']<self.best_feasible['metrics']['J']):self.best_feasible=copy.deepcopy(record)
        for name,value in [('last_valid',self.last_valid),('best_valid',self.best_valid),('best_feasible',self.best_feasible)]:self.snapshot(name,value)
        with (self.directory/'valid_evaluations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(json_value(record),allow_nan=False)+'\n')

    def fail(self,error):
        if self.fatal_error is None:self.fatal_error=error;self.failed_candidate=copy.deepcopy(self.current)
        reason=getattr(self.fatal_error,'details',{}).get('reason',type(self.fatal_error).__name__)
        report={**self.base,'status':'FAILED','optimizer_success':False,'reason':reason,'error_type':type(self.fatal_error).__name__,'message':str(self.fatal_error),'failure_details':getattr(self.fatal_error,'details',None),'failed_candidate':self.failed_candidate,'last_valid':self.last_valid,'best_valid':self.best_valid,'best_feasible':self.best_feasible,'traceback':traceback.format_exc()}
        for name,value in [('failed_candidate',self.failed_candidate),('last_valid',self.last_valid),('best_valid',self.best_valid),('best_feasible',self.best_feasible)]:self.snapshot(name,value)
        write_json(self.directory/'failure.json',report);write_json(self.directory/'status.json',report)
        try:self.fatal_error.run_directory=str(self.directory)
        except (AttributeError,TypeError):pass

    def finish(self,result):
        self.raise_if_failed();write_json(self.directory/'result.json',result)
        write_json(self.directory/'status.json',{**self.base,'status':'SUCCEEDED' if result['optimizer_success'] else 'FAILED_OPTIMIZER','optimizer_success':result['optimizer_success'],'message':result['message'],'last_valid':self.last_valid,'best_valid':self.best_valid,'best_feasible':self.best_feasible})
