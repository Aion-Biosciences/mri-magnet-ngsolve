from pathlib import Path
import shutil
R=Path(__file__).resolve().parent;p=R/'code/run_stage2.py';shutil.copy2(p,R/'code/run_stage2_before_trial_recovery.py');s=p.read_text()
s=s.replace("            cache={};base=x.copy();local_start=iteration", """            cache={};base=x.copy();local_start=iteration
            if epoch==0:
                rec=dict(prior);rec.update(pair_angles_rad=x.tolist(),mean_margin_T=rec['mean_B_T']-.06,mean_feasible=rec['mean_B_T']>=.06,objective_scale=scale)
                cache[x.tobytes()]=(rec['weighted_objective'],reduced(rec['gradient_per_rad']),reduced(rec['timing_s']['mean_gradient_per_rad']),rec,ev.u.vec.FV().NumPy().copy())
            def extension(y):
                # Local Taylor extension outside geometry domain only; not a FEM field.
                key=min(cache,key=lambda k:np.linalg.norm(np.frombuffer(k,dtype=float)-y));row=cache[key];dx=y-np.frombuffer(key,dtype=float)
                return row,dx
""")
s=s.replace("bad=np.minimum(gg,0);return 10.+100.*float(bad@bad),200.*gap_jac(x).T@bad", "bad=np.minimum(gg,0);row,dx=extension(x);return (row[0]+row[1]@dx)*scale+100.*float(bad@bad),row[1]*scale+200.*gap_jac(x).T@bad")
s=s.replace("if min(gaps(x))<-1e-8:return -1.", "if min(gaps(x))<-1e-8:\n                    row,dx=extension(x);return (row[3]['mean_B_T']+row[2]@dx)/.06-1")
s=s.replace("if min(gaps(x))<-1e-8:return np.zeros(len(x))", "if min(gaps(x))<-1e-8:return extension(x)[0][2]/.06")
s=s.replace("if min(gaps(y))<-1e-8:raise RuntimeError('Optimizer accepted infeasible geometry; no FEM executed')", "if min(gaps(y))<-1e-8:\n                    emit('geometric_trial_rejected',minimum_gap_mm=float(min(gaps(y))+.5),FEM_evaluated=False);return")
s=s.replace("x=np.array(res.x);J,g,mg,r,v=evaluate(x)", "if min(gaps(res.x))<-1e-8:\n                    stop=dict(reason='SLSQP ended at inadmissible trial; retained only completed feasible FEM points',strict_KKT_passed=False,SLSQP_message=str(res.message));break\n                x=np.array(res.x);J,g,mg,r,v=evaluate(x)")
# Ensure starting feasible state participates in best selection even with cache reuse.
s=s.replace("row=cache[k];ev.set_theta(physical(x));", "row=cache[k]\n        if best is None and row[3]['mean_feasible']:\n            best={'J':row[0],'pair_angles_rad':x.tolist(),'record':row[3],'gradient':row[1].tolist(),'mean_gradient':row[2].tolist()};atomic_json(ROOT/'results/best_feasible.json',best)\n        ev.set_theta(physical(x));")
p.write_text(s,encoding='utf8');compile(s,str(p),'exec')
print('Infeasible geometry trials use explicitly non-FEM local extension; only true feasible fields enter best/history. Initial field and sensitivities reused.')
