"""No FEM: check retry policy and attempted-solve accounting on the draft."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

spec=importlib.util.spec_from_file_location('adaptive_eqs_draft',Path(__file__).with_name('rf_capacitance_adaptive_draft.py'))
cap=importlib.util.module_from_spec(spec);sys.modules[spec.name]=cap;spec.loader.exec_module(cap)


def diagnostic(order,error,accepted):
    return dict(integration_order=order,refined_integration_order=order+4,
                relative_residual=1e-13,power_balance_relative=1e-14,
                floating_charge_balance_relative=1e-15,
                quadrature_refinement_relative=error,accepted=accepted,
                stop_reason='quadrature_target_met' if accepted else 'quadrature_accuracy_not_met')


def test_quadrature_only_retries_share_orders_and_count_every_rhs(monkeypatch):
    orders=[];stops=[]
    def trial(*args,integration_order,**kwargs):
        orders.append(integration_order)
        if len(orders)==1:raise cap._QuadratureRefinementNeeded(diagnostic(integration_order,1.2e-5,False))
        return SimpleNamespace(report=diagnostic(integration_order,1e-7,True))
    monkeypatch.setattr(cap,'_solve_electroquasistatic_order',trial)
    result=cap.solve_electroquasistatic(None,2e6,{'winding':1},{},floating_groups=[['winding'],['metal']],check_stop=lambda:stops.append(1))
    assert orders==[14,18]
    assert result.report['integration_order']==18
    assert result.report['linear_solve_count']==6
    assert result.report['assembly_count']==2
    assert [x['accepted'] for x in result.report['quadrature_attempts']]==[False,True]
    assert len(stops)==3


@pytest.mark.parametrize('message',['residual failure','power failure','charge failure'])
def test_other_failures_never_trigger_quadrature_retry(monkeypatch,message):
    calls=[]
    def trial(*args,**kwargs):
        calls.append(1);raise ArithmeticError(message)
    monkeypatch.setattr(cap,'_solve_electroquasistatic_order',trial)
    with pytest.raises(ArithmeticError,match=message):
        cap.solve_electroquasistatic(None,2e6,{'winding':1},{})
    assert calls==[1]


def test_retry_is_bounded_and_returns_no_unaccepted_state(monkeypatch):
    orders=[]
    def trial(*args,integration_order,**kwargs):
        orders.append(integration_order)
        raise cap._QuadratureRefinementNeeded(diagnostic(integration_order,.01,False))
    monkeypatch.setattr(cap,'_solve_electroquasistatic_order',trial)
    with pytest.raises(ArithmeticError,match='refinement limit reached; no field accepted'):
        cap.solve_electroquasistatic(None,2e6,{'winding':1},{})
    assert orders==[14,18,22]


def test_stop_between_trials_is_respected(monkeypatch):
    calls=[]
    def trial(*args,integration_order,**kwargs):
        calls.append(1)
        raise cap._QuadratureRefinementNeeded(diagnostic(integration_order,.01,False))
    def stop():
        if calls:raise InterruptedError('cancelled')
    monkeypatch.setattr(cap,'_solve_electroquasistatic_order',trial)
    with pytest.raises(InterruptedError,match='cancelled'):
        cap.solve_electroquasistatic(None,2e6,{'winding':1},{},check_stop=stop)
    assert calls==[1]
