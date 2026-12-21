from PIL import Image, ImageDraw, ImageFont
from math import pi,cos,sin,sqrt
import numpy as np
def ease(x):
    x=min(1,max(0,x))
    return x*x*(3-2*x)


def flock(progress):
    # projected two-link wings; banking birds sweep across the pagoda
    sc=2
    im=Image.new('RGBA',(2560*sc,608*sc))
    d=ImageDraw.Draw(im)
    r=np.random.default_rng(741)
    tt=progress
    for i in range(18):
        depth=r.uniform(.59,1.2)
        x=1280+1240-495*tt*depth+r.normal(0,236)
        y=355+r.normal(0,86)+76*sin(tt*.9+i*.39)-tt*50
        if x<-100 or x>2680:continue
        phase=r.uniform(0,6.283)+tt*(10.7+depth*1.45)
        roll=.1+.28*sin(i*3.15+tt*1.7)
        def pt(x0,y0):
            return (round((x+depth*(x0*cos(roll)-y0*sin(roll)))*sc),round((y+depth*(x0*sin(roll)+y0*cos(roll)))*sc))
        def poly(pts,c):
            d.polygon([pt(*p) for p in pts],c)
        for sign in [1,-1]:
            a=sin(phase)*1.21
            b=sin(phase-.91)*1.11-.32
            kx=sign*5.-4
            ky=sign*5-14*sin(a)
            tx=kx+9+sign*3
            ty=ky-16*sin(b)+sign*6
            c=(255,246,218,250) if sign==-1 else (157,182,184,246)
            poly([(-4,0),(kx-2,ky),(tx-4,ty-.5),(tx+3,ty),(kx+8,ky+1),(6,1)],c)
            poly([(-2,0),(kx-2,ky),(tx-3,ty),(kx+1,ky+2)],(254,251,235,235))
            if sign==1:
                poly([(-19,0),(-10,-3),(-6,-2),(-2,-4),(6,-2),(13,-3),(11,1),(3,3),(-4,3),(-10,0)],(243,239,215,253))
                d.line([pt(6,0),pt(20,-2)],fill=(194,160,93,219),width=2)
    return im
def fishing(q):
    # A cast net drifts in an elliptical ballistic arc before making contact with the river.
    k=2
    im=Image.new('RGBA',(1500*k,560*k));d=ImageDraw.Draw(im)
    ink=(28,12,12,255);hi=(81,27,12,255)
    x=1075-123*q;y=405+3*sin(7*q)
    def pt(a,b):return int((x+a)*k),int((y+b)*k)
    def poly(ps,c=ink):d.polygon([pt(*p) for p in ps],c)
    def line(ps,w=1,c=ink):d.line([pt(*p) for p in ps],c,max(1,round(k*w)),joint='curve')
    def ell(a,b,w,h,c=ink):d.ellipse([pt(a-w,b-h),pt(a+w,b+h)],c)
    poly([(-207,-34),(-151,-20),(170,-20),(207,-30),(168,0),(111,5),(-152,2),(-197,-24)])
    line([(-205,-34),(-151,-19),(169,-19),(208,-30)],4)
    line([(-150,-8),(146,-10)],1,hi)
    for j in range(34):ell(-160+j*10,-18,4,4,ink)
    for j in range(6):
        dx=18+j*16
        line([(dx-18,-21),(dx-14,-36),(dx-8,-45),(dx,-49),(dx+17,-43),(dx+23,-33),(dx+26,-21)],2.1)
    poly([(18,-49),(102,-49),(120,-35),(116,-30),(4,-31)])
    line([(76,-25),(121,-99)],2.5)
    line([(83,-48),(166,-50),(210,-22)],2.2)
    # weight transfer and arm follow-through
    w=ease(q/.44)
    hip=-57-14*w
    sh=hip+9-30*w
    sy=-132+10*w+6*sin(pi*q)
    line([(-92,-20),(-87-14*w,-48),(hip,-79),(-32,-56),(-19,-17)],13)
    poly([(hip-17,-71),(sh-12,sy+5),(sh-8,sy-4),(sh+14,sy-2),(hip+14,-70)])
    ell(sh-3,sy-11,9,12)
    poly([(sh-29,sy-13),(sh-5,sy-32),(sh+22,sy-19)])
    line([(sh-25,sy-13),(sh+22,sy-19)],2)
    hand=(sh+18-79*w,sy+27-29*w-36*sin(w*pi))
    line([(sh-4,sy+2),(sh+15-w*49,sy+17-w*20),hand],8)
    line([(sh+4,sy+3),(sh+32-33*w,sy+19),(sh+51-38*w,sy+9)],7)
    ell(hand[0],hand[1],4,5)
    u=min(1,max(0,(q-.12)/.82))
    a=ease(u*1.55)
    cx=hand[0]-16-409*u
    cy=hand[1]+89-237*4*u*(1-u)+u*43
    r=12+176*a
    lift=74+38*a-109*ease((u-.67)/.33)
    top=(cx+r*.42,cy-lift)
    line([hand,(hand[0]-.4*(hand[0]-top[0]),(hand[1]+top[1])*.5+29),top],1.24)
    def mesh(i,j):
        v=i*pi*2
        w=j**1.08
        return (top[0]+(cx+r*cos(v)-top[0])*w,top[1]+(lift+sin(v)*r*.19)*w+13*sin(j*pi))
    for j in range(33):
        line([mesh(j/33,i/12) for i in range(13)],1.05,(38,13,10,197))
        ell(*mesh(j/33,1),1.6,1.6)
    for j in range(1,15):line([mesh(i/48,j/14) for i in range(49)],.85,(41,22,8,185))
    for j in [4,7,10,13,14]:
        line([mesh(i/58,j/14) for i in range(30,58)],1.42 if j==14 else .94,(255,161,55,174))
    line([mesh(.5,i/20) for i in range(21)],1.5,(254,169,53,196))
    if q>.90:
        rng=np.random.default_rng(5578)
        for i in range(124):
            f=rng.uniform(-1,1)
            z=(q-.9)*12
            ell(cx+f*r*(1+.14*z),-z*(1.4-z)*rng.uniform(0,69),1.3,1.3,(255,173,55,220))
    return im
