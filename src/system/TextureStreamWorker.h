// Port-only bounded, cancellable room texture pipeline. No engine/GPU access.
#pragma once
#include "TextureCache.h"
#include <condition_variable>
#include <deque>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>
struct TextureStreamJob {unsigned int material=0;std::string path,directory;};
struct TextureStreamResult {unsigned int generation=0,material=0;PreparedRoomTexture texture;};
class TextureStreamWorker {
    std::mutex mutex;std::condition_variable wake;std::thread workers[2];
    bool stopping=false;unsigned int generation=0,active=0;
    std::deque<TextureStreamJob> pending;
    std::deque<std::unique_ptr<TextureStreamResult>> ready,retired;
    void loop(){
        for(;;){TextureStreamJob job;unsigned int ticket;
            {std::unique_lock<std::mutex> lock(mutex);wake.wait(lock,[&](){return stopping || !pending.empty() || !retired.empty();});
             if(stopping)return;
             if(!retired.empty()){auto discarded=std::move(retired.front());retired.pop_front();lock.unlock();discarded.reset();continue;}
             ticket=generation;job=std::move(pending.front());pending.pop_front();++active;}
            auto result=std::unique_ptr<TextureStreamResult>(new TextureStreamResult);
            result->generation=ticket;result->material=job.material;
            try{result->texture=PrepareRoomTexture(job.path,job.directory,false);}catch(...){/* retain the preview */}
            {std::unique_lock<std::mutex> lock(mutex);
             wake.wait(lock,[&](){return stopping || generation!=ticket || ready.size()<2;});
             --active;if(stopping)return;
             if(generation==ticket)ready.push_back(std::move(result));}
            wake.notify_all();
        }
    }
public:
    TextureStreamWorker(){
        try{for(auto& worker:workers)worker=std::thread([this](){loop();});}
        catch(...){ {std::lock_guard<std::mutex> lock(mutex);stopping=true;}wake.notify_all();for(auto& w:workers)if(w.joinable())w.join();throw;}
    }
    ~TextureStreamWorker(){ {std::lock_guard<std::mutex> lock(mutex);stopping=true;++generation;pending.clear();ready.clear();}wake.notify_all();for(auto& w:workers)w.join();}
    unsigned int begin(std::vector<TextureStreamJob> jobs){std::lock_guard<std::mutex> lock(mutex);++generation;pending.clear();while(!ready.empty()){retired.push_back(std::move(ready.front()));ready.pop_front();}for(auto& job:jobs)pending.push_back(std::move(job));wake.notify_all();return generation;}
    void cancel(){std::lock_guard<std::mutex> lock(mutex);++generation;pending.clear();while(!ready.empty()){retired.push_back(std::move(ready.front()));ready.pop_front();}wake.notify_all();}
    std::unique_ptr<TextureStreamResult> poll(unsigned int ticket){std::lock_guard<std::mutex> lock(mutex);if(ticket!=generation || ready.empty())return {};auto result=std::move(ready.front());ready.pop_front();wake.notify_all();return result;}
    void retire(std::unique_ptr<TextureStreamResult> result){if(!result)return;std::lock_guard<std::mutex> lock(mutex);retired.push_back(std::move(result));wake.notify_all();}
    bool finished(unsigned int ticket){std::lock_guard<std::mutex> lock(mutex);return ticket==generation && pending.empty() && ready.empty() && active==0;}
};
