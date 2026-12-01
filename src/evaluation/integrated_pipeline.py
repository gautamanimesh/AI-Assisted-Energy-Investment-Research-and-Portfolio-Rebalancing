"""Single orchestration entry point for a dated decision, controlled replay and dashboard artifacts."""
from dataclasses import replace, asdict
from hashlib import sha256
from pathlib import Path
from datetime import datetime, timezone
import json
import os
import time
import numpy as np
import pandas as pd
from stat_core.config import load_config,config_hash
from stat_core.data import read_returns
from stat_core.backtest import equal_weight_monthly,simulate_hedges
from stat_core.hedges import hedge_matrix,hedge_schedule,bounded_adjustment
from stat_core.regime import statistical_flags
from stat_core.timing import utc,weekly_decisions
from stat_core.evaluate import summarize,bootstrap_intervals
from stat_core.views_eia import load_eia,eia_views
from stat_core.interfaces import ViewSet
from stat_core.engine import propose
from stat_core.views_llm import matured_outcomes
from src.research.integrated_agents import run_agents,engine_views,read_news
from src.governance.pm_gate import authorize

ROOT=Path(__file__).resolve().parents[2]
RETURNS=ROOT/'data/processed/hedging_engine/returns.csv'
EIA=ROOT/'data/processed/eia'


def write_json(p,value):
    p.write_text(json.dumps(value,indent=2,default=str,allow_nan=False),encoding='utf-8')


def data_inputs(): return read_returns(RETURNS),{p.stem:pd.read_csv(p) for p in EIA.glob("*.csv")}


def session_inputs(returns,cfg):
    return pd.concat([equal_weight_monthly(returns[list(cfg.equities)])[['equity']],returns[cfg.hedges]],axis=1)


def adjust_schedule(base,decisions,flags,k,cfg):
    result=base.copy()
    for t,fill in decisions.items():
        scale=1+sum(k.get(f,0) for f in flags.get(t,[]))
        result.loc[fill]=bounded_adjustment(base.loc[fill].to_numpy(),np.full(len(cfg.hedges),scale),cfg.hedge_band)
    return result


def decision_fills(index):
    return {t:index[index.get_loc(t)+1] for t in weekly_decisions(index) if index.get_loc(t)+1<len(index)}


def fit_flags(inputs,base,cfg):
    train=inputs.loc[:'2013-12-31']; fills=decision_fills(train.index); fills={t:f for t,f in fills.items() if f in base.index}
    flags={t:statistical_flags(train,t)['flags'] for t in fills}
    schedule=base.loc[base.index<=train.index[-1]]
    k={}; grid=[0,-.125,.125,-.25,.25]
    for name in ['oil_correlation_drop','high_vol']:
        scores=[]
        for x in grid:
            h=adjust_schedule(schedule,fills,flags,{**k,name:x},cfg)
            sim,_=simulate_hedges(train,h,cfg.hedges,cfg.cost_bps)
            scores.append(summarize(sim.loc[schedule.index[0]:])['he'])
        k[name]=grid[int(np.argmax(np.round(scores,12)))]
    return k


def _comparison(inputs,base,selected,agent_runs,k,cfg,mode):
    start,end=selected[0],selected[-1]; fills=decision_fills(inputs.index)
    # Static is trained strictly before evaluation begins, with first fill at the first decision's next close.
    first_decision=next(t for t,f in fills.items() if f==start)
    before=inputs.loc[:first_decision]
    h=hedge_matrix(before,['equity'],cfg.hedges,'static_ols',cfg,first_decision)[:,0]
    fills={t:f for t,f in fills.items() if start<=f<=end and f in base.index}
    stat={t:statistical_flags(inputs,t)['flags'] for t in fills}
    ai={}; coverage=[]
    for t in fills:
        r=agent_runs.get(t); usable=bool(r and r['status']=='approved_evidence' and (mode=='fixture' or r['clean_test']))
        if usable: ai[t]=r['flags']
        coverage.append({'decision_at':t,'fill_at':fills[t],'agent_usable':usable,'status':r['status'] if r else 'missing','news_items':sum(i['source']=='GDELT' for p in r['packets'].values() for i in p['items']) if r else 0,'statistical_flags':','.join(stat[t]),'agent_flags':','.join(ai.get(t,[])) if usable else 'NOT AVAILABLE'})
    coverage=pd.DataFrame(coverage)
    # Missing AI dates never become implicit 'no flags' in the primary comparison.
    schedules={'unhedged':pd.DataFrame([np.zeros(len(cfg.hedges))],index=[start],columns=cfg.hedges),'static_ols':pd.DataFrame([h],index=[start],columns=cfg.hedges),'dynamic':base.loc[start:end].copy(),'dynamic_stat_flags':adjust_schedule(base.loc[start:end],fills,stat,k,cfg)}
    if len(ai)==len(fills) and fills:
        schedules['dynamic_fixture_flags' if mode=='fixture' else 'dynamic_ai_flags']=adjust_schedule(base.loc[start:end],fills,ai,k,cfg)
    sims={}; actives={}
    for name,sched in schedules.items():
        s,a=simulate_hedges(inputs,sched,cfg.hedges,cfg.cost_bps)
        sims[name]=s.loc[selected]; actives[name]=a.loc[selected]
    rows=[]
    for name,s in sims.items():
        row={'method':name,**summarize(s),'total_return':float((1+s.net_hedged).prod()-1)}
        for ref in ['static_ols','dynamic_stat_flags']:
            intervals=bootstrap_intervals(s.unhedged,s.net_hedged,sims[ref].net_hedged,cfg.bootstrap_reps,cfg.bootstrap_block,cfg.seed)
            row['delta_he_vs_'+ref]=row['he']-summarize(sims[ref])['he']; row['delta_low_vs_'+ref],row['delta_high_vs_'+ref]=intervals['delta_he_ci']
        rows.append(row)
    return pd.DataFrame(rows),sims,actives,coverage


def portfolio_replay(returns,eia,agent_runs,decisions,cfg,mode):
    """Optional full-engine comparison: same constraints, separately drifted equity books and next-close fills."""
    names=list(cfg.equities); hedges=cfg.hedges; data=returns[names+hedges]
    start=decisions[0]; end=data.index[-1]; active_names=['statistical_eia'];
    if all(t in agent_runs and agent_runs[t]['status']=='approved_evidence' and (mode=='fixture' or agent_runs[t]['clean_test']) for t in decisions): active_names.append('fixture_assisted' if mode=='fixture' else 'ai_assisted')
    views={t:eia_views(returns,eia,t,cfg) for t in decisions}
    traces=[]; frames={}
    for arm in active_names:
        w=np.zeros(len(names)); h=np.zeros(len(hedges)); pending=None; rows=[]; history=[]; funded=False
        for t,r in data.loc[start:end].iterrows():
            er=float(w@r[names]); gross=er-float(h@r[hedges]); w=w*(1+r[names].to_numpy())/(1+er); cost=0.; turn=0.
            if pending is not None:
                # Revalidate turnover and risk at decision only; fills use approved target at the next close.
                new_w,new_h=pending; turn=float(np.abs(new_w-w).sum()+np.abs(new_h-h).sum()); cost=turn*cfg.cost_bps/10000; w,h=new_w,new_h; pending=None; funded=True
            rows.append({'available_at':t,'unhedged':er,'net_hedged':gross-cost,'cost':cost,'turnover':turn})
            if t not in decisions:continue
            vs=views[t]; label='EIA statistical views'; result=agent_runs.get(t)
            if arm!=active_names[0] and result:
                av=engine_views(result,returns,cfg)
                if av.views: vs=av; label='fixture inputs' if mode=='fixture' else 'approved AI views'
            pos=dict(zip(names+hedges,np.r_[w,-h])); outcomes=[]
            for c,proxy in [('oil','USO'),('gas','UNG')]:
                fs=[{**a['forecasts'][c]} for a in agent_runs.values() if c in a['forecasts'] and (mode=='fixture' or a['clean_test'])]
                outcomes+=matured_outcomes(fs,returns,t,proxy)
            try:
                p=propose(returns,t,pos,cfg,vs,outcomes=outcomes,initial_allocation=not funded)
                if p.status=='ready_for_risk_and_pm_review': pending=(np.array(list(p.equity_weights.values())),np.array(list(p.hedge_ratios.values())))
                traces.append({'arm':arm,'decision_at':t,'source':label,'status':p.status,'proposal':p.to_dict(),'approval':'hypothetical historical replay, not human authorization'})
            except (ValueError,RuntimeError) as exc: traces.append({'arm':arm,'decision_at':t,'source':label,'status':'blocked','reason':str(exc)})
        frames[arm]=pd.DataFrame(rows).set_index('available_at').iloc[1:]
    metrics=pd.DataFrame([{'method':k,**(summarize(v) if v.unhedged.var()>0 else {'he':None,'observations':len(v)}),'total_return':float((1+v.net_hedged).prod()-1)} for k,v in frames.items()])
    return metrics,frames,traces


def run_pipeline(*,mode='fixture',model=None,provider='gemini',cutoff=None,start='2026-09-04',end='2026-10-09',method='rolling_ols_252',samples=8,critic_samples=5,live_news=False,full_engine=True,output=None,log=print):
    """Replay the same decision dates and execution lag for every method. No real trades."""
    from dotenv import load_dotenv
    load_dotenv(ROOT/'.env')
    returns,eia=data_inputs(); cfg=replace(load_config(),hedge_method=method,tau=.05/252)
    out=Path(output or ROOT/'outputs'/datetime.now(timezone.utc).strftime('integrated_%Y%m%d_%H%M%S_%f')); out.mkdir(parents=True,exist_ok=False)
    inputs=session_inputs(returns,cfg)
    all_fills=decision_fills(inputs.index); decisions=[t for t in all_fills if start<=t.strftime('%Y-%m-%d')<=end]
    if len(decisions)<2: raise ValueError('Choose at least two Friday decisions with subsequent fills')
    # End immediately before the next untested fill (or at the last frozen observation).
    next_fills=[f for t,f in all_fills.items() if t>decisions[-1]]; first=all_fills[decisions[0]]; last=inputs.index[inputs.index<next_fills[0]][-1] if next_fills else inputs.index[-1]
    selected=inputs.loc[first:last].index
    manifest={'mode':mode,'provider':provider if mode=='model' else None,'model_id':model,'cutoff':cutoff,'start':start,'end':end,'method':method,'samples':samples,'critic_samples':critic_samples,'config':asdict(cfg),'config_sha256':config_hash(cfg),'returns_sha256':sha256(RETURNS.read_bytes()).hexdigest(),'eia_sha256':{p.name:sha256(p.read_bytes()).hexdigest() for p in EIA.glob('*.csv')},'evaluation_status':'scripted integration only' if mode=='fixture' else 'experimental replay, subject to model cutoff and coverage','execution':'next close, returns accrue following session','tau_decision':'0.05/252 daily-unit provisional conversion','run_started_at':datetime.now(timezone.utc).isoformat()}
    write_json(out/'manifest.json',manifest)
    log('Collecting dated news snapshots...'); records,source,issues=read_news(live_news); write_json(out/'news_manifest.json',{'source':source,'records':len(records),'errors':issues}); write_json(out/'news_raw.json',records)
    log('Computing statistical hedge schedule and pre-2014 flag calibration...')
    base=hedge_schedule(inputs,last,cfg,method); k=fit_flags(inputs,base,cfg); write_json(out/'flag_calibration.json',{'training_end':'2013-12-31','method':method,'k':k})
    runs={}
    for t in decisions:
        tick=time.monotonic(); log(f'{t.date()} | oil → gas → synthesis → critic')
        r=run_agents(returns,eia,records,t,mode,provider,model,cutoff,samples,critic_samples); r['elapsed_seconds']=time.monotonic()-tick; runs[t]=r
        write_json(out/f'agents_{t.date()}.json',r)
        log(f"  {r['status']} | {len(r['forecasts'])} approved forecasts | flags {r['flags']} | clean model date {r['clean_test']}")
    metrics,sims,actives,coverage=_comparison(inputs,base,selected,runs,k,cfg,mode)
    metrics.to_csv(out/'hedge_metrics.csv',index=False); coverage.to_csv(out/'coverage.csv',index=False)
    daily=pd.DataFrame({name:s.net_hedged for name,s in sims.items()}); daily.to_csv(out/'daily_returns.csv'); pd.concat(actives,axis=1).to_csv(out/'hedge_ratios.csv')
    forecasts=[]
    for t,r in runs.items():
        for c,f in r['forecasts'].items():
            proxy='USO' if c=='oil' else 'UNG'; i=returns.index.get_loc(t); y=returns[proxy].iloc[i+2:i+23]; realized=float((1+y).prod()-1) if len(y)==21 else None
            forecasts.append({'decision_at':t,'commodity':c,'prob_up':f['prob_up'],'expected_pct':f['expected_pct'],'std_pct':f['std_pct'],'realized_proxy_return':realized,'brier':(f['prob_up']-float(realized>0))**2 if realized is not None else None,'hit':float((f['prob_up']>=.5)==(realized>0)) if realized is not None else None,'clean_test':r['clean_test'],'mode':mode})
    pd.DataFrame(forecasts,columns=['decision_at','commodity','prob_up','expected_pct','std_pct','realized_proxy_return','brier','hit','clean_test','mode']).to_csv(out/'forecast_scores.csv',index=False)
    full_metrics=None
    if full_engine:
        log('Running constrained portfolio replay...')
        fcfg=replace(cfg,flag_adjustments={flag:{h:x for h in cfg.hedges} for flag,x in k.items()})
        full_metrics,full_daily,trace=portfolio_replay(returns.loc[:last],eia,runs,decisions,fcfg,mode); full_metrics.to_csv(out/'portfolio_metrics.csv',index=False); pd.DataFrame({a:v.net_hedged for a,v in full_daily.items()}).to_csv(out/'portfolio_daily.csv'); write_json(out/'portfolio_trace.json',trace)
    return {'output':out,'metrics':metrics,'daily':daily,'coverage':coverage,'actives':actives,'runs':runs,'k':k,'forecast_scores':pd.DataFrame(forecasts),'portfolio_metrics':full_metrics,'config':cfg,'source':source}


def latest_proposal(*,mode='fixture',provider='gemini',model=None,cutoff=None,samples=8,critic_samples=5,live_news=False,refresh_market=False,reviewer='',pm_decision='pending',method='rolling_ols_252',k=None,output=None):
    """Dated frozen proposal or optional live-data proposal; never issues a real order."""
    from dotenv import load_dotenv
    load_dotenv(ROOT/'.env'); returns,eia=data_inputs(); records,source,errors=read_news(live_news)
    stamp=returns.index[-1]
    if refresh_market:
        import yfinance as yf
        now=pd.Timestamp.now(tz='UTC'); names=list(returns.columns)
        px=yf.download(names,start=(now-pd.Timedelta(days=550)).date().isoformat(),auto_adjust=True,progress=False)['Close'][names].dropna()
        idx=pd.DatetimeIndex(px.index).tz_localize(None).normalize().tz_localize('America/New_York')+pd.Timedelta(hours=16)
        px.index=idx.tz_convert('UTC'); px=px.loc[px.index<=now-pd.Timedelta(minutes=15)]
        fresh=px.pct_change(fill_method=None).dropna(); returns=pd.concat([returns.loc[returns.index<fresh.index[0]],fresh]).sort_index()
        stamp=now
        if stamp-returns.index[-1]>pd.Timedelta(days=4): raise ValueError('Live market prices stale; proposal blocked')
    cfg=replace(load_config(),tau=.05/252,hedge_method=method,flag_adjustments={flag:{h:x for h in ['USO','UNG']} for flag,x in (k or {}).items()})
    result=run_agents(returns,eia,records,stamp,mode,provider,model,cutoff,samples,critic_samples)
    views=engine_views(result,returns,cfg)
    positions={a:0.0 for a in list(cfg.equities)+cfg.hedges}
    proposal=propose(returns,stamp,positions,cfg,views,initial_allocation=True)
    gate=authorize(proposal,decision=pm_decision,reviewer=reviewer,fixture=mode=='fixture' or not result['clean_test'] or result['status']!='approved_evidence')
    out=Path(output or ROOT/'outputs'/datetime.now(timezone.utc).strftime('proposal_%Y%m%d_%H%M%S_%f'));out.mkdir(parents=True,exist_ok=False)
    for name,value in [('agents',result),('views',asdict(views)),('proposal',proposal.to_dict()),('pm_gate',gate),('manifest',{'decision_at':stamp.isoformat(),'market_through':returns.index[-1].isoformat(),'news_source':source,'news_errors':errors,'refresh_market':refresh_market,'eia_source':'frozen snapshot, not refreshed','method':method})]:write_json(out/f'{name}.json',value)
    return {'output':out,'agent':result,'views':views,'proposal':proposal,'gate':gate,'source':source}
