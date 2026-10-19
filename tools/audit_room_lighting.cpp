// Port-only light/geometry audit. Uses the renderer's actual BVH and rig
// parser.
#include "../src/marni/ModernLighting.h"
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
using ModernLight::V;
static std::string directory(const std::string &path) {
  auto i = path.find_last_of("/\\");
  return i == std::string::npos ? "" : path.substr(0, i + 1);
}
static bool inferredEmitter(const std::string &name) {
  return name.find("glow") != std::string::npos ||
         name.find("emissive") != std::string::npos || name == "shade" ||
         name.rfind("shade.", 0) == 0;
}
int main(int argc, char **argv) {
  if (argc != 3) {
    std::cerr << "usage: audit_room_lighting OBJ LIGHTS\n";
    return 2;
  }
  std::ifstream input(argv[1]), rig(argv[2]);
  if (!input || !rig)
    return 2;
  std::string text((std::istreambuf_iterator<char>(rig)), {});
  ModernLight::Scene scene;
  if (!scene.parse(text)) {
    std::cerr << scene.error << '\n';
    return 2;
  }
  std::vector<V> points;
  std::vector<ModernLight::Tri> triangles;
  std::string line, material, group;
  std::map<std::string, float> emission;
  V lo(1e30f, 1e30f, 1e30f), hi(-1e30f, -1e30f, -1e30f);
  unsigned faces = 0;
  while (std::getline(input, line)) {
    std::istringstream in(line);
    std::string kind;
    in >> kind;
    if (kind == "mtllib") {
      std::string path;
      in >> path;
      std::ifstream mtl(directory(argv[1]) + path);
      std::string mline, name;
      while (std::getline(mtl, mline)) {
        std::istringstream m(mline);
        std::string k;
        m >> k;
        if (k == "newmtl")
          m >> name;
        else if (k == "re1_surface") {
          float r, metal, bump, e;
          if (m >> r >> metal >> bump >> e)
            emission[name] = e;
        }
      }
    } else if (kind == "v") {
      V p;
      if (in >> p.x >> p.y >> p.z)
        points.push_back(p);
    } else if (kind == "usemtl")
      in >> material;
    else if (kind == "g") {
      std::getline(in, group);
    } else if (kind == "f") {
      std::vector<int> refs;
      std::string token;
      while (in >> token) {
        int i = std::stoi(token.substr(0, token.find('/')));
        i = i < 0 ? (int)points.size() + i : i - 1;
        if (i < 0 || i >= (int)points.size())
          return 2;
        refs.push_back(i);
      }
      bool emitter = emission.count(material) ? emission[material] > 0
                                              : inferredEmitter(material);
      for (size_t j = 1; j + 1 < refs.size(); ++j) {
        V a = points[refs[0]], b = points[refs[j]], c = points[refs[j + 1]];
        ++faces;
        if (group.find("void") == std::string::npos)
          for (V p : {a, b, c}) {
            lo.x = std::min(lo.x, p.x);
            lo.y = std::min(lo.y, p.y);
            lo.z = std::min(lo.z, p.z);
            hi.x = std::max(hi.x, p.x);
            hi.y = std::max(hi.y, p.y);
            hi.z = std::max(hi.z, p.z);
          }
        if (material.find("glass") == std::string::npos &&
            material.find("glow") == std::string::npos && !emitter)
          triangles.push_back({a, b, c});
      }
    }
  }
  if (triangles.empty())
    return 2;
  scene.geometry(std::move(triangles));
  std::cout << "{\"triangles\":" << faces << ",\"bounds\":[[" << lo.x << ','
            << lo.y << ',' << lo.z << "],[" << hi.x << ',' << hi.y << ','
            << hi.z << "]],\"lights\":[";
  for (int l = 0; l < (int)scene.frame.effects[2]; ++l) {
    if (l)
      std::cout << ',';
    V p(scene.frame.pos[l][0], scene.frame.pos[l][1], scene.frame.pos[l][2]);
    int close = 0;
    float nearest = 1000;
    for (int k = 0; k < 96; ++k) {
      float y = 1 - 2 * (k + .5f) / 96;
      float a = k * 2.399963f;
      float r = std::sqrt(std::max(0.f, 1 - y * y));
      V d(r * std::cos(a), y, r * std::sin(a));
      float hit = scene.trace(p, d, 1000);
      nearest = std::min(nearest, hit);
      if (hit < 40)
        ++close;
    }
    bool outside = p.x < lo.x - 500 || p.y < lo.y - 500 || p.z < lo.z - 500 ||
                   p.x > hi.x + 500 || p.y > hi.y + 500 || p.z > hi.z + 500;
    std::cout << "{\"index\":" << l << ",\"at\":[" << p.x << ',' << p.y << ','
              << p.z << "],\"near_hit_fraction\":" << close / 96.f
              << ",\"nearest_opaque\":" << nearest
              << ",\"outside_geometry\":" << (outside ? "true" : "false")
              << '}';
  }
  std::cout << "]}\n";
  return 0;
}
