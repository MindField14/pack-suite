"""Verify the encoded artifact and build a seekable offline cue sheet."""
import base64
from html import escape
from pathlib import Path
import re
import subprocess
from urllib.parse import quote
import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe
from storyboard import FPS,N
from music import REFERENCE

FF=get_ffmpeg_exe()

def run(*args):
    subprocess.run([FF,"-hide_banner","-v","error","-nostdin","-y",*map(str,args)],check=True)

def validate(file,cuts,size,expected=None):
    cmd=[FF,"-hide_banner","-nostdin","-xerror","-i",str(file)]
    p=subprocess.run(cmd+["-vf","scale=160:90,format=gray","-f","rawvideo","-"],
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
    meta=p.stderr.decode(errors="replace")
    w,h=size
    if not re.search(rf"Video: h264.*{w}x{h}\b.*\b{FPS} fps",meta) or not re.search(r"Audio: aac.*48000 Hz, stereo",meta):
        raise ValueError("Unexpected audio/video settings\n"+meta[:1400])
    frames=np.frombuffer(p.stdout,dtype=np.uint8).reshape(-1,90,160)
    if len(frames)!=N:
        raise ValueError(f"Expected {N} frames, found {len(frames)}")
    track=subprocess.check_output(cmd+["-v","error","-vn","-f","f32le","-"])
    sound=np.frombuffer(track,dtype="<f4").reshape(-1,2)
    if expected is not None and not np.array_equal(sound,expected):
        raise ValueError(f"Reference audio mismatch in {file.name}")
    rms=np.sqrt(np.mean(sound**2))
    if abs(len(sound)/48000-N/FPS)>.045 or not np.isfinite(rms) or rms<.0001:
        raise ValueError("Audio duration, silence or non-finite samples")
    delta=np.abs(np.diff(frames.astype(np.float32),axis=0)).mean((1,2))
    light=frames.mean((1,2))
    loop=float(np.abs(frames[0].astype(float)-frames[-1]).mean())
    still=np.flatnonzero(np.convolve((delta<.05).astype(int),np.ones(8),mode="valid")==8)
    black=np.flatnonzero((light<3)|(light>253))
    if len(black) or len(still):
        raise ValueError(f"Black/white frames {black[:8]}, freeze starts {still[:8]}")
    edges=np.array(cuts[1:-1])
    flashes=np.flatnonzero(np.abs(np.diff(light))>60)+1
    weak=[int(i) for i in edges if delta[i-1]<4]
    return dict(frames=N,size=list(size),fps=FPS,audio_seconds=round(len(sound)/48000,4),
                reference_pcm_match=True if expected is not None else None,
                dbfs=round(float(20*np.log10(rms)),2),loop_delta=round(loop,3),review_weak_cuts=weak,
                review_flashes=sorted(map(int,set(flashes)-set(edges))),black_frames=0,freezes=0)

def cue_sheet(movie,folder,shots,cuts,mode,artist,report,audio):
    name=movie.stem
    share=folder/(name+"-分享版.mp4")
    dest=folder/(name+"-配乐与分镜.html")
    sel="+".join(f"eq(n,{(a+b)//2})" for a,b in zip(cuts,cuts[1:]))
    run("-i",movie,"-vf","select='"+sel+"',scale=448:252:flags=lanczos","-fps_mode","passthrough",
        "-q:v","3",folder/"still%02d.jpg")
    cards=[]
    for j,(a,b,s) in enumerate(zip(cuts,cuts[1:],shots)):
        img=base64.b64encode((folder/f"still{j+1:02}.jpg").read_bytes()).decode()
        cards.append(f'<button data-t="{a/FPS}"><img alt="" src="data:image/jpeg;base64,{img}">'
                     f'<small>{j+1:02}　{a/FPS:05.2f} s · {b-a} 帧</small> {escape(s["cn"])}</button>')
    amp=[np.sqrt(np.mean(block**2)) for block in np.array_split(audio,480)]
    bars="".join(f"M{2*i+1} {50-v:.1f}v{v*2:.1f}" for i,v in enumerate(np.array(amp)*48/max(amp)))
    doc="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>__NAME__ · CityArc</title>
    <style>body{margin:auto;max-width:1100px;padding:4%;font:16px/1.65 system-ui,sans-serif;background:#f6f3eb;color:#123c39}
    video,img,svg{display:block;width:100%}video{aspect-ratio:16/9;max-height:68vh;background:#092b2b}
    article{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(285px,100%),1fr));gap:24px 14px}
    button{background:none;border:0;padding:0;text-align:left;font:inherit;color:inherit;cursor:pointer}button:hover{color:#b54d2b}
    h1{font:clamp(32px,5vw,58px) serif;margin:12px 0 24px}small{font:14px monospace;color:#985331}
    svg{cursor:crosshair;margin:20px 0}p{max-width:56em}img{margin-bottom:8px}</style>
    <small>CITYARC　/　39 SHOTS　·　20.05 S　·　60 FPS</small><h1>__NAME__</h1>
    <video id="film" preload="metadata" controls playsinline src="__SRC__"></video>
    <svg id="wave" viewBox="0 0 960 100"><path stroke="#17615c" stroke-width="1.55" d="__BARS__"/>
    <path id="mark" stroke="#df672a" stroke-width="4" d="M0 0V100"/></svg>
    <p>配乐　__SCORE__　·　__DB__ dBFS　·　__MODE__</p>
    <p>点击波形或分镜即可回看。第 15.75 秒进入「这里是」，第 17.52 秒回到地名。播放时将本页与分享版 MP4 放在同一目录。</p>
    <article>__CARDS__</article><p>艺术化场景与程序动画合成。请以实地资料核对建筑与地理细节。</p>
    <script>const film=document.querySelector("video"),wave=document.getElementById("wave");
    function jump(t){film.currentTime=t;film.play().catch(()=>{});film.scrollIntoView({block:"center"})}
    document.querySelectorAll("button").forEach(b=>b.onclick=()=>jump(Number(b.dataset.t)));
    wave.onclick=e=>jump((e.clientX-wave.getBoundingClientRect().left)/wave.getBoundingClientRect().width*20.05);
    film.ontimeupdate=()=>document.getElementById('mark').setAttribute('transform','translate('+film.currentTime*960/20.05+' 0)');
    </script></html>"""
    for key,val in dict(NAME=escape(name),SRC=quote(share.name),BARS=bars,SCORE=escape(artist),
                        MODE=mode,DB=str(report["dbfs"]),CARDS="".join(cards)).items():
        doc=doc.replace("__"+key+"__",val)
    dest.write_text(doc,encoding="utf8")
    return dest

def finish(cache,files,out,name,w,h,cuts,shots,engine,audio,credit,replace,audio_file):
    concat=cache/"list.txt"
    concat.write_text("".join(f"file '{f.name}'\n" for f in files),encoding="ascii")
    movie=cache/(name+".mp4")
    share=cache/(name+"-分享版.mp4")
    cover=cache/(name+"-封面.jpg")
    expected=audio if audio_file==REFERENCE else None
    codec=["-c:a","copy"] if expected is not None else ["-c:a","aac","-b:a","192k"]
    run("-f","concat","-safe","1","-i",concat,"-i",audio_file,"-map","0:v:0","-map","1:a:0",
        "-c:v","copy",*codec,"-movflags","+faststart",movie)
    sw=min(w,1920)
    sh=sw*9//16
    run("-i",movie,"-vf",f"scale={sw}:{sh}:flags=lanczos","-c:v","libx264","-preset","fast",
        "-crf","21","-maxrate","10M","-bufsize","20M","-threads","10","-c:a","copy","-movflags","+faststart",share)
    run("-ss","18.55","-i",movie,"-frames:v","1","-q:v","1","-update","1",cover)
    reports=[validate(movie,cuts,(w,h),expected),validate(share,cuts,(sw,sh),expected)]
    doc=cue_sheet(movie,cache,shots,cuts,engine,credit,reports[0],audio)
    for file in (movie,share,cover,doc):
        target=out/file.name
        if target.exists() and not replace:
            raise FileExistsError(f"Existing output: {target}. Choose a fresh folder or --replace")
    for file in (movie,share,cover,doc):
        file.replace(out/file.name)
    return reports
