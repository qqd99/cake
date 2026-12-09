"""Render Procedural Symphony v2 music, then mix independently timed Foley."""
import argparse, hashlib, importlib.util, json, math, re, subprocess as sp, sys, wave
from pathlib import Path
import numpy as np

SKILL_ROOT = Path(__file__).resolve().parent.parent
_LINKED_ENGINE = SKILL_ROOT / "music_engine" / "procedural_symphony_v2.py"
ENGINE_PATH = _LINKED_ENGINE if _LINKED_ENGINE.is_file() else Path(r"E:\QStuffs\procedural_music_generator_final\procedural_symphony_v2.py")


def load_engine():
    if not ENGINE_PATH.is_file():
        raise FileNotFoundError(f"Required Procedural Symphony v2 generator is missing at {ENGINE_PATH}.")
    spec = importlib.util.spec_from_file_location("procedural_symphony_v2", ENGINE_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


tau=2*np.pi
R=48000
db=lambda x: float(20*np.log10(np.sqrt(np.mean(np.square(x)))+1e-12))
def tt(s):return np.arange(round(s*R))/R
def hz(m):return 440*2**((m-69)/12)
def smooth(x):
 q=np.clip(x,0,1);return q*q*(3-2*q)
def ad(t,a=.003,d=.02):return smooth(t/a)*smooth((len(t)/R-t)/d)
def bp(x,lo,hi):
 f=np.fft.rfftfreq(len(x),1/R)
 u=(f/max(1,lo))**6
 return np.fft.irfft(np.fft.rfft(x)*(u/(1+u))/(1+(f/hi)**8),len(x))
def noise(t,a,b):return bp(rng.standard_normal(len(t)),a,b)
def pan(x,p=0):
 a=(p+1)*np.pi/4
 return np.column_stack([np.cos(a)*x,np.sin(a)*x])
def bus():return np.zeros((N,2),np.float32)
def put(buf,x,t,gain=1.,p=0.):
 if x.ndim==1:x=pan(x,p)
 i=round(t*R)%N; n=min(N-i,len(x));buf[i:i+n]+=gain*x[:n]
 if n<len(x):buf[:len(x)-n]+=gain*x[n:]
def meter(y):
 raw=np.asarray(y,dtype='<f4').tobytes()
 r=sp.run(['ffmpeg','-hide_banner','-nostdin','-f','f32le','-ar',str(R),'-ac','2','-i','-','-af','ebur128=peak=true','-f','null','-'],input=raw,capture_output=True,check=True)
 s=r.stderr.decode(errors='replace').split('Summary:')[-1]
 return float(re.search(r'I:\s*([-\d.]+) LUFS',s)[1]),float(re.search(r'Peak:\s*([-\d.]+) dBFS',s)[1])


FX={'crack','chop','pour','boil','sear','flip','shake','plate','land','fork','dip','herbs','butter'}
MUSIC_FIELDS={'seed','form_name','symmetric_loop','taper_loop_out','darkness','grit','brightness','density','root_midi',
 'target_bpm','beat_anchors','bpm_curve','tension_curve','layer_curves','cue_points_sec','climax_times_s',
 'action_cues','tape_stops','min_bpm','max_bpm','max_accel_bpm_s','voice_profile','arp_gain_db',
 'harmony','build_style','drop_impact','sound_world','melody_engine','melody_seed','melody_archetype',
 'intro_style','lyrical_phrase_bars','drop_pad_lift','lead_ceiling_midi','target_rms_dbfs','piano_samples_dir','piano_only'}
def main():
 global N,rng
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('plan',type=Path); p.add_argument('out',type=Path); p.add_argument('--music-only',action='store_true')
 a=p.parse_args()
 plan=json.loads(a.plan.read_text(encoding='utf-8-sig'))
 if set(plan)-{'seconds','music','cues'}:p.error('Use only seconds, music and cues; custom melodies/bars are not supported.')
 cfg=dict(plan['music']); cues=plan.get('cues',[])
 if set(cfg)-MUSIC_FIELDS:p.error('Use supported Symphony settings; custom notes are not supported.')
 duration=float(plan['seconds'])
 if not math.isfinite(duration) or not 0<duration<=120:p.error('Use exact 48 kHz runtime up to 120 seconds.')
 N=round(duration*R)
 if abs(N/R-duration)>1e-8:p.error('Runtime must be representable at 48 kHz.')
 if sum(cfg.get(k) is not None for k in ('beat_anchors','bpm_curve','target_bpm'))>1:
  p.error('Choose only one of beat_anchors, bpm_curve, and target_bpm.')
 if not any(cfg.get(k) is not None for k in ('beat_anchors','bpm_curve','target_bpm')):cfg['target_bpm']=120
 if 'form_name' not in cfg:cfg.setdefault('symmetric_loop',True)
 if not cfg.get('piano_samples_dir'):cfg.setdefault('voice_profile','soft_rhodes')
 try:
  engine=load_engine()
 except FileNotFoundError as error:p.error(str(error))
 except ImportError as error:
  p.error(f'Procedural Symphony v2 requires NumPy and SciPy. Try the installed Miniconda Python. {error}')
 roles={role for form in engine.FORMS.values() for role,_ in form}|{'organ'}
 if 'cue_points_sec' in cfg and (not cfg['cue_points_sec'] or cfg['cue_points_sec'][0][0]!=0 or any(role not in roles or not 0<=t<duration for t,role in cfg['cue_points_sec'])):
  p.error('Section map must start at zero and contain valid Symphony roles and times.')
 climaxes=cfg.get('climax_times_s',[])
 if any(not 0<t<duration for t in climaxes):p.error('A climax must be inside the reel, with time to reset.')
 for c in cues:
  if set(c)-{'at','kind','length','gain','pan'} or c['kind'] not in FX or not 0<=c['at']<duration or not 0<c.get('length',.15)<=min(duration,20) or not 0<c.get('gain',.22)<=1 or not -1<=c.get('pan',0)<=1:p.error('Invalid Foley cue: '+str(c))
 if a.out.exists() and (not a.out.is_dir() or any(a.out.iterdir())):p.error('Output directory must be empty.')
 try:
  opts=engine.TimelineConfig.from_dict(dict(cfg,duration_s=duration,sr=R,seamless_loop=True,strict_clock=True))
  music,meta=engine.compose_from_timeline(opts)
 except ValueError as e:p.error(str(e))
 if music.shape!=(N,2) or not np.isfinite(music).all():p.error('Invalid samples returned by Symphony.')
 drops=meta['drop_events']
 matches=[]
 for t in climaxes:
  actual=min((e['time_s'] for e in drops),key=lambda x:abs(x-t),default=None)
  exact=any(abs(anchor[0]-t)<=.5/R and abs(anchor[1]%4)<1e-7 for anchor in (opts.beat_anchors or []))
  offset=None if actual is None else round(1000*(actual-t),3)
  matches.append(dict(requested_s=t,actual_s=actual,offset_ms=offset,exact_downbeat_requested=exact))
  if exact and (actual is None or abs(actual-t)>.5/R):p.error('No sample-exact musical drop at anchored climax '+str(t))
 rng=np.random.default_rng(51020)
 fx=bus(); duck=np.zeros(N); ts=np.arange(N)/R
 for c in ([] if a.music_only else cues):
  at=c['at']; kind=c['kind']; g=c.get('gain',.22); panpos=c.get('pan',0)
  length=c.get('length',{'crack':.115,'chop':.125,'flip':.19,'land':.19,'fork':.14,'plate':.21,'shake':.22,'herbs':.19}.get(kind,.55))
  t=tt(max(.008,length))
  if kind=='crack':
   y=(.70*noise(t,650,7200)*np.exp(-t/.008)+.24*noise(t,300,1450)*np.exp(-t/.019))*ad(t,.001,.015)
  elif kind=='chop':
   y=(.60*noise(t,810,6100)*np.exp(-t/.010)+.38*noise(t,145,670)*np.exp(-t/.031)+.22*np.sin(tau*170*t)*np.exp(-t/.018))*ad(t,.0015,.018)
  elif kind in ('sear','butter','boil'):
   if kind=='boil':
    y=.58*noise(t,450,2900)*ad(t,.04,.17)
    for loc in rng.uniform(0,length,min(380,int(28*length))):
     u=tt(.044); f=rng.uniform(170,460)
     bubble=np.sin(tau*f*(.68*u+.010*(1-np.exp(-u/.010))))*ad(u,.003,.014)*np.exp(-u/.016)
     put(fx,bubble,at+loc,g*rng.uniform(.15,.43),panpos)
   else:
    n=noise(t,1740,9100)
    y=(.48*n+np.clip(n,-2,2)**3*.045)*ad(t,.04,.16)*(.76+.18*np.sin(tau*13.7*t)+.06*np.sin(tau*31.1*t))
    for loc in rng.uniform(0,length,min(380,int(16*length))):
     u=tt(.026); pop=noise(u,2300,9800)*ad(u,.002,.007)*np.exp(-u/.009)
     put(fx,pop,at+loc,g*rng.uniform(.18,.38),panpos)
  elif kind in ('pour','dip'):
   y=(noise(t,320,3600)*(.72+.18*np.sin(tau*21.6*t)+.10*np.sin(tau*36.9*t))+.21*noise(t,3700,8000))*ad(t,.035,.12)
  elif kind in ('flip','land','plate','fork'):
   f={'flip':1320,'land':133,'plate':884,'fork':1240}[kind]
   y=(.50*noise(t,220 if kind=='land' else 1400,6500)+.36*np.sin(tau*f*t)+.14*np.sin(tau*1.66*f*t))*np.exp(-t/.028)*ad(t,.002,.033)
  else:
   y=noise(t,2100 if kind=='herbs' else 3100,9500)*(.46+.54*(.5+.5*np.sin(tau*23*t))**3)*ad(t,.009,.035)*np.exp(-t/.088)
  put(fx,y,at,g,panpos)
  if kind not in ('boil','butter','sear'):
   x=(ts-at+.012)%duration-.012
   duck=np.maximum(duck,(.14 if kind in ('crack','chop','flip','plate','pour') else .086)*smooth((x+.012)/.012)*np.exp(-np.maximum(0,x)/.105))

 # Gain and short Foley ducks only: do not change the generated notes or arrangement.
 full=music*(1-duck[:,None])+fx
 l,pk=meter(full)
 full*=10**(min(-15.0-l,-1.50-pk)/20)
 a.out.mkdir(parents=True,exist_ok=True)
 def wav(name,y):
  with (a.out/name).open('xb') as f, wave.open(f,'wb') as w:
   w.setparams((2,3,R,N,'NONE','not compressed'))
   pcm=np.rint(np.clip(y,-1,1-2**-23)*8388608).astype('<i4')
   w.writeframes(np.ascontiguousarray(pcm).view(np.uint8).reshape(-1,4)[:,:3].tobytes())
 wav('music.wav',music)
 if not a.music_only:
  wav('foley.wav',fx)
  wav('full-mix.wav',full)
 rendered=music if a.music_only else full
 l,pk=meter(rendered)
 near=np.concatenate([rendered[-1200:],rendered[:1200]])
 steps=np.max(np.abs(np.diff(near,axis=0)),axis=1)
 report=dict(engine=ENGINE_PATH.name,engine_path=str(ENGINE_PATH),engine_sha256=hashlib.sha256(ENGINE_PATH.read_bytes()).hexdigest(),
  voice_profile=opts.voice_profile,dsp_backend='SciPy',samples=N,climax_alignment=matches,**meta,
  lufs=l,true_peak_dbtp=pk,export_seam_step=float(steps[1199]),local_step_p95=float(np.quantile(np.delete(steps,1199),.95)),
  last_first_half_second_dbfs=[db(rendered[-R//2:]),db(rendered[:R//2])],foley_cues=[] if a.music_only else cues)
 (a.out/'render-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 print(json.dumps({k:v for k,v in report.items() if k!='foley_cues'},indent=2))

if __name__=='__main__':main()
