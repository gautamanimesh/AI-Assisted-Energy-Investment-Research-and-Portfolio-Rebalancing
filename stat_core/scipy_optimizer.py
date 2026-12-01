"""Optional portable implementation of the same convex problem using SciPy."""
import numpy as np
from scipy.optimize import linprog, minimize


def optimize_scipy(mu,covariance,hedge_map,exposure_map,groups,current_equity,current_hedges,config,initial_allocation=False):
    n=len(mu); m=len(current_hedges); k=n+m
    a=np.vstack([np.eye(n),-hedge_map]); current=np.r_[current_equity,current_hedges]
    # x=(weights, absolute trade auxiliaries); linear constraints keep the problem convex.
    A=[np.c_[a,-np.eye(k)],np.c_[-a,-np.eye(k)]]; b=[current,-current]
    expo=exposure_map-hedge_map
    A += [np.c_[expo,np.zeros((m,k))],np.c_[-expo,np.zeros((m,k))]]; b += [np.full(m,config.net_beta_cap)]*2
    for group in sorted(set(groups)):
        A.append(np.array([[float(g==group) for g in groups]+[0]*k])); b.append(np.array([config.subsector_cap]))
    if not initial_allocation:
        A.append(np.array([[0]*n+[1]*k])); b.append(np.array([config.turnover_cap]))
    A=np.vstack(A); b=np.concatenate(b); eq=np.r_[np.ones(n),np.zeros(k)][None,:]
    bounds=[(0,config.name_cap)]*n+[(0,None)]*k
    feasible=linprog(np.zeros(n+k),A_ub=A,b_ub=b,A_eq=eq,b_eq=[1],bounds=bounds,method='highs')
    if not feasible.success: raise ValueError('Portfolio constraints infeasible: '+feasible.message)
    cost=52*config.cost_bps/10000; ann=config.annualization; delta=config.risk_aversion
    def obj(x):
        w=x[:n]; return float(ann*(delta/2*w@covariance@w-mu@w)+cost*x[n:].sum())
    def jac(x): return np.r_[ann*(delta*covariance@x[:n]-mu),np.full(k,cost)]
    sol=minimize(obj,feasible.x,jac=jac,bounds=bounds,method='SLSQP',constraints=[{'type':'ineq','fun':lambda x:b-A@x,'jac':lambda x:-A},{'type':'eq','fun':lambda x:eq@x-1,'jac':lambda x:eq}],options={'ftol':1e-11,'maxiter':500})
    if not sol.success or np.max(A@sol.x-b)>1e-6 or abs(sol.x[:n].sum()-1)>1e-6: raise ValueError('SciPy optimizer blocked: '+sol.message)
    return sol.x[:n], 'optimal_scipy_slsqp'
