"""Explicit human approval of a checked proposal; no broker connection."""
import hashlib
import json
from datetime import datetime, timezone


def authorize(proposal, *, decision='pending', reviewer='', fixture=False):
    if decision not in {'pending','approve','reject'}: raise ValueError('Unknown approval decision')
    p=proposal.to_dict() if hasattr(proposal,'to_dict') else proposal
    digest=hashlib.sha256(json.dumps(p,sort_keys=True,default=str).encode()).hexdigest()
    passed=p['status']=='ready_for_risk_and_pm_review' and bool(p['checks']) and all(x['passed'] for x in p['checks'].values())
    state='blocked_by_risk' if not passed else 'pending_pm'
    orders=[]
    if passed and decision=='reject': state='rejected_by_pm'
    if passed and decision=='approve':
        if not reviewer.strip(): raise ValueError('Human reviewer is required')
        if fixture: state='blocked_fixture'
        else:
            state='approved_simulation_only'
            orders=[{'instrument':k,'side':'BUY' if v>0 else 'SELL','notional_fraction':abs(v),'execution':'next observed close (not executed)'} for k,v in p['trade_deltas'].items() if abs(v)>1e-8]
    return {'status':state,'reviewer':reviewer,'decision':decision,'proposal_sha256':digest,'recorded_at':datetime.now(timezone.utc).isoformat(),'simulated_only':True,'orders':orders}
