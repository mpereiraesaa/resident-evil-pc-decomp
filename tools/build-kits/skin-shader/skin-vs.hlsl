#define ML_MAX_LIGHTS 64

#define F2 float2
#define F3 float3
#define F4 float4
#define mix3 lerp
#define sat(x) saturate(x)
#define ML_SAMPLE(uv) mlShadow.SampleLevel(mlShadowSampler,uv,0)
#define ML_DDX(p) ddx(p)
#define ML_DDY(p) ddy(p)
#define ML_UNROLL [unroll]
Texture2D mlShadow : register(t1);
SamplerState mlShadowSampler : register(s1);
cbuffer ModernLighting : register(b2) {
 float4 mlEnv,mlAmbient,mlFog,mlEffects;
 float4 mlPos[ML_MAX_LIGHTS],mlColor[ML_MAX_LIGHTS],mlDir[ML_MAX_LIGHTS],mlShape[ML_MAX_LIGHTS],mlActor[8],mlCamera[4],mlScreen,mlHeight[8],mlPipeline;
};

F3 mlCubeRay(float face,F2 uv){F2 v=uv*2.0-1.0;F3 ray;
 if(face<.5)ray=F3(1,v.y,-v.x);else if(face<1.5)ray=F3(-1,v.y,v.x);
 else if(face<2.5)ray=F3(v.x,1,-v.y);else if(face<3.5)ray=F3(v.x,-1,v.y);
 else if(face<4.5)ray=F3(v.x,v.y,1);else ray=F3(-v.x,v.y,-1);return normalize(ray);}
float mlVisibilitySurface(F3 p,F3 n,int l) {
 F3 d=p-mlPos[l].xyz;float r=length(d);F3 a=max(abs(d),F3(.001,.001,.001));float face=0.0;F2 uv=F2(0,0);
 if(a.x>=a.y && a.x>=a.z){if(d.x>0.0){face=0.0;uv=F2(-d.z,d.y)/a.x;}else{face=1.0;uv=F2(d.z,d.y)/a.x;}}
 else if(a.y>=a.z){if(d.y>0.0){face=2.0;uv=F2(d.x,-d.z)/a.y;}else{face=3.0;uv=F2(d.x,d.z)/a.y;}}
 else {if(d.z>0.0){face=4.0;uv=F2(d.x,d.y)/a.z;}else{face=5.0;uv=F2(-d.x,d.y)/a.z;}}
 uv=uv*.5+.5;float visibility=0.0;
 F2 fraction=uv*128.0-.5;fraction-=floor(fraction);
 ML_UNROLL for(int tap=0;tap<4;++tap){F2 off=F2(float(tap&1)-.5,float(tap>>1)-.5)/128.0;
  F2 cell=clamp(uv+off,F2(.5/128.0,.5/128.0),F2(127.5/128.0,127.5/128.0));
  cell=(floor(cell*128.0)+.5)/128.0;
  F2 atlas=(F2(face,float(l))+cell)/F2(6,float(ML_MAX_LIGHTS));F4 z=ML_SAMPLE(atlas);
  float hit=(z.r*65280.0+z.g*255.0)/65535.0*mlPos[l].w;
  // Compare against the receiver plane at the sampled ray, not the centre
  // ray's radial depth. This removes grazing-wall/stair shadow acne without
  // pushing every shadow away from its contact edge.
  F3 ray=mlCubeRay(face,cell);float den=dot(ray,n);float expected=r;
  if(abs(den)>.025)expected=dot(d,n)/den;
  float bias=dot(n,n)>.5?30.0:max(40.0,r*(2.0/128.0));
  // Bilinear PCF interpolates comparison results, never encoded depth.
  // Equal tap weights quantized visibility into four broad shadow bands.
  F2 weight=mix3(F2(1,1)-fraction,fraction,F2(float(tap&1),float(tap>>1)));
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
 F3 light=base*mlAmbient.xyz*mix3(1.0,ao,mlAmbient.w);F3 V=normalize(camera-p);F3 F0=mix3(F3(.04,.04,.04),base,metal);
 for(int l=0;l<ML_MAX_LIGHTS;++l){if(float(l)>=mlEffects.z)break;F3 delta=mlPos[l].xyz-p;float d=length(delta);if(d>=mlPos[l].w)continue;F3 L=delta/max(d,1.0);
  float fall=sat(1.0-d/mlPos[l].w);fall=fall*fall;
  float cone=1.0;if(mlDir[l].w>-.999)cone=smoothstep(mlDir[l].w,min(mlDir[l].w+.15,1.0),dot(-L,mlDir[l].xyz));
  float diffuse=max(dot(n,L),0.0);if(diffuse<=0.0 || cone<=0.0)continue;float shadow=mlVisibilitySurface(p,receiverNormal,l);
  // A fully blocked source contributes zero: avoid its capsule and BRDF work.
  if(shadow<=0.0)continue;
  shadow*=mlActorShadow(p+n*20.0,mlPos[l].xyz,self);
  if(shadow<=0.0)continue;
  F3 H=(L+V)/max(length(L+V),.00001);float nh=max(dot(n,H),0.0),nv=max(dot(n,V),.001),vh=sat(dot(V,H));
  float a=rough*rough,a2=a*a,den=nh*nh*(a2-1.0)+1.0;float distribution=a2/max(3.141593*den*den,.00001);
  float k=(rough+1.0)*(rough+1.0)*.125;float geometry=(nv/(nv*(1.0-k)+k))*(diffuse/(diffuse*(1.0-k)+k));
  F3 fresnel=F0+(F3(1,1,1)-F0)*pow(1.0-vh,5.0);
  F3 spec=distribution*geometry*fresnel/max(4.0*nv*diffuse,.001);
  F3 diffuseColor=base*(1.0-metal)*(F3(1,1,1)-fresnel);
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
 return radiance*trans+scatter;
}
F3 mlShadeSurfacePrepared(F3 albedo,F3 p,F3 n,float ao,float emission,F3 camera,float self,float rough,float metal,F3 receiverNormal){
 F3 base=pow(max(albedo,F3(0,0,0)),F3(2.2,2.2,2.2));
 F3 radiance=mlRadiancePrepared(p,n,ao,self,base,rough,metal,camera,receiverNormal)+base*emission;
 return mlFinish(radiance,p,camera);
}
F3 mlShadeSurface(F3 albedo,F3 p,F3 n,float ao,float emission,F3 camera,float self,float rough,float metal){
 n=normalize(n);return mlShadeSurfacePrepared(albedo,p,n,ao,emission,camera,self,rough,metal,mlReceiverNormal(p,n));
}
F3 mlShade(F3 albedo,F3 p,F3 n,float ao,float emission,F3 camera,float self){return mlShadeSurface(albedo,p,n,ao,emission,camera,self,.75,0.0);}

cbuffer DenseCB : register(b0) {
 row_major float4x4 presentation;
 column_major float4x4 unusedModel;
 float4 direction[3]; float4 lightColor[3];
 float4 ambient; float4 tint; float4 flatNormal;
 float4 projection; float4 clipping; float4 mode;
};
cbuffer SkinCB : register(b1) { column_major float4x4 bones[32]; };
struct SIn { float3 normal:NORMAL; float2 uv:TEXCOORD0; float3 sel:TEXCOORD1;
 float3 p0:POSITION0; float4 j0:BLENDINDICES0; float4 w0:BLENDWEIGHT0;
 float3 p1:POSITION1; float4 j1:BLENDINDICES1; float4 w1:BLENDWEIGHT1;
 float3 p2:POSITION2; float4 j2:BLENDINDICES2; float4 w2:BLENDWEIGHT2; };
struct VOut { float4 pos:SV_Position; float2 tex:TEXCOORD0; float4 col:COLOR0; float depth:TEXCOORD1; float3 world:TEXCOORD4; float3 worldNormal:TEXCOORD5; float3 albedo:COLOR1; };
float4x4 skinOf(float4 j, float4 w) {
 return bones[(uint)j.x]*w.x+bones[(uint)j.y]*w.y+bones[(uint)j.z]*w.z+bones[(uint)j.w]*w.w;
}
VOut vsMain(SIn i) {
 VOut o;
 float4x4 m0=skinOf(i.j0,i.w0);
 float4x4 m1=skinOf(i.j1,i.w1);
 float4x4 m2=skinOf(i.j2,i.w2);
 float3 ta=mul(m0,float4(i.p0,1)).xyz;
 float3 tb=mul(m1,float4(i.p1,1)).xyz;
 float3 tc=mul(m2,float4(i.p2,1)).xyz;
 float3 v=ta*i.sel.x+tb*i.sel.y+tc*i.sel.z;
 float4x4 m=m0*i.sel.x+m1*i.sel.y+m2*i.sel.z;
 float meanZ=(ta.z+tb.z+tc.z)*(1.0/3.0);
 float iza=projection.x/max(ta.z,1e-4),izb=projection.x/max(tb.z,1e-4),izc=projection.x/max(tc.z,1e-4);
 float2 a=float2(projection.w+ta.x*iza*projection.y,clipping.x-ta.y*iza*projection.z);
 float2 b=float2(projection.w+tb.x*izb*projection.y,clipping.x-tb.y*izb*projection.z);
 float2 c=float2(projection.w+tc.x*izc*projection.y,clipping.x-tc.y*izc*projection.z);
 float area=(b.x-a.x)*(c.y-a.y)-(c.x-a.x)*(b.y-a.y);
 float valid=step(clipping.y,min(ta.z,min(tb.z,tc.z)))*step(clipping.z,meanZ)*(1-step(clipping.w,meanZ))*(1-step(area,0));
 float z=max(v.z,1e-4);
 float iz=projection.x/z;
 float sx=projection.w+v.x*iz*projection.y;
 float sy=clipping.x-v.y*iz*projection.z;
 float4 p=mul(float4(sx,sy,0,1),presentation);
 float depth=saturate((v.z-1.0)*(1.0/131071.0));
 o.pos=lerp(float4(0,0,-1,1),float4(p.xy*z,depth*z,z),valid);o.depth=depth;o.tex=i.uv;
 float3 n=mul((float3x3)m,i.normal);   // unnormalized, exactly like the dense shader
 float3 rgb=ambient.xyz;
 rgb+=max(-dot(n,direction[0].xyz),0)*lightColor[0].xyz;
 rgb+=max(-dot(n,direction[1].xyz),0)*lightColor[1].xyz;
 rgb+=max(-dot(n,direction[2].xyz),0)*lightColor[2].xyz;
 rgb=min(rgb,float3(1,1,1))*tint.xyz;
 float hasTint=float(tint.x!=0 || tint.y!=0 || tint.z!=0);
 float3 unlitColor=lerp(float3(1,1,1),tint.xyz,hasTint);
 o.world=mlCamera[0].xyz+mlCamera[1].xyz*v.x-mlCamera[2].xyz*v.y+mlCamera[3].xyz*v.z;
 o.worldNormal=mlCamera[1].xyz*n.x-mlCamera[2].xyz*n.y+mlCamera[3].xyz*n.z;
 o.albedo=tint.xyz;
 o.col=float4(lerp(rgb,unlitColor,step(.5,mode.x)),1);return o;
}
