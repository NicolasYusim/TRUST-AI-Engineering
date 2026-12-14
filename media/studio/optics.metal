#include <metal_stdlib>
using namespace metal;

float hash(float2 p) {
  float3 u=fract(float3(p.xyx)*float3(.1031,.1030,.0973));
  u+=dot(u,u.yzx+33.33);
  return fract((u.x+u.y)*u.z);
}
float beam(float v,float k) {return 1./(1.+v*v*k*k);}
float sd(float2 p,int variant) {
  if(variant==1)return length(p)-1.16;
  float2 d=abs(p)-float2(.91,.91);
  return length(max(d,0.))+min(max(d.x,d.y),0.)-.195;
}
float line(float2 p,float2 a,float2 b) {
  float2 v=b-a;
  return length(p-a-v*saturate(dot(p-a,v)/dot(v,v)));
}
float3 studio(float3 v,float t) {
  float u=v.x+.34*v.z+.1*sin(t);
  return float3(.05,.11,.22)*(.38+.56*v.y)
       +float3(.64,.86,1.)*(beam(u+.42,7.)+3.*beam(u+.43,130.)+2.*beam(v.z+.53,56.))
       +float3(.09,.33,1.)*(beam(u-.25,8.)+2.*beam(u-.72,16.))
       +float3(1.,.62,.32)*(beam(u-.56,55.)+.24*beam(u-.53,9.))
       +float3(.67,.86,1.)*beam(v.y-.25,32.);
}
float3 camera(float2 uv,constant float *p) {
  float t=p[2],yaw=p[3],pitch=p[4],zoom=p[5],gap=p[6],stale=p[7],fail=p[8];
  int variant=int(p[9]);
  float3 axis=float3(sin(yaw),0.,cos(yaw)), right=float3(axis.z,0.,-axis.x);
  float3 up=float3(0.,1.,0.)*cos(pitch)-axis*sin(pitch);
  float3 view=axis*cos(pitch)+float3(0.,sin(pitch),0.);
  float2 q=uv-float2(p[10],p[11]);
  float3 ro=view*8.,rd=normalize((right*q.x+up*q.y)*zoom-8.*view);
  float3 blue=float3(.018,.202,1.), ice=float3(.28,.79,1.);
  float3 gold=float3(1.,.34,.035), red=float3(1.,.045,.021);
  float3 light=mix(mix(blue,gold,stale),red,fail);
  float3 bg=float3(.0011,.0021,.005)+blue*.056*exp(-8.*dot(q-float2(.08,.17),q-float2(.08,.17)));
  bg+=light*.034*exp(-15.*dot(q,q)) + ice*.02*beam(q.x+.235,16.)*beam(q.y-.18,10.);
  for(int j=0;j<3;j++){
    float2 cells=(q+float2(.02*t*j,.013*t))*(54.+j*24.);
    float2 center=floor(cells);
    float a=hash(center);
    float r=length(fract(cells)-float2(hash(center+91.),hash(center-27.)));
    bg+=float3(.28,.58,1.)*beam(r,15.+22.*a)*step(.946,a)*(.4+.4*sin(31.*a+t))*exp(-3.*dot(q,q));
  }
  float3 col=bg;
  float safeY=min(-.025,rd.y);
  for(int i=0;i<5;++i){
    float y=(float(i)-2.)*gap;
    float offset=(i==3?stale*.48:0.)+(i==4?fail*.11:0.);
    float2 move=right.xz*offset;
    float h=i==0?.115:(i==2?.082:.058);
    if(variant==2)h*=.55;
    float3 a=ro+rd*((y+h-ro.y)/safeY);
    float2 x=a.xz-move;
    float2 slope=rd.xz/(-safeY);
    float d=sd(x,variant);
    float2 v=x+2.*h*slope;
    float b=sd(v,variant);
    float edge=min(abs(d),abs(b));
    float3 neon=(i==3||i==4)?light:blue;
    float3 glint=mix(ice,neon,.22+.67*max(stale,fail));
    col+=neon*(.125*beam(edge,20.)+.32*beam(edge,95.))*(.18+beam(dot(x,right.xz)-sin(i*1.9+t)*.71,3.));
    if(d<0. || b<0. || (d<.85&&sd((x+v)*.5,variant)<0.)){
      bool side=d>0.;
      float l=0.,r=2.*h;
      if(side) {
        if(b>0.)r=h;
        for(int k=0;k<9;k++){
          float mid=(l+r)*.5;
          if(sd(x+mid*slope,variant)>0.)l=mid;else r=mid;
        }
        x+=slope*r;
      }
      float z=side?r/(2.*h):0.;
      float2 grad=normalize(float2(sd(x+float2(.001,0.),variant)-sd(x-float2(.001,0.),variant),
                                   sd(x+float2(0.,.001),variant)-sd(x-float2(0.,.001),variant))+float2(.00001));
      float bevel=side ? smoothstep(0.,.16,z)-smoothstep(.84,1.,z) : .44*exp(80.*d);
      float3 normal=normalize(mix(float3(0.,1.,0.),float3(grad.x,0.,grad.y),side?.44+bevel*.56:bevel));
      float3 env=studio(normalize(reflect(rd,normal)+.24*float3(x.x,z,x.y)),t);
      float radial=length(x), u=dot(right.xz,x),angle=atan2(x.y,x.x);
      float flash=beam(u-.87*sin(t*.61+float(i)*2.4),13.);
      float3 layer;
      if(side){
        float bands=.07+.09*pow(abs(sin(z*22.)),4.)+1.6*beam(z-.085,36.)+beam(z-.9,35.);
        float comb=step(.65,fract(u*70.))*step(.68,abs(u))*step(.22,z)*step(z,.68);
        layer=env*bands+neon*(.14+.46*beam(z-.67,11.))+.11*col;
        layer+=glint*(.6+4.*flash)*(beam(z-.12,52.)+.42*beam(z-.86,42.));
        if(i==0||i==2)layer=layer*.52+env*.12+float3(.54,.31,.115)*comb*(.46+.67*flash);
        layer+=float3(1.,.32,.11)*beam(u+.55,150.)*beam(z-.3,14.);
      } else {
        float f=pow(1.-abs(dot(rd,normal)),4.);
        float rim=-d;
        layer=col*(i==4?.46:.34)+env*(.038+.25*f+.8*beam(rim,150.))+.036*neon;
        if(i==0||i==2)layer=env*.13+neon*.12;
        layer+=neon*(beam(rim,19.)*.44+beam(rim-.056,120.)*.85);
        layer+=glint*(1.32+flash*5.)*beam(rim-.014,250.);
        layer+=ice*(beam(rim-.088,290.)*.45+.22*beam(rim-.15,320.)*step(.45,fract(u*64.)));
        float dial=abs(radial-.735);
        float ticks=step(.71,fract(angle*30.558))*step(dial,.021+.028*step(.86,fract(angle*3.82)));
        layer+=glint*(.29*ticks+.35*beam(dial-.06,280.)+.34*beam(radial-.59,240.));
        float2 g=abs(fract(x*13.)-.5);
        layer+=ice*(.03*beam(min(g.x,g.y),70.)+.11*beam(length(g),50.));
        if(i==2||i==0) {
          float2 chain=abs(x);
          float lane=fract(max(chain.x,chain.y)*36.);
          layer+=glint*(.14+.6*flash)*step(.84,lane)*step(.49,radial);
        }
        float2 local=float2(u,-dot(axis.xz,x));
        if(i==4){
          float mark=min(line(local,float2(-.31,0.),float2(-.078,-.228)),
                         line(local,float2(-.078,-.228),float2(.33,.21)));
          float crossD=min(line(local,float2(-.21),float2(.21)),line(local,float2(-.21,.21),float2(.21,-.21)));
          float alert=max(stale,fail);
          float shape=mix(mark,crossD,smoothstep(.35,.65,alert));
          layer=layer*(.55+.45*smoothstep(.47,.54,radial))+neon*.17*beam(radial-.45,22.);
          layer+=mix(float3(.35,1.,.88),light,alert)*(3.4*(1.-smoothstep(.047,.057,shape))+.46*beam(shape,12.));
        }
        float studs=length(abs(x)-.881);
        if(variant!=1&&studs<.08) layer=env*.3+glint*beam(studs-.06,200.)+neon*beam(studs,49.)*3.;
        layer+=ice*.22*beam(radial-.43-.34*sin(t+i),90.);
      }
      col=layer;
    }
    float3 mid=ro+rd*((y-ro.y)/safeY);
    for(int k=0;k<5;++k){
      float phi=float(k)*1.570796;
      float2 origin=k==4?float2(0.):float2(cos(phi+.35),sin(phi+.35))*.53;
      float2 rel=mid.xz-origin;
      float ratio=-dot(rel,axis.xz)*safeY/(length(rd.xz)*gap);
      float span=smoothstep(-.02,.05,ratio)*(1.-smoothstep(.92,1.03,ratio));
      float2 shift=right.xz*((k==4?1.46*fail:0.)*max(0.,(ratio+float(i)-2.)*.5));
      float dx=dot(rel-shift,right.xz);
      float3 ray=k==4?red:neon;
      float flow=beam(fract(ratio*.52-t*1.6+i*.52+k*.24)-.5,22.);
      if(i<4 && (k<4 || fail>.01)){
        col+=ray*span*(.38+flow)*(.52*beam(dx,26.)+4.2*beam(dx,184.))*(k==4?fail:1.);
      }
    }
  }
  col+=light*.044*beam(q.y-.07,94.)*beam(q.x-.09,3.);
  return col;
}
kernel void render(device uchar4 *dst [[buffer(0)]],constant float *p [[buffer(1)]],uint2 id [[thread_position_in_grid]]){
  float2 uv=(float2(id.x,p[1]-id.y)-float2(p[0],p[1])*.5)/p[1];
  float3 c=camera(uv,p);
  c=pow(c/(c+.83),float3(.56));
  c=saturate((c-.05)*1.23+.022);
  c+=(hash(float2(id))-.5)*.016;
  dst[id.y*uint(p[0])+id.x]=uchar4(uchar3(255.*saturate(c*p[12])),255);
}
