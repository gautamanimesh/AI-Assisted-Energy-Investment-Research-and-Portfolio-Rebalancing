"""Local, dependency-free web dashboard for the integrated historical backtest."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from threading import Thread, Lock
import argparse
import json
import os
import uuid
import math
import webbrowser
import pandas as pd
from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/'.env')
JOBS={}; LOCK=Lock()

def safe(x):
    if isinstance(x,dict): return {str(k):safe(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)): return [safe(v) for v in x]
    if isinstance(x,float) and not math.isfinite(x): return None
    if hasattr(x,'item'):
        try:return safe(x.item())
        except (ValueError,TypeError):pass
    if isinstance(x,(str,int,float,bool)) or x is None:return x
    return str(x)

def read(p): return json.loads(p.read_text())
def csv(p): return pd.read_csv(p).to_dict('records') if p.exists() else []
def runs():
    paths=list((ROOT/'outputs').glob('integrated_*'))+[ROOT/'results/integrated_fixture_example/replay']
    result={}
    for p in sorted(paths,reverse=True):
        if (p/'manifest.json').is_file() and (p/'daily_returns.csv').is_file() and (p/'coverage.csv').is_file():
            try: result[str(p.relative_to(ROOT))]=read(p/'manifest.json')
            except (ValueError,OSError): continue
    return dict(sorted(result.items(),key=lambda kv:(kv[1].get('mode')!='model',kv[0].startswith('results/'))))

def portfolio(p):
    return {'metrics':csv(p/'portfolio_metrics.csv'),'daily':csv(p/'portfolio_daily.csv'),'trace':read(p/'portfolio_trace.json') if (p/'portfolio_trace.json').exists() else []}

def replay(p,emit):
    manifest=read(p/'manifest.json'); coverage=csv(p/'coverage.csv'); calibration=read(p/'flag_calibration.json')['k']; daily=csv(p/'daily_returns.csv'); pf=portfolio(p)
    ratios=pd.read_csv(p/'hedge_ratios.csv',header=[0,1],index_col=0,parse_dates=True)
    ratios.index=pd.to_datetime(ratios.index,utc=True)
    ai='dynamic_fixture_flags' if manifest['mode']=='fixture' else 'dynamic_ai_flags'
    emit('setup',{'manifest':manifest,'calibration':calibration,'dates':[str(c['decision_at'])[:10] for c in coverage], 'news_source':'Saved evidence snapshots'})
    def flags(x):return str(x).split(',') if pd.notna(x) and x else []
    for i,c in enumerate(coverage):
        date=str(c['decision_at'])[:10]; fill=pd.Timestamp(c['fill_at']); stat=flags(c['statistical_flags']); r=read(p/f'agents_{date}.json')
        later=ratios.loc[ratios.index>fill]; row=later.iloc[0] if len(later) else None
        def target(arm):return {h:float(row[(arm,h)]) for h in ['USO','UNG']} if row is not None and arm in ratios.columns.get_level_values(0) else None
        emit('decision_start',{'date':date,'decision_at':c['decision_at'],'fill_at':c['fill_at'],'statistical':{'flags':stat},'base_hedge':target('dynamic')})
        emit('evidence',{'packets':r['packets']})
        for t in r['trace']:
            emit('agent_start',{'role':t['role'],'requested':t['requested']})
            for s in t['samples']:emit('agent_sample',{'role':t['role'],**s})
            emit('agent_end',{'role':t['role'],'valid':t['valid'],'requested':t['requested']})
        emit('decision_end',{'date':date,'status':r['status'],'usable':bool(c['agent_usable']),'forecasts':r['forecasts'],'flags':r['flags'],'statistical_flags':stat,'base_hedge':target('dynamic'),'stat_hedge':target('dynamic_stat_flags'),'ai_hedge':target(ai),'conflict':r.get('conflict')})
        nxt=pd.Timestamp(coverage[i+1]['fill_at']) if i+1<len(coverage) else None
        sub=[v for v in daily if nxt is None or pd.Timestamp(v['available_at'])<nxt]
        # Saved daily data includes the actual original execution lag and transaction costs.
        emit('performance',{'daily':sub,'metrics':csv(p/'hedge_metrics.csv') if nxt is None else []})
        rows=[t for t in pf['trace'] if str(t['decision_at'])[:10]==date]
        emit('portfolio_decision',{'date':date,'trace':rows})
    emit('complete',{'output':str(p.relative_to(ROOT)),'metrics':csv(p/'hedge_metrics.csv'),'daily':daily,'portfolio':pf,'scores':csv(p/'forecast_scores.csv')})

def job_worker(jid, opts):
    def emit(kind,payload):
        with LOCK:JOBS[jid]['events'].append({'type':kind,'data':safe(payload)})
    try:
        if opts['mode']=='saved':
            replay(ROOT/opts['saved'],emit)
        else:
            from src.evaluation.integrated_pipeline import run_pipeline
            mode=opts['mode']; model=os.getenv('GEMINI_MODEL'); cutoff=os.getenv('MODEL_TRAINING_CUTOFF') or None
            if mode=='model' and (not os.getenv('GEMINI_API_KEY') or not model or not cutoff):raise ValueError('Set GEMINI_API_KEY, GEMINI_MODEL and MODEL_TRAINING_CUTOFF in .env, then restart the server.')
            n=8 if opts.get('full') else 2; c=5 if opts.get('full') else 2  # a spread needs at least two answers per agent
            emit('log',{'message':f'Historical run · {mode} · {3*n+c} calls/decision (zero in fixture mode)'})
            r=run_pipeline(mode=mode,provider='gemini',model=model if mode=='model' else None,cutoff=cutoff,start=opts['start'],end=opts['end'],method=opts['method'],samples=n,critic_samples=c,full_engine=True,live_news=False,log=lambda s:emit('log',{'message':s}))
            # Play the finished run's records through the same events as a saved replay; replay() ends with 'complete'.
            replay(r['output'],emit)
    except Exception as e:
        # Avoid printing request URLs, credentials or raw provider errors in the browser.
        msg=str(e)[:300] if isinstance(e,(ValueError,FileNotFoundError,ImportError)) else 'Inspect server logs or pipeline artifacts.'
        emit('failed',{'message':type(e).__name__+': '+msg})
    finally:
        with LOCK:JOBS[jid]['done']=True

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,obj,status=200):
        b=json.dumps(safe(obj),allow_nan=False).encode(); self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
    def do_GET(self):
        u=urlparse(self.path)
        if u.path=='/':
            b=(ROOT/'dashboard/index.html').read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(b)
        elif u.path=='/api/runs':self.reply({'runs':runs(),'model':os.getenv('GEMINI_MODEL'),'cutoff':os.getenv('MODEL_TRAINING_CUTOFF'),'configured':bool(os.getenv('GEMINI_API_KEY'))})
        elif u.path=='/api/events':
            q=parse_qs(u.query); jid=q.get('job',[''])[0]
            try:offset=max(0,int(q.get('offset',['0'])[0]))
            except ValueError:return self.reply({'error':'Invalid offset'},400)
            with LOCK:
                j=JOBS.get(jid); result={'events':j['events'][offset:],'done':j['done']} if j else None
            self.reply(result or {'error':'Unknown job'},200 if result else 404)
        else:self.reply({'error':'Not found'},404)
    def do_POST(self):
        if self.path!='/api/start':return self.reply({'error':'Not found'},404)
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply({'error':'JSON required'},415)
        origin=self.headers.get('Origin')
        if origin and origin!=f'http://127.0.0.1:{self.server.server_port}':return self.reply({'error':'Local origin required'},403)
        try:
            n=int(self.headers.get('Content-Length',0)); assert 0<n<10000
            o=json.loads(self.rfile.read(n)); assert o['mode'] in ['saved','model','fixture']
            if o['mode']=='saved': assert o['saved'] in runs()
            else:
                start=pd.Timestamp(o['start']);end=pd.Timestamp(o['end']);assert start<end and (end-start).days<=730
                assert o['method'] in ['rolling_ols_252','gjr_dcc','ewma_094']
        except (AssertionError,KeyError,TypeError,ValueError):return self.reply({'error':'Invalid run settings'},400)
        with LOCK:
            if any(not j['done'] for j in JOBS.values()):return self.reply({'error':'Another backtest is still running.'},409)
            jid=uuid.uuid4().hex;JOBS[jid]={'events':[],'done':False}
        Thread(target=job_worker,args=(jid,o),daemon=True).start();self.reply({'job':jid})

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--port',type=int,default=8765);a.add_argument('--no-browser',action='store_true');args=a.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler);url=f'http://127.0.0.1:{args.port}'
    print('Energy research dashboard: '+url,flush=True)
    if not args.no_browser:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:server.server_close()
