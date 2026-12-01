import copy
from dataclasses import replace
import numpy as np
import pandas as pd
import pytest
from src.evaluation.integrated_pipeline import data_inputs,session_inputs,fit_flags,decision_fills,adjust_schedule
from src.research.integrated_agents import read_news,news_asof,run_agents,engine_views,fixture_answer
from src.governance.pm_gate import authorize
from stat_core.config import load_config
from stat_core.hedges import hedge_schedule
from stat_core.engine import propose


def test_future_news_excluded_before_clustering():
    records,_,_=read_news(); t=pd.Timestamp('2026-11-13T21:00:00Z')
    a=news_asof(records,t,'oil'); assert a
    future=copy.deepcopy(records[0]); future['title']='Oil supply shock and crude oil shortage'; future['url']='https://example.org/new-oil';future['seendate']='20261114200000Z';future['retrieved_at_utc']='2026-11-14T20:30:00Z'
    assert a==news_asof(records+[future],t,'oil')


def test_agent_future_returns_and_evidence_invariance():
    ret,eia=data_inputs(); records,_,_=read_news(); t=pd.Timestamp('2026-10-02T20:00:00Z')
    a=run_agents(ret,eia,records,t); other=ret.copy();other.loc[other.index>t]*=10
    b=run_agents(other,eia,records,t)
    assert a==b
    v=engine_views(a,ret,load_config()); assert len(v.views)==2
    assert all(x.origin=='statistical' for x in v.views)
    assert not a['clean_test']


def test_invalid_llm_ids_fail_closed():
    ret,eia=data_inputs(); t=ret.index[-1]
    class Bad:
        def answer(self,prompt): return '{"evidence_ids":["invented"],"weight":1}'
    r=run_agents(ret,eia,[],t,mode='model',model='test-model',cutoff='2020-01-01T00:00:00Z',client_factory=lambda _:Bad())
    assert r['status']=='blocked' and not r['flags'] and not engine_views(r,ret,load_config()).views


def test_no_critic_majority_blocks(monkeypatch):
    import src.research.integrated_agents as a
    old=a.fixture_answer
    def answer(role,payload,i):
        obj=old(role,payload,i)
        if role=='critic': obj['oil_evidence_ids']=['fake'];obj['gas_evidence_ids']=['fake']
        return obj
    monkeypatch.setattr(a,'fixture_answer',answer)
    ret,eia=data_inputs(); r=run_agents(ret,eia,[],ret.index[-1]); assert not r['forecasts']


def test_pm_gate_and_weight_causality():
    ret,eia=data_inputs(); cfg=replace(load_config(),hedge_method='rolling_ols_252',tau=.05/252);t=pd.Timestamp('2026-10-02T20:00:00Z')
    r=run_agents(ret,eia,[],t); v=engine_views(r,ret,cfg); pos={n:0.0 for n in list(cfg.equities)+cfg.hedges}
    p=propose(ret,t,pos,cfg,v,initial_allocation=True);changed=ret.copy();changed.loc[changed.index>t]*=10
    q=propose(changed,t,pos,cfg,v,initial_allocation=True)
    np.testing.assert_allclose(list(p.target_positions.values()),list(q.target_positions.values()),atol=1e-8)
    assert p.status=='ready_for_risk_and_pm_review'
    assert authorize(p)['status']=='pending_pm'
    assert authorize(p,decision='approve',reviewer='test',fixture=True)['orders']==[]
    assert authorize(p,decision='reject',reviewer='test')['orders']==[]
    assert authorize(p,decision='approve',reviewer='test')['orders']


def test_pre_cutoff_gate():
    ret,eia=data_inputs();r=run_agents(ret,eia,[],ret.index[-1]);r['mode']='model';r['clean_test']=False
    assert engine_views(r,ret,load_config()).views==[]
