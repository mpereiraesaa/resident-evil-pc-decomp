// Port-only, lossless room texture preparation. No original address.
#pragma once
#include <cstddef>
#include <string>
#include <vector>
struct TextureCacheKey { unsigned int a=0,b=0,bytes=0; };
TextureCacheKey TextureCacheIdentify(const unsigned char* encoded,size_t size);
std::string TextureCachePath(const std::string& directory,TextureCacheKey key);
bool TextureCacheReadPreview(const std::string& directory,TextureCacheKey key,
                             std::vector<unsigned char>& rgba,int& width,int& height,bool& reduced);
bool TextureCacheRead(const std::string& directory,TextureCacheKey key,
                      std::vector<unsigned char>& rgba,int& width,int& height);
bool TextureCacheWrite(const std::string& directory,TextureCacheKey key,
                       const std::vector<unsigned char>& rgba,int width,int height);

// Background jobs own files/buffers only; no engine state or graphics API.
struct TextureMipSlice {int width=0,height=0;size_t offset=0,bytes=0;};
std::vector<TextureMipSlice> TextureCacheMipLayout(int width,int height);
struct PreparedRoomTexture {
    TextureCacheKey key;
    std::vector<unsigned char> rgba;
    std::vector<TextureMipSlice> mips;
    int width=0,height=0;
    bool cached=false,reduced=false;
    double readMs=0,decodeMs=0;
};
PreparedRoomTexture PrepareRoomTexture(const std::string& path,const std::string& directory,bool preview);
