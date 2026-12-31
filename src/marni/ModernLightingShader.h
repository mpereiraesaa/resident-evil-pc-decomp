// Port-only shared HLSL/GLSL lighting equations. Keep both backends identical.
#pragma once
#include <string>
#include "ModernLighting.h"
inline std::string ModernLightingShader(bool gl, bool uniformBlock=false) {
 std::string s=gl?R"(
#define F2 vec2
#define F3 vec3
#define ML_FRACT fract
#define F4 vec4
#define mix3 mix
#define sat(x) clamp(x,0.0,1.0)
// The depth atlas has one level; match HLSL SampleLevel even inside light culls.
#define ML_SAMPLE(uv) textureLod(mlShadow,uv,0.0)
#define ML_DDX(p) dFdx(p)
#define ML_DDY(p) dFdy(p)
#define ML_UNROLL
#define ML_BRANCH
uniform sampler2D mlShadow;
#ifdef ML_UNIFORM_BLOCK
// std140 vec4 members match the shared CPU/D3D constant buffer exactly.
layout(std140) uniform ModernLighting {
 vec4 mlEnv,mlAmbient,mlFog,mlEffects;
 vec4 mlPos[ML_MAX_LIGHTS],mlColor[ML_MAX_LIGHTS],mlDir[ML_MAX_LIGHTS],mlShape[ML_MAX_LIGHTS],mlActor[8],mlCamera[4],mlScreen,mlHeight[8],mlPipeline;
};
#else
uniform vec4 mlEnv,mlAmbient,mlFog,mlEffects;
uniform vec4 mlPos[ML_MAX_LIGHTS],mlColor[ML_MAX_LIGHTS],mlDir[ML_MAX_LIGHTS],mlShape[ML_MAX_LIGHTS],mlActor[8],mlCamera[4],mlScreen,mlHeight[8],mlPipeline;
#endif
)":R"(
#define F2 float2
#define F3 float3
#define ML_FRACT frac
#define F4 float4
#define mix3 lerp
#define sat(x) saturate(x)
#define ML_SAMPLE(uv) mlShadow.SampleLevel(mlShadowSampler,uv,0)
#define ML_DDX(p) ddx(p)
#define ML_DDY(p) ddy(p)
#define ML_UNROLL [unroll]
#define ML_BRANCH [branch]
Texture2D mlShadow : register(t1);
SamplerState mlShadowSampler : register(s1);
cbuffer ModernLighting : register(b2) {
 float4 mlEnv,mlAmbient,mlFog,mlEffects;
 float4 mlPos[ML_MAX_LIGHTS],mlColor[ML_MAX_LIGHTS],mlDir[ML_MAX_LIGHTS],mlShape[ML_MAX_LIGHTS],mlActor[8],mlCamera[4],mlScreen,mlHeight[8],mlPipeline;
};
)";
 s=std::string("#define ML_MAX_LIGHTS ")+std::to_string(ModernLight::MaxLights)+"\n"+(gl && uniformBlock?"#define ML_UNIFORM_BLOCK\n":"")+s;
 s+=R"(
// Through (x, y), each -1..1, of a side of the cube; not of unit length.
F3 mlCubeSide(float face,F2 v){F3 ray;
 if(face<.5)ray=F3(1,v.y,-v.x);else if(face<1.5)ray=F3(-1,v.y,v.x);
 else if(face<2.5)ray=F3(v.x,1,-v.y);else if(face<3.5)ray=F3(v.x,-1,v.y);
 else if(face<4.5)ray=F3(v.x,v.y,1);else ray=F3(-v.x,v.y,-1);return ray;}
float mlVisibilitySurface(F3 p,F3 n,int l) {
 // A shadowless fixture keeps its direct light and dynamic actor shadows, but
 // avoids four static depth samples for every shaded receiver.
 if(mlShape[l].w<-.5)return 1.0;
 F3 d=p-mlPos[l].xyz;float r=length(d);F3 a=max(abs(d),F3(.001,.001,.001));float face=0.0;F2 uv=F2(0,0);
 if(a.x>=a.y && a.x>=a.z){if(d.x>0.0){face=0.0;uv=F2(-d.z,d.y)/a.x;}else{face=1.0;uv=F2(d.z,d.y)/a.x;}}
 else if(a.y>=a.z){if(d.y>0.0){face=2.0;uv=F2(d.x,-d.z)/a.y;}else{face=3.0;uv=F2(d.x,d.z)/a.y;}}
 else {if(d.z>0.0){face=4.0;uv=F2(d.x,d.y)/a.z;}else{face=5.0;uv=F2(-d.x,d.y)/a.z;}}
 // One side for every sample below: its three axes are worked out once.
 F3 middle=mlCubeSide(face,F2(0,0)),across=mlCubeSide(face,F2(1,0))-middle,down=mlCubeSide(face,F2(0,1))-middle;
 uv=uv*.5+.5;float visibility=0.0;
 // Quadratic B-spline over 3x3 depths: a kernel one texel wide leaves the
 // atlas grid visible as saw-teeth along every raked or distant edge.
 F2 centre=floor(uv*128.0);F2 t=uv*128.0-centre-.5;
 F2 wLow=.5*(.5-t)*(.5-t),wMid=.75-t*t,wHigh=.5*(.5+t)*(.5+t);
 ML_UNROLL for(int tap=0;tap<9;++tap){int ix=tap%3,iy=tap/3;
  F2 cell=(clamp(centre+F2(float(ix)-1.0,float(iy)-1.0),F2(0,0),F2(127,127))+.5)/128.0;
  F2 atlas=(F2(face,float(l))+cell)/F2(6,float(ML_MAX_LIGHTS));F4 z=ML_SAMPLE(atlas);
  float hit=(z.r*65280.0+z.g*255.0)/65535.0*mlPos[l].w;
  // Compare against the receiver plane at the sampled ray, not the centre
  // ray's radial depth. This removes grazing-wall/stair shadow acne without
  // pushing every shadow away from its contact edge.
  F2 v=cell*2.0-1.0;F3 ray=normalize(middle+across*v.x+down*v.y);float den=dot(ray,n);float expected=r;
  if(abs(den)>.025)expected=dot(d,n)/den;
  float bias=dot(n,n)>.5?30.0:max(40.0,r*(2.0/128.0));
  // The kernel weighs comparison results, never encoded depth.
  F2 weight=F2(ix==0?wLow.x:(ix==1?wMid.x:wHigh.x),iy==0?wLow.y:(iy==1?wMid.y:wHigh.y));
  visibility+=step(expected-bias,hit)*weight.x*weight.y;
 }return visibility;
}
float mlVisibility(F3 p,int l){return mlVisibilitySurface(p,F3(0,0,0),l);}
// Soft analytic capsule shadows supplement the static geometry shadow atlas.
// Models use self=1 to omit their own capsule, but retain other actors' shadows.
float mlActorShadow(F3 p,F3 lamp,float self) {
 F3 ray=lamp-p;F2 horizontal=ray.xz;float invHorizontal=1.0/max(dot(horizontal,horizontal),.0001);float len=length(ray);ray/=max(len,1.0);float visibility=1.0;
 for(int j=0;j<8;++j){if(float(j)>=mlEffects.w)break;F3 c=mlActor[j].xyz;float rad=mlActor[j].w;
  // The vertical capsule lies inside this horizontal cylinder. Its radius
  // includes the largest possible penumbra on the finite light ray. Reject
  // only rays that cannot touch it; keep the original shadow at every edge.
  F2 offset=p.xz-c.xz;float along=clamp(-dot(offset,horizontal)*invHorizontal,0.0,1.0);
  F2 gap=offset+horizontal*along;float bound=rad*1.3+len*.015+1.0;
  if(dot(gap,gap)>bound*bound)continue;
  if(self>0.5 && length(p-c)<mlHeight[j].x+rad*2.0)continue;
  // Alternate closest points on finite light ray and vertical capsule segment.
  float t=clamp(dot(c-p,ray),0.0,len);F3 q=p+ray*t;
  F3 cp=F3(c.x,clamp(q.y,c.y-mlHeight[j].x,c.y+mlHeight[j].x),c.z);
  t=clamp(dot(cp-p,ray),0.0,len);float d=length(p+ray*t-cp);
  float penumbra=rad*.3+max(t,0.0)*.015;
  visibility*=mix3(1.0,smoothstep(rad-penumbra,rad+penumbra,d),step(25.0,t)*step(t,len-25.0));
 }return visibility;
}
float mlFlicker(int l){if(mlShape[l].x<=0.0)return 1.0;float t=mlEnv.w;float phase=mlShape[l].y;return 1.0+mlShape[l].x*(.55*sin(t*6.7+phase)+.3*sin(t*11.3+phase*2.1)+.15*sin(t*17.9+phase*.7));}
// The receiver plane follows actual geometry, including when a smooth or
// normal-mapped lighting normal tilts across a flat architectural face.
F3 mlReceiverNormal(F3 p,F3 shadingNormal){
 F3 geometric=cross(ML_DDX(p),ML_DDY(p));float squared=dot(geometric,geometric);
 if(squared<1e-12)return shadingNormal;
 geometric/=sqrt(squared);return dot(geometric,shadingNormal)<0.0?-geometric:geometric;
}
// Receiver derivatives are prepared before any per-fragment occlusion branch.
F3 mlRadiancePrepared(F3 p,F3 n,float ao,float self,F3 base,float rough,float metal,F3 camera,F3 receiverNormal){
 // Leaves (metal < 0) are thin: light wraps round them and shows through.
 float leaf=step(metal,-.5);metal=max(metal,0.0);
 F3 light=base*mlAmbient.xyz*mix3(1.0,ao,mlAmbient.w);F3 V=normalize(camera-p);F3 F0=mix3(F3(.04,.04,.04),base,metal);
 for(int l=0;l<ML_MAX_LIGHTS;++l){if(float(l)>=mlEffects.z)break;F3 delta=mlPos[l].xyz-p;float d=length(delta);if(d>=mlPos[l].w)continue;F3 L=delta/max(d,1.0);
  float fall=sat(1.0-d/mlPos[l].w);fall=fall*fall;
  float cone=1.0;if(mlDir[l].w>-.999)cone=smoothstep(mlDir[l].w,min(mlDir[l].w+.15,1.0),dot(-L,mlDir[l].xyz));
  float facing=dot(n,L);float diffuse=mix3(max(facing,0.0),sat(facing*.6+.4)*mix3(ao,1.0,.35),leaf);if(diffuse<=0.0 || cone<=0.0)continue;float shadow=mlVisibilitySurface(p,receiverNormal,l);
  // A fully blocked source contributes zero: avoid its capsule and BRDF work.
  if(shadow<=0.0)continue;
  shadow*=mlActorShadow(p+n*20.0,mlPos[l].xyz,self);
  if(shadow<=0.0)continue;
  F3 H=(L+V)/max(length(L+V),.00001);float nh=max(dot(n,H),0.0),nv=max(dot(n,V),.001),vh=sat(dot(V,H));
  // A source of some size spreads its highlight, more the nearer it is: the wide
  // helper lights must not leave a hot spot on a wall like an unseen bulb.
  // Radius 1 marks a fill light: there is nothing there to be mirrored.
  float a=rough*rough,wide=min(a+(mlShape[l].z<1.5?4000.0:mlShape[l].z)/max(d,1.0),1.0),spread=a/max(wide,.0001);
  float a2=wide*wide,den=nh*nh*(a2-1.0)+1.0;float distribution=a2*spread*spread/max(3.141593*den*den,.00001);
  float k=(rough+1.0)*(rough+1.0)*.125;float geometry=(nv/(nv*(1.0-k)+k))*(diffuse/(diffuse*(1.0-k)+k));
  // Matte room surfaces do not turn into mirrors edge on; characters keep theirs.
  float graze=mix3(1.0-.9*rough,1.0,step(.5,self));
  float away=1.0-vh;F3 fresnel=F0+max(F3(graze,graze,graze)-F0,F3(0,0,0))*(away*away*away*away*away);
  F3 spec=distribution*geometry*fresnel/max(4.0*nv*diffuse,.001);
  spec*=1.0-.75*leaf;
  F3 diffuseColor=base*(1.0-metal)*(F3(1,1,1)-fresnel);
  float through=leaf*pow(sat(-dot(V,L)),3.0)*.55*ao;
  diffuseColor+=base*F3(1.1,1.2,.5)*(through/max(diffuse,.05));
  light+=mlColor[l].xyz*(mlColor[l].w*mlFlicker(l)*fall*cone*diffuse*shadow)*(diffuseColor+spec);
 }return light;
}
F3 mlRadiance(F3 p,F3 n,float ao,float self,F3 base,float rough,float metal,F3 camera){return mlRadiancePrepared(p,n,ao,self,base,rough,metal,camera,mlReceiverNormal(p,n));}
F3 mlTone(F3 radiance){radiance=max(radiance*mlEnv.y,F3(0,0,0));return pow(radiance/(F3(1,1,1)+radiance),F3(1.0/2.2,1.0/2.2,1.0/2.2));}
F3 mlSourceScatter(F3 p,F3 camera,float trans){
 F3 sourceScatter=F3(0,0,0);
 // Sparse, shadowed single-scattering samples: a beam stops at real geometry.
 // Disabled scattering contributes zero; avoid all four shadow marches.
 if(mlFog.w>0.0 && mlEnv.z>0.0)for(int k=0;k<4;++k){F3 q=mix3(camera,p,(float(k)+.5)/4.0);
  for(int l=0;l<ML_MAX_LIGHTS;++l){if(float(l)>=mlEffects.z)break;F3 delta=q-mlPos[l].xyz;float d=length(delta);if(d>=mlPos[l].w)continue;float f=sat(1.0-d/mlPos[l].w);float cone=1.0;
   if(mlDir[l].w>-.999)cone=smoothstep(mlDir[l].w,min(mlDir[l].w+.15,1.0),dot(delta/max(d,.001),mlDir[l].xyz));
   if(cone<=0.0)continue;sourceScatter+=mlColor[l].xyz*(mlColor[l].w*mlFlicker(l)*f*f*cone*mlVisibility(q,l)*mlFog.w*(1.0-trans)*.25);
  }
 }
 return sourceScatter;
}
// Ground mist outdoors: a negative scattering strength is its amount. It lies
// on the floor (y 0, -Y is up), thins out by knee height and drifts.
float mlHash(F2 q){return ML_FRACT(sin(dot(q,F2(127.1,311.7)))*43758.5453);}
float mlCloud(F2 q){F2 c=floor(q),f=q-c;f=f*f*(3.0-2.0*f);
 return mix3(mix3(mlHash(c),mlHash(c+F2(1,0)),f.x),mix3(mlHash(c+F2(0,1)),mlHash(c+F2(1,1)),f.x),f.y);}
F3 mlMist(F3 radiance,F3 p,F3 camera){
 if(mlFog.w>=0.0)return radiance;
 float eye=max(-camera.y,0.0),high=max(-p.y,0.0),far=length(p-camera),rise=abs(high-eye);
 float a=exp(-eye/420.0),b=exp(-high/420.0),mean=rise<1.0?a:420.0*abs(a-b)/rise;
 F3 at=camera+(p-camera)*min(1.0,7000.0/max(far,1.0));
 float drift=mlCloud(F2(at.x,at.z)/2300.0+F2(mlEnv.w,mlEnv.w*.6)*.05)*.65+mlCloud(F2(at.x,at.z)/900.0-F2(mlEnv.w*.6,mlEnv.w)*.06)*.35;
 float cover=1.0-exp(mlFog.w*min(far,20000.0)*mean*.0008*(.25+1.5*drift));
 return mix3(radiance,mlFog.xyz*2.0,cover*.8);
}
F3 mlFinish(F3 radiance,F3 p,F3 camera){
 float distanceToEye=length(p-camera);float trans=exp(-mlEnv.z*distanceToEye);
 F3 scatter=mlFog.xyz*(1.0-trans);
 if(mlPipeline.x<.5)scatter+=mlSourceScatter(p,camera,trans);
 // Emissive-source optical glow: occluded by geometry, independent of exposure.
 F3 ray=normalize(p-camera);
 // Mansion profiles use material bloom. Avoid all corona/shadow samples when
 // that optional optical effect is disabled, rather than multiplying by zero.
 if(mlEffects.x>0.0)for(int l=0;l<ML_MAX_LIGHTS;++l){if(float(l)>=mlEffects.z)break;F3 delta=mlPos[l].xyz-camera;float along=dot(delta,ray);float d=length(delta-ray*along);float radius=max(mlShape[l].z*3.0,50.0);
  float visible=step(0.0,along)*step(along,distanceToEye+radius)*mlVisibility(camera,l);
  scatter+=mlColor[l].xyz*(exp(-d*d/(radius*radius))*mlEffects.x*mlFlicker(l)*visible);
 }
 return mlMist(radiance*trans+scatter,p,camera);
}
// The night outside: overcast, broken where the moon stands (-Y is up).
F3 mlNightSky(F3 ray){
 float up=max(-ray.y,0.0);F2 q=F2(ray.x,ray.z)/(up+.22)*1.5+F2(mlEnv.w,mlEnv.w*.4)*.012;
 float cloud=mlCloud(q)*.5+mlCloud(q*2.1+F2(7.3,1.9))*.27+mlCloud(q*4.3+F2(2.1,9.4))*.15+mlCloud(q*8.7)*.08;
 float moon=max(dot(ray,F3(-.42,-.62,.66)),0.0);float open=1.0-smoothstep(.36,.68,cloud);
 F3 sky=mix3(F3(.0035,.0050,.0085),F3(.020,.026,.037),smoothstep(.30,.75,cloud));
 sky+=F3(.115,.135,.165)*(pow(moon,14.0)*(.30+.70*cloud)+pow(moon,220.0)*open*3.0);
 return sky*smoothstep(-.02,.30,up)+F3(.0050,.0068,.0095);
}
// As mlCloud, for every lit pixel: its four corners at once and no sine.
float mlStain(F2 q){F2 c=floor(q),f=q-c;f=f*f*(3.0-2.0*f);
 F4 a=ML_FRACT(F4(c.x,c.x+1.0,c.x,c.x+1.0)*.1031),b=ML_FRACT(F4(c.y,c.y,c.y+1.0,c.y+1.0)*.1031);
 F4 d=a*(b+33.33)+b*(a+33.33)+a*(a+33.33);a+=d;b+=d;F4 h=ML_FRACT((a+b)*a);
 F2 row=mix3(h.xz,h.yw,f.x);return mix3(row.x,row.y,f.y);}
// Uneven shine. `wear` is a kind plus its amount (0..0.99): 1 damp stone, 2
// waxed wood, 3 handled metal, 4 tiles, 0 none (Room3D.cpp, SurfaceWear). It
// depends on the place in the room alone, so it runs on across faces and needs
// no pictures; the two slanted axes keep it from smearing on any of them. Call
// it for a wear of 1 or more: an early return here overflows fxc's stack.
void mlWear(inout F3 albedo,inout F3 n,inout float rough,inout float metal,out float gloss,F3 p,F3 geometric,float ao,float wear){
 float kind=floor(wear),amount=wear-kind,level=abs(geometric.y),upright=1.0-smoothstep(.35,.75,level);
 float along=p.x*.8+p.z*.6;F2 q=F2(along,p.y+p.z*.8-p.x*.6);
 float broad=mlStain(q/980.0+F2(3.7,8.1)),middle=mlStain(q/270.0);
 float mixed=broad*.6+middle*.4;
 ML_BRANCH if(kind<1.5){
  // Seeps out of the upper rock in runs, gathers in patches and lies in pools.
  float run=0.0;
  ML_BRANCH if(upright>0.0)run=smoothstep(.56,.80,mlStain(F2(along/64.0,p.y/1500.0)))*smoothstep(.40,.66,broad);
  float patches=smoothstep(.44,.74,mixed+.10*sat(1.0+p.y/700.0)*upright);
  float wet=amount*max(patches,run*upright*.95);
  float pool=step(.985,-geometric.y)*smoothstep(.55,.61,broad*.7+middle*.3+.07*smoothstep(.8,.95,amount))*smoothstep(.45,.75,amount);
  albedo*=(1.0-.26*wet)*(1.0-.42*pool);gloss=max(wet*(.75-.45*upright),pool*2.2);
  rough=mix3(rough,.34+.16*upright,wet);rough=mix3(rough,.14,pool);
  n=normalize(mix3(n,geometric,max(wet*.35,pool*.94)));
 }else ML_BRANCH if(kind<2.5){
  // Wax worn off where hands and feet go, thick where nobody touches it.
  float dry=smoothstep(.32,.72,mixed);
  rough=mix3(rough,mix3(max(rough*.72,.24),min(rough+.24,.92),dry),amount);
  albedo*=1.0-amount*(.13*(1.0-ao)+.05*(1.0-dry));gloss=amount*(.34-.24*upright)*(1.0-dry);
 }else ML_BRANCH if(kind<3.5){
  // Fine scuffs one way, dull tarnish in patches.
  float scuff=mlStain(F2(along/9.0,p.y/170.0));
  float dull=smoothstep(.46,.70,mixed);
  rough=mix3(rough,sat(rough*(.78+.50*scuff)+.34*dull),amount);
  metal*=1.0-.55*dull*amount;albedo*=1.0-amount*(.30*dull*(1.0-.5*scuff)+.10*scuff);gloss=amount*.35*(1.0-dull);
 }else{
  // Wiped tiles: a clear sheen, smeared here and there, dirt in the corners.
  float smear=smoothstep(.36,.74,mixed),light=dot(albedo,F3(.33,.34,.33));
  rough=mix3(rough,sat(max(rough*.62,.14)+.30*smear+.25*(1.0-smoothstep(.05,.22,light))),amount);
  albedo*=1.0-amount*(.10*smear+.30*sat(1.0-ao));gloss=amount*.65*(1.0-.8*smear);
 }
 rough=clamp(rough,.08,1.0);
}
F3 mlShadeSurfacePrepared(F3 albedo,F3 p,F3 n,float ao,float emission,F3 camera,float self,float rough,float metal,float gloss,F3 receiverNormal){
 if(rough>1.5){F3 ray=normalize(p-camera);return mlMist(mlNightSky(ray),camera+ray*9000.0,camera);}
 F3 base=pow(max(albedo,F3(0,0,0)),F3(2.2,2.2,2.2));
 F3 radiance=mlRadiancePrepared(p,n,ao,self,base,rough,metal,camera,receiverNormal)+base*emission;
 // A glossy surface shows the lit room about it, most when seen edge on: the
 // light that reaches this very place stands in for a picture of the room.
 ML_BRANCH if(gloss>0.0){float edge=1.0-sat(dot(n,normalize(camera-p)));edge*=edge;
  F3 about=radiance/max(dot(base,F3(.33,.34,.33)),.03);
  radiance+=about/(1.0+.35*dot(about,F3(.33,.34,.33)))*(gloss*(.015+.45*edge*sqrt(edge)));
 }
 return mlFinish(radiance,p,camera);
}
F3 mlShadeSurface(F3 albedo,F3 p,F3 n,float ao,float emission,F3 camera,float self,float rough,float metal){
 n=normalize(n);return mlShadeSurfacePrepared(albedo,p,n,ao,emission,camera,self,rough,metal,0.0,mlReceiverNormal(p,n));
}
// Light thrown back by the room onto statues, busts and loose objects: it wraps
// round from every lamp in reach, shadow or not, and draws the outline. Weak
// against a lit side; on a side no lamp reaches it keeps the face readable.
F3 mlSoftFill(F3 albedo,F3 p,F3 n,F3 camera){
 F3 sum=mlAmbient.xyz*.45;
 for(int l=0;l<ML_MAX_LIGHTS;++l){if(float(l)>=mlEffects.z)break;F3 delta=mlPos[l].xyz-p;float d=length(delta);
  float fall=sat(1.0-d/mlPos[l].w);
  sum+=mlColor[l].xyz*(mlColor[l].w*mlFlicker(l)*fall*fall*(.55+.45*dot(n,delta/max(d,1.0)))*.06);
 }
 float rim=1.0-sat(dot(n,normalize(camera-p)));rim=rim*rim*rim;
 F3 base=pow(max(albedo,F3(0,0,0)),F3(2.2,2.2,2.2))+F3(.022,.022,.022);
 sum/=1.0+dot(sum,F3(.33,.34,.33));
 return base*sum*(1.0+2.2*rim)+sum*(.035*rim);
}
// Some original models have triangles without a normal: they take no side here.
F3 mlShade(F3 albedo,F3 p,F3 n,float ao,float emission,F3 camera,float self){return mlShadeSurface(albedo,p,n,ao,emission,camera,self,.75,0.0)+mlSoftFill(albedo,p,n/max(length(n),.0001),camera);}
)";return s;
}
