"""Regression on a specified design: cold GPU field, then CPU/GPU adjoints."""
import argparse,json,sys
from pathlib import Path
import manage

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--source',required=True)
    args=p.parse_args();run=manage.checked_run(args.run);sys.path.insert(0,str(run/'code'))
    from gpu_search import prepare_field,worker
    spec=manage.read(run/'config/experiment.json');template=manage.read(run/'config/geometry_template.json')
    source=manage.read(Path(args.source)/'fit_result.json');folder=run/'validation/roi_mapping_regression'
    prepare_field(folder,source['angles10_rad'],spec,template)
    worker(folder,'field',spec)
    worker(folder,'validate-gradient',spec)
    gradient=manage.read(folder/'gradient_validation.json');field=manage.read(folder/'fit_result.json')
    result=dict(complete=True,source=args.source,field_residual=field['nonlinear_residual'],
                saved_sample_max_error_T=gradient['saved_sample_max_error_T'],
                objective_error=abs(gradient['values']['J']-field['J']),
                mean_error_T=abs(gradient['values']['mean_T']-field['mean_mT']*.001),
                CPU_agreement=gradient['CPU_agreement'])
    manage.write(run/'validation/roi_mapping_regression.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':main()
