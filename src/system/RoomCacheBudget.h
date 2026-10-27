// Port-only disk cache housekeeping. Runs on preparation workers, never the GPU thread.
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <mutex>
#include <set>
#include <string>
#include <vector>

namespace RoomCacheBudget {
enum class Kind { Texture, Lighting };
inline std::uint64_t limit(Kind kind){
    const unsigned int fallback=kind==Kind::Texture?4096:1024;
    const char* value=std::getenv(kind==Kind::Texture?"RE1_TEXTURE_CACHE_MB":"RE1_LIGHTING_CACHE_MB");
    if(!value || !*value)return std::uint64_t(fallback)*1024*1024;
    unsigned int mb=0;
    for(const char* p=value;*p;++p){
        if(*p<'0' || *p>'9' || mb>104857 || (mb==104857 && *p>'6'))
            return std::uint64_t(fallback)*1024*1024;
        mb=mb*10+(*p-'0');
    }
    // Disk totals explicitly use 64 bits; texture allocations remain bounded 32-bit sizes.
    return std::uint64_t(mb)*1024*1024;
}
inline bool ownedName(const std::string& name,Kind kind){
    const char* prefix=kind==Kind::Texture?"rgba-v3-":"room-v1-";
    const size_t fields=kind==Kind::Texture?3:2,begin=std::strlen(prefix);
    if(name.size()!=begin+fields*9-1+4 || name.compare(0,begin,prefix)!=0 ||
       name.compare(name.size()-4,4,".bin")!=0)return false;
    for(size_t field=0;field<fields;++field){
        const size_t offset=begin+field*9;
        for(size_t i=0;i<8;++i){char c=name[offset+i];if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;}
        if(field+1<fields && name[offset+8]!='-')return false;
    }
    return true;
}
inline void touch(const std::string& path) noexcept {
    if(path.empty())return;
    try{std::error_code ec;std::filesystem::last_write_time(path,std::filesystem::file_time_type::clock::now(),ec);}catch(...){}
}
inline std::mutex& mutex(){static std::mutex value;return value;}
inline void trimUnlocked(const std::string& directory,Kind kind,std::uint64_t budget){
    namespace fs=std::filesystem;
    struct Entry {fs::path path;fs::file_time_type time;std::uint64_t bytes;};
    std::vector<Entry> entries;std::uint64_t total=0;std::error_code ec;
    for(fs::directory_iterator it(directory,ec),end;!ec && it!=end;it.increment(ec)){
        const auto& file=*it;
        if(!ownedName(file.path().filename().string(),kind))continue;
        const auto status=file.symlink_status(ec);if(ec || !fs::is_regular_file(status)){ec.clear();continue;}
        const auto bytes=file.file_size(ec);if(ec){ec.clear();continue;}
        const auto time=file.last_write_time(ec);if(ec){ec.clear();continue;}
        entries.push_back({file.path(),time,bytes});total+=bytes;
    }
    std::sort(entries.begin(),entries.end(),[](const Entry& a,const Entry& b){return a.time==b.time?a.path<b.path:a.time<b.time;});
    for(const auto& entry:entries){
        if(total<=budget)break;
        // A concurrent reader can refresh a file while the directory is scanned.
        if(fs::last_write_time(entry.path,ec)!=entry.time || ec){ec.clear();continue;}
        if(fs::remove(entry.path,ec))total-=entry.bytes;
        ec.clear(); // Windows may keep an open file locked: try other old entries.
    }
}
inline void trim(const std::string& directory,Kind kind) noexcept {
    if(directory.empty())return;
    try{std::lock_guard<std::mutex> lock(mutex());trimUnlocked(directory,kind,limit(kind));}catch(...){}
}
inline void initialize(const std::string& directory,Kind kind) noexcept {
    if(directory.empty())return;
    try{
        std::lock_guard<std::mutex> lock(mutex());
        static std::set<std::pair<std::string,Kind>> initialized;
        if(initialized.emplace(directory,kind).second)trimUnlocked(directory,kind,limit(kind));
    }catch(...){}
}
} // namespace RoomCacheBudget
