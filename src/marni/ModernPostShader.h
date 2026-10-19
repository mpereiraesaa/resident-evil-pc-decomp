// Port-only HDR highlight bloom and fixed exposure. Applied before HUD/fades.
#pragma once
#include <string>
inline std::string ModernPostVS(bool gl){return gl?R"(#version 330 core
out vec2 uv;void main(){uv=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));gl_Position=vec4(uv*2.0-1.0,0,1);}
)":R"(
struct Out{float4 pos:SV_Position;float2 uv:TEXCOORD0;};
Out main(uint id:SV_VertexID){Out o;o.uv=float2((id<<1)&2,id&2);o.pos=float4(o.uv.x*2-1,1-o.uv.y*2,0,1);return o;}
)";}
inline std::string ModernPostPS(bool gl){std::string s=gl?R"(#version 330 core
#define F2 vec2
#define F3 vec3
#define SAMPLE(uv) texture(scene,uv).rgb
uniform sampler2D scene;uniform vec4 post;in vec2 uv;out vec4 color;
void main(){
)":R"(
#define F2 float2
#define F3 float3
#define SAMPLE(uv) scene.Sample(sceneSampler,uv).rgb
Texture2D scene:register(t0);SamplerState sceneSampler:register(s0);
cbuffer Post:register(b0){float4 post;};
struct In{float4 pos:SV_Position;float2 uv:TEXCOORD0;};
float4 main(In i):SV_Target{float2 uv=i.uv;
)";
s+=R"(
 F3 base=SAMPLE(uv);F3 bloom=F3(0,0,0);
 // Two rings of bright-pass taps: bounded local bloom, not a screen wash.
 for(int k=0;k<12;++k){float a=float(k)*2.399963;float r=k<6?3.0:8.0;
  F2 offset=F2(cos(a),sin(a))*post.xy*r;F3 sampleColor=SAMPLE(uv+offset);
  bloom+=max(sampleColor-F3(1,1,1),F3(0,0,0))/12.0;
 }
 F3 hdr=max((base+bloom*post.w)*post.z,F3(0,0,0));F3 mapped=pow(hdr/(F3(1,1,1)+hdr),F3(1.0/2.2,1.0/2.2,1.0/2.2));
)";
s+=gl?"color=vec4(mapped,1);}\n":"return float4(mapped,1);}\n";return s;}
