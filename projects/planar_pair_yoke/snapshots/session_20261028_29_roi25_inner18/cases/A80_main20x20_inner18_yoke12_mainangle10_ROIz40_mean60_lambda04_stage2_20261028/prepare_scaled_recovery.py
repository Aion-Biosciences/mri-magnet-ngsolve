from pathlib import Path
import hashlib,json,ast,math,datetime
R=Path(__file__).resolve().parent
p=R/'code/run_ten.py';s=p.read_text(encoding='utf8')
original=hashlib.sha256(p.read_bytes()).hexdigest()
s=s.replace("def optimize():", "def optimize_scaled():")
s=s.replace("if (ROOT/'STOP').exists():", "if (ROOT/'STOP_SCALED').exists():")
s=s.replace("f'eval_{calls:04d}'", "f'scaled_{calls:04d}'")
s=s.replace("ROOT/'independent_checks'", "ROOT/'final_checks'")
old="r,d=extension(y);bad=np.minimum(gg,0);return (r['J']+np.array(r['gradient'])@d)*scale+100*(bad@bad),np.array(r['gradient'])*scale+200*gj(y).T@bad"
new="r,d=extension(y);bad=np.minimum(gg,0);return (r['J']+np.array(r['gradient'])@d)*scale+.5*(d@d)/(S*S)+100*(bad@bad),np.array(r['gradient'])*scale+d/(S*S)+200*gj(y).T@bad"
assert old in s;s=s.replace(old,new)
old="res=minimize(fun,x,jac=True,method='SLSQP',bounds=[(None,None)]*9+[(LO,HI)],constraints=[dict(type='ineq',fun=con,jac=jac),dict(type='ineq',fun=gap,jac=gj)],callback=cb,options={'ftol':1e-8,'maxiter':80,'disp':False})"
new="""xref=x.copy();S=math.radians(10.)
  def sf(y):
   value,gradient=fun(xref+S*np.asarray(y));return value,S*gradient
  res=minimize(sf,np.zeros(10),jac=True,method='SLSQP',bounds=[(None,None)]*9+[((LO-xref[-1])/S,(HI-xref[-1])/S)],constraints=[dict(type='ineq',fun=lambda y:con(xref+S*y),jac=lambda y:S*jac(xref+S*y)),dict(type='ineq',fun=lambda y:gap(xref+S*y),jac=lambda y:S*gj(xref+S*y))],callback=lambda y:cb(xref+S*y),options={'ftol':1e-8,'maxiter':80,'disp':False})"""
assert old in s;s=s.replace(old,new)
s=s[:s.index("if __name__=='__main__':")]+"if __name__=='__main__':\n optimize_scaled();validate()\n"
ast.parse(s)
(R/'code/run_scaled.py').write_text(s,encoding='utf8')
record={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'reason':'Radian-scaled first SQP step reached outer upper bound through geometrically invalid surrogate iterates; four converged physical trials had not improved initial point. Preserve them and restart from initial best feasible point with 10degree numerical variable units, quadratic regularization of invalid-geometry extension.','original_driver_sha256':original,'original_driver_unchanged':original==hashlib.sha256(p.read_bytes()).hexdigest(),'physical_conditions_changed':False,'FEM_accuracy_changed':False,'practical_stopping_rule_changed':False,'numerical_unit_rad':math.radians(10.),'PDE_gradient_check_added':False,'code':str(R/'code/run_scaled.py')}
(R/'validation/scaled_recovery.json').write_text(json.dumps(record,indent=2),encoding='utf8')
print(json.dumps(record))
