// Port-only: actual worker cache budgets, exact file scope and concurrent pruning.
#include "../src/system/RoomCacheBudget.h"
#include <cassert>
#include <fstream>
#include <thread>

int main(int argc,char** argv){
    static_assert(sizeof(void*)==4,"runtime is 32-bit");assert(argc==2);
    namespace fs=std::filesystem;using namespace RoomCacheBudget;
    const fs::path dir(argv[1]);
    auto put=[&](const char* name,int age){auto p=dir/name;std::ofstream f(p,std::ios::binary);std::string bytes(600*1024,'a');f<<bytes;f.close();fs::last_write_time(p,fs::file_time_type::clock::now()-std::chrono::seconds(age));return p;};
    auto old=put("rgba-v3-00000000-00000000-00000001.bin",30);
    auto warm=put("rgba-v3-00000001-00000000-00000001.bin",20);
    auto fresh=put("rgba-v3-00000002-00000000-00000001.bin",10);
    auto other=put("save.bin",40);
    auto wrong=put("rgba-v3-not-a-cache.bin",40);
    assert(limit(Kind::Texture)==1024*1024); // runner sets RE1_TEXTURE_CACHE_MB=1
    assert(limit(Kind::Lighting)==std::uint64_t(1024)*1024*1024);
    touch(old.string()); // Cache reads, rather than creation age, determine retention.
    std::thread a([&]{trim(dir.string(),Kind::Texture);});
    std::thread b([&]{trim(dir.string(),Kind::Texture);});a.join();b.join();
    assert(fs::exists(old) && !fs::exists(warm) && !fs::exists(fresh));
    assert(fs::exists(other) && fs::exists(wrong));
    assert(!ownedName("rgba-v3-00000000-00000000-00000001.bin.tmp",Kind::Texture));
    assert(ownedName("room-v1-00000000-00000000.bin",Kind::Lighting));
    fs::remove(old);fs::remove(other);fs::remove(wrong);
}
