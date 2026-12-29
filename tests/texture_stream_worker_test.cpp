// 32-bit cancellation/supersession and bounded worker lifetime regression.
#include "../src/system/TextureStreamWorker.h"
#include <cassert>
#include <chrono>
#include <iostream>
int main(int argc,char** argv){
    static_assert(sizeof(void*)==4,"test runtime ABI");assert(argc==3);
    const std::string source=argv[1],cache=argv[2];
    std::vector<TextureStreamJob> jobs;for(unsigned int i=0;i<100;++i)jobs.push_back({i,source,cache});
    auto before=std::chrono::steady_clock::now();
    {
        TextureStreamWorker worker;auto ticket=worker.begin(jobs);
        // Cancel without waiting for source I/O, inflate or publication space.
        worker.cancel();ticket=worker.begin({TextureStreamJob{900,source,cache}});
        std::unique_ptr<TextureStreamResult> result;
        for(int i=0;i<1000 && !result;++i){result=worker.poll(ticket);std::this_thread::sleep_for(std::chrono::milliseconds(2));}
        assert(result && result->generation==ticket && result->material==900 && !result->texture.rgba.empty());
        for(int i=0;i<1000 && !worker.finished(ticket);++i)std::this_thread::sleep_for(std::chrono::milliseconds(2));
        assert(worker.finished(ticket) && !worker.poll(ticket));
        worker.begin(jobs);std::this_thread::sleep_for(std::chrono::milliseconds(10));
        // Destruction also wakes producers waiting on a full result queue.
    }
    assert(std::chrono::duration<double>(std::chrono::steady_clock::now()-before).count()<15);
    std::cout<<"32-bit texture job supersession, bounded publication and shutdown pass\n";
}
