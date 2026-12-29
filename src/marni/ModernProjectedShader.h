// Port-only lighting for small/legacy TMD packets. Reconstructs room space
// from the existing linear-depth ramp; face normals use screen derivatives.
#pragma once
#include "ModernLightingShader.h"
inline std::string ModernProjectedPS(bool gl, bool uniformBlock=false){std::string s=(gl?std::string("#version 330 core\n"):std::string())+ModernLightingShader(gl,uniformBlock);
s+=gl?R"(
uniform sampler2D uTex;in vec2 vUV;in vec4 vCol;in float vDepth;out vec4 oCol;
void main(){vec2 screen=vec2(gl_FragCoord.x,mlCamera[0].w-gl_FragCoord.y);float depth=vDepth;vec4 texel=texture(uTex,vUV);vec4 tint=vCol;
)":R"(
Texture2D image:register(t0);SamplerState imageSampler:register(s0);
// Keep UV and linear depth in one varying: Wine's runtime compiler and the
// native DXBC compiler otherwise pack the scalar depth into different slots.
struct In{float4 pos:SV_Position;float3 texDepth:TEXCOORD0;float4 col:COLOR0;};
struct Out{float4 color:SV_Target;float depth:SV_Depth;};
Out main(In i){float2 screen=i.pos.xy;float depth=i.texDepth.z;float4 texel=image.Sample(imageSampler,i.texDepth.xy);float4 tint=i.col;
)";
s+=R"(
 float z=depth*131071.0+1.0;F2 xy=(screen-mlScreen.zw)*z/mlScreen.xy;
 F3 world=mlCamera[0].xyz+mlCamera[1].xyz*xy.x+mlCamera[2].xyz*xy.y+mlCamera[3].xyz*z;
)";
s+=gl?"vec3 n=normalize(cross(dFdx(world),dFdy(world)));\n":"float3 n=normalize(cross(ddx(world),ddy(world)));\n";
s+=R"(
 if(dot(n,mlCamera[0].xyz-world)<0.0)n=-n;
 F3 rgb=mlShade(texel.rgb*tint.rgb,world,n,1.0,0.0,mlCamera[0].xyz,1.0);
)";
s+=gl?"oCol=vec4(rgb,texel.a*tint.a);gl_FragDepth=depth;}\n":"Out o;o.color=float4(rgb,texel.a*tint.a);o.depth=depth;return o;}\n";return s;}
