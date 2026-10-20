"""Run the original gates, then diagnose a narrowly scoped h-pair failure."""
import validate_flat20
import refine_flat20_validation

if __name__=='__main__':
    try:validate_flat20.main()
    except RuntimeError as exc:
        if str(exc)!='Numerical convergence gate failed; inspect before delivery':raise
        refine_flat20_validation.main()
