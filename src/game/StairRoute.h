// Port addition: the way over a walked stair for whoever is not the player.
// The stair profile's ramps are corridors with a centre line and a half
// width; where one corridor's end lies inside another at the same height the
// two join. Route() finds the shortest way along them between two points.
// docs/STAIR_CLUSTERS.md, "Enemies on the stairs".
#pragma once
#include "ModernGameplayMath.h"
#include <algorithm>
#include <cmath>
#include <functional>
#include <queue>
#include <utility>
#include <vector>
namespace StairRoute {
using ModernGeometry::Vec3;
struct Ramp { Vec3 a, b; float width; };

inline float Plan(Vec3 a, Vec3 b) { return std::sqrt((a.x-b.x)*(a.x-b.x)+(a.z-b.z)*(a.z-b.z)); }

// Where (x,z) falls on a corridor's centre line; false outside the corridor.
inline bool Project(const Ramp& r, float x, float z, float* t, float* y) {
    const float dx=r.b.x-r.a.x, dz=r.b.z-r.a.z, length=std::sqrt(dx*dx+dz*dz);
    if (length<1) return false;
    const float ax=dx/length, az=dz/length, px=x-r.a.x, pz=z-r.a.z;
    *t=px*ax+pz*az;
    if (*t<-1 || *t>length+1 || std::fabs(px*az-pz*ax)>r.width+1) return false;
    *t=std::max(0.0f,std::min(length,*t));
    *y=r.a.y+(r.b.y-r.a.y)*(*t/length);
    return true;
}
// The floor under a body: the corridor nearest its height, within `reach`.
inline bool Floor(const std::vector<Ramp>& ramps, float x, float z, float oldY, float reach, float* y) {
    bool found=false; float best=reach;
    for (const Ramp& r:ramps) {
        float t,h;
        if (!Project(r,x,z,&t,&h) || std::fabs(h-oldY)>=best) continue;
        best=std::fabs(h-oldY); *y=h; found=true;
    }
    return found;
}

// A corridor is a convex floor: any two points in it are joined by a straight
// walk. The nodes are the corridors' ends; the ends of one corridor that lie
// inside another are where the two meet.
struct Graph {
    static constexpr float kJoin=250.0f;   // height two joining corridors may differ by
    struct Edge { int to; float cost; };
    std::vector<Vec3> nodes;
    std::vector<std::vector<Edge>> edges;
    std::vector<std::vector<int>> inside;   // per ramp: the nodes in it

    void Build(const std::vector<Ramp>& ramps) {
        nodes.clear(); edges.clear(); inside.assign(ramps.size(),{});
        for (const Ramp& r:ramps) { nodes.push_back(r.a); nodes.push_back(r.b); }
        edges.resize(nodes.size());
        for (size_t i=0;i<ramps.size();++i) for (size_t n=0;n<nodes.size();++n) {
            float t,y;
            if (Project(ramps[i],nodes[n].x,nodes[n].z,&t,&y) && std::fabs(y-nodes[n].y)<=kJoin) inside[i].push_back((int)n);
        }
        std::vector<char> joined(nodes.size()*nodes.size(),0);
        for (const auto& group:inside) for (int a:group) for (int b:group)
            if (a!=b && !joined[a*nodes.size()+b]++) edges[a].push_back({b,ModernGeometry::Length(nodes[a]-nodes[b])});
    }

    // The way from `from` to `to`, both ends included. A point outside every
    // corridor joins at the nearest one of its own storey. Empty when the
    // corridors do not connect the two.
    std::vector<Vec3> Route(const std::vector<Ramp>& ramps, Vec3 from, Vec3 to) const {
        std::vector<Vec3> path;
        if (nodes.empty()) return path;
        std::vector<float> start(nodes.size(),1e9f), finish(nodes.size(),1e9f);
        Attach(ramps,from,start); Attach(ramps,to,finish);
        std::vector<float> cost=start; std::vector<int> previous(nodes.size(),-1);
        std::vector<char> settled(nodes.size(),0);
        typedef std::pair<float,int> Item;
        std::priority_queue<Item,std::vector<Item>,std::greater<Item>> open;
        for (size_t n=0;n<nodes.size();++n) if (cost[n]<1e9f) open.push({cost[n],(int)n});
        // Both in one corridor: straight along it.
        int goal=-1; float best=1e9f; bool direct=false;
        for (const Ramp& r:ramps) {
            float t,u,y,h;
            if (Project(r,from.x,from.z,&t,&y) && std::fabs(y-from.y)<=kJoin &&
                Project(r,to.x,to.z,&u,&h) && std::fabs(h-to.y)<=kJoin) { best=Plan(from,to); direct=true; }
        }
        while (!open.empty()) {
            const Item item=open.top(); open.pop();
            // Once each: a sum the x87 keeps longer than a float can look
            // shorter than the same cost stored, and would come back forever.
            if (settled[item.second]) continue;
            settled[item.second]=1;
            if (item.first>=best) break;
            if (item.first+finish[item.second]<best) { best=item.first+finish[item.second]; goal=item.second; direct=false; }
            for (const Edge& e:edges[item.second]) if (!settled[e.to] && item.first+e.cost<cost[e.to]) {
                cost[e.to]=item.first+e.cost; previous[e.to]=item.second; open.push({cost[e.to],e.to});
            }
        }
        if (direct) return {from,to};
        if (goal<0) return path;
        path.push_back(to);
        for (int n=goal;n>=0;n=previous[n]) path.push_back(nodes[n]);
        path.push_back(from);
        std::reverse(path.begin(),path.end());
        return path;
    }
private:
    void Attach(const std::vector<Ramp>& ramps, Vec3 p, std::vector<float>& cost) const {
        bool within=false;
        for (size_t i=0;i<ramps.size();++i) {
            float t,y;
            if (!Project(ramps[i],p.x,p.z,&t,&y) || std::fabs(y-p.y)>kJoin) continue;
            within=true;
            for (int n:inside[i]) cost[n]=std::min(cost[n],Plan(nodes[n],p));
        }
        if (within) return;
        for (size_t n=0;n<nodes.size();++n)
            if (std::fabs(nodes[n].y-p.y)<=kJoin) cost[n]=Plan(nodes[n],p)*1.3f;   // off the corridors costs more
    }
};

// A straight walk that stays on the corridors, a step at a time.
inline bool Clear(const std::vector<Ramp>& ramps, Vec3 a, Vec3 b) {
    const int steps=(int)(Plan(a,b)/25)+1;
    float y=a.y;
    for (int i=1;i<=steps;++i) {
        const Vec3 p=a+(b-a)*((float)i/steps);
        if (!Floor(ramps,p.x,p.z,y,200,&y)) return false;
    }
    return std::fabs(y-b.y)<Graph::kJoin;
}

// Where to walk to now: the last point of the way within `distance` of its
// start that a straight walk reaches. Not past three times that along it,
// where the next flight comes back beside this one.
inline Vec3 Ahead(const std::vector<Ramp>& ramps, const std::vector<Vec3>& path, float distance) {
    std::vector<Vec3> seen; float walked=0;
    for (size_t i=1;i<path.size() && walked<distance*3;++i) {
        const float length=Plan(path[i-1],path[i]);
        const int steps=(int)(length/100)+1;
        for (int k=1;k<=steps && walked+length*k/steps<=distance*3;++k) {
            const Vec3 p=path[i-1]+(path[i]-path[i-1])*((float)k/steps);
            if (Plan(p,path.front())<=distance) seen.push_back(p);
        }
        walked+=length;
    }
    for (size_t i=seen.size();i-->0;) if (Clear(ramps,path.front(),seen[i])) return seen[i];
    return seen.empty()?path.back():seen.front();
}
}
