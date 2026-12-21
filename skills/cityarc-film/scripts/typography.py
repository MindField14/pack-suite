import os
from pathlib import Path
from functools import lru_cache
from PIL import Image, ImageFont, ImageDraw

def locate():
    win = Path(os.environ.get("WINDIR","C:/Windows")) / "Fonts"
    options=[os.getenv("CITYARC_FONT"),win/"NotoSerifSC-VF.ttf",win/"simsun.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc","/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",win/"msyh.ttc"]
    zh=next((str(p) for p in options if p and Path(p).is_file()),None)
    if not zh:
        raise RuntimeError("Set CITYARC_FONT to a CJK .ttf/.ttc/.otf file, e.g. Noto Serif SC")
    en=next((str(p) for p in [os.getenv("CITYARC_LATIN"),win/"arialbd.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"] if p and Path(p).is_file()),zh)
    return zh,en

@lru_cache(maxsize=16)
def font(path,size,weight):
    f=ImageFont.truetype(path,size,index=2 if "CJK-" in path and path.endswith(".ttc") else 0)
    if "SerifSC-VF" in path:
        f.set_variation_by_axes([weight])
    return f

def label(s,hero):
    zh,en=locate()
    f=font(zh,366 if hero else 173,520 if hero else 409)
    g=font(en,105,700)
    mask=Image.new('L',(2100,720))
    for text,face,y,track,squeeze in [(s["cn"],f,314 if hero else 339,26 if hero else 6,1),
                                       (s["en"],g,560,6 if hero else 2.6,.68)]:
        if len(text)>80:
            raise ValueError("Shorten title: "+text)
        widths=[face.getlength(ch) if ch!="·" else face.size for ch in text]
        w=round(sum(widths)+(len(text)-1)*track)+12
        h=round(face.size*1.38)
        row=Image.new('L',(w,h))
        d=ImageDraw.Draw(row)
        x=6
        for k,width in zip(text,widths):
            if k=="·":
                r=face.size*.06
                d.ellipse((x+width/2-r,h/2-r,x+width/2+r,h/2+r),fill=255)
            else:
                if not k.isspace() and bytes(face.getmask(k))==bytes(face.getmask("\U0010ffff")):
                    raise ValueError(f"Missing glyph {k}, choose a font with coverage")
                d.text((x+width/2,h/2),k,font=face,fill=255,anchor="mm")
            x+=width+track
        row=row.crop(row.getbbox())
        scale=min(1.,1980/(squeeze*row.width))
        row=row.resize((round(row.width*scale*squeeze),round(row.height*scale)),Image.Resampling.LANCZOS)
        mask.paste(row,((2100-row.width)//2,y-row.height//2))
    return mask
