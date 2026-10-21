// Port-only source scattering, evaluated once after opaque room/model depth.
// Material lighting, extinction, ambient fog and optical coronas stay forward.
#pragma once
#include "ModernLightingShader.h"
inline std::string ModernFogCommon(bool gl) {
 return std::string(R"(
F3 mfWorld(F2 uv,float depth){
 F2 pixel=floor(uv*mlPipeline.yz)+F2(.5,.5);
)")+(gl?" pixel.y=mlPipeline.z-pixel.y;\n":"")+R"(
 float z=depth*131071.0+1.0;F2 xy=(pixel-mlScreen.zw)*z/mlScreen.xy;
 return mlCamera[0].xyz+mlCamera[1].xyz*xy.x+mlCamera[2].xyz*xy.y+mlCamera[3].xyz*z;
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
void main(){float depth=textureLod(fogDepth,uv,0).r;color=vec4(mfScatter(uv,depth),depth);}
)":R"(
Texture2D fogDepth:register(t0);SamplerState fogSampler:register(s0);
struct In{float4 pos:SV_Position;float2 uv:TEXCOORD0;};
float4 main(In i):SV_Target{float depth=fogDepth.SampleLevel(fogSampler,i.uv,0).r;return float4(mfScatter(i.uv,depth),depth);}
)";return s;
}
inline std::string ModernFogCompositePS(bool gl,bool uniformBlock=false){
 std::string s=(gl?"#version 330 core\n":"")+ModernLightingShader(gl,uniformBlock)+ModernFogCommon(gl);
 s+=gl?R"(
uniform sampler2D fogScene,fogDepth,fogImage;in vec2 uv;out vec4 color;
#define MF_SCENE(q) textureLod(fogScene,q,0.0)
#define MF_DEPTH(q) textureLod(fogDepth,q,0.0).r
#define MF_LOW(q) textureLod(fogImage,q,0.0)
void main(){
)":R"(
Texture2D fogScene:register(t0),fogDepth:register(t2),fogImage:register(t3);
SamplerState fogSampler:register(s0);
#define MF_SCENE(q) fogScene.SampleLevel(fogSampler,q,0)
#define MF_DEPTH(q) fogDepth.SampleLevel(fogSampler,q,0).r
#define MF_LOW(q) fogImage.SampleLevel(fogSampler,q,0)
struct In{float4 pos:SV_Position;float2 uv:TEXCOORD0;};
float4 main(In i):SV_Target{float2 uv=i.uv;
)";
 s+=R"(
 F4 original=MF_SCENE(uv);float depth=MF_DEPTH(uv);F3 scatter=F3(0,0,0);
 if(depth<.999999){
  F2 size=ceil(mlPipeline.yz*.25);F2 cell=uv*size-F2(.5,.5);F2 base=floor(cell),fraction=cell-base;
  float z=depth*131071.0+1.0,weights=0.0;
  for(int k=0;k<4;++k){F2 corner=F2(float(k%2),float(k/2));F4 sampleFog=MF_LOW((base+corner+F2(.5,.5))/size);
   float sampleZ=sampleFog.a*131071.0+1.0;F2 weight=mix3(F2(1,1)-fraction,fraction,corner);
   float valid=step(abs(sampleZ-z),max(64.0,z*.005))*step(sampleFog.a,.999998);
   float amount=weight.x*weight.y*valid;scatter+=sampleFog.rgb*amount;weights+=amount;
  }
  // Never borrow background fog for a thin foreground surface absent from
  // the reduced depth samples. Its original marches remain the exact fallback.
  if(weights>.00001)scatter/=weights;else scatter=mfScatter(uv,depth);
 }
 F4 combined=F4(original.rgb+scatter,original.a);
)";
 s+=gl?"color=combined;}\n":"return combined;}\n";return s;
}
