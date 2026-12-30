// The way over a stair for enemies, on small stairs and on the installed ones.
#include "game/StairRoute.h"
#include <cstdio>
#include <cstdlib>
using namespace StairRoute;
#define CHECK(c) do { if (!(c)) { printf("FAILED %s:%d %s\n",__FILE__,__LINE__,#c); return 1; } } while (0)
static float Rise(const std::vector<Vec3>& path) {
    float most=0;
    for (size_t i=2;i+1<path.size();++i) most=std::fmax(most,std::fabs(path[i].y-path[i-1].y));
    return most;
}
static int Walk(const std::vector<Ramp>& ramps, Vec3 from, Vec3 to) {
    Graph g; g.Build(ramps);
    Vec3 p=from; int steps=0;
    for (;steps<4000 && Plan(p,to)>300;++steps) {
        const auto path=g.Route(ramps,p,to);
        CHECK(!path.empty());
        const Vec3 ahead=Ahead(ramps,path,700);
        const float d=Plan(ahead,p);
        if (d<1) break;
        Vec3 next={p.x+(ahead.x-p.x)*45/d,p.y,p.z+(ahead.z-p.z)*45/d};
        float y;
        const Vec3 step=next;                           // along the edge, as RoomCluster_ResolveMove does
        if (!Floor(ramps,next.x,next.z,p.y,300,&y)) { next.z=p.z; if (!Floor(ramps,next.x,next.z,p.y,300,&y)) { next.x=p.x; next.z=step.z; } }
        CHECK(Floor(ramps,next.x,next.z,p.y,300,&y));   // never off the corridors, never a jump
        CHECK(std::fabs(y-p.y)<120);
        next.y=y; p=next;
    }
    CHECK(Plan(p,to)<=300 && std::fabs(p.y-to.y)<350);
    printf("walked in %d steps\n",steps);
    return 0;
}
int main(int argc,char** argv) {
    // an L: up along x, a landing, up along z; a gallery passes over the foot
    std::vector<Ramp> r={{{0,0,0},{2000,0,0},600},{{2000,0,0},{5000,-2000,0},600},{{5000,-2000,0},{6200,-2000,0},600},
                         {{5600,-2000,0},{5600,-2000,600},600},{{5600,-2000,600},{5600,-4000,3000},600},{{5600,-4000,3000},{5600,-4000,4000},600},{{0,-4000,3500},{5600,-4000,3500},600}};
    Graph g; g.Build(r);
    const auto path=g.Route(r,{500,0,100},{500,-4000,3500});
    CHECK(path.size()>=6 && path.front().x==500 && path.back().z==3500);
    CHECK(Rise(path)<=2000);
    // beside the centre line, the way round the corner does not lead back to it
    const auto beside=g.Route(r,{5700,-2000,400},{5600,-4000,3500});
    CHECK(Ahead(r,beside,700).z>1000);
    // from any spot in the first corridor
    for (float z=-590;z<600;z+=118) if (Walk(r,{100,0,z},{500,-4000,3500})) return 1;
    CHECK(g.Route(r,{500,-2000,-9000},{500,0,0}).size()>2);         // off the corridors: joins the landing's storey
    CHECK(g.Route(r,{500,9000,0},{500,0,0}).empty());               // no such storey
    const std::vector<Ramp> apart={{{0,0,0},{1000,0,0},100},{{0,-3000,0},{1000,-3000,0},100}};
    Graph h; h.Build(apart);
    CHECK(h.Route(apart,{0,0,0},{0,-3000,0}).empty());              // one above the other is not joined
    float y; CHECK(Floor(r,500,0,-100,300,&y) && y==0 && !Floor(r,500,0,-2000,300,&y));
    if (Walk(r,{500,0,100},{500,-4000,3500}) || Walk(r,{500,-4000,3500},{500,0,100})) return 1;
    for (int i=1;i<argc;++i) {   // installed profiles: every portal reachable from every other
        std::vector<Ramp> ramps; std::vector<Vec3> portals; char line[512];
        FILE* f=fopen(argv[i],"r"); CHECK(f);
        while (fgets(line,sizeof(line),f)) {
            Ramp a; Vec3 p; int slot; float radius;
            if (sscanf(line,"ramp %f %f %f %f %f %f %f",&a.a.x,&a.a.y,&a.a.z,&a.b.x,&a.b.y,&a.b.z,&a.width)==7) ramps.push_back(a);
            else if (sscanf(line,"portal %d %f %f %f %f",&slot,&p.x,&p.y,&p.z,&radius)==5) portals.push_back(p);
        }
        fclose(f); printf("%s: %zu ramps, %zu portals\n",argv[i],ramps.size(),portals.size());
        CHECK(!portals.empty());
        // The hall is one model with one portal: both ways between it and each
        // end of the route (the foot of the central flight, the two galleries).
        if (portals.size()==1) {
            int ends=0;
            for (const Ramp& r:ramps) for (const Vec3& e:{r.a,r.b}) {
                bool shared=false;
                for (const Ramp& o:ramps) if (&o!=&r) for (const Vec3& q:{o.a,o.b}) shared=shared || (Plan(q,e)<1 && fabsf(q.y-e.y)<1);
                if (shared || Plan(e,portals[0])<1000 || fabsf(e.y-portals[0].y)<1000) continue;
                ++ends;
                if (Walk(ramps,portals[0],e) || Walk(ramps,e,portals[0])) return 1;
            }
            printf("  %d ends walked\n",ends); CHECK(ends>=2);
        }
        for (const Vec3& a:portals) for (const Vec3& b:portals) if (Plan(a,b)>1)
            for (float dx:{-400.f,0.f,400.f}) for (float dz:{-400.f,0.f,400.f}) {
                Vec3 from={a.x+dx,a.y,a.z+dz};
                if (Floor(ramps,from.x,from.z,a.y,300,&from.y) && Walk(ramps,from,b)) return 1;
            }
    }
    puts("stair_route: ok"); return 0;
}
