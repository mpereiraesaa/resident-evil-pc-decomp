// Port-only HDR highlight bloom and fixed exposure. Applied before HUD/fades.
#pragma once
#include <cstdlib>
#include <string>
inline std::string ModernPostVS(bool gl){return gl?R"(#version 330 core
out vec2 uv;void main(){uv=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));gl_Position=vec4(uv*2.0-1.0,0,1);}
)":R"(
struct Out{float4 pos:SV_Position;float2 uv:TEXCOORD0;};
Out main(uint id:SV_VertexID){Out o;o.uv=float2((id<<1)&2,id&2);o.pos=float4(o.uv.x*2-1,1-o.uv.y*2,0,1);return o;}
)";}
// The shader's eight constants: texel size, exposure, a room's own near glow;
// then how much of the film look to use. RE1_FILMIC=0 gives the plain curve
// without glow or grading, for comparison; values between mix the two.
// RE1_FILMIC_COLOUR is the strength of the colours (1 = as painted) and
// RE1_FILMIC_DEPTH how far the darkest tones sink (0 = not at all).
inline void ModernPostValues(float out[8],int width,int height,float exposure,float glow){
 static const float film=[](){const char* v=std::getenv("RE1_FILMIC");return v?(float)std::atof(v):1.0f;}();
 static const float colour=[](){const char* v=std::getenv("RE1_FILMIC_COLOUR");return v?(float)std::atof(v):1.0f;}();
 static const float depth=[](){const char* v=std::getenv("RE1_FILMIC_DEPTH");return v?(float)std::atof(v):0.015f;}();
 out[0]=1.f/width;out[1]=1.f/height;out[2]=exposure;out[3]=glow;out[4]=film;out[5]=colour;out[6]=depth;out[7]=0;
}
inline std::string ModernPostPS(bool gl){std::string s=gl?R"(#version 330 core
#define F2 vec2
#define F3 vec3
#define MIX mix
#define SAMPLE(uv) texture(scene,uv).rgb
#define LEVEL(uv,level) textureLod(scene,uv,level).rgb
uniform sampler2D scene;uniform vec4 post;uniform vec4 look;in vec2 uv;out vec4 color;
void main(){vec2 pixel=gl_FragCoord.xy;
)":R"(
#define F2 float2
#define F3 float3
#define MIX lerp
#define fract frac
#define SAMPLE(uv) scene.SampleLevel(sceneSampler,uv,0).rgb
#define LEVEL(uv,level) scene.SampleLevel(sceneSampler,uv,level).rgb
Texture2D scene:register(t0);SamplerState sceneSampler:register(s0);
cbuffer Post:register(b0){float4 post;float4 look;};
struct In{float4 pos:SV_Position;float2 uv:TEXCOORD0;};
float4 main(In i):SV_Target{float2 uv=i.uv;float2 pixel=i.pos.xy;
)";
s+=R"(
 F3 base=SAMPLE(uv);F3 bloom=F3(0,0,0);
 for(int k=0;k<12;++k){float a=float(k)*2.399963;float r=k<6?3.0:8.0;
  F2 offset=F2(cos(a),sin(a))*post.xy*r;F3 sampleColor=SAMPLE(uv+offset);
  bloom+=max(sampleColor-F3(1,1,1),F3(0,0,0))/12.0;
 }
 F3 hdr=max((base+bloom*post.w)*post.z,F3(0,0,0));F3 one=F3(1,1,1);F3 mapped=hdr/(one+hdr);
 if(look.x>0.0){
  // Soft halo of the bulbs: the frame's own mip levels, each smoothed by a
  // small tent, wider ones reddened a little as film halation is.
  F3 halo=F3(0,0,0);
  for(int level=2;level<7;++level){float size=exp2(float(level));F3 sum=F3(0,0,0);
   for(int y=-1;y<2;++y)for(int x=-1;x<2;++x){
    float weight=(x==0?0.5:0.25)*(y==0?0.5:0.25);
    sum+=min(LEVEL(uv+F2(float(x),float(y))*post.xy*size,float(level)),F3(12,12,12))*weight;
   }
   float wide=float(level-2)/4.0;
   halo+=max(sum-F3(0.25,0.25,0.25)*(1.0-wide*0.8),F3(0,0,0))*F3(1.0,1.0-0.22*wide,1.0-0.38*wide)*0.2;
  }
  F3 film=max((base+halo*0.20)*post.z,F3(0,0,0));
  // Vignette: about a sixth of a stop in the corners.
  F2 edge=(uv-F2(0.5,0.5))*F2(1.0,0.85);float corner=dot(edge,edge)*2.0;film*=1.0-0.30*corner*corner*2.0;
  // Film curve (Narkowicz's fit of ACES), softened in the toe by the plain
  // curve so that dark rooms stay readable.
  F3 x=film*0.56;F3 aces=(x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14);
  film=MIX(film/(one+film),clamp(aces,0.0,1.0),0.62);
  // The colours as painted, deeper shadows, cool shadows and warm lights.
  float grey=dot(film,F3(0.2126,0.7152,0.0722));film=max(MIX(F3(grey,grey,grey),film,look.y),F3(0,0,0));
  // The darkest tones sink by a fifth at most: unlit rooms stay readable.
  film*=MIX(0.8,1.0,min((1.0+look.z)*grey/max(grey+look.z,0.00001),1.0));
  film*=MIX(F3(0.95,0.99,1.05),F3(1.02,1.0,0.95),clamp(grey*3.0,0.0,1.0));
  mapped=MIX(mapped,film,look.x);
 }
 mapped=pow(clamp(mapped,0.0,1.0),F3(1.0/2.2,1.0/2.2,1.0/2.2));
 // One 8-bit step of still noise hides the bands of dark gradients.
 if(look.x>0.0)mapped+=(fract(52.9829189*fract(dot(pixel,F2(0.06711056,0.00583715))))-0.5)/255.0;
)";
s+=gl?"color=vec4(mapped,1);}\n":"return float4(mapped,1);}\n";return s;}
