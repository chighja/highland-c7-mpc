import numpy as np, subprocess, sys
sys.path.insert(0,'.')
SO="/home/claude/mpc-plugin-builder-sdk/plugins/HighlandC7/build/native/highland-c7.so"
HM=[0.5,1.5,1,2,3,4,5,6,8]          # drawbar d -> harmonic of the 8' pitch
def render(note,secs=1.2,p=()):
    args=["./rend",SO,"/tmp/r.raw",str(note),str(secs)]+["%d=%g"%(k,v) for k,v in p]
    subprocess.run(args,check=True); return np.fromfile("/tmp/r.raw",dtype=np.float32)
def amp(x,f,t0,t1,sr=44100):
    seg=x[int(t0*sr):int(t1*sr)]; n=len(seg); w=np.hanning(n); t=np.arange(n)/sr
    return max(abs(np.sum(seg*w*np.exp(-2j*np.pi*f*(1+df)*t)))/np.sum(w)*2 for df in np.linspace(-0.012,0.012,25))
