// Port-only: PNG decoding stays deterministic with two bounded image workers.
#include "../src/system/PngImage.h"
#include <cassert>
#include <cstdio>
#include <future>
#include <iostream>
#include <vector>
struct Image {std::vector<unsigned char> encoded,rgba;int width=0,height=0;};
int main(int argc,char** argv){
    static_assert(sizeof(void*)==4,"image workers are tested as 32-bit");assert(argc>1);
    std::vector<Image> images;
    for(int i=1;i<argc;++i){
        FILE* f=fopen(argv[i],"rb");assert(f);assert(!fseek(f,0,SEEK_END));long n=ftell(f);assert(n>0);rewind(f);
        Image image;image.encoded.resize(n);assert(fread(image.encoded.data(),1,n,f)==(size_t)n);fclose(f);
        assert(PngDecodeRGBA(image.encoded.data(),image.encoded.size(),&image.rgba,&image.width,&image.height));images.push_back(std::move(image));
    }
    auto decode=[&](){for(int pass=0;pass<4;++pass)for(const auto& image:images){std::vector<unsigned char> out;int w=0,h=0;
        assert(PngDecodeRGBA(image.encoded.data(),image.encoded.size(),&out,&w,&h));assert(w==image.width && h==image.height && out==image.rgba);
    }};
    auto a=std::async(std::launch::async,decode),b=std::async(std::launch::async,decode);a.get();b.get();
    std::cout<<"32-bit concurrent PNG decode parity passed\n";
}
