// Port-only diagnostic; no original binary counterpart and no runtime hook.
// Build: g++ -m32 -std=c++17 -O2 -pthread tools/check_static_area_visibility.cpp -o check_visibility
// Usage: check_visibility mesh.obj rig.lights receivers.bin existing_output_dir
// receivers.bin: little-endian uint32(count,grid_begin,grid_count), then count
// float32(px,py,pz,nx,ny,nz). Produces64-sample surface visibility/Lambertian
// references and256-sample grid references; not a full-BRDF or game benchmark.
#define main original_bake_main
#include "bake_room_lighting.cpp"
#undef main
#include <thread>
#include <atomic>
#include <cstring>
struct Receiver{V p,n;};static_assert(sizeof(Receiver)==24,"32-bit receiver ABI");
struct Result{std::vector<float> visibility,radiance;};
static Result evaluate(const Scene& scene,const std::vector<Receiver>& receivers,size_t begin,size_t count,int samples,int workers){
 int lights=(int)scene.frame.effects[2];Result result;result.visibility.resize(count*lights,1);result.radiance.resize(count*3);std::vector<V> offsets;
 for(int i=0;i<samples;++i){float z=1-2*(i+.5f)/samples,t=i*2.39996323f,s=std::sqrt(std::max(0.f,1-z*z));offsets.push_back(V(s*std::cos(t),s*std::sin(t),z));}
 std::atomic<size_t> next(0);auto work=[&](){for(;;){size_t block=next.fetch_add(16);if(block>=count)return;
  for(size_t j=block;j<std::min(block+16,count);++j){auto receiver=receivers[begin+j];V rgb(scene.frame.ambient[0],scene.frame.ambient[1],scene.frame.ambient[2]);
   for(int l=0;l<lights;++l){const auto& f=scene.frame;V centre(f.pos[l][0],f.pos[l][1],f.pos[l][2]);float radius=f.shape[l][2],range=f.pos[l][3];V delta=centre-receiver.p;
    if(delta.length()>=range+radius || delta.dot(receiver.n)+radius<=0)continue;
    float visible=0,diffuse=0;V origin=receiver.p+receiver.n*31;
    for(V offset:offsets){V source=centre+offset*radius,ray=source-origin;float length=ray.length();bool clear=scene.trace(origin,ray.unit(),std::max(length-40.f,0.f))>=length-40.f;if(clear)visible+=1.f;
     V light=source-receiver.p;float distance=light.length();if(clear && distance<range){float fall=std::max(1-distance/range,0.f),cone=1;
      if(f.direction[l][3]>-.999f){float cosine=V(f.direction[l][0],f.direction[l][1],f.direction[l][2]).dot(light.unit()*-1.f);float low=f.direction[l][3],high=std::min(low+.15f,1.f);float t=std::max(0.f,std::min((cosine-low)/std::max(high-low,1e-6f),1.f));cone=t*t*(3-2*t);}
      diffuse+=std::max(receiver.n.dot(light.unit()),0.f)*fall*fall*cone;}
    }result.visibility[j*lights+l]=visible/samples;V color(f.color[l][0],f.color[l][1],f.color[l][2]);rgb=rgb+color*(diffuse*f.color[l][3]/samples);
   }for(int c=0;c<3;++c)result.radiance[j*3+c]=rgb.at(c);
  }
 }};std::vector<std::thread> threads;threads.reserve(workers);
 try{for(int i=0;i<workers;++i)threads.emplace_back(work);}
 catch(...){fprintf(stderr,"Worker creation failed; completing queued work on caller\n");work();}
 for(auto& t:threads)t.join();return result;
}
static void save(const std::string& file,const std::vector<float>& values){std::ofstream out(file+".tmp",std::ios::binary);out.write((char*)values.data(),values.size()*sizeof(float));out.close();if(!out)throw std::runtime_error("write failed");if(std::rename((file+".tmp").c_str(),file.c_str()))throw std::runtime_error("rename failed");}
static int run(int argc,char**argv){static_assert(sizeof(void*)==4,"32-bit diagnostic");if(argc!=5)return 2;
 BakeInput input=load(argv[1],argv[2],"");Scene scene;scene.frame=input.frame;std::vector<Tri> triangles;for(const auto& t:input.triangles)if(t.caster)triangles.push_back({t.p[0],t.p[1],t.p[2]});input.triangles.clear();input.triangles.shrink_to_fit();scene.geometry(std::move(triangles));
 std::ifstream in(argv[3],std::ios::binary);unsigned n=0,gridBegin=0,gridCount=0;in.read((char*)&n,4);in.read((char*)&gridBegin,4);in.read((char*)&gridCount,4);if(!in||!n||!gridCount||n>200000||gridBegin>n||gridCount!=n-gridBegin)return 3;
 std::vector<Receiver> receivers(n);in.read((char*)receivers.data(),n*sizeof(Receiver));if(!in||in.peek()!=std::char_traits<char>::eof())return 4;
 for(const auto& receiver:receivers)for(int axis=0;axis<3;++axis)
  if(!std::isfinite(receiver.p.at(axis))||std::fabs(receiver.p.at(axis))>1000000||!std::isfinite(receiver.n.at(axis)))return 4;
 for(const auto& receiver:receivers)if(std::fabs(receiver.n.length()-1)>1e-4f)return 4;
 std::string out=argv[4];auto start=std::chrono::steady_clock::now();
 size_t control=std::min<size_t>(64,n);auto one=evaluate(scene,receivers,0,control,64,1),four=evaluate(scene,receivers,0,control,64,4);if(one.visibility!=four.visibility||one.radiance!=four.radiance)return 5;fprintf(stderr,"64receiver1/4worker bitwise parity passed\n");
 auto all=evaluate(scene,receivers,0,n,64,4);save(out+"/visibility64.f32",all.visibility);save(out+"/radiance64.f32",all.radiance);fprintf(stderr,"64samples %u receivers %.3fs\n",n,std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count());
 auto oracle=evaluate(scene,receivers,gridBegin,gridCount,256,4);save(out+"/grid-visibility256.f32",oracle.visibility);save(out+"/grid-radiance256.f32",oracle.radiance);fprintf(stderr,"256samples %u oracle receivers %.3fs\n",gridCount,std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count());
 std::ofstream frame(out+"/frame.bin",std::ios::binary);frame.write((char*)&scene.frame,sizeof(scene.frame));return frame?0:6;
}

int main(int argc,char**argv){try{return run(argc,argv);}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
