// Port-only source scattering, evaluated once after opaque room/model depth.
// Material lighting, extinction, ambient fog and optical coronas stay forward.
#pragma once
#include "ModernLightingShader.h"
inline std::string ModernOcclusion(){return R"(
// Occlusion per pixel from the depth of the frame: corners, the joint of a
// step, the floor under furniture and feet. World positions, so its reach
// (MF_REACH units, about two thirds of a metre) does not depend on the camera.
#define MF_REACH 1100.0
float mfOcclusion(F2 uv,float depth){
 F2 texel=F2(1,1)/mlPipeline.yz;F3 centre=mfWorld(uv,depth);
 F2 dx=F2(texel.x,0),dy=F2(0,texel.y);
 F3 right=mfWorld(uv+dx,MF_DEPTH(uv+dx))-centre,left=centre-mfWorld(uv-dx,MF_DEPTH(uv-dx));
 F3 down=mfWorld(uv+dy,MF_DEPTH(uv+dy))-centre,up=centre-mfWorld(uv-dy,MF_DEPTH(uv-dy));
 F3 across=dot(right,right)<dot(left,left)?right:left,along=dot(down,down)<dot(up,up)?down:up;
 F3 normal=cross(across,along);normal/=max(length(normal),1e-6);
 F3 eye=mlCamera[0].xyz-centre;if(dot(normal,eye)<0.0)normal=-normal;
 float z=depth*131071.0+1.0;
 float reach=min(MF_REACH*abs(mlScreen.x)/z*texel.x,.22);              // of the frame's width
 float aspect=mlPipeline.y/mlPipeline.z;
 F2 pixel=floor(uv*mlPipeline.yz);
 float noise=52.9829189*frac1(dot(pixel,F2(.06711056,.00583715)));noise=frac1(noise);
 float sum=0.0;
 for(int k=0;k<20;++k){
  float radius=(float(k)+.5+.5*noise)/20.5;float angle=float(k)*2.399963+noise*6.283185;
  F2 at=uv+F2(cos(angle),sin(angle)*aspect)*radius*radius*reach;
  if(at.x<=0.0||at.y<=0.0||at.x>=1.0||at.y>=1.0)continue;
  float other=MF_DEPTH(at);if(other>=.999999)continue;
  F3 v=mfWorld(at,other)-centre;float d2=dot(v,v);
  float near=max(1.0-d2/(MF_REACH*MF_REACH),0.0);
  sum+=near*max(dot(v,normal)/sqrt(d2+1.0)-.06,0.0);
 }
 return max(1.0-sum*(3.4/20.0),.25);
}
)";}
inline std::string ModernFogCommon(bool gl) {
 return std::string(R"(
F3 mfWorld(F2 uv,float depth){
 F2 pixel=floor(uv*mlPipeline.yz)+F2(.5,.5);
)")+(gl?" pixel.y=mlPipeline.z-pixel.y;\n":"")+R"(
 float z=depth*131071.0+1.0;F2 xy=(pixel-mlScreen.zw)*z/mlScreen.xy;
 return mlCamera[0].xyz+mlCamera[1].xyz*xy.x+mlCamera[2].xyz*xy.y+mlCamera[3].xyz*z;
}
// Choose a deterministic full-resolution texel centre for each reduced cell.
F2 mfLowUv(F2 uv){F2 size=ceil(mlPipeline.yz*.25);F2 cell=floor(uv*size);
 return (floor((cell+F2(.5,.5))/size*mlPipeline.yz+F2(.001,.001))+F2(.5,.5))/mlPipeline.yz;
}
F3 mfScatter(F2 uv,float depth){
 if(depth>=.999999)return F3(0,0,0);
 F3 world=mfWorld(uv,depth);float trans=exp(-mlEnv.z*length(world-mlCamera[0].xyz));
 return mlSourceScatter(world,mlCamera[0].xyz,trans);
}
)";
}
inline std::string ModernFogPS(bool gl,bool uniformBlock=false){
 std::string s=(gl?"#version 330 core\n":"")+ModernLightingShader(gl,uniformBlock)+ModernFogCommon(gl);
 s+=gl?R"(
uniform sampler2D fogDepth;in vec2 uv;out vec4 color;
void main(){vec2 sampleUv=mfLowUv(uv);float depth=textureLod(fogDepth,sampleUv,0).r;color=vec4(mfScatter(sampleUv,depth),depth);}
)":R"(
Texture2D fogDepth:register(t0);SamplerState fogSampler:register(s0);
struct In{float4 pos:SV_Position;float2 uv:TEXCOORD0;};
float4 main(In i):SV_Target{float2 sampleUv=mfLowUv(i.uv);float depth=fogDepth.SampleLevel(fogSampler,sampleUv,0).r;return float4(mfScatter(sampleUv,depth),depth);}
)";return s;
}
inline std::string ModernFogCompositePS(bool gl,bool uniformBlock=false){
 std::string s=(gl?"#version 330 core\n":"")+ModernLightingShader(gl,uniformBlock)+ModernFogCommon(gl);
 s+=gl?std::string(R"(
uniform sampler2D fogScene,fogDepth,fogImage;in vec2 uv;out vec4 color;
#define MF_SCENE(q) textureLod(fogScene,q,0.0)
#define MF_DEPTH(q) textureLod(fogDepth,q,0.0).r
#define MF_LOW(q) textureLod(fogImage,q,0.0)
#define frac1(x) fract(x)
)")+ModernOcclusion()+"void main(){\n":std::string(R"(
Texture2D fogScene:register(t0),fogDepth:register(t2),fogImage:register(t3);
SamplerState fogSampler:register(s0);
#define MF_SCENE(q) fogScene.SampleLevel(fogSampler,q,0)
#define MF_DEPTH(q) fogDepth.SampleLevel(fogSampler,q,0).r
#define MF_LOW(q) fogImage.SampleLevel(fogSampler,q,0)
#define frac1(x) frac(x)
struct In{float4 pos:SV_Position;float2 uv:TEXCOORD0;};
)")+ModernOcclusion()+"float4 main(In i):SV_Target{float2 uv=i.uv;\n";
 s+=R"(
 F4 original=MF_SCENE(uv);float depth=MF_DEPTH(uv);F3 scatter=F3(0,0,0);
 // Reciprocal view depth is affine on a perspective-projected plane. Prepare
 // derivatives before divergent branches; validate the local plane against
 // four full-resolution neighbours so depth edges keep the original fallback.
 float centreZ=depth*131071.0+1.0,inverseZ=1.0/centreZ;
 F2 gradient=F2(ML_DDX(inverseZ),ML_DDY(inverseZ));float planeSafe=1.0;
 for(int j=0;j<4;++j){F2 offset=j==0?F2(1,0):(j==1?F2(-1,0):(j==2?F2(0,1):F2(0,-1)));
  F2 neighbour=clamp(uv+offset/mlPipeline.yz,F2(.5,.5)/mlPipeline.yz,F2(1,1)-F2(.5,.5)/mlPipeline.yz);
  float neighbourDepth=MF_DEPTH(neighbour),neighbourZ=neighbourDepth*131071.0+1.0;
  float predicted=1.0/max(inverseZ+dot(gradient,(neighbour-uv)*mlPipeline.yz),1e-8);
  planeSafe*=step(abs(neighbourZ-predicted),max(1.0,centreZ*.0001))*step(neighbourDepth,.999998);
 }

 if(depth<.999999){
  F2 size=ceil(mlPipeline.yz*.25);F2 cell=uv*size-F2(.5,.5);F2 base=floor(cell),fraction=cell-base;
  float z=depth*131071.0+1.0,weights=0.0;
  for(int k=0;k<4;++k){F2 corner=F2(float(k%2),float(k/2));F4 sampleFog=MF_LOW((base+corner+F2(.5,.5))/size);
   float sampleZ=sampleFog.a*131071.0+1.0;F2 weight=mix3(F2(1,1)-fraction,fraction,corner);
   float valid=step(abs(sampleZ-z),max(64.0,z*.005))*step(sampleFog.a,.999998);
   F2 lowPixel=clamp(base+corner,F2(0,0),size-F2(1,1));
   F2 fullPixel=floor((lowPixel+F2(.5,.5))/size*mlPipeline.yz+F2(.001,.001))+F2(.5,.5);
   float projectedInverse=inverseZ+dot(gradient,fullPixel-uv*mlPipeline.yz);
   float projectedZ=1.0/max(projectedInverse,1e-8);
   float planeValid=planeSafe*step(1e-8,projectedInverse)*step(abs(sampleZ-projectedZ),max(64.0,projectedZ*.005))*step(sampleFog.a,.999998);
   valid=max(valid,planeValid);
   float amount=weight.x*weight.y*valid;scatter+=sampleFog.rgb*amount;weights+=amount;
  }
  // Never borrow background fog for a thin foreground surface absent from
  // the reduced depth samples. Its original marches remain the exact fallback.
  if(weights>.00001)scatter/=weights;else scatter=mfScatter(uv,depth);
 }
 // Glowing things keep their light: nothing shades a lamp's globe.
 float shade=1.0;
 // The night sky marks itself with this alpha: its box has no corners to shade.
 if(depth<.999999&&mlPipeline.w>.5&&abs(original.a-.985)>.004)shade=mfOcclusion(uv,depth);
 float bright=clamp(max(original.r,max(original.g,original.b))-1.0,0.0,1.0);
 shade=shade+(1.0-shade)*bright;
 F4 combined=F4(original.rgb*shade+scatter,original.a);
)";
 s+=gl?"color=combined;}\n":"return combined;}\n";return s;
}
