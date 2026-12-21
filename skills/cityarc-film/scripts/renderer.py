"""OpenGL 3.3 two-pass compositor and portable reduced-effects renderer."""
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageEnhance
from storyboard import ROOT, EFFECTS, timing, plate
from typography import label
from motion import flock, fishing

def load(root,s):
    if s["effect"]=="caustics":
        return Image.new("RGB",(2,2))
    with Image.open(plate(root,s)) as f:
        x,y,u,v=s.get("crop",(0,0,1,1))
        return f.crop((round(x*f.width),round(y*f.height),round(u*f.width),round(v*f.height))).convert("RGB")

def overlay(mode,p,q):
    if mode in ("lake","flight","pagoda"):
        return flock(p*3.55)
    if mode=="cast":
        return fishing(q)
    return None

class Renderer:
    def __init__(self,size,root,shots,cuts):
        self.size,self.root,self.shots,self.cuts=size,root,shots,cuts

    def prepare(self,i):
        self.i=i
        self.s=s=self.shots[i]
        self.mode=s["effect"]
        self.im=load(self.root,s)
        self.mask=label(s,i in (0,len(self.shots)-1))

    def clock(self,n):
        return timing(self.i,n,self.cuts,self.shots)

class GL(Renderer):
    name="gl"
    def __init__(self,*args):
        super().__init__(*args)
        import moderngl as gl
        try:
            self.ctx=gl.create_standalone_context(require=330)
        except Exception:
            if not sys.platform.startswith("linux"):
                raise
            self.ctx=gl.create_standalone_context(require=330,backend="egl")
        print("OpenGL:",self.ctx.info["GL_RENDERER"])
        self.passes=[]
        for name in ("scene","grade"):
            # Row 0 is the top row on both texture upload and raw readback.
            pg=self.ctx.program(vertex_shader="""#version 330
            out vec2 uv;
            void main(){
              uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
              gl_Position=vec4(uv*2.-1.,0.,1.);
            }""",fragment_shader=(ROOT/"shaders"/(name+".frag")).read_text(encoding="utf8"))
            self.passes.append((pg,self.ctx.vertex_array(pg,[])))
        self.mid=self.ctx.texture(self.size,4,dtype='f2')
        self.mid.repeat_x=self.mid.repeat_y=False
        self.buffers=[self.ctx.framebuffer([self.mid]),self.ctx.simple_framebuffer(self.size)]
        self.noise=self.ctx.texture((256,256),4,np.random.default_rng(116).integers(256,size=(256,256,4),dtype=np.uint8).tobytes())
        self.empty=self.ctx.texture((1,1),4,bytes(4))
        self.src=None

    def texture(self,img,mip=False):
        tex=self.ctx.texture(img.size,len(img.getbands()),img.tobytes(),alignment=1)
        tex.repeat_x=tex.repeat_y=False
        if mip:
            tex.build_mipmaps()
        return tex

    def prepare(self,i):
        super().prepare(i)
        if self.src is not None:
            self.src.release()
            self.glyph.release()
        self.src=self.texture(self.im)
        self.glyph=self.texture(self.mask,True)

    def draw(self,i,textures,**params):
        pg,vao=self.passes[i]
        self.buffers[i].use()
        for k,v in params.items():
            if k in pg:
                pg[k].value=v
        for unit,(name,tex) in enumerate(textures.items()):
            pg[name].value=unit
            tex.use(unit)
        vao.render(vertices=3)

    def frame(self,n):
        s=self.s
        q,p,t=self.clock(n)
        f=overlay(self.mode,p,q)
        fx=self.texture(f,True) if f else self.empty
        common=dict(q=q,scene=float(EFFECTS[self.mode]))
        self.draw(0,dict(plate=self.src,fx=fx,grain=self.noise),**common,
                  src=(0.,1.),t=t,p=p,horizon=s.get("horizon",.65 if self.mode in ("lake","skyline","water") else 1.),
                  arc=tuple(s.get("arc",(0.,0.))))
        self.draw(1,dict(pic=self.mid,glyph=self.glyph),**common,n=float(n),sz=self.size,
                  ink=float(s.get("ink")=="dark"),offsetX=s.get("dx",0.))
        data=self.buffers[1].read(components=3,alignment=1)
        if f:
            fx.release()
        return data

class CPU(Renderer):
    name="cpu"
    def prepare(self,i):
        super().prepare(i)
        w,h=self.size
        if self.mode=="caustics":
            self.field=np.indices((360,640),dtype=np.float32)
        self.im=ImageOps.fit(self.im,self.size)
        if self.mode=="blueprint":
            self.im=ImageOps.colorize(self.im.convert("L").filter(ImageFilter.FIND_EDGES),"#062750","#99d6ff")
        scale=w/2560*(1.094 if self.mode=="city" else 1)
        self.mask=self.mask.resize((int(1050*scale),int(360*scale)),Image.Resampling.LANCZOS)
        # The CPU path preserves the original silhouette, so use the measured crest.
        line=min(.28125,self.s.get("arc",[.5])[0]-.138)
        self.pos=(int(w*(.5+self.s.get("dx",0))-self.mask.width/2),int(h*max(.15,line)-self.mask.height/2))
        self.shadow=self.mask.filter(ImageFilter.MaxFilter(3)).filter(
            ImageFilter.GaussianBlur(max(1.,scale*3))).point(lambda x:min(255,x*1.08))

    def caustics(self,q):
        # Three refracted wave fronts over a spherical cap. Only this short shot
        # needs procedural rasterization on the portable backend.
        y,x=self.field
        depth=(y-159-88*((x-320)/320)**2)/202
        u=x*.036+.56*np.sin(y*.065+q*3.1)
        v=y*.043+.74*np.sin(x*.049+q*2.5)
        w=np.sin(u+q*2)+np.sin(v+q*1.4)+np.sin(u-v-q)
        focus=np.exp(-np.abs(w)*6)+.32*np.exp(-np.abs(w)*2)
        sky=np.array([4,26,42])+(.5+.5*np.cos(x*.014))[...,None]*[3,9,11]
        water=[12,86,103]+np.clip(1-depth,0,1)[...,None]*[47,86,71]+focus[...,None]*[132,118,106]
        rgb=np.where((depth>0)[...,None],water,sky)
        return Image.fromarray(rgb.clip(0,255).astype('uint8')).resize(self.size,Image.Resampling.BICUBIC)

    def frame(self,n):
        w,h=self.size
        q,p,t=self.clock(n)
        m=self.mode
        z=.989-.086*p
        cx,cy=.5,.55
        if m=="lion":
            cy+=.022*math.sin(11*p)
        box=((cx-.5*z)*w,cy*(1-z)*h,(cx+.5*z)*w,(cy+(1-cy)*z)*h)
        im=self.caustics(q) if m=="caustics" else self.im.resize(self.size,Image.Resampling.BILINEAR,box)
        if m=="lights":
            im=ImageEnhance.Brightness(im).enhance(.54+.65*q)
        f=overlay(m,p,q)
        if f:
            width=1 if m!="cast" else .586
            f=f.resize((round(w*width),round(w*width*f.height/f.width)),Image.Resampling.BILINEAR)
            im.paste(f,(0,int(.36*h)) if m!="cast" else (round(.387*w),int(.669*h)),f)
        d=ImageDraw.Draw(im,"RGBA")
        if m in ("petals","snow","rain","embers","fireflies","blossom","mist","pollen"):
            for j in range(70):
                x=int(w*((.618*j+.1*math.sin(j+p*4))%1))
                y=int(h*((j*.273+p*(.23+j%5*.15))%1))
                r=max(1,int(h*.002*(1+j%3)))
                if m=="rain":
                    d.line((x,y,x-r,y+3*r),(218,242,250,112))
                else:
                    d.ellipse((x-r,y-r,x+r,y+r),fill=(249,112,147,172) if m=="petals" else (255,246,212,143))
        if m in ("pour","honey","milk","lake","water"):
            x,y=(int(.67*w),int(.76*h)) if m!="honey" else (int(.683*w),int(.563*h))
            if m in ("pour","honey"):
                d.line((int(.77*w),-1,x,y),(205,111,37,220),max(1,round(w*.009)))
                d.line((int(.77*w),-1,x,y),(255,210,105,207),max(1,round(w*.002)))
            for k in range(3):
                r=w*.18*((p+k/3)%1)
                d.ellipse((x-r,y-.18*r,x+r,y+.18*r),outline=(255,242,187,74),width=max(1,h//600))
        dark=self.s.get("ink")=="dark"
        im.paste("white" if dark else "black",self.pos,self.shadow)
        im.paste("#171010" if dark else "#fffaf0",self.pos,self.mask)
        return im.tobytes()

def create(engine,*params):
    if engine!="cpu":
        try:
            return GL(*params)
        except Exception as error:
            if engine=="gl":
                raise
            print("OpenGL unavailable:",error)
    print("CPU edition: simpler motion, lighting and texture effects")
    return CPU(*params)
