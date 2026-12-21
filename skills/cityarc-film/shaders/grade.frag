#version 330
in vec2 uv;
out vec4 frag;
uniform sampler2D pic,glyph;
uniform float scene,n,ink,q,offsetX;
uniform vec2 sz;
float hash(vec2 a){
    vec3 p=fract(vec3(a.xyx)*vec3(.1031,.103,.0973));
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}
float g(float x){return exp(-x*x);}
void main(){
    vec3 c=textureLod(pic,uv,0.).rgb;
    int i=int(scene+.1);
    vec3 n4=vec3(0.);
    vec3 glow=vec3(0.);
    for(int s=0;s<8;++s){
        vec2 e=vec2(cos(float(s)*.7854),sin(float(s)*.7854));
        n4+=textureLod(pic,uv+1.72*e/sz,0.).rgb*.125;
        glow+=max(vec3(0.),textureLod(pic,uv+e*vec2(.004,.007),0.).rgb-.72)*.125;
    }
    c+=.42*(c-n4)+glow*vec3(.21,.167,.095);
    float cen=1.-.201*dot(uv-.5,uv-.5);
    c*=cen;
    c=(c-.42)*1.034+.42;
    c=max(vec3(0.),c);
    float l=dot(c,vec3(.227,.69,.083));
    c=mix(vec3(l),c,.979);
    c-=.694*max(c-.856,0.)*smoothstep(.79,1.23,c);
    c=.979*c+vec3(.014,.014,.019);
    float dx=offsetX;
    float size=i==37?1.094:1.;
    vec2 rel=(uv-vec2(.5+dx,.28125))*vec2(2560.,1440.)/size;
    vec2 st=rel/vec2(1050.,360.)+.5;
    float lod=log2(2880./sz.y*1./size);
    float m=textureLod(glyph,st,lod).r;
    float sd=textureLod(glyph,st-vec2(.0019,.007),lod+1.8).r;
    float bg=g((uv.y-.287)/.138)*g((uv.x-.5-dx)/.237);
    c*=1.-.167*bg*(1.-ink);
    if(i==1||i==15||i==22||i==16)c*=1.-.255*bg;
    c=mix(c,vec3(.97,.925,.813),ink*.08*bg);
    c=mix(c,ink>.5?vec3(.918,.855,.691):vec3(.047,.016,.009),sd*(ink>.5?.44:.81));
    c=mix(c,ink>.5?vec3(.088,.074,.058):vec3(.996,.983,.938),m);
    float film=hash(gl_FragCoord.xy+n*vec2(37.,17.))+hash(gl_FragCoord.yx+n*vec2(231.,514.))-1.;
    c+=film*(.016+.011*g((l-.52)/.34));
    frag=vec4(c,1.);
}
