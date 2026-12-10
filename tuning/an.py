import numpy as np, glob, os, wave, re, sys
def load(f):
    w=wave.open(f); n=w.getnframes(); sw=w.getsampwidth(); ch=w.getnchannels(); raw=w.readframes(n)
    if sw==3:
        b=np.frombuffer(raw,dtype=np.uint8).reshape(-1,3); x=(b[:,0].astype(np.int32)|(b[:,1].astype(np.int32)<<8)|(b[:,2].astype(np.int32)<<16)); x=np.where(x>=1<<23,x-(1<<24),x)/float(1<<23)
    elif sw==2: x=np.frombuffer(raw,dtype=np.int16)/32768.0
    else: x=np.frombuffer(raw,dtype=np.int32)/2147483648.0
    x=x.reshape(-1,ch); return x, w.getframerate()
NN={'C':0,'Db':1,'D':2,'Eb':3,'E':4,'F':5,'Gb':6,'G':7,'Ab':8,'A':9,'Bb':10,'B':11}
def midi(name):
    m=re.match(r'([A-G]b?)(\d)',name); return 12*(int(m.group(2))+2)+NN[m.group(1)]   # C4 = 60
def harm(x,sr,f0,t0,t1,hs):
    seg=x[int(t0*sr):int(t1*sr)]; n=len(seg); w=np.hanning(n)
    out=[]
    t=np.arange(n)/sr
    for h in hs:
        f=f0*h
        if f>sr/2-200: out.append(np.nan); continue
        # local peak search +-1.5% for detuning
        best=0
        for df in np.linspace(-0.012,0.012,25):
            c=np.abs(np.sum(seg*w*np.exp(-2j*np.pi*f*(1+df)*t)))/np.sum(w)*2
            best=max(best,c)
        out.append(best)
    return np.array(out)
if __name__=="__main__":
    for f in sorted(glob.glob("/mnt/user-data/uploads/organsamples/Vintage Organs/Inst-Keys-B3 Organ-[A-G]*.WAV")):
        nm=re.search(r'Organ-([A-G]b?\d)',f).group(1)
        x,sr=load(f); x=x[:,0]; d=len(x)/sr
        f0=440*2**((midi(nm)-69)/12)
        env=np.abs(x); pk=env.max()
        hs=[0.5,1,1.5,2,3,4,5,6,8]
        a=harm(x,sr,f0,0.25*d,0.6*d,hs)
        print(nm,"dur %.2f"%d,"pk %.3f"%pk," ".join("%s:%.1f"%(h,20*np.log10(max(v,1e-9)/max(a[1],1e-9))) for h,v in zip(hs,a)))
