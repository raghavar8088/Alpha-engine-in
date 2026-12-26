"""High Grade Strategies: the ten paper accounts moved on by the newest NSE day(s). Paper only. Each account is one sum of money that up to 40 share
strategies use in order of priority: a rule met at a day's close buys at the next session. Made by test/make_hg.py; the rules must never be tuned on paper results.
python engine.py '{"accounts":..,"bars":..,"index":..,"holidays":..,"list":..,"day0":"2026-12-28","state":..,"out":..,"splits":[[share,day,factor]],"renames":[[old,new]]}' """
import os,pickle,json,sys,gc,time,datetime as dt,numpy as np,pandas as pd,warnings;warnings.filterwarnings('ignore')
CFG=json.loads(sys.argv[1]);REP={r['v']:r for r in json.load(open(CFG['accounts']))};WANT=CFG.get('want') or list(REP);DAY0=pd.Timestamp(CFG['day0']);CUT=CFG.get('cut');MINR=int(CFG.get('minrows',60));P={};ACC={};T0_=time.time()
for v in WANT:
    ACC[v]=[]
    for sk,p in REP[v]['p']['parts']: k=json.dumps([sk,p],sort_keys=True);P[k]=(sk,p);ACC[v].append(k)
FACT=sorted({p[f] for sk,p in P.values() if sk=='SW30' for f in('f1','f2','f3','f4') if p[f]!='none'}|{p['st'][2:] for sk,p in P.values() if sk in('SW41','SW42','SW47','SW48','SW49','SW55','SW57','SW58','SW59','SW60','SW61','SW64','SW66','SW67','SW68','SW69','SW76','SW81','SW82','SW84','SW93','SW100')}|({'g5'} if any(sk=='SW55' for sk,p in P.values()) else set())|({'va6'} if any(p.get('score')=='on+va6' for sk,p in P.values()) else set())|({'g3','g6','g12'} if any(p.get('score')=='blend' for sk,p in P.values()) else set()))
B=pickle.load(open(CFG['bars'],'rb'))
if CUT:
    e_=np.datetime64(CUT);B={s:{q:x[:n_] for q,x in b.items()} for s,b in B.items() for n_ in [int(np.searchsorted(np.asarray(b['d'],'datetime64[D]'),e_,'right'))] if n_}
names=[s for s in B if len(B[s]['c'])>=MINR]
for s in list(B):
    if len(B[s]["c"])<MINR: del B[s]
cal=pd.DatetimeIndex(np.unique(np.concatenate([np.asarray(B[s]['d'],'datetime64[D]') for s in names])));T=len(cal);C2=pd.Series(np.arange(T),cal)
ST=json.load(open(CFG['state'])) if os.path.exists(CFG['state']) else None;ren_=dict(CFG.get('renames') or []);spl_={}
for s_,d_,k_ in CFG.get('splits') or []:
    s_=ren_.get(s_,s_)
    if ST and d_>ST['last']: spl_[s_]=spl_.get(s_,1.)*k_
if ST:
    assert ST['day0']==str(DAY0.date()) and list(ST['accounts'])==list(REP),'this state belongs to other accounts';assert pd.Timestamp(ST['last']) in C2.index,'the last day of the state is not in the prices'
    FROM=int(C2[pd.Timestamp(ST['last'])])+1
else: FROM=int(cal.searchsorted(DAY0))-1
BEG=cal[min(FROM,T-1)]-pd.Timedelta(days=80)
L=pd.read_csv(CFG['list']);L.columns=[x.strip() for x in L.columns];LIST=dict(zip(L.SYMBOL,pd.to_datetime(L['DATE OF LISTING'],format='%d-%b-%Y')))
# ---- first pass: how many liquid stocks are above their 50-day average, and the 6-month gain table
up=np.zeros(T);nn=np.zeros(T);EL={};G={}
for s in names:
    b=B[s];k=C2[pd.DatetimeIndex(b['d'])].values;c=pd.Series(np.asarray(b['c'],float));t20=pd.Series(np.asarray(b['to'],float)).rolling(20).mean();s50=c.rolling(50).mean();lq=((t20>200)&s50.notna()).values;up[k]+=lq&(c>s50).values;nn[k]+=lq
    el=(t20>=1000).values&(np.asarray(b['raw'])>50)&np.asarray(b['eq']).astype(bool)&(np.arange(len(c))>=60)&(cal[k]>=BEG)
    if el.any(): EL[s]=el;G[s]=pd.Series((c/c.shift(126)-1).values[el],index=k[el])
RS=pd.concat(G,axis=1).rank(axis=1,pct=True);RO=None;del G;br=pd.Series(up/np.maximum(nn,1));IX_=pd.read_csv(CFG['index'],parse_dates=['date']).set_index('date');NI=IX_.nifty50.dropna().reindex(cal).ffill().reset_index(drop=True);MI=IX_.midcap150.dropna().reindex(cal).ffill().reset_index(drop=True);NI3=(NI/NI.shift(63)-1).values;BR5=br.rolling(5).min().values;BRD=br.diff().values;NIR=(NI/NI.shift()-1).values
ab=lambda x,n:(x>x.rolling(n).mean()).values;REG={'none':np.ones(T,bool),'n20':ab(NI,20),'n50':ab(NI,50),'n200':ab(NI,200),'brise':ab(br,20),**{f'm{n}':ab(MI,n) for n in(20,50,100,200)},**{f'b{z}':(br>z/100).values for z in(30,35,40,45,50,55,60)}};REG['n50b']=REG['n50']&REG['b45'];REG['m50b40']=REG['m50']&REG['b40'];REG['brise40']=REG['brise']&REG['b40'];REG['n200b40']=REG['n200']&REG['b40'];REG['n200b50']=REG['n200']&REG['b50'];REG={q_:np.array(x_) for q_,x_ in REG.items()}
if ST:
    for q_,x_ in ST['reg'].items(): REG[q_][FROM-1]=bool(x_)
HOL=set(json.load(open(CFG['holidays']))['holidays']);WKS=set(json.load(open(CFG['holidays']))['weekend_sessions']);FUT=[];d_=cal[-1]
while len(FUT)<45:
    d_+=pd.Timedelta(days=1)
    if (d_.weekday()<5 and str(d_.date()) not in HOL) or str(d_.date()) in WKS: FUT.append(d_)
NEXT=FUT[0];calx=cal.append(pd.DatetimeIndex(FUT));wkx=(calx-pd.to_timedelta(calx.weekday,unit='D')).values;mox=(calx.year*100+calx.month).values;w2x=((calx-pd.Timestamp('1969-12-29')).days//14).values;wk,mo,w2=wkx[:T],mox[:T],w2x[:T]
REB={'W':(wkx[1:]!=wkx[:-1])[:T],'M':(mox[1:]!=mox[:-1])[:T],'2W':(w2x[1:]!=w2x[:-1])[:T]};LEFT=np.array([(mox[t+1:t+30]==mox[t]).sum() for t in range(T)])
def trend(h,l,c,N,k):      # Supertrend: 1 = up, 0 = down
    D=[];a=0.
    for i in range(len(c)):
        tr=h[i]-l[i] if i==0 else max(h[i],c[i-1])-min(l[i],c[i-1]);a=tr if i==0 else a+(tr-a)/N;m=(h[i]+l[i])/2;b1,b2=m+k*a,m-k*a
        if i==0: up,dn,dr=b1,b2,1;D.append(1);continue
        nu=min(b1,up) if c[i-1]<=up else b1;nd=max(b2,dn) if c[i-1]>=dn else b2
        if dr==1 and c[i]<nd: dr=0
        elif dr==0 and c[i]>nu: dr=1
        up,dn=nu,nd;D.append(dr)
    return pd.Series(D)
class Stock:
    """everything about one stock, worked out when asked"""
    def __init__(z,s): b=B[s];z.s=s;z.b=b;z.k=C2[pd.DatetimeIndex(b['d'])].values;z.o,z.h,z.l,z.c,z.v=[pd.Series(np.asarray(b[q],float)) for q in('o','h','l','c','v')];z.m={}
    def __getattr__(z,q):
        if q.startswith('_') or q=='m': raise AttributeError(q)
        if q not in z.m: z.m[q]=z.work(q)
        return z.m[q]
    def work(z,q):
        o,h,l,c,v=z.o,z.h,z.l,z.c,z.v;pc=c.shift()
        if q=='tr': return pd.concat([h,pc],axis=1).max(axis=1)-pd.concat([l,pc],axis=1).min(axis=1)
        if q=='atrabs': return z.tr.rolling(14).mean()
        if q=='atr': return z.atrabs/c
        if q=='to': return pd.Series(np.asarray(z.b['to'],float)).rolling(20).mean()
        if q=='vdry': return v.rolling(5).mean().shift()/v.rolling(50).mean().shift()
        if q=='wr': return z.tr/z.tr.rolling(14).mean().shift()
        if q=='togr': return z.to/pd.Series(np.asarray(z.b['to'],float)).rolling(120,min_periods=60).mean()
        if q=='vol63': return np.log(c).diff().fillna(0).rolling(63).std()*252**.5
        if q in('g1','g3','g6','g12'): n={'g1':21,'g3':63,'g6':126,'g12':250}[q];return c/c.shift(n)-1
        if q=='va6': return z.g6/z.vol63
        if q=='fipva': return z.va6*z.fip
        if q=='va36': return z.va3+z.va6
        if q=='near6': return z.near*(1+z.g6.clip(-.9,3)*.3)
        if q=='g121': return (1+z.g12)/(1+z.g1)-1
        if q=='va12': return z.g12/z.vol63
        if q=='va3': return z.g3/z.vol63
        if q=='lowext': return -z.yo
        if q=='on20': return np.log(o/pc).rolling(20).sum()
        if q=='id20': return np.log(c/o).rolling(20).sum()
        if q=='on-id': return z.on60-z.id20
        if q=='g5': return c/c.shift(5)-1
        if q=='p_on60': return pd.Series(RO[z.s].reindex(z.k).values)
        if q=='on+va6': return pd.Series(RO[z.s].reindex(z.k).values+QR['va6'][z.s].reindex(z.k).values)
        if q=='blend': return pd.Series(sum(QR[f_][z.s].reindex(z.k).values for f_ in('g3','g6','g12')))
        if q=='on+g6': return z.rs+pd.Series(RO[z.s].reindex(z.k).values)
        if q[:2]=='st' and q[2:].isdigit(): return trend(z.h.values,z.l.values,z.c.values,*{1:(10,3.),2:(10,2.),3:(14,3.)}[int(q[2:])])
        if q=='near': return c/h.rolling(250,min_periods=60).max()
        if q=='volr': return v/v.rolling(20).mean().shift()
        if q=='quiet': return -z.volr
        if q=='small': return -z.to
        if q=='lowatr': return -z.atr
        if q=='young': return -z.lage
        if q=='r1': return c/pc-1
        if q=='gap': return o/pc-1
        if q=='cpos': return ((c-l)/(h-l).clip(lower=1e-9)).round(6)      # exact ties such as 7.70 of 11.00 count as 70%
        if q=='yo': return c/z.sma20-1
        if q=='ext200': return c/z.sma200-1
        if q[:3]=='sma': return c.rolling(int(q[3:])).mean()
        if q[:3]=='low': return l.rolling(int(q[3:])).min().shift()          # lowest low of the n days before today
        if q[:3]=='top': return h.rolling(int(q[3:])).max().shift()
        if q=='circ': return ((c>=h*.9999)&(z.r1>.045)).astype(float)
        if q=='uc20': return z.circ.rolling(20).sum()
        if q=='uc60': return z.circ.rolling(60).sum().shift()
        if q=='contr': x=z.tr/c;return x.rolling(10).mean()/x.rolling(63).mean()
        if q=='fip': return (c.pct_change()>0).astype(float).rolling(126).mean()
        if q=='rel3': return z.g3-NI3[z.k]
        if q=='dq': return pd.Series(np.asarray(z.b['dq'],float))
        if q=='dqr': return z.dq/z.dq.rolling(20).mean().shift()
        if q=='dp': return pd.Series(np.asarray(z.b['dp'],float))
        if q=='dp5': return z.dp.rolling(5).mean()
        if q=='on60': return np.log(o/pc).rolling(60).sum()
        if q=='rs': return pd.Series(RS[z.s].reindex(z.k).values) if z.s in RS else c*np.nan
        if q=='lage':
            f=cal[z.k[0]];d=pd.Timestamp('1990-01-01') if '~' in z.s else max(LIST[z.s],pd.Timestamp('1990-01-01')) if z.s in LIST else (f if f>pd.Timestamp('2020-02-01') else pd.Timestamp('1990-01-01'));return pd.Series(np.minimum((cal[z.k]-d).days,9999).astype(float))
        if q=='clen':
            y=np.log(c.values);r=np.full(len(y),np.nan);x=np.arange(90.)
            for i in np.flatnonzero(EL[z.s]):
                if i>=89: w=y[i-89:i+1];s_=np.corrcoef(x,w)[0,1];r[i]=(np.exp(s_*w.std()/x.std()*250)-1)*s_**2 if w.std()>0 else 0.
            return pd.Series(r)
        if q[:3]=='lvl':      # price level at which an order waits the next day
            e=q[3:];m=int(e[1:]);return c.rolling(m).mean() if e[0]=='m' else l.rolling(m).min()*1.001 if e[0]=='w' else h.rolling(m,min_periods=60 if m==250 else m).max()
        if q=='rsi14':
            g=np.diff(c.values);R=np.full(len(c),np.nan)
            if len(g)<14: return pd.Series(R)
            a,b=np.maximum(g[:14],0).mean(),np.maximum(-g[:14],0).mean();R[14]=100. if b==0 else 100-100/(1+a/b)
            for i in range(14,len(g)): a=(13*a+max(g[i],0))/14;b=(13*b+max(-g[i],0))/14;R[i+1]=100. if b==0 else 100-100/(1+a/b)
            return pd.Series(R)
        if q=='macd': return c.ewm(span=12,adjust=False).mean()-c.ewm(span=26,adjust=False).mean()
        if q=='since':      # days since the highest price of the last 250 days
            H=h.values;return pd.Series([np.nan if i<59 else float(H[max(0,i-249):i+1][::-1].argmax()) for i in range(len(H))])
        if q=='dirup':      # +DI above -DI, 14 days
            H,Lo,K=h.values,l.values,c.values;R=np.zeros(len(K),bool);p=n=0.
            for i in range(1,len(K)):
                a,e=H[i]-H[i-1],Lo[i-1]-Lo[i];p+=((a if a>e and a>0 else 0)-p)/14;n+=((e if e>a and e>0 else 0)-n)/14;R[i]=p>n
            return pd.Series(R)
        if q=='rsi2': d=c.diff().fillna(0);u=d.clip(lower=0).ewm(alpha=.5,adjust=False).mean();w=(-d).clip(lower=0).ewm(alpha=.5,adjust=False).mean();return (100*u/(u+w)).fillna(50)
        if q=='adx':
            H,Lo,K=h.values,l.values,c.values;R=np.full(len(K),np.nan);A=p=n=x=0.
            for i in range(1,len(K)):
                a,e=H[i]-H[i-1],Lo[i-1]-Lo[i];A+=(max(H[i],K[i-1])-min(Lo[i],K[i-1])-A)/14;p+=((a if a>e and a>0 else 0)-p)/14;n+=((e if e>a and e>0 else 0)-n)/14
                if A>0 and p+n>0: x+=(100*abs(p-n)/(p+n)-x)/14
                if i>42: R[i]=x
            return pd.Series(R)
        raise KeyError(q)
def signal(sk,p,z):
    """True on the days on which this strategy's own rule is met"""
    o,h,l,c,v=z.o,z.h,z.l,z.c,z.v;pc=c.shift();n=len(c);H,Lo,K=h.values,l.values,c.values
    if sk=='SW01':
        a=np.zeros(n,bool);W=p['W'];ok=(z.volr>=p['vol']).values&(c>pc).values&EL[z.s]
        for i in np.flatnonzero(ok):
            if i<W+22: continue
            q=i-W+int(np.argmax(H[i-W:i]));rest=i-1-q
            if rest<3: continue
            bot=Lo[max(0,q-20):q+1].min();a[i]=p['k0']<=rest<=p['k1'] and H[q]/bot-1>=p['pole'] and (H[q]-Lo[q+1:i].min())/(H[q]-bot)<p['retr'] and K[i]>(H[q] if p['lvl']=='pk' else H[q+1:i].max())
        return a
    if sk=='SW02': return (c>getattr(z,f"top{p['hi']}"))&(z.volr>=p['vol'])&(z.cpos>=p['cpos'])
    if sk in('SW03','SW04'):
        S=getattr(z,f"sma{p['ma']}");a=((l/S-1).rolling(p['w']).min()<=p.get('prox',0))&(c>S)&(z.g6>=p['g6min']);a&=(c>h.shift()) if p['trg']=='ph' else (c>pc) if p['trg']=='pc' else z.rsi2>50
        if sk=='SW03': x,y,w=z.sma20,z.sma50,z.sma200;a&={'20>50>200':(x>y)&(y>w),'50>200':y>w,'20>50':x>y}[p['st']]
        else: a&=z.volr>=p['vol']
        return a
    if sk=='SW05': x=getattr(z,f"top{p['m']}");return (x/getattr(z,f"low{p['m']}")-1<p['wd'])&(c>x)&(z.volr>=p['vol'])&(z.near>=p['nr'])&(z.cpos>=p['cpos'])
    if sk=='SW07': return (z.gap>=p['gap'])&(z.cpos>=p['cpos'])&(z.volr>=p['vol'])&((z.g6>=p['g6min']) if p['g6min']>-9 else True)
    if sk=='SW08':
        q=z.yo<=-p['drop'] if p['drop'] else True;w=(z.rsi2.rolling(3).max()<p['thr']+15) if p['cum'] else (z.rsi2<p['thr'])
        return q&w&(c>z.sma200)&((z.sma50>z.sma200) if p['tr2']=='stack' else True)
    if sk=='SW09': return (z.dqr>=p['dq'])&(z.dp>=p['dp'])&(c>c.rolling(p['ch']).max().shift())&(z.volr>=p['vol'])&(z.dp5>=p['dp5'])
    if sk=='SW10':
        x,y=map(int,p['x'].split('_'));x,y=getattr(z,f'sma{x}'),getattr(z,f'sma{y}');g=(x>y)&~(x.shift()>y.shift())&y.shift().notna();g=(g.astype(float).rolling(10).max()>0) if p['within'] else g
        return g&(z.rel3>=p['rel'])&(z.volr>=p['vol'])&(c>z.sma50)
    a=pd.Series(True,range(n))
    if sk=='SW13': bw=c.rolling(20).std()/z.sma20;a&=(bw.rolling(10).min()/bw.rolling(int(p['sq'][3:])).min()<=p['sl'])&((c-z.sma20)/(2*c.rolling(20).std())>=p['bb'])
    if sk=='SW15': a&=(c>pc)&(v>v.where(c<pc,0.).rolling(10).max().shift())&(c/z.sma10-1<=p['mx'])&(c>z.sma50)
    if sk=='SW19': x=getattr(z,f"st{p['stk']}");a&=(x==1)&(x.shift()==0)
    if sk=='SW26': a&=(c>z.sma200)&((c<z.sma200).astype(float).rolling(30).sum().shift()>=p['bel'])&(z.near.rolling(120).min()<=p['lo'])
    if sk=='SW31': x=l.rolling(5).min();a&=(c/c.shift(5)-1>=p['g5'])&((c-x)/(h.rolling(5).max()-x).clip(lower=1e-9)>=p['cp5'])&(v.rolling(5).mean()/v.rolling(50).mean().shift(5)>=p['v5'])&(c>pc)
    if sk=='SW35': x=br.rolling(p['lb']).min();a&=(x.values<=p['lo'])[z.k]&((br-x).values>=p['up'])[z.k];a&=(c>h.shift()) if p['brk']=='trg' else (c>getattr(z,'top'+p['brk'][2:])) if p['brk']!='any' else True
    if sk=='SW37':      # first close above the 55-day high (none in the 20 days before), then back to that level and up again
        x=z.top55.values;hit=[i for i in range(1,n) if x[i]==x[i] and K[i]>x[i]];st_=[i for j,i in enumerate(hit) if j==0 or i-hit[j-1]>20];g=np.zeros(n,bool);l3=l.rolling(3).min().values;t_={'pc':c>pc,'ph':c>h.shift(),'rsi':z.rsi2>50}[p['trg']].values
        for i in np.flatnonzero(EL[z.s]):
            e=[q for q in st_ if q<i]
            if e: e=e[-1];g[i]=p['r0']<=i-e<=p['r1'] and l3[i]<=x[e]*(1+p['tol']) and x[e]<K[i] and Lo[e+1:i+1].min()/x[e]>=p['deep'] and t_[i]
        a&=g
    if sk=='SW39':
        k=np.zeros(n)
        for i in range(1,n): k[i]=k[i-1]+1 if K[i]<K[i-1] else 0
        po=o.shift();a&=(pd.Series(k).shift()>=p['k'])&({'pc':c>pc,'ph':c>h.shift(),'eng':(c>o)&(pc<po)&(o<=pc*1.002)&(c>=po)}[p['trg']])
    if sk=='SW18': assert p['turn'] in('nret','brchg');a&=(BR5[z.k]<=p['w'])&((NIR if p['turn']=='nret' else BRD)[z.k]>p['tz'])
    if sk=='SW22': a&=z.gap<=-p['g'];a&=(c>pc) if p['grn']==1 else (z.cpos>=.6) if p['grn']==2 else True
    if sk=='SW27': a&=(z.dq.rolling(20).mean()/z.dq.rolling(100).mean()>=p['acc'])&(z.dp5>=p['dp5'])&(c>getattr(z,'top'+p['brk'][2:]));a&=(z.g1.abs()<=p['flat']) if p['flat']<9 else True
    if sk=='SW32': a&=(z.wr>=p['wr'])&(c>pc)
    if sk=='SW34': a&=(z.togr>=p['tg'])&(c>getattr(z,'top'+p['brk'][2:]))
    if sk=='SW36': g=(c>o)&(c>pc);w=v>v.shift();a&=g&g.shift().fillna(False).astype(bool)&g.shift(2).fillna(False).astype(bool)&w&w.shift().fillna(False).astype(bool)
    if sk=='SW38': a&=((o-l)/(h-l).clip(lower=1e-9)<=p['op'])&(z.r1>=p['r1']);a&=(c>getattr(z,'top'+p['brk'][2:])) if p['brk']!='any' else True
    if sk=='SW40': a&=((c>h.cummax().shift()) if p['brk']=='hiall' else c>getattr(z,'top'+p['brk'][2:]))&(z.g1.abs()<=p['flat'])
    if sk in('SW41','SW42','SW47','SW48','SW57','SW58','SW59','SW60','SW61','SW64','SW66'): a&=pd.Series(QR[p['st'][2:]][z.s].reindex(z.k).fillna(0).values)>=p['qmin']
    if sk=='SW49': a&=(pd.Series(QR[p['st'][2:]][z.s].reindex(z.k).fillna(0).values)>=p['qmin'])&(NIR[z.k]<=-p['dn'])      # strong stock on a day when NIFTY closes lower
    if sk=='SW50': x=getattr(z,'low'+p['fb'][2:]);a&=(l<x)&(c>x)      # fell under the lowest price of the n days before, closed back above it
    if sk=='SW51': d=c/h.rolling(20).max()-1;m=int(p['hb'][2:]);a&=(d.shift().rolling(5).min()<=-p['d'])&(c>h.shift().rolling(m).max())      # was far under its 20-day high in the last 5 days, closes above the highest price of the last m days
    if sk=='SW52': a&=(v.shift()/v.shift(2).rolling(20).mean()<=p['v0'])&(z.r1>=p['r1'])      # yesterday quiet, today up
    if sk=='SW53': m=p['nd'];a&=((NI/NI.shift(m)-1).values[z.k]<=-p['dn'])&(c/c.shift(m)-1>=p['g'])      # stock up over m days while NIFTY is down
    if sk=='SW54': a&=(z.r1.shift()<=-p['a'])&(c>=c.shift(2))      # yesterday's fall fully won back today
    if sk=='SW55': a&=(pd.Series(QR['g5'][z.s].reindex(z.k).fillna(0).values)>=p['q1'])&(pd.Series(QR[p['st'][2:]][z.s].reindex(z.k).fillna(0).values)>=p['q2'])
    if sk=='SW56': a&=(z.dqr>=p['dq'])&(z.r1>=p['r1'])
    if sk=='SW58':
        k=np.zeros(n)
        for i in range(1,n): k[i]=k[i-1]+1 if K[i]<K[i-1] else 0
        a&=pd.Series(k)>=p['k']
    if sk=='SW59': a&=(z.cpos<=p['cp'])&(z.r1<=-p['dn'])
    if sk=='SW60': a&=(z.r1<=-p['f'])&(z.volr>=p['v'])
    if sk=='SW61': a&=(c-getattr(z,'sma'+p['av'][1:]))/z.atrabs<=-p['z']
    if sk in('SW67','SW68','SW69','SW76','SW81','SW82','SW84'): a&=pd.Series(QR[p['st'][2:]][z.s].reindex(z.k).fillna(0).values)>=p['qmin']
    if sk in('SW67','SW68','SW69','SW83'): x=getattr(z,'lvl'+p['entry']);a&=(x<=c*(1+p['d'])) if p['entry'][0]=='h' else (x<c)&(c<=x*(1+p['d']))
    if sk=='SW70': a&=(z.rsi14.shift()<p['rx'])&(z.rsi14>=p['rx'])
    if sk=='SW71': g=z.macd-z.macd.ewm(span=9,adjust=False).mean();a&=(g>0)&(g.shift()<=0);a&=(z.macd>0) if p['mz']=='pos' else (z.macd<=0) if p['mz']=='neg' else True
    if sk=='SW72':
        k=np.zeros(n)
        for i in range(1,n): k[i]=k[i-1]+1 if Lo[i]>Lo[i-1] else 0
        a&=pd.Series(k)>=p['k']
    if sk=='SW73':      # the last gap down of g% is won back for the first time, at most n days later
        g=np.flatnonzero((o/pc-1).values<=-p['g']/100);r=np.zeros(n,bool)
        for i in np.flatnonzero(EL[z.s]):
            e=g[g<=i]
            if not len(e): continue
            e=e[-1];r[i]=K[i]>K[e-1] and not (K[e:i]>K[e-1]).any() and i-e<=p['n']
        a&=r
    if sk=='SW74':
        m_=mo[z.k];mx=h.groupby(m_).max();pr={x:(x-1 if x%100>1 else x-89) for x in mx.index};pm=pd.Series([mx.get(pr[x],np.nan) for x in m_]);a&=(c>pm)&(pc<=pm)&(np.r_[False,m_[1:]==m_[:-1]])
    if sk in('SW75','SW79'):
        m=21 if sk=='SW75' else 1;gm=pd.Series(GR[m][z.s].reindex(z.k).values) if z.s in GR[m] else pd.Series(np.nan,range(n));gap=c/c.shift(m)-1-gm
        if sk=='SW75': q=GR['q'+p['gk'][2:]];a&=(pd.Series(q[z.s].reindex(z.k).fillna(0).values if z.s in q else 0.,range(n))>=p['gq'])&(gap<=-p['lg'])
        else: a&=(gm>=p['ga'])&(gap>=p['lead'])
    if sk=='SW76': a&=(z.volr>=p['v'])&(z.r1.abs()<=p['q'])
    if sk in('SW77','SW78','SW83'): a&=z.lage<=min(p['a'],1000)
    if sk in('SW77','SW80'): d=c/h.rolling(20).max()-1;a&=(c>h.shift()) if p['trg']=='ph' else (c>pc)
    if sk=='SW77': a&=d<=-p['d']
    if sk=='SW78': a&=z.r1>=p['r1']
    if sk=='SW80': a&=(z.since>=1)&(z.since<=p['n'])&(d<=-p['d0'])&(d>=-p['d1'])
    if sk=='SW81': a&=cal[z.k].weekday==p['dow']
    if sk=='SW82': a&=(z.dqr>=p['dq'])&(z.r1<=-p['dn'])
    if sk=='SW84': a&=(z.since<=p['n'])&(z.r1>=p['r1'])
    def before(x):      # days in a row, up to yesterday, on which x was true
        r=[];m_=0
        for y in np.asarray(x,bool): r.append(m_);m_=m_+1 if y else 0
        return pd.Series(r)
    if sk=='SW85': N_=int(p['lvl'][3:]);a&=o/h.rolling(N_,min_periods=60 if N_==250 else N_).max().shift()-1>=p['g']
    if sk=='SW86':      # closes above every earlier price; the earlier peak was at least n days ago
        pk=[];b_=H[0];w_=0
        for i in range(n):
            pk.append(i-w_)
            if H[i]>b_: b_=H[i];w_=i
        a&=(c>h.cummax().shift())&(pd.Series(pk)>=p['n'])
    if sk=='SW87':
        wn=wk[z.k];wc=c.groupby(wn).last();u=(wc>wc.shift());r_=[];m_=0
        for y in u: m_=m_+1 if y else 0;r_.append(m_)
        a&=REB['W'][z.k]&(pd.Series(wn).map(dict(zip(wc.index.values,r_))).values>=p['k'])
    if sk=='SW88': m1,m2,m3=[c.rolling(x).mean() for x in(10,20,50)];al=(m1>m2)&(m2>m3);a&=al&(before(~al)>=p['n'])
    if sk=='SW89': a&=(z.volr.rolling(3).min()>=p['v'])&(c/c.shift(3)-1>=p['a'])
    if sk=='SW90': a&=(z.r1.shift()>=p['a'])&(z.r1>=p['b'])
    if sk=='SW91': a&=((c>c.rolling(20).mean()+2*c.rolling(20).std()).astype(int).rolling(10).sum()>=p['k'])&(c>pc)
    if sk=='SW92': a&=(z.adx.shift()<p['rx'])&(z.adx>=p['rx'])&z.dirup
    if sk=='SW93': q=GR['q'+p['gk'][2:]];a&=(pd.Series(q[z.s].reindex(z.k).fillna(9).values if z.s in q else 9.,range(n))<=p['w'])&(pd.Series(QR[p['st'][2:]][z.s].reindex(z.k).fillna(0).values)>=p['qmin'])
    if sk=='SW94': a&=(c>getattr(z,'top'+p['brk'][2:]))&(br.values[z.k]<=p['w'])
    if sk=='SW95': a&=(before((c<=pc)&(z.volr<1))>=p['k'])&((c>h.shift()) if p['trg']=='ph' else (c>pc))
    if sk=='SW96': m1=c.rolling(p['ma']).mean();a&=(c>m1)&(before(c<m1)>=p['k'])
    if sk=='SW97': a&=(getattr(z,f"top{p['m']}")/getattr(z,f"low{p['m']}")-1<=p['wd'])&(z.vdry<=p['vd'])&(getattr(z,'lvl'+p['entry'])<=c*(1+p['d']))
    if sk=='SW98':      # first close above the high of the heaviest day of the n days before today
        V_=v.values;r_=np.zeros(n,bool)
        for i in np.flatnonzero(EL[z.s]):
            if i<2: continue
            j=max(0,i-p['n']);w=V_[j:i];e=j+len(w)-1-int(np.argmax(w[::-1]));r_[i]=V_[e]>0 and e<i-1 and K[i]>H[e] and K[i-1]<=H[e] and i-e<=p['k']
        a&=r_
    if sk=='SW99':
        wn=pd.Series(wk[z.k]);hh,ll_=h.groupby(wn).max(),l.groupby(wn).min();ins=((hh<=hh.shift())&(ll_>=ll_.shift())).values;run=[];m_=0
        for y in ins: m_=m_+1 if y else 0;run.append(m_)
        ph=wn.map(dict(zip(hh.index[1:],hh.values[:-1])));pr=wn.map(dict(zip(hh.index[1:],run[:-1])));ab=(c>ph)&ph.notna();a&=ab&(ab.astype(int).groupby(wn).cumsum()==1)&(pr>=p['k'])
    if sk=='SW100': a&=(pd.Series(QR[p['st'][2:]][z.s].reindex(z.k).fillna(0).values)>=p['qmin'])&(pc/c.shift(6)-1<=-p['f'])&(z.gap>=p['g'])
    if sk=='SW101': a&=(o/h.shift()-1>=p['g'])&(c/o-1>=p['b'])
    if sk in('SW102','SW112'): a&=v>v.shift().rolling(p['n'],min_periods=p['n']).max()
    if sk=='SW102': a&=z.r1>=p['r1']
    if sk=='SW112': a&=(c>h.cummax().shift()) if p['brk']=='hiall' else c>getattr(z,'top'+p['brk'][2:])
    if sk=='SW103':      # the last day with the highest volume of 120 days that closed 3% up; no close below its low since
        big=np.flatnonzero(((v>v.shift().rolling(120,min_periods=120).max())&(c>=pc*1.03)).values);r_=np.zeros(n,bool)
        for i in np.flatnonzero(EL[z.s]):
            e=big[big<i]
            if len(e): e=e[-1];r_[i]=p['a0']<=i-e<=p['a1'] and not (K[e+1:i]<l.values[e]).any() and not K[i]<l.values[e]
        a&=r_;a&=(c>h.shift()) if p['trg']=='ph' else (c>pc)
    if sk=='SW104':      # volume of an up day against the heaviest down day of the m days before
        dv=v.where(c<pc,0.).shift().rolling(p['m']).max();a&=(c>pc)&(v>=p['v']*dv)&(pd.Series(range(n))>p['m'])&(c/z.sma10-1>0)&(c/z.sma10-1<=p['w'])
    if sk=='SW105': M_=[c.rolling(x).mean() for x in((10,20,50) if p['av']=='a3' else (20,50,100))];a&=(c>M_[0])&(c>M_[1])&(c>M_[2])&(pc<M_[0].shift())&(pc<M_[1].shift())&(pc<M_[2].shift())&(z.r1>=p['r1'])
    if sk=='SW106': M_=pd.concat([c.rolling(x).mean() for x in(10,20,50)],axis=1);mx,mn=M_.max(axis=1,skipna=False),M_.min(axis=1,skipna=False);a&=(((mx-mn)/c).shift()<=p['w'])&(c>mx)&(z.r1>=p['r1'])
    if sk=='SW107':
        wn=wk[z.k];wc=c.groupby(wn).last();x_=np.full(len(wc),np.nan);G_=np.diff(wc.values)
        if len(G_)>=14:
            u_,d_=np.maximum(G_[:14],0).mean(),np.maximum(-G_[:14],0).mean();f_=lambda u,d:50. if u==0 and d==0 else 100. if d==0 else 100-100/(1+u/d);x_[14]=f_(u_,d_)
            for i in range(14,len(G_)): u_=(13*u_+max(G_[i],0))/14;d_=(13*d_+max(-G_[i],0))/14;x_[i+1]=f_(u_,d_)
        ok_=dict(zip(wc.index.values,(np.r_[np.nan,x_[:-1]]<p['rx'])&(x_>=p['rx'])));a&=REB['W'][z.k]&pd.Series(wn).map(ok_).values.astype(bool)
    if sk=='SW108':
        md=lambda q:(h.rolling(q).max()+l.rolling(q).min())/2;tk_,kj=md(9),md(26);cl=pd.concat([((tk_+kj)/2).shift(26),md(52).shift(26)],axis=1).max(axis=1,skipna=False);ab=c>cl;a&=ab&cl.notna()&(before(~ab)>=p['n'])
        if p['tk']: a&=tk_>kj
    if sk=='SW109':      # Parabolic SAR .02/.02/.2
        Lo=l.values;r_=np.zeros(n);up_=True;s_,e_,f_,q_=Lo[0],H[0],.02,0
        for i in range(1,n):
            s_+=f_*(e_-s_)
            if up_:
                s_=min(s_,*Lo[max(0,i-2):i])
                if Lo[i]<s_: up_=False;s_,e_,f_,q_=e_,Lo[i],.02,0
                elif H[i]>e_: e_=H[i];f_=min(.2,f_+.02)
            else:
                q_+=1;s_=max(s_,*H[max(0,i-2):i])
                if H[i]>s_: up_=True;s_,e_,f_=e_,H[i],.02;r_[i]=q_
                elif Lo[i]<e_: e_=Lo[i];f_=min(.2,f_+.02)
        a&=pd.Series(r_)>=p['n']
    if sk=='SW110':      # Heikin-Ashi candles
        hc=((o+h+l+c)/4).values;ho=np.empty(n);ho[0]=o.iat[0]
        for i in range(1,n): ho[i]=(ho[i-1]+hc[i-1])/2
        gr=hc>ho;a&=pd.Series(gr&(l.values>=ho*(1-1e-9)))&(before(~gr)>=p['k'])
        a&=pd.Series(np.arange(n)>0)
    if sk=='SW111':
        m_=mo[z.k];mh=h.groupby(m_).max().values;w_={x:i for i,x in enumerate(sorted(set(m_)))};r_=np.zeros(n)
        for i in np.flatnonzero(REB['M'][z.k]&EL[z.s]):
            j=w_[m_[i]]-1;q_=0
            while j>=0 and q_<60 and mh[j]<K[i]: q_+=1;j-=1
            r_[i]=q_
        a&=pd.Series(r_)>=p['n']
    if sk in('SW62','SW63'): q=GR['q'+p['gk'][2:]];a&=pd.Series(q[z.s].reindex(z.k).fillna(0).values if z.s in q else 0.,range(n))>=p['gq']
    if sk=='SW62': m=int(p['lk'][3:]);a&=c/c.shift(m)-1-(pd.Series(GR[m][z.s].reindex(z.k).values) if z.s in GR[m] else np.nan)<=-p['lg']
    if sk=='SW63': a&=c>getattr(z,'top'+p['brk'][2:])
    assert sk!='SW65','not among these accounts'
    if sk=='SW66': a&=((np.minimum(o,c)-l)/(h-l).clip(lower=1e-9)>=p['wk'])&(z.wr>=p['rg'])
    if sk=='SW47': a&=c/c.shift(5)-1<=-p['f']
    if sk=='SW48': a&=z.r1<=-p['f']
    if sk=='SW43': g=(h-l)/c;a&=(z.r1>=p['r1'])&(z.r1.shift().abs()<=p['q1'])&(g.shift()/g.rolling(10).mean().shift(2)<=p['q2'])
    if sk=='SW44': a&=(NIR[z.k]<=-p['dn'])&(z.r1>=p['r1']);a&=(c>getattr(z,'top'+(p['brk'][2:]))) if p['brk']!='any' else True
    if sk=='SW45': d=c/h.rolling(20).max()-1;a&=(z.uc20>=p['k'])&(d<=-p['d0'])&(d>=-p['d1'])&((c>h.shift()) if p['trg']=='ph' else (c>pc))
    if sk=='SW46':
        g=((h-l)/c).shift();w=((h<=h.shift())&(l>=l.shift())).astype(float)
        a&=(c>h.shift())&({'nr4':g<=g.rolling(4).min()*(1+1e-9),'nr7':g<=g.rolling(7).min()*(1+1e-9),'ins':w.shift()>0,'ins2':(w.shift()>0)&(w.shift(2)>0)}[p['pat']])
    if sk=='SW33':
        g=np.zeros(n,bool);av=v.rolling(20).mean().shift();q=np.flatnonzero(((z.r1>=.07)&(v>=3*av)&(av>0)).values);vr=(v/av).values;r1=z.r1.values;ok=a&((z.volr>=p['vol']) if p.get('vol') else True)
        for i in np.flatnonzero(ok.values&EL[z.s]):
            e=q[q<i]
            if len(e): e=e[-1];g[i]=p['g0']<=i-e<=p['g1'] and r1[e]>=p['gz'] and vr[e]>=p['gv'] and K[e:i+1].min()/K[e]>=p['gh'] and K[i]>H[e:i].max()
        return g
    if p.get('vol'): a&=z.volr>=p['vol']
    if p.get('cpos'): a&=z.cpos>=p['cpos']
    if sk=='SW11': a&=(z.lage<=min(p['agemax'],1000))&((c>h.cummax().shift()) if p['brk']=='hiall' else c>getattr(z,'top'+p['brk'][2:]))
    if sk=='SW12': x=getattr(z,f"top{p['m']}");a&=(x/getattr(z,f"low{p['m']}")-1<p['wd'])&(c>x)
    if sk=='SW14':
        g=np.zeros(n,bool);big=((z.gap>=.05)&(v>=3*v.rolling(20).mean().shift())&(v.rolling(20).mean().shift()>0)).values;av=v.rolling(20).mean().shift().values;q=np.flatnonzero(big)
        for i in np.flatnonzero(a.values&EL[z.s]):
            e=q[q<i]
            if len(e): e=e[-1];g[i]=p['g0']<=i-e<=p['g1'] and z.gap.iat[e]>=p['gz'] and v.iat[e]/av[e]>=p['gv'] and K[e:i+1].min()/K[e]>=p['gh'] and K[i]>H[e:i].max()
        return g
    if sk=='SW16': m=int(p['rw'][3:]);r=c/NI.values[z.k];a&=(r>r.rolling(m).max().shift())&(z.near<=p['nmax'])
    if sk=='SW17': x=getattr(z,f"top{p['m']}");a&=(c/l.rolling(40).min()-1>=p['u'])&(x/getattr(z,f"low{p['m']}")-1<p['wd'])&(c>x)
    if sk=='SW20': a&=(c>getattr(z,'top'+p['brk'][2:]))&((z.adx>=p['adx']) if p['adx'] else True)
    if sk=='SW21': d=l.rolling(3).min()/h.rolling(20).max()-1;a&=(c>o)&(pc<o.shift())&(o<=pc*1.002)&(c>=o.shift())&(d<=-p['p0'])&(d>=-p['p1'])
    if sk=='SW24': a&=(z.circ>0)&(z.uc60<=p['k'])&(z.r1>=p['rm'])
    if sk=='SW25': m=p['m'];y=c.shift();a&=(y.rolling(m).max()/y.rolling(m).min()-1<=p['wd'])&(c>getattr(z,f'top{m}'));a&=(z.g3>=p['g3']) if p['g3']>-9 else True
    if sk=='SW28': a&=(z.r1>=p['r1'])&(z.gap<=.03)
    assert sk in('SW11','SW12','SW16','SW17','SW20','SW21','SW23','SW24','SW25','SW28','SW29','SW06','SW30','SW18','SW22','SW27','SW32','SW34','SW36','SW38','SW40','SW41','SW42','SW43','SW44','SW45','SW46','SW47','SW48','SW49','SW50','SW51','SW52','SW53','SW54','SW55','SW56','SW13','SW15','SW19','SW26','SW31','SW35','SW37','SW39',*[f'SW{x}' for x in range(57,113)]),sk
    return a
def stockok(p,z,atr=True):
    c=z.c;m=(z.to>=p['minto'])
    if p['rs']: m&=z.rs>=p['rs']
    if p['near']: m&=z.near>=p['near']
    if atr and p['atr']<1: m&=z.atr<=p['atr']
    if p['trend']=='c200': m&=c>z.sma200
    if p['trend']=='stack': m&=(c>z.sma50)&(z.sma50>z.sma200)
    return m
def more(p,z):
    m=pd.Series(True,range(len(z.c)))
    if p['g1max']<9: m&=~(z.g1>p['g1max'])
    if p['yomax']<9: m&=~(z.yo>p['yomax'])
    if p['uc']<99: m&=z.uc20<=p['uc']
    if p['contr']<9: m&=z.contr<=p['contr']
    if p['dp5m']: m&=z.dp5>=p['dp5m']
    if p['tomax']: m&=z.to<=p['tomax']
    if p['relmin']>-9: m&=z.rel3>=p['relmin']
    if p['togr']: m&=z.togr>=p['togr']
    if p['ext200']<9: m&=z.ext200<=p['ext200']
    if p['cposm']: m&=z.cpos>=p['cposm']
    if p['agemax']<9999: m&=z.lage<=p['agemax']
    if p['agemin']: m&=z.lage>=p['agemin']
    if p['vdry']<9: m&=z.vdry<=p['vdry']
    return m
# ---- second pass: day ranks for the many-factor strategy, then the signals of every strategy
VAL={'id20':lambda z:z.id20,'on60':lambda z:z.on60,'va6':lambda z:z.va6,'young':lambda z:-z.lage,'near':lambda z:z.near,'g1':lambda z:z.g1,'dp5':lambda z:z.dp5,'togr':lambda z:z.togr,'fip':lambda z:z.fip,'clen':lambda z:z.clen,'adx':lambda z:z.adx,'lowatr':lambda z:-z.atr,'small':lambda z:-z.to,'va3':lambda z:z.va3,'quiet':lambda z:-z.volr,'dry':lambda z:-z.vdry,'tight':lambda z:-z.contr,'g12':lambda z:z.g12,'g5':lambda z:z.c/z.c.shift(5)-1,'lowext':lambda z:-z.yo,'g6':lambda z:z.g6,'g3':lambda z:z.g3}
def fix(z):
    if 'dq' not in z.b: z.b=dict(z.b,dq=np.full(len(z.c),np.nan),dp=np.full(len(z.c),np.nan))
    return z
D00=FROM+1;QR={}
if any(p.get('score') in('on+g6','on+va6','p_on60') for sk,p in P.values() if sk in('SW23','SW29')):      # overnight strength ranked against all stocks of the day
    w={}
    for s in EL: z=Stock(s);w[s]=pd.Series(z.on60.values[EL[s]],index=z.k[EL[s]])
    RO=pd.concat(w,axis=1).rank(axis=1,pct=True);del w
if FACT:
    W={f:{} for f in FACT}
    for s in EL:
        z=fix(Stock(s))
        for f in FACT: W[f][s]=pd.Series(VAL[f](z).values[EL[s]],index=z.k[EL[s]])
    for f in FACT: QR[f]=pd.concat(W[f],axis=1).rank(axis=1,pct=True)
    del W
GR={}
if any(sk in('SW62','SW63','SW75','SW79','SW93') for sk,p in P.values()):      # groups of eight stocks that moved alike in the 120 days before the month
    CLS=pd.DataFrame({s:pd.Series(np.asarray(B[s]['c'],float),C2[pd.DatetimeIndex(B[s]['d'])].values) for s in B}).reindex(range(T)).ffill();DR=CLS/CLS.shift()-1;MV={m:CLS/CLS.shift(m)-1 for m in(1,5,21,63)};GV={m:{} for m in MV};TOV=pd.DataFrame({s:pd.Series(pd.Series(np.asarray(B[s]['to'],float)).rolling(20).mean().values[EL[s]],C2[pd.DatetimeIndex(B[s]['d'])].values[EL[s]]) for s in EL}).reindex(range(T))
    first_=[t for t in range(121,T) if mo[t]!=mo[t-1]]
    for j,f in enumerate(first_):
        if f<D00-1 and (j+1<len(first_) and first_[j+1]<=D00-1): continue
        end=first_[j+1] if j+1<len(first_) else T;liq=[s for s in TOV.columns if TOV[s].iat[f-1]>=1000];R=DR.iloc[f-120:f][liq];R=R.loc[:,(R.notna().sum()>=100)&(((R!=0)&R.notna()).sum()>=90)];X=R.clip(-.2,.2).fillna(0);X=X.sub(X.mean(axis=1),axis=0);Q=X.corr().values.copy();np.fill_diagonal(Q,-9);nm=np.array(X.columns)
        for i,s in enumerate(nm):
            if s not in EL: continue
            g=list(nm[np.argsort(-Q[i],kind='stable')[:8]])
            for m in MV: GV[m].setdefault(s,[]).append(MV[m][g].iloc[f:end].mean(axis=1))
    for m in GV: GR[m]=pd.DataFrame({s:pd.concat(x) for s,x in GV[m].items()})
    EM_=pd.DataFrame({s:pd.Series(True,C2[pd.DatetimeIndex(B[s]['d'])].values[EL[s]]) for s in EL}).reindex(range(T)).fillna(False).astype(bool)
    for m,nme in((21,'q1'),(63,'q3')): GR[nme]=GR[m].where(EM_.reindex(index=GR[m].index,columns=GR[m].columns).fillna(False).astype(bool)).rank(axis=1,pct=True)
    del CLS,DR,MV,TOV,GV
LOW1={'SW15','SW07','SW22','SW24','SW28','SW32','SW38','SW43','SW44','SW46','SW50','SW52','SW56','SW66','SW73','SW78','SW79','SW84','SW85','SW90','SW100','SW101','SW102','SW104','SW105'}
def ownstop(sk,p,z):      # the strategy's own stop loss: a low of the chart. Kept as a share of the close in single precision, as the engine does, so that exact touches fall the same way
    l=z.l
    if sk in LOW1: x=l
    elif sk in('SW05','SW12','SW17','SW25','SW97'): x=getattr(z,f"low{p['m']}")
    elif sk=='SW27': x=z.low20
    elif sk in('SW36','SW89'): x=l.rolling(3).min()
    elif sk=='SW04': return getattr(z,f"sma{p['ma']}").values*.97
    elif sk=='SW09': return np.maximum((l/z.c).astype(np.float32).values,np.float32(.9)).astype(float)*z.c.values.astype(np.float32).astype(float)
    elif sk in('SW14','SW33'):      # low of the last big gap day / big up day
        av=z.v.rolling(20).mean().shift();q=np.flatnonzero((((z.gap>=.05) if sk=='SW14' else (z.r1>=.07))&(z.v>=3*av)&(av>0)).values);r=np.full(len(l),np.nan)
        for i in range(len(l)):
            e=q[q<i]
            if len(e): r[i]=l.iat[e[-1]]
        x=pd.Series(r)
    elif sk=='SW01':      # low of the flag: lowest low after the top of the pole, until yesterday
        W=p['W'];H,Lo=z.h.values,l.values;r=np.full(len(l),np.nan)
        for i in np.flatnonzero(EL[z.s]):
            if i<W+22: continue
            q=i-W+int(np.argmax(H[i-W:i]))
            if i-1-q>=3: r[i]=Lo[q+1:i].min()
        x=pd.Series(r)
    elif sk in('SW02','SW06','SW08','SW10'): raise SystemExit(f'own stop of {sk} not written')
    else: x=l.rolling(5).min()
    return (x/z.c).astype(np.float32).values.astype(float)*z.c.values.astype(np.float32).astype(float)
def quick(p,z,W,reg=True):      # the same comparisons as stockok and more, only on the rows W
    c_=z.__dict__.setdefault('_w',{})
    def g(q):
        if q not in c_: c_[q]=np.asarray(z.c if q=='c' else getattr(z,q),float)[W]
        return c_[q]
    m=g('to')>=p['minto']
    if reg: m&=REG[p['reg']][z.k[W]]
    if p['rs']: m&=g('rs')>=p['rs']
    if p['near']: m&=g('near')>=p['near']
    if not m.any(): return False
    if reg and p['atr']<1: m&=g('atr')<=p['atr']
    if p['trend']=='c200': m&=g('c')>g('sma200')
    if p['trend']=='stack': m&=(g('c')>g('sma50'))&(g('sma50')>g('sma200'))
    if not reg: return bool(m.any())
    if p['g1max']<9: m&=~(g('g1')>p['g1max'])
    if p['yomax']<9: m&=~(g('yo')>p['yomax'])
    if p['uc']<99: m&=g('uc20')<=p['uc']
    if p['contr']<9: m&=g('contr')<=p['contr']
    if p['dp5m']: m&=g('dp5')>=p['dp5m']
    if p['tomax']: m&=g('to')<=p['tomax']
    if p['relmin']>-9: m&=g('rel3')>=p['relmin']
    if p['togr']: m&=g('togr')>=p['togr']
    if p['ext200']<9: m&=g('ext200')<=p['ext200']
    if p['cposm']: m&=g('cpos')>=p['cposm']
    if p['agemax']<9999: m&=g('lage')<=p['agemax']
    if p['agemin']: m&=g('lage')>=p['agemin']
    if p['vdry']<9: m&=g('vdry')<=p['vdry']
    return bool(m.any())
SG={k:[] for k in P};KEEP={k:[] for k in P};order={s:i for i,s in enumerate(names)}
for s in EL:
    z=fix(Stock(s));el=pd.Series(EL[s]);t=z.k;W_=np.flatnonzero(EL[s]&(t>=D00-1))
    if not len(W_): continue
    for k,(sk,p) in P.items():
        if sk in('SW06','SW23','SW29','SW30'):
            on_=(LEFT[t]==p['tl']) if sk=='SW29' else REB[p['reb']][t]
            if not on_[W_].any() or not quick(p,z,W_,False): continue
        elif not quick(p,z,W_): continue
        ow=p['stop']=='own';kk=int(p['stop'][0]) if isinstance(p['stop'],str) and not ow else 0;STP=(lambda i:SV[i]) if ow else (lambda i:max(z.c.iat[i]-kk*z.atrabs.iat[i],.6*z.c.iat[i]) if kk else 0.);SV=ownstop(sk,p,z) if ow else None
        if sk in('SW06','SW23','SW29','SW30'):
            on=(LEFT[t]==p['tl']) if sk=='SW29' else REB[p['reb']][t]
            sc=getattr(z,p['score']) if sk!='SW30' else sum(pd.Series(QR[p[f]][s].reindex(t).values).where(~el,pd.Series(QR[p[f]][s].reindex(t).fillna(0).values)) for f in('f1','f2','f3','f4') if p[f]!='none')
            if sk!='SW29':
                for i in np.flatnonzero((el&stockok(p,z,False)&sc.notna()).values&on): KEEP[k].append((t[i],s,sc.iat[i]))
            m=(el&stockok(p,z)&more(p,z)&sc.notna()).values&on&REG[p['reg']][t]
            for i in np.flatnonzero(m): SG[k].append((t[i],s,i,sc.iat[i],0.,STP(i),z.to.iat[i]*1e5))
            continue
        m0=(el&stockok(p,z)&more(p,z)).values&REG[p['reg']][t]
        if not m0.any(): continue
        m=m0&np.asarray(signal(sk,p,z),bool)
        if not m.any(): continue
        r1=getattr(z,p['rank']);r2=getattr(z,p['rank2']) if p['rank2']!='none' else r1*0
        for i in np.flatnonzero(m): SG[k].append((t[i],s,i,r1.iat[i],r2.iat[i],STP(i),z.to.iat[i]*1e5))
    del z
SG={k:[q for q in x if q[0]>=FROM] for k,x in SG.items()};KEEP={k:[q for q in x if q[0]>=FROM] for k,x in KEEP.items()};KEYS=list(P)
def row_of(s,t):
    d=np.asarray(B[s]['d'],'datetime64[D]');i=int(np.searchsorted(d,np.datetime64(cal[t].date())));return i if i<len(d) and d[i]==np.datetime64(cal[t].date()) else None
if ST:
    assert ST['keys']==KEYS,'other rules than the state was made with'
    for n_,x in ST['signals'].items():
        for s,a,b_,st,c_,adv in x:
            s=ren_.get(s,s);i=row_of(s,FROM-1) if s in B else None
            if i is None: print('kept signal without prices:',s);continue
            now=float(B[s]['c'][i]);SG[KEYS[int(n_)]].append((FROM-1,s,i,a,b_,st if now==c_ else st*now/c_,adv))
SX={}
def stock(s):
    if s not in SX: SX[s]=Stock(s);SX[s].row=dict(zip(SX[s].k.tolist(),range(len(SX[s].k))))
    return SX[s]
D0=int(cal.searchsorted(DAY0));LIM={'open':None,'lim0':0.,'lim1':.01,'lim2':.02,'lim3':.03,'lim4':.04,'lim5':.05,'lim7':.07,'lim10':.1,'brk':'stop'};QUICK=('SW08','SW41','SW42','SW47','SW48','SW49','SW50','SW54','SW55','SW57','SW58','SW59','SW60','SW61','SW62','SW64','SW66','SW67','SW68','SW75','SW76','SW81','SW82','SW93','SW100');READY={};NXT={}
def part(k):      # the orders of one strategy: {day of the order: [(rank, stock order, stock, row, stop, normal turnover)]}, its signals by day, the stocks it may keep at a rebalancing check
    if k in READY: return READY[k]
    sk,p=P[k];Q=pd.DataFrame(SG[k],columns=['t','s','i','a','b','st','adv']);Q=Q[Q.t>=D0-1].astype({'t':int,'i':int,'a':float,'b':float,'st':float,'adv':float});good=None
    if sk in('SW06','SW23','SW29','SW30'):
        Q=Q[Q.groupby('t').a.rank(ascending=False)<=p['N']];Q['rk']=Q.a
        if sk!='SW29': K=pd.DataFrame(KEEP[k],columns=['t','s','a']).astype({'t':int,'a':float});K=K[K.groupby('t').a.rank(ascending=False)<=p['N']*p['buf']];good=set(zip(K.t,K.s))
    elif p['rank2']!='none': Q['rk']=Q.groupby('t').a.rank(pct=True).fillna(0)+Q.groupby('t').b.rank(pct=True).fillna(0)
    else: Q['rk']=Q.a
    O={};SIG={};NX=[]
    for q in Q.itertuples():
        SIG.setdefault(q.t,set()).add(q.s);x=stock(q.s)
        if q.i+1<len(x.k): O.setdefault(int(x.k[q.i+1]),[]).append((-q.rk if q.rk==q.rk else 9e9,order[q.s],q.s,q.i,q.st,q.adv))
        elif q.t==T-1: NX.append((-q.rk if q.rk==q.rk else 9e9,order[q.s],q.s,q.i,q.st,q.adv))
    READY[k]=(sk,p,O,SIG,good,~REG['n200' if p['regx']==1 else p['regx']] if p['regx'] else np.zeros(T,bool));NXT[k]=sorted(NX);return READY[k]
TPLUS=int(C2[C2.index>=pd.Timestamp('2023-01-27')].iloc[0])
NUM=('q','q0','p','st','hi','h1','T','H','B','R0')
def back(v,KS,L):      # an account as it was after the last evening; a split since then changes the number of shares and every price of it
    if not ST: return 1e6,{},0,[],{},[],{}
    x=ST['accounts'][v];H={};last={}
    for w in x['holdings']:
        w=dict(w);s=ren_.get(w['stock'],w['stock']);del w['stock'];n_=w.pop('lot');day=w.pop('day');c_=w.pop('close');k_=spl_.get(s,1.)
        for q in('p','st','hi','T','H','B','R0'): w[q]=w[q]*k_ if w[q]<1e17 else w[q]
        if w['h1'] is not None: w['h1']*=k_
        w['q']/=k_;w['q0']/=k_;last[s]=c_*k_;w['t']=int(C2[pd.Timestamp(day)]);w['e']=row_of(s,w['t']);sk,p,_,_,good,off_=L[w['src']];w.update(sk=sk,P=p,good=good,off=off_);H[(s,n_)]=w
    return x['cash'],H,x['lot'],list(x['equity']),{ren_.get(s,s):FROM-1+n for s,n in x['wait'].items()},list(x['trades']),last
def pack(v,cash,H,lot,E,wait,log,last):      # the same, to be kept
    W=[]
    for (s,n_),w in H.items(): W.append(dict({q:(None if w[q] is None else float(w[q])) for q in NUM},stock=s,lot=n_,day=str(cal[w['t']].date()),close=float(last[s]),src=int(w['src']),pl=bool(w['pl']),pend=bool(w['pend']),intr=bool(w['intr']),dc=int(w['dc']),why=w.get('why',''),open=bool(w.get('open'))))
    return dict(cash=float(cash),lot=int(lot),equity=[float(x) for x in E],wait={s:int(x-(T-1)) for s,x in wait.items() if x>T-1},trades=log,holdings=W)
def run(v,cost=.0025,share=1e12):
    m=REP[v]['p'];slots=m['n'];cap=m.get('cap') or 1/slots;same=m.get('same') or 0.;repl=int(m.get('rep') or 0);KS=ACC[v];L=[part(k) for k in KS];cash,H,lot,E,wait,log,last=back(v,KS,L);close_={}
    def close(u,x,t):      # u = (stock, number of the lot)
        nonlocal cash
        w=H.pop(u);s=u[0];cash+=w['q']*x*(1-cost);g=(x if w['h1'] is None else .5*(x+w['h1']))*(1-cost)/(w['p']*(1+cost))-1;log.append(dict(stock=s,buy=str(cal[w['t']].date()),sell=str(cal[t].date()),strategy=w['sk'],buy_price=float(w['p']),sell_price=float(x),half=None if w['h1'] is None else float(w['h1']),shares=float(w['q0']),ret=float(g),why=w.get('why',''),lot=int(u[1]),src=int(w['src']),risk=float(w['R0']),stop=float(w['st']),at_open=bool(w.get('open'))));log[-1]['rs']=float(g*w['q0']*w['p']*(1+cost))
        if w['P']['cd'] and g<0: wait[s]=t+w['P']['cd']
    for t in range(max(D0,FROM),T):
        val=cash+sum(w['q']*last[u[0]] for u,w in H.items());later=0.;old=lambda w:t-w['t']>=(2 if t>=TPLUS else 3)
        def morning(u,x):      # sold at this open: part of the money can be used at once, the rest from tomorrow; the stock is not bought back today
            nonlocal cash,later
            w=H.pop(u);s=u[0];pr=w['q']*x*(1-cost);cash+=same*pr;later+=(1-same)*pr;g=(x if w['h1'] is None else .5*(x+w['h1']))*(1-cost)/(w['p']*(1+cost))-1;log.append(dict(stock=s,buy=str(cal[w['t']].date()),sell=str(cal[t].date()),strategy=w['sk'],buy_price=float(w['p']),sell_price=float(x),half=None if w['h1'] is None else float(w['h1']),shares=float(w['q0']),ret=float(g),why=w.get('why',''),lot=int(u[1]),src=int(w['src']),risk=float(w['R0']),stop=float(w['st']),at_open=bool(w.get('open'))));log[-1]['rs']=float(g*w['q0']*w['p']*(1+cost));wait[s]=max(wait.get(s,-1),t)
            if w['P']['cd'] and g<0: wait[s]=t+w['P']['cd']
        def opens(s):
            f=stock(s);j=f.row.get(t);return None if j is None or f.h.iat[j]==f.l.iat[j] else f.o.iat[j]
        if same>0:
            for u in list(H):
                if H[u]['pend'] and H[u].get('pl') and old(H[u]) and opens(u[0]) is not None: morning(u,opens(u[0]))
        if repl>0:
            nr=0;left=cash;places=slots-len(H)
            for q_,s in [(i,s) for i,x in enumerate(L) for s in sorted(x[3].get(t-1,()),key=lambda s:order[s])]:
                if wait.get(s,-1)>=t or any(u[0]==s for u in H): continue
                if places>0 and left>=.5*cap*val: left-=min(cap*val,left);places-=1;continue
                if nr>=repl: break
                W=[(last[u[0]]/w['p']-1,u) for u,w in H.items() if w['src']>q_ and old(w) and opens(u[0]) is not None]
                if W: u=min(W)[1];morning(u,opens(u[0]));nr+=1
        free=slots-len(H);full=free==0;held=0.;new=0
        for src_,(sk,p,O,SIG,good,off_) in enumerate(L):
            en=p['entry'];lim=LIM.get(en,en);size=(1. if p['hs']=='none' or REG[p['hs']][t-1] else .5)*p.get('wt',1.)
            for _,_,s,i,st,adv in sorted(O.get(t,[])):
                f=stock(s);o,h,l=f.o.iat[i+1],f.h.iat[i+1],f.l.iat[i+1];c=f.c.iat[i];intr=False
                if not f.b['eq'][i+1] or h==l: continue
                if lim is None:
                    if o>(1+p['gapmax'])*c: continue
                    x=o;fill=True
                elif lim=='stop':
                    if o>(1+p['gapmax'])*c: continue
                    LM=f.h.iat[i]*1.001;fill=o>=LM or h>LM;x=o if o>=LM else LM
                    if fill and x>(1+p['gapmax']+.02)*c: continue
                elif en[:2]=='up':
                    if o<(1+int(en[2:])/100)*c or o>(1+p['gapmax'])*c: continue
                    x=o;fill=True
                elif en[:2]=='ol':
                    if o>(1+p['gapmax'])*c: continue
                    x=LM=o*(1-int(en[2:])/100);fill=l<LM;intr=True
                elif en[0] in 'mw' and en[1:].isdigit():
                    LM=getattr(f,'lvl'+en).iat[i]
                    if not(LM<c and LM>=.9*c): continue
                    fill=o<=LM or l<LM;x=o if o<=LM else LM;intr=x!=o
                elif en[0]=='h' and en[1:].isdigit():
                    LM=getattr(f,'lvl'+en).iat[i]*1.001
                    if not(LM<=(1+p['gapmax']+.02)*c) or o>(1+p['gapmax'])*c: continue
                    fill=o>=LM or h>LM;x=o if o>=LM else LM
                else: LM=c*(1-lim);fill=o<=LM or l<LM;x=o if o<=LM else LM;intr=x!=o
                sl=st if st else (x*(1-p['stop']) if p['stop'] else 0.)
                if sl>=x: continue
                if wait.get(s,-1)>=t or free<=0 or new>=m['maxnew']: continue
                mine=[w for u,w in H.items() if u[0]==s];have=sum(w['q']*last.get(s,0.) for w in mine)
                if mine and (len(mine)>m.get('pyr',0) or any(w['t']==t or last[s]<=w['p'] for w in mine)): continue      # another lot only when every earlier one is older than today and in profit
                q=np.floor(min((cap*val-have)/x*size,((2*share*adv-have)/x*size if mine else 9e18),share*adv/x,(cash-held)/(x*(1+cost))))
                if q<1 or q*x<.02*val: continue
                free-=1;new+=1
                if not fill: held+=q*x*(1+cost);continue
                R=x-sl if sl>0 else .1*x;cash-=q*x*(1+cost);lot+=1;H[(s,lot)]=dict(open=bool(x==o),R0=float(R),src=src_,pl=False,sk=sk,P=p,good=good,off=off_,q=q,q0=q,p=x,e=i+1,st=sl,pend=False,t=t,intr=intr,hi=c,h1=None,dc=0,T=x+p['tgt']*R if p['tgt'] else 1e18,H=x+p['half']*R if p['half'] and (not p['tgt'] or p['half']<p['tgt']) else 1e18,B=x+p['be']*R if p['be'] else 1e18)
        if full and any(p['swp'] for _,p,*_ in L):
            own_={u[0] for u in H};waiting=any(s not in own_ and wait.get(s,-1)<t for x in L for s in x[3].get(t-1,()));leave=False;W=[]
            for u,w in H.items():
                s=u[0];f=stock(s);j=f.row.get(t);p=w['P']
                if j is None: continue
                o,h,l,c=f.o.iat[j],f.h.iat[j],f.l.iat[j],f.c.iat[j]
                if h==l: continue
                if w['pend'] or (not p['sc'] and o<=w['st'] and j>w['e']) or (o>=min(w['T'],f.c.iat[j-1]*(1+p['jump']) if p.get('jump') else 1e18) and j>w['e']) or (j-w['e']+1>=p['maxh'] and c==o): leave=True
                if p['swp'] and t-w['t']>=p['swp'][0] and last[s]/w['p']-1<p['swp'][1]: W.append((last[s]/w['p']-1,u,o))
            if waiting and not leave and W: g,u,o=min(W);H[u]['why']='its place was needed: sold at the open';close(u,o,t)
        for u in list(H):
            s=u[0];w=H[u];p=w['P'];sk=w['sk'];f=stock(s);j=f.row.get(t)
            if j is None: continue
            o,h,l,c=f.o.iat[j],f.h.iat[j],f.l.iat[j],f.c.iat[j];n=j-w['e']+1;x=None;close_[s]=c
            if h==l:
                if (c if p['sc'] else l)<=w['st']: w['pend']=True;w['pl']=bool(p['sc']);w['why']='stop, but the share was locked at its price limit: sold at the next open'
                elif n>=p['maxh']: w['pend']=True;w['pl']=False;w['why']='longest holding time reached, share locked at its price limit: sold at the next open'
            elif w['pend']: x=o
            elif not p['sc'] and l<=w['st']: x=min(o,w['st']) if n>1 else w['st'];w['why']='stop'
            else:
                ok=not(n==1 and w['intr'])
                tp=min(w['T'],f.c.iat[j-1]*(1+p['jump']) if p.get('jump') and n>1 else 1e18)
                if ok and w['h1'] is None and h>=w['H'] and w['H']<=tp: a=max(o,w['H']) if n>1 else w['H'];w['h1']=a;cash+=w['q0']*.5*a*(1-cost);w['q']-=w['q0']*.5
                if ok and h>=tp: x=max(o,tp) if n>1 else tp;w['why']='target'
                elif n>=p['maxh']: x=c;w['why']=f"longest holding time ({p['maxh']} trading days)"
                else:
                    w['hi']=max(w['hi'],c);w['dc']=w['dc']+1 if c<f.c.iat[j-1] else 0
                    if c>=w['B']: w['st']=max(w['st'],w['p']*1.005)
                    lock=p['lock'];tr=lock[1] if lock and w['hi']>=w['p']*(1+lock[0]) else p['trail'];bad=p['sc'] and c<=w['st'];bad|=bool(p.get('xma')) and c<getattr(f,f"sma{p.get('xma')}").iat[j];bad|=bool(p['chan']) and c<getattr(f,f"low{p['chan']}").iat[j];bad|=bool(w['off'][t])
                    if sk in QUICK and p.get('x','none')!='none': bad|=(f.rsi2.iat[j]>70) if p['x']=='rsi70' else (c>getattr(f,'sma'+p['x'][1:]).iat[j])
                    bad|=w['good'] is not None and bool(REB[p['reb']][t]) and (t,s) not in w['good'];bad|=bool(tr) and c<(1-tr)*w['hi'];bad|=bool(p['atrk']) and c<w['hi']-p['atrk']*f.atrabs.iat[j]
                    bad|=bool(p['xst']) and getattr(f,f"st{p['xst']}").iat[j]==0;bad|=bool(p['climax']) and n>=5 and c>=f.c.iat[j-5]*(1+p['climax']);bad|=bool(p.get('tstop')) and n>=p['tstop'] and c<w['p']*p['tmin']
                    bad|=bool(p.get('dnx')) and w['dc']>=p['dnx']
                    if bad: w['pend']=True;w['pl']=True;w['why']='closed at or below its stop: sold at the next open' if p['sc'] and c<=w['st'] else 'its exit rule was met at the close: sold at the next open'
            if x is None and j==len(f.k)-1 and '~' in s: x=c;w['why']='trading in the share stopped'      # the history of this share ended with a long halt
            if x is not None: close(u,x,t)
        cash+=later;last.update(close_);close_.clear()
        E.append(cash+sum(w['q']*last[u[0]] for u,w in H.items()))
    KEPT['accounts'][v]=pack(v,cash,H,lot,E,wait,log,last)
    return finish(v,m,KS,L,cash,H,wait,last,E,log,cost,slots,cap,same,own=lambda w:T-w['t']>=2)
AHEAD={s_:k_ for s_,d_,k_ in CFG.get('ahead') or [] if d_==str(NEXT.date())}
def howto(p,f,i):      # the conditions of one order in words, and the price that is expected to be paid
    k_=AHEAD.get(f.s,1.);en=p['entry'];c=f.c.iat[i]*k_;h=f.h.iat[i]*k_;lim=LIM.get(en,en);top=(1+p['gapmax'])*c
    if lim is None: return f'at the open, only if it opens at Rs {top:.2f} or lower',min(c,top)
    if lim=='stop': return f'when the price goes above Rs {h*1.001:.2f}; not if it opens above Rs {top:.2f}',max(h*1.001,c)
    if en[:2]=='up': return f'at the open, only if it opens between Rs {(1+int(en[2:])/100)*c:.2f} and Rs {top:.2f}',(1+int(en[2:])/100)*c
    if en[:2]=='ol': return f'limit order {int(en[2:])}% under the opening price, only if it opens at Rs {top:.2f} or lower',min(c,top)*(1-int(en[2:])/100)
    if en[0] in 'mw' and en[1:].isdigit():
        x=getattr(f,'lvl'+en).iat[i]*k_;return (f'limit order at Rs {x:.2f}',x) if x<c and x>=.9*c else (None,0)
    if en[0]=='h' and en[1:].isdigit():
        x=getattr(f,'lvl'+en).iat[i]*1.001*k_;return (f'when the price goes above Rs {x:.2f}; not if it opens above Rs {top:.2f}',max(x,c)) if x<=(1+p['gapmax']+.02)*c else (None,0)
    return f'limit order at Rs {c*(1-lim):.2f}',c*(1-lim)
def finish(v,m,KS,L,cash,H,wait,last,E,log,cost,slots,cap,same,own):
    """the account after the last day, and what it will do at the next session"""
    val=cash+sum(w['q']*last[u[0]] for u,w in H.items());hold=[];money=cash;places=slots-len(H);gone=set()
    for u,w in H.items():
        s=u[0];f=stock(s);j=len(f.k)-1;c=f.c.iat[j];p=w['P'];n=j+1-w['e']+1;tp=min(w['T'],c*(1+p['jump']) if p.get('jump') else 1e18);do=[]
        if w['pend']:
            do=['SELL at the open']
            if w.get('pl') and own(w): money+=same*w['q']*c*(1-cost);places+=1;gone.add(s)
        else:
            if w['st']>0: do.append(f"sell if the price falls to Rs {w['st']:.2f}" if not p['sc'] else f"sell the next morning if it closes at Rs {w['st']:.2f} or lower")
            if w['h1'] is None and w['H']<=tp and w['H']<1e17: do.append(f"sell half at Rs {w['H']:.2f}")
            if tp<1e17: do.append(f'sell at Rs {tp:.2f}')
            if n>=p['maxh']: do.append('sell at the close (longest holding time reached)')
        hold.append(dict(stock=s,lot=int(u[1]),src=int(w['src']),strategy=w['sk'],risk=float(w['R0']),at_open=bool(w.get('open')),half=None if w['h1'] is None else float(w['h1']),shares0=float(w['q0']),stop=float(w['st']),target=float(min(w['T'],w['H'])) if min(w['T'],w['H'])<1e17 else None,rs=float((w['q0']*.5*w['h1']*(1-cost) if w['h1'] is not None else 0.)+w['q']*c-w['q0']*w['p']*(1+cost)),bought=str(cal[w['t']].date()),buy_price=float(w['p']),shares=float(w['q']),close=c,value=w['q']*c,ret=(c if w['h1'] is None else .5*(c+w['h1']))/w['p']-1,days=n-1,longest=p['maxh'],todo=do,sell_open=bool(w['pend'])))
    buys=[];t=T;left=money;pl=places;own_={u[0] for u in H}
    for src,(k,x) in enumerate(zip(KS,L)):
        sk,p=x[0],x[1];size=(1. if p['hs']=='none' or REG[p['hs']][T-1] else .5)*p.get('wt',1.)
        for rk,_,s,i,st,adv in NXT.get(k,[]):
            f=stock(s);txt,px=howto(p,f,i)
            if txt is None or wait.get(s,-1)>=t or s in gone: continue
            mine=[w for u,w in H.items() if u[0]==s]
            if mine and (len(mine)>m.get('pyr',0) or any(last[s]<=w['p'] for w in mine)): continue
            k_=AHEAD.get(s,1.);st=st*k_;have=sum(w['q']*last[s] for w in mine);q=np.floor(min((cap*val-have)/px*size,money/(px*(1+cost))));sl=st if st else px*(1-p['stop']) if p['stop'] else 0.
            if sl>=px or (st and st>=px): sl=st
            buys.append(dict(n=len(buys)+1,strategy=sk,stock=s,how=txt,price=px,shares=float(max(q,0)),rupees=float(max(q,0)*px),stop=float(sl),stop_close=bool(p['sc']),longest=p['maxh'],close=float(f.c.iat[i]*k_),adds=bool(mine),split=k_ if k_!=1. else None))
    OUT['accounts'][v]=dict(value=val,cash=cash,places=int(places),slots=slots,maxnew=m['maxnew'],equity=[float(x) for x in E],trades=log,holdings=hold,buys=buys)
OUT=dict(last=str(cal[-1].date()),next=str(NEXT.date()),days=[str(d.date()) for d in cal[D0:]],nifty50=[float(x) for x in NI.iloc[max(D0-1,0):]],midcap150=[float(x) for x in MI.iloc[max(D0-1,0):]],stocks=len(names),eligible=int(sum(bool(EL[s][-1]) and C2[pd.DatetimeIndex(B[s]['d'][-1:])].values[0]==T-1 for s in EL)),signals=sum(q[0]==T-1 for x in SG.values() for q in x),rules=sum(any(q[0]==T-1 for q in x) for x in SG.values()),accounts={})
KEPT=dict(day0=str(DAY0.date()),last=str(cal[-1].date()),keys=KEYS,reg={q:int(x[T-1]) for q,x in REG.items()},signals={str(n_):[[q[1],float(q[3]),float(q[4]),float(q[5]),float(B[q[1]]['c'][q[2]]),float(q[6])] for q in SG[k] if q[0]==T-1] for n_,k in enumerate(KEYS) if any(q[0]==T-1 for q in SG[k])},accounts={})
for v in WANT: run(v)
for f_,x_ in((CFG.get('save') or CFG['state'],KEPT),(CFG['out'],OUT)):
    json.dump(x_,open(f_+'.part','w'),default=float);os.replace(f_+'.part',f_)
print('new sessions',max(0,T-max(FROM,D0)),'| last day',OUT['last'],'| next session',OUT['next'],'| shares',OUT['stocks'],'eligible',OUT['eligible'],'| signals of the last day',OUT['signals'],'from',OUT['rules'],'of',len(P),'rule settings |',round(time.time()-T0_),'s',flush=True)
