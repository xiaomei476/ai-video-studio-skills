"""Three voice clips v1.mp3 to v3.mp3. Re-time cuts, cues and length for each episode."""
import subprocess as sp
from functools import lru_cache
from pathlib import Path



import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

SR = 48000
TAU = 2 * np.pi


def loudness(y):
    """Stereo BS.1770 K-weighting at 48 kHz, gated 400 ms windows."""
    k = [[1.535124860, -2.691696189, 1.198392810, 1, -1.690659293, .732480774],
         [1, -2, 1, 1, -1.990047455, .990072250]]
    stride = SR // 10
    p = 0.
    for ch in y.T:
        samples = sosfilt(k, ch)
        p += np.mean(samples[:len(ch) // stride * stride].reshape(-1, stride)**2, axis=1)
    p = np.convolve(p, np.ones(4) / 4, mode="valid")
    p = p[p > 10**((-70 + .691) / 10)]
    if not len(p):
        raise ValueError("Silent score")
    return -.691 + 10 * np.log10(np.mean(p[p >= p.mean() * .1]))


def fade(t):
    return .5 - .5 * np.cos(np.pi * np.clip(t, 0, 1))


@lru_cache(maxsize=128)
def tone(midi, part):
    """Felt keys with two slightly detuned strings, muted bass and glass UI notes."""
    f = 440 * 2**((midi - 69) / 12)
    attack, decay, partials = {
        "key": (.008, 1.36, (1., .34, .20, .095, .052, .032, .017, .009)),
        "bass": (.028, 1.9, (1., .48, .19, .077, .021)),
        "bell": (.007, .155, (1., .16, .013)),
        "wood": (.002, .09, (1., .23, .064)),
    }[part]
    t = np.arange(int(SR * min(5, 6 * decay))) / SR
    wave = np.zeros_like(t)
    for h, a in enumerate(partials, start=1):
        phase = TAU * f * h * (1 + .000084 * h*h) * t + .4 * h
        if part == "wood":
            phase *= 1 + .02 * h + .02 * np.exp(-t * 38)
        x = np.sin(phase)
        if part == "key":
            x = .65 * x + .35 * np.sin(phase + TAU * .41 * t * h)
        wave += a * x * np.exp(-t * (1 + .44 * (h-1)) / decay)
    return (wave * fade(t / attack) * fade((t[-1] - t) / .09)).astype(np.float32)


here=Path(__file__).resolve().parent
sr=48000;n=int(sr*9.75)
bed=np.zeros((n,2));speech=np.zeros_like(bed);sfx=np.zeros_like(bed)
rng=np.random.default_rng(935)
def put(track,y,t,level,pan=0):
    start=round(t*sr);y=y[:n-start]*level
    track[start:start+len(y)] += y[:,None]*np.sqrt([1-pan,1+pan])
def write(name,x):
    assert abs(x).max()<1,abs(x).max()
    wavfile.write(here/(name+'.wav'),sr,np.rint(x*32767).astype('<i2'))
for i,t in enumerate([.0,2.68,5.08],1):
    y=np.frombuffer(sp.check_output(['ffmpeg','-v','error','-i',str(here/f'v{i}.mp3'),'-ar','48000','-ac','1','-f','f32le','-']),'<f4')
    y=sosfilt(butter(2,75,'highpass',fs=sr,output='sos'),y)
    put(speech,y,t,.59/abs(y).max())
for k,ch in enumerate([[45,60,64,71,76],[41,60,64,69,72],[43,59,62,69,74],[48,59,64,67,74]]):
    t=2.4*k
    put(bed,tone(ch[0],'bass'),t,.078)
    for j in range(4):put(bed,tone(ch[j+1],'key'),t+.08+.15*j,.086-(j*.008),.24*(-1)**j)
    for j in [1,3,5,7]:
        ts=t+j*.3
        put(bed,tone(ch[2 if j==1 else 3]+12,'wood'),ts,.022,(-1)**k*.25)
    put(bed,tone(ch[3]+12,'bell'),t+1.51,.031,.3)
for t,m in [(0.13,60),(3.56,67),(3.69,74),(5.61,55),(6.61,62),(7.96,71),(8.11,76)]:
    put(sfx,tone(m,'bell' if t>6 else 'wood'),t,.064)
rain=sosfilt(butter(2,(1500,5500),'bandpass',fs=sr,output='sos'),rng.normal(size=sr*3))
put(sfx,rain,.0,.009*fade(np.linspace(4,0,len(rain))),-.32)
bed*=fade(np.linspace(15,0,n))[:,None]
write('bed',bed);write('speech',speech);write('cues',sfx)
print('speech, bed',loudness(speech),loudness(bed))
