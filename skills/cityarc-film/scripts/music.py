"""CityArc reference AAC and optional custom local audio."""
import hashlib
import subprocess
import wave
from pathlib import Path
import numpy as np
from storyboard import FPS, N, CUTS, ROOT
from imageio_ffmpeg import get_ffmpeg_exe

RATE=48000
LENGTH=N*RATE//FPS
REFERENCE=ROOT/"assets"/"reference.m4a"
REFERENCE_SHA256="d699b61088f330b64baaf8a22b4b93e6799830d806cb26e9c1ad9e6e2f07ec02"
REFERENCE_CREDIT="原版参考音轨 · 梧州篇"

def reference():
    """Decode for waveform and comparison only. The muxer copies the AAC packets."""
    if not REFERENCE.is_file() or hashlib.sha256(REFERENCE.read_bytes()).hexdigest()!=REFERENCE_SHA256:
        raise ValueError("Missing or damaged assets/reference.m4a. Reinstall the full CityArc skill.")
    data=subprocess.check_output([get_ffmpeg_exe(),"-v","error","-xerror","-i",str(REFERENCE),
        "-map","0:a:0","-f","f32le","-"])
    return np.frombuffer(data,dtype="<f4").reshape(-1,2)

def prepare(cache,source=None,start=0,snap=False):
    if source is None:
        if start or snap:
            raise ValueError("--start and --sync need --audio")
        return REFERENCE,reference(),REFERENCE_CREDIT,CUTS
    audio=local_track(source,start)
    file=cache/"track.wav"
    save(file,audio)
    return file,audio,"本地音频 · "+source.name,sync(audio) if snap else CUTS

def local_track(file,start):
    if start<0 or not Path(file).is_file():
        raise ValueError("Supply an existing local media file and nonnegative offset")
    data=subprocess.check_output([get_ffmpeg_exe(),"-v","error","-protocol_whitelist","file,pipe",
        "-ss",str(start),"-i",str(Path(file).resolve()),"-t",str(N/FPS),"-vn",
        "-ac","2","-ar",str(RATE),"-f","f32le","-"])
    a=np.frombuffer(data,dtype="<f4").reshape(-1,2)
    if len(a)<LENGTH-RATE//20:
        raise ValueError(f"Need {N/FPS}s of music after offset, got {len(a)/RATE:.3f}s")
    return np.pad(a[:LENGTH],((0,max(0,LENGTH-len(a))),(0,0)))

def onsets(a):
    mono=a.mean(1).reshape(N,-1)
    power=np.abs(np.fft.rfft(mono*np.hanning(mono.shape[1]),axis=1))
    flux=np.maximum(0,np.diff(np.log1p(power),axis=0,prepend=power[:1])).mean(1)
    return flux

def sync(a):
    # Match local onsets while protecting the title, loop and a minimum shot duration.
    flux=onsets(a)
    out=CUTS.copy()
    for j in range(1,len(CUTS)-3):
        c=CUTS[j]
        p=np.arange(max(out[j-1]+9,c-5),min(c+5,CUTS[j+1]-9)+1)
        if flux[p].max()>max(1e-5,np.median(flux)):
            out[j]=int(p[np.argmax(flux[p]*(1-.065*abs(p-c)))])
    return out

def save(file,a):
    if not np.isfinite(a).all() or np.max(np.abs(a))<.0005:
        raise ValueError("Silent or invalid sound")
    with wave.open(str(file),"wb") as w:
        w.setparams((2,2,RATE,0,'NONE','not compressed'))
        w.writeframes((a.clip(-1,1)*32767).astype("<i2").tobytes())
