"""CityArc film CLI. Run 'python scripts/cityarc.py --help'."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from PIL import Image
from storyboard import CUTS, FPS, ROOT, check, plate, prompts, read, scaffold, write
import delivery
import music
import renderer
import typography

SIZES={"draft":(640,360),"720p":(1280,720),"1080p":(1920,1080),"1440p":(2560,1440),"4k":(3840,2160)}

def encode(path,engine,a,b):
    w,h=engine.size
    pending=path.with_suffix(".part.mp4")
    cmd=[delivery.FF,"-nostdin","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24",
         "-s",f"{w}x{h}","-r",str(FPS),"-i","-","-an","-c:v","libx264",
         "-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709",
         "-preset","fast","-crf","17","-threads","10","-video_track_timescale","60000",
         "-bf","0","-maxrate","85M" if w>2560 else "42M","-bufsize","85M",str(pending)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as p:
        try:
            for n in range(a,b):
                p.stdin.write(engine.frame(n))
        finally:
            p.stdin.close()
        if p.wait():
            raise RuntimeError(f"Encoding failed at frame {a}")
    pending.replace(path)

def render(args,root,board):
    shots=board["shots"]
    out=args.out.resolve()
    out.mkdir(exist_ok=True,parents=True)
    name=board["place"]+"的弧度"
    if not args.replace and any((out/(name+x)).exists() for x in
            [".mp4","-分享版.mp4","-封面.jpg","-配乐与分镜.html"]):
        raise FileExistsError("Use a new output folder or --replace for an intentional update")
    cache=out/".cityarc"/hashlib.sha256(name.encode()).hexdigest()[:14]
    cache.mkdir(parents=True,exist_ok=True)
    audio_file,audio,credit,cuts=music.prepare(cache,args.audio,args.start,args.sync)
    print("Music:",credit,flush=True)
    write(cache/"timing.json",cuts)
    size=SIZES[args.size]
    engine=renderer.create(args.engine,size,root,shots,cuts)
    digest=hashlib.sha256()
    for path in sorted([*ROOT.glob("scripts/*.py"),*ROOT.glob("shaders/*.frag"),*ROOT.glob("templates/*.json")]):
        digest.update(path.read_bytes())
    for font in typography.locate():
        digest.update(Path(font).read_bytes())
    digest.update(repr((engine.name,size,cuts,[(s["effect"]) for s in shots])).encode())
    paths=[]
    for i,(a,b,s) in enumerate(zip(cuts,cuts[1:],shots)):
        key=digest.copy()
        key.update(json.dumps(s,sort_keys=True).encode())
        if s["effect"]!="caustics":
            key.update(plate(root,s).read_bytes())
        file=cache/f"{i:02}-{key.hexdigest()[:20]}.mp4"
        paths.append(file)
        if args.fresh or not file.is_file() or file.stat().st_size<100:
            print(f"{i+1:02}/39  {s['cn']}  {s['effect']}  {b-a}f",flush=True)
            engine.prepare(i)
            encode(file,engine,a,b)
    print("Exporting and checking both cuts...",flush=True)
    reports=delivery.finish(cache,paths,out,name,*size,cuts,shots,engine.name,audio,credit,args.replace,audio_file)
    write(cache/"report.json",reports)
    print(engine.name,out, reports)

def main():
    parser=argparse.ArgumentParser(description="CityArc · 万城一弧")
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("doctor")
    init=sub.add_parser("new")
    init.add_argument("place")
    init.add_argument("english")
    init.add_argument("folder",type=Path)
    for cmd in ("prompts","check","proof","render"):
        p=sub.add_parser(cmd)
        p.add_argument("story",type=Path)
        if cmd in ("prompts","proof","render"):
            p.add_argument("--out",type=Path,required=True)
        if cmd in ("proof","render"):
            p.add_argument("--engine",choices=["auto","gl","cpu"],default="auto")
    p.add_argument("--size",choices=SIZES,default="1440p")
    p.add_argument("--audio",type=Path)
    p.add_argument("--start",type=float,default=0)
    p.add_argument("--sync",action="store_true",help="Snap interior cuts to local musical attacks")
    p.add_argument("--replace",action="store_true",help="Replace this title's four deliverables")
    p.add_argument("--fresh",action="store_true",help="Disregard encoded shot cache")
    args=parser.parse_args()
    if args.action=="doctor":
        print("Python",sys.version.split()[0],"FFmpeg",delivery.FF,"Fonts",typography.locate())
        delivery.run("-version")
        renderer.create("auto",(320,180),Path("."),[],CUTS)
        return
    if args.action=="new":
        print(scaffold(args.folder,args.place,args.english))
        return
    root=args.story.resolve().parent
    board=read(args.story)
    check(board,root,args.action!="prompts")
    if args.action=="prompts":
        write(args.out,prompts(board))
    elif args.action=="check":
        for i,s in enumerate(board["shots"]):
            renderer.load(root,s)
            typography.label(s,i in (0,38))
        print("39 captions and plates OK")
    elif args.action=="proof":
        engine=renderer.create(args.engine,(480,270),root,board["shots"],CUTS)
        board_img=Image.new("RGB",(5*480,8*270),"#0d2929")
        for i,(a,b) in enumerate(zip(CUTS,CUTS[1:])):
            engine.prepare(i)
            pic=Image.frombytes("RGB",engine.size,engine.frame((a+b)//2))
            board_img.paste(pic,((i%5)*480,(i//5)*270))
        board_img.save(args.out,quality=92)
    else:
        render(args,root,board)

if __name__=="__main__":
    main()
