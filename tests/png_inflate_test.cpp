// Port-only inflate regression harness; includes the internal bounded decoder.
#include "../src/system/PngImage.cpp"
#include <cassert>
#include <fstream>
#include <iterator>
#include <iostream>
static std::vector<unsigned char> read(const std::string& p){std::ifstream f(p,std::ios::binary);assert(f);return std::vector<unsigned char>((std::istreambuf_iterator<char>(f)),{});}
int main(int argc,char** argv){
    static_assert(sizeof(void*)==4,"inflate regressions use the game's 32-bit ABI");assert(argc>1);
    for(int i=1;i<argc;++i){std::string p=argv[i];auto compressed=read(p),expected=read(p+".raw");std::vector<unsigned char> out;
        if(p.size()>4 && p.substr(p.size()-4)==".png"){
            int w=0,h=0;assert(PngDecodeRGBA(compressed.data(),compressed.size(),&out,&w,&h));assert(w>0 && h>0 && out==expected);
        }else{
            assert(ZlibInflate(compressed.data(),compressed.size(),&out,expected.size()));assert(out==expected);
            if(!expected.empty()){out.clear();assert(!ZlibInflate(compressed.data(),compressed.size(),&out,expected.size()-1));}
            out.clear();assert(!ZlibInflate(compressed.data(),1,&out,expected.size()));
        }
    }
    std::cout<<argc-1<<" bounded inflate/PNG byte-parity cases passed\n";
}
