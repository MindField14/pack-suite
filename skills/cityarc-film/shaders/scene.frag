#version 330
uniform sampler2D plate,fx,grain;
uniform vec2 arc,src;
uniform float t,q,p,scene,horizon;
in vec2 uv;
out vec4 frag;
#define S(a,b,x) smoothstep(a,b,x)
#define sat(x) clamp(x,0.,1.)
const float pi=3.14159265;
float sq(float x){return x*x;}
float g(float x){return exp(-x*x);}
float no(vec2 v){return textureLod(grain,(v+.5)/256.,0.).r;}
vec3 hash(vec2 p){vec3 a=fract(p.xyx*vec3(.1031,.1030,.0973));a+=dot(a,a.yxz+33.33);return fract((a.xxy+a.yzz)*a.zyx);}
float fb(vec2 v){
    float z=0.;
    for(int i=0;i<5;i++){
        z+=exp2(-float(i+1))*no(v);
        v=mat2(1.62,1.246,-1.246,1.62)*v;
    }
    return z;
}
float lum(vec3 c){return dot(c,vec3(.22,.71,.07));}
vec3 pic(vec2 st){return textureLod(plate,vec2(clamp(st.x,.003,.997),src.x+clamp(st.y,.008,.99)*src.y),0.).rgb;}
mat2 rot(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
float glint(vec2 a){
    a.x*=1.7778;
    float r=length(a)+.00001;
    float b=atan(a.y,a.x);
    return .74*exp(-r*22.)+1.92*exp(-r*126.)+pow(abs(cos(b*4.)),49.)*exp(-r*32.)*1.54+.52*exp(-abs(a.y)*720.-abs(a.x)*9.);
}
float spray(vec2 v,float seed,vec2 wind){
    float k=0.;
    for(int j=0;j<6;j++){
        float f=float(j)+.9;
        vec2 a=(v+wind*(q*.7+.3*q*q)/f)*vec2(10.3,5.8)*f+seed*j+float(j)*21.45;
        vec3 h=hash(floor(a));
        vec2 d=fract(a)-.26-.48*h.xy+.12*cos(h.yz*21.+q*3.);
        float r=length(d)*(.55+.4*h.x);
        float b=.009+abs(f-2.6)*.009;
        k+=g(r/b)*h.z*h.z*(.5+.5*sin(q*3.+h.x*15.))/(1.+.15*sq(f-2.6));
    }
    return k;
}
vec2 waves(vec2 v,float tm){
    v*=vec2(49.,164.);
    return vec2(no(v+vec2(tm,-tm*.54)),no(v*.49+vec2(-.73*tm,1.25*tm)))-.5;
}
vec3 home(){
    // Move along the water independently of the pagoda. Time continues through the loop.
    float clock=p*3.55;
    float scale=1.153-.039*p;
    vec2 v=vec2(.5,.369)+(uv-vec2(.5,.463))*scale;
    v.x=mix(v.x,.5+(uv.x-.5)*(.977-.019*p),S(.04,.414,abs(uv.x-.5)));
    v.y+=.224*pow(1.-S(.0,.468,uv.y),1.18);
    float breadth=.048+.034*max(0.,v.y-.42);
    float tower=(1.-S(breadth,breadth+.028,abs(v.x-.5)))*S(.32,.369,v.y);
    float river=(1.-tower)*(1.-S(.819,.877,v.y-.24*abs(v.x-.5)));
    vec2 w=waves(v,clock*1.13);
    vec2 st=v+river*(w*vec2(.005,.003)+vec2(.006*(p-.5),-.007*p));
    vec3 c=pic(st);
    c=mix(c,vec3(.022,.294,.346)*(.45+lum(c)*3.),S(.012,.096,c.g-c.r)*.249);
    float sparkle=no(st*vec2(210.,792.)+clock*3.);
    c+=river*vec3(1.,.71,.36)*S(.36,.68,c.r)*(.46+.53*sin(28.*v.y+4.*clock))*sparkle;
    c+=vec3(.037,.023,.012)*fb(v*6.-.14*clock);
    vec2 pin=(uv*vec2(2560.,1440.)-vec2(0.,545.))/vec2(2560.,608.);
    if(pin.y>0.&&pin.y<1.){
        vec4 bird=textureLod(fx,pin,1.);
        vec4 shadow=textureLod(fx,pin+vec2(.004,-.048),2.86);
        c*=1.-.34*shadow.a*river;
        c=mix(c,bird.rgb,bird.a*.986);
    }
    return c;
}
vec3 lion(){
    // Perspective projection of a lacquered convex shell, with an articulated lower jaw and eyelids.
    float dip=.103*exp(-q*8.)+.087*g((q-.31)/.118)-.064*g((q-.56)/.21)+.041*g((q-.88)/.11);
    float yaw=.38*sin(q*5.8-.96)+.12*cos(10.*q);
    float roll=.146*sin(5.4*q+.72)-.061*cos(10.*q);
    vec2 a=(uv-vec2(.413-.035*sin(q*5.8-.73),.715+dip))*vec2(1.77778,1.);
    a=rot(roll)*a*(1.03-.19*q);
    float rz=.66;
    vec3 n=vec3(a,sqrt(max(.003,rz*rz-dot(a,a))));
    n.xz=rot(yaw)*n.xz;
    n.yz=rot(-.068*sin(q*8.))*n.yz;
    vec2 b=vec2(.5,.625)+n.xy*vec2(.5625,1.);
    vec2 mirror=vec2(.505,.505);
    vec2 e=b.x<.5?vec2(.381,.624):vec2(.623,.622);
    vec2 eye=(b-e)*vec2(1.78,1.);
    float shut=g((q-.318)/.052)+g((q-.883)/.051);
    float lid=(1.-S(.065,.107,abs(eye.x)))*(1.-S(.012,.094,abs(eye.y)));
    vec2 st=b;
    st.y-=shut*.034*lid;
    float jaw=S(.823,.895,b.y)*(1.-S(.123,.18,abs(b.x-.5)));
    st.y+=jaw*(.051*g((q-.32)/.163)-.042*g((q-.55)/.18)+.061*g((q-.95)/.11));
    vec3 c=pic(st);
    c+=vec3(1.,.805,.439)*glint(b-mirror-.025*vec2(sin(8.*q),cos(q*11.)))*g((q-.53)/.17)*.82;
    c+=vec3(1.,.92,.68)*glint((eye+vec2(.012+.016*sin(6.*q),.013))*4.6)*(.41-.4*shut);
    float m=S(-.02,.055,c.r-c.g*.56);
    vec3 bg=vec3(.01,.058,.057)+vec3(.03,.12,.087)*fb(uv*4.+.19*q);
    c=mix(bg,c*(.96+.09*abs(yaw)),max(m,1.-S(.235,.314,length((st-vec2(.5,.704))*vec2(1.,.58)))));
    c+=vec3(1.,.58,.11)*spray(uv,6.33,vec2(-.34,-.79))*.68;
    return c;
}
vec3 dawn(){
    vec2 st=vec2(.5,.907)+(uv-vec2(.5,.911))*(.947+.023*q);
    st.y+=(q-.5)*.056*(1.-S(.47,.764,uv.y));
    st.x+=.006*q;
    st+=waves(uv,q)*vec2(.012,.008)*S(.905,.94,uv.y);
    vec3 c=pic(st);
    vec2 boat=(uv*vec2(2560.,1440.)-vec2(992.,964.))/vec2(1500.,560.);
    if(boat.x>0.&&boat.y>0.){
        vec4 a=textureLod(fx,boat,1.);
        vec4 refl=textureLod(fx,vec2(boat.x,1.439-boat.y)+waves(uv,q*2.)*vec2(.025,.035),1.7);
        c*=1.-.63*refl.a*S(.721,.729,boat.y);
        c=mix(c,a.rgb,a.a);
    }
    return c;
}
vec3 street(bool blue){
    vec2 st=vec2(.5,.85)+(uv-vec2(.5,.852))*vec2(.872,.971)*(1.-.108*p);
    vec3 c=pic(st);
    if(blue){
        vec2 d=vec2(.00095,.00188);
        vec3 dx=pic(st+vec2(d.x,0))-pic(st-vec2(d.x,0));
        vec3 dy=pic(st+vec2(0,d.y))-pic(st-vec2(0,d.y));
        float b=length(vec2(length(dx),length(dy)));
        float ed=S(.061,.51,b);
        vec2 gr=abs(fract(uv*vec2(64.,36.))-.5);
        float grid=S(.467,.5,max(gr.x,gr.y));
        c=vec3(.013,.133,.277)+vec3(.53,.68,.79)*(ed*(.78+.22*q)+.063*grid);
        c+=vec3(.2,.42,.51)*g((uv.x-q)/.019)*(.12+ed);
    }else{
        float light=S(.19,.61,c.r-c.b)*(.4+.6*S(0.,.58,q));
        c*=.65+.37*S(0.,.48,q+.3*uv.y);
        c+=vec3(1.,.49,.12)*light*(.31+.28*sin(st.x*18.+q*6.));
        c+=vec3(.44,.65,1.)*S(.5,.97,st.y)*.069;
    }
    return c;
}

// foreground fibres and petals moving in a light crosswind
vec3 petals(vec3 c){
    for(int k=0;k<13;k++){
        float j=float(k);
        vec3 r=hash(vec2(j+28.48,1.));
        vec2 centre=vec2(r.x-.29+.51*q,.12+.86*r.y+q*(.23*r.z+.24)-.107*sin(q*3.5+j));
        float sc=.011+.031*r.z*r.z;
        if(k==0){centre=vec2(.032+.281*q,.22+.36*q-.067*sin(q*5.));sc=.055;}
        if(k==1){centre=vec2(.781+.174*q,.064+.52*q+.053*sin(q*5.));sc=.042;}
        vec2 a=rot(r.z*6.+q*(j*.4+2.))*(uv-centre)*vec2(1.78,1.)/sc;
        a.y+=.22*a.x*a.x;
        a.y/=.1+.55*abs(cos(8.*r.x+5.*q));
        float f=length(a);
        float weight=S(.12,.24,abs(centre.x-.5))+S(.37,.4,centre.y);
        vec3 col=mix(vec3(.78,.031,.33),vec3(1.,.74,.83),S(-.7,.8,a.y+.31*a.x));
        c=mix(c,col,sat(weight)*(1.-S(.88,1.03,f)));
    }return c;
}
vec3 au(vec3 c,int id,float d){
    float milk=float(id==18);
    float sugar=float(id==12);
    float u=id==11?.672:id==18?.397:.683;
    float v=id==11?.765:id==18?.879:.563;
    vec2 a=(uv-vec2(u,v))*vec2(1.78,1.);
    float r=length(a*vec2(1.,1.64));
    float ring=r-.74*q;
    float ww=sin(77.*ring)*g(ring/.246)*S(.013,.12,r);
    float clip0=S(.10,.135,d);
    vec3 shade=vec3(1.,.591,.195);
    if(sugar<.5){
        float ripples=sin(76.*r-18.*q+.8*sin(11.*a.x+7.*a.y));
        vec3 spec=mix(shade,vec3(.89,.88,.86),milk);
        c+=clip0*(.066-.035*milk)*spec*(.44*ww+.34*sin(49.*r-14.*q)+.39*ripples);
        c+=clip0*(.096-.047*milk)*spec*g((r-.064-.261*q)/.009)*(1.+.48*sin(20.*a.x));
        c+=.081*clip0*spec*spray(a,1.22,vec2(-.04,-.4));
    }
    if(id!=18){
        vec2 h=uv-vec2(u,v);
        float dx=h.x-(-h.y)*(.071+.18*(1.-sugar))-.004*sin(h.y*12.-q*6.);
        float w=(.0063+.008*(1.-sugar))*(1.-.168*sin(33.*h.y-13.*q))*(1.-.64*h.y);
        float m=abs(dx)/w;
        float hit=S(.0,.12,q);
        float beam=(1.-S(.908,1.06,m))*(1.-S(-.001,.009,h.y))*hit;
        vec3 pour=mix(vec3(.618,.171,.027),vec3(1.21,.689,.092),.25+.31*sin(dx/w*4.+.81)+.33*abs(dx)/w);
        pour+=vec3(1.,.86,.57)*(.71*g((dx/w-.67)/.134)+.48*g((dx/w+.778)/.089))*(.77+.23*cos(65.*h.y-31.*q));
        c=mix(c,pour,beam);
        c+=vec3(1.,.778,.396)*.29*g(length(a*vec2(1.1,2.))/.041);
        c-=.18*vec3(1.,.65,.34)*g(length(a*vec2(1.1,2.))/.022);
    }
    return c;
}
vec3 mist(vec3 c,float d,int id){
    vec2 u=uv*vec2(9.6,3.9)+vec2(-.56*t,1.65*t);
    u+=vec2(fb(u*1.6+q*.4),fb(-u*2.+q*.66))*.99;
    float f=fb(u);
    float h=S(.28,.69,f)*S(.193,.82,fb(u*1.72-q*.24));
    float mask=g((d+.09)/.306)*(.4+.6*sq(sin(uv.x*10.+1.7*t)));
    return mix(c,vec3(1.,.94,.879),.68*h*mask);
}
// Project each curved macro plate onto its own rotating cap. Keep the silhouette fixed.
vec3 material(int id){
    float x=uv.x*2.-1.;
    float Y=(id==22?.552:.444)+.222*x*x+.019*pow(x*x,2.);
    float d=uv.y-Y;
    float z=.803+(.066*(.5-q)*(1.-2.*mod(scene,2.)));
    float sgn=mod(scene,3.)==1.?-1.:1.;
    float spin=(q-.5)*(.095+.019*sin(scene*73.))*sgn;
    float u=sin(asin(x*.522)+spin)*z/.522;
    if(id==11||id==12||id==18)u=x*.837;
    if(id==3)u=x*(.876-.04*q);
    if(id==7||id==32)u+=.004*sin(uv.x*14.+q*6.);
    float a=arc.x+arc.y*u*u;
    float w=min(z*1.075,(.985-a)/(1.-Y));
    float y=a+d*w;
    y=mix(y,a+d*min(w,(a-.012)/Y),S(.016,.32,-d));
    if(id==20){
        vec2 flow=waves(uv,q*2.);
        float front=.041*sin(uv.x*17.-q*2.)-.08*cos(q*5.);
        float f=1.-S(.0,.13,d-front);
        y+=f*(.045*q+.028*flow.y);
        u+=f*.044*flow.x;
    }
    if(id==27)y+=.021*sin(uv.x*9.+q*4.)*S(-.1,.31,d);
    vec2 st=vec2(.5+.5*u,y);
    vec3 c=pic(st);
    float sweep=g((x-.92*sgn*(q*2.-1.)+.28*d)/.6);
    c*=.911+.113*sweep+.042*q;
    if(id==3){
        float f=fb(vec2(uv.x*7.-q*.5,uv.y*11.+q*.37));
        c=mix(c,vec3(1.,.966,.891),.47*f*(1.-S(-.07,.012,d)));
    }
    if(id==4||id==11||id==18||id==26)c=mist(c,d,id);
    if(id==7)c=petals(c);
    if(id==10){
        float fall=max(0.,q-.22);
        vec2 center=vec2(.708+.121*q,.295+.89*fall*fall);
        vec2 dp=uv-center;
        vec2 lens=dp*vec2(1.78,.92)/(.017+.014*S(0.,.41,q));
        float r=length(lens);
        float f=S(.02,.2,q)*(1.-S(.748,.838,q));
        if(r<1.){
            vec3 refr=pic(st-2.12*dp+vec2(.04,.18));
            refr+=vec3(.69,.86,.72)*g((r-.88)/.083)*(.74-.24*lens.y);
            refr+=vec3(1.,.959,.716)*1.6*g(length(lens+vec2(.42,.47))/.19);
            c=mix(c,refr,f*(1.-S(.93,1.,r)));
        }
        c+=glint(dp+vec2(.007,.014))*.46*g((q-.41)/.118);
        if(q>.774){
            float tau=q-.774;
            for(int i=0;i<11;i++){
                vec3 rand=hash(vec2(float(i),.87));
                vec2 pos=vec2(.8,.55)+vec2((rand.x-.5)*1.39*tau,-.92*(.2+rand.y)*tau+tau*tau*2.2);
                c+=vec3(.96,.876,.61)*g(length((uv-pos)*vec2(1.77,1.))/.004);
            }
        }
    }
    if(id==11||id==12||id==18)c=au(c,id,d);
    if(id==8||id==17||id==14||id==36){
        vec2 z=vec2(.5+(q-.5)*.795,.444+.14*sq(2.*q-1.));
        if(id==17)z.y+=.067;
        if(id==36)z=vec2(.563,.356);
        if(id==14)z.y+=.136;
        float f=glint(uv-z);
        c+=vec3(1.,.822,.52)*f*(id==14?.86:.47)*g((q-.49)/.299);
        c+=pow(sat(lum(c)*1.237),6.)*sweep*(id==14?.683:.235);
    }
    if(id==9||id==8||id==10||id==14||id==19||id==20||id==22||id==23||id==24){
        vec3 color=id==20?vec3(.68,.99,1.):vec3(1.,.717,.368);
        c+=color*spray(uv,scene+.14,vec2(.15,id==20?.89:.24))*g((d+.072)/.26)*(id==20?1.33:.67);
    }
    if(id==14){
        float strobe=sin(q*10.+st.x*24.+st.y*13.);
        c+=vec3(.411,.64,1.)*S(.05,.89,lum(c))*.74*strobe;
    }
    return c;
}
vec3 jade(){
    float r=length((uv-vec2(.5,2.147))*vec2(1.779,1.));
    float d=1.7-r;
    vec2 y=uv*vec2(5.7,3.15);
    y+=.47*vec2(fb(y-q*.49),fb(1.3*y+q*.46));
    float path=fb(1.8*y+vec2(.22*q,.355*q));
    float arc=fb(y*1.7+vec2(.51*q,-q*.32));
    float s=0.;
    for(int i=0;i<3;i++){
        vec2 k=vec2(path,arc)*2.-.97;
        y=rot(1.215)*y+.16*k;
        vec2 a=abs(fract(.85*y+path+.11*float(i)+q*.21)-.5);
        s+=g((a.x+a.y-.419)/(.015+.045*arc));
    }
    vec3 c=mix(vec3(.012,.141,.209),vec3(.13,.58,.613),sat(path*.93+d));
    c+=vec3(.73,.93,.773)*(.51*s+.25*arc)*(.27+.85*path);
    c+=.36*g(d/.093);
    vec3 deep=mix(vec3(.012,.052,.156),vec3(.015,.32,.427),(.36*arc+.54)*exp(-abs(d)*6.));
    return mix(deep,c,S(-.002,.002,d))+.4*vec3(.65,.85,.729)*g(d/.0027);
}

vec3 dragonfly(vec3 c){
    float s=1.-pow(1.-q,2.66);
    vec2 center=vec2(.887-.32*s,.4+.212*s-.056*sin(q*4.))-vec2(0.,.025);
    vec2 d=rot(-.14+.25*q)*(uv-center)*vec2(1.77778,1.);
    if(length(d)>.17)return c;
    float hover=.48+.445*sin(q*49.);
    vec2 a=d*vec2(1.,1.);
    for(int i=0;i<4;i++){
        float signy=i>1?1.:-1.;
        float pair=mod(float(i),2.);
        vec2 v=rot(signy*(.59+hover*.88+.51*pair))*(a-vec2(.005*pair,0.));
        v.x-=.043;
        float r=length(v/vec2(.047,.010));
        float light=.29+.48*g((r-.91)/.133)+.11*cos(834.*v.x);
        c=mix(c,vec3(.973,.874,.623),(1.-S(.86,1.05,r))*light);
    }
    float body=length((a-vec2(.031,0.))/vec2(.053,.0043));
    c=mix(c,vec3(.212,.049,.013),(1.-S(.83,1.12,body)));
    c+=vec3(.676,.131,.029)*g(a.y/.0028)*g((a.x-.03)/.035);
    c=mix(c,vec3(.253,.037,.002),1.-S(.006,.008,length(a+vec2(.016,0.))));
    c+=vec3(.93,.36,.013)*g(length(a+vec2(.018,.002))/.0039);
    return c;
}
vec3 location(int id){
    float amp=id==37?.088:.043;
    float zoom=.968-amp*q;
    vec2 st=vec2(.5,.51)+(uv-vec2(.5,.51))*vec2(id==37?1.:.897,.991)*zoom;
    if(id==13)st=vec2(.5,.743)+(uv-vec2(.5,.704))*vec2(.795,.838-.08*q);
    if(id==15||id==34||id==32){
        float off=id==32?.089:.13;
        st.y=st.y-off;
        if(st.y<.116)st.y=.116*exp((st.y-.116)*8.62);
    }
    if(id==16)st.y-=.039;
    if(id==30){
        st=vec2(.5,.944)+(uv-vec2(.5,.962))*vec2(.872,1.256-.063*q);
        if(st.y<.227)st.y=.227*exp((st.y-.227)*4.4);
    }
    if(id==35){
        // flying silhouette isolated above the training poles
        vec2 v=vec2(.51,.561)+(uv-vec2(.48+.186*(q-.5),.661-.074*4.*q*(1.-q)))*vec2(.93,1.13);
        vec3 lion=pic(v);
        vec3 sky=mix(vec3(.895,.841,.803),vec3(1.,.937,.827),uv.y);
        vec3 base=pic(vec2(st.x,.807+(uv.y-.803)*.866));
        float l=(1.-S(.59,.77,lum(lion)))*S(.318,.386,v.y)*(1.-S(.761,.79,v.y));
        float plateEdge=mix(.804,.765,S(.38,.46,st.x)*(1.-S(.537,.566,st.x)));
        base=mix(sky,base,S(plateEdge-.013,plateEdge+.002,uv.y));
        return mix(base,lion,l);
    }
    vec2 w=waves(st,t*1.18);
    vec3 c=pic(st);
    if(id==37||id==16||id==13||id==30){
        float mask=0.;
        if(id==37)mask=(1.-S(.88,.95,st.y))*S(.84-.63*abs(st.x-.5),.858-.63*abs(st.x-.5),st.y);
        if(id==16)mask=S(.797,.84,st.y);
        if(id==30)mask=S(.937,.958,st.y);
        if(id==13)mask=S(.668,.702,st.y)*(1.-S(.799,.89,st.y))*(1.-S(.12,.24,c.r-c.g));
        c=pic(st+mask*w*vec2(.013,.021));
        c+=vec3(1.,.725,.348)*mask*max(.0,w.x+w.y)*.37;
        if(id==37||id==16){
            float l=S(.344,.759,c.r)*S(.214,.547,c.r-c.b)*S(.404,.63,st.y);
            float n=no(floor(st*vec2(211.,116.))+.032);
            float lit=S(n-.24,n+.11,q*1.78);
            c*=vec3(1.-.27*q,1.-.203*q,.989)*(1.-l*.52*(1.-lit));
            c+=vec3(1.,.516,.057)*l*(lit*(.445+.18*sin(13.*q+71.*n)));
            if(id==16){
                c+=vec3(1.,.55,.215)*g((st.y-.737)/.004)*g((uv.x-q)/.102);
            }
        }
    }
    if(id==15||id==31||id==33||id==34||id==37){
        float f=fb(vec2(st.x*5.-t*.33,st.y*13.+t*.15));
        c=mix(c,vec3(.996,.785,.53),.28*f*g((st.y-.423)/.126));
        if(id==15||id==34)c+=vec3(1.,.55,.19)*.56*spray(uv,4.4,vec2(-.08,.43));
    }
    if(id==13)c=dragonfly(c);
    if(id==32)c+=vec3(1.,.846,.33)*.75*glint(uv-vec2(.469,.425))*sin(q*pi);
    return c;
}
// Portable presets use the supplied waterline instead of landmark-specific masks.
vec3 surroundings(int id) {
    float k=p;
    vec2 st=.5+(uv-.5)*(.991-.055*k);
    vec2 flow=waves(st,4.*p);
    float mask=S(horizon,horizon+.06,st.y);
    if(id==39)mask*=S(.038,.078,abs(st.x-.5))+.8*S(.857,.91,st.y);
    vec3 c=pic(st+min(1.,mask)*flow*vec2(.007,.012));
    if(id==39||id==44||id==41) {
        c+=vec3(.99,.73,.41)*mask*max(0.,flow.x+flow.y)*.27*S(.25,.67,c.r);
    }
    if(id==39||id==46){
        vec2 pin=(uv-vec2(0.,.34))/vec2(1.,.2375);
        if(pin.y>0.&&pin.y<1.){
            vec4 bird=textureLod(fx,pin,1.);
            c=mix(c,bird.rgb,bird.a);
        }
    }
    if(id==41){
        vec2 cell=floor(st*vec2(320.,190.));
        float lit=S(.0,.25,k*1.27-no(cell));
        float lights=S(.09,.37,c.r-c.b)*S(.25,.64,c.r);
        c*=1.-.31*k+.6*lit*lights;
        c+=lights*vec3(.58,.34,.128)*lit;
    }
    if(id==40){
        for(int i=1;i<=3;i++){
            float a=float(i);
            vec2 grid=(uv+vec2(.16*uv.y,-1.41*k))*vec2(91.,5.)*a;
            vec3 r=hash(floor(grid));
            vec2 d=fract(grid)-.5;
            c+=vec3(.69,.86,.96)*g(d.x*23.)*g(d.y*4.)*S(.32,.98,r.y)*.36/a;
        }
    }
    if(id==42||id==43||id==45){
        vec2 wind=id==42?vec2(.23,-.68):vec2(-.23,.59);
        c+=(id==42?vec3(.95):vec3(1.,.68,.22))*spray(uv,12.,wind)*1.26;
    }
    if(id==47)c+=vec3(.68,.49,.24)*fb(st*vec2(13.,6.)-.6*k)*g((uv.x-k+.46*uv.y)/.35);
    return c;
}
void main(){
    int id=int(scene+.01);
    vec3 c;
    if(id>=39)c=surroundings(id);
    else if(id==0)c=home();
    else if(id==1)c=lion();
    else if(id==2)c=dawn();
    else if(id==5||id==6)c=street(id==5);
    else if(id==21)c=jade();
    else if(arc.x>0.)c=material(id);
    else c=location(id);
    frag=vec4(max(vec3(0.),c),1.);
}
