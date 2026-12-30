// Port-only lighting invariants. Build: g++ -std=c++17
// tests/test_modern_lighting.cpp -o /tmp/test-lighting
#include "../src/marni/ModernLighting.h"
#include <cassert>
#include <iostream>
using namespace ModernLight;
int main() {
  static_assert(sizeof(Frame)==4512,"shared fog pipeline constant-buffer layout");
  Frame pipeline;pipeline.env[0]=1;
  configureFogPipeline(pipeline,true,true,1280,720);assert(pipeline.pipeline[0]==1);
  assert(pipeline.pipeline[1]==1280 && pipeline.pipeline[2]==720);
  configureFogPipeline(pipeline,false,true,1280,720);assert(pipeline.pipeline[0]==0);
  configureFogPipeline(pipeline,true,false,1280,720);assert(pipeline.pipeline[0]==0);
  pipeline.fog[3]=0;configureFogPipeline(pipeline,true,true,1280,720);assert(pipeline.pipeline[0]==1);
  pipeline.fog[3]=.02f;pipeline.env[2]=0;configureFogPipeline(pipeline,true,true,1280,720);assert(pipeline.pipeline[0]==1);
  pipeline.env[2]=.00001f;pipeline.env[0]=0;configureFogPipeline(pipeline,true,true,1280,720);assert(pipeline.pipeline[0]==0);
  Scene s;
  std::string rig =
      "modern_lighting 1\nambient .01 .02 .03\nexposure 2\nfog .00001 .05 .06 "
      ".08 .03\neffects "
      ".1 .004\nlight 0 0 0 2000 1 .8 .6 3 .02 1 40 0\nspot 0 0 0 1 .5\n";
  assert(s.parse(rig));
  {
    // lamp_gain: stronger lamps plus one bounce of the mean lamp; authored
    // camera light scales and ambients follow, and 1 changes nothing.
    const std::string plain = "modern_lighting 1\nambient .01 .02 .03\nexposure 1\n"
        "light 0 0 0 5000 1 .5 0 2 0 0 80 0\nlight 100 0 0 5000 1 .5 0 4 0 0 80 0\n"
        "camera_ambient 1 .1 .1 .1\ncamera_light 1 0 .5\n";
    auto near = [](float a, float b) { return std::fabs(a - b) < 1e-5f; };
    Scene gain;
    assert(gain.parse(plain + "lamp_gain 1\n") && near(gain.frame.ambient[0], .01f) && near(gain.frame.color[1][3], 4));
    assert(gain.parse(plain + "lamp_gain 1.5\n"));
    assert(near(gain.frame.color[0][3], 3) && near(gain.frame.color[1][3], 6));
    assert(near(gain.frame.ambient[0], .01f + .045f) && near(gain.frame.ambient[1], .02f + .0225f) && near(gain.frame.ambient[2], .03f));
    gain.applyCamera(1, 1);
    assert(near(gain.frame.color[0][3], 1.5f) && near(gain.frame.ambient[0], .145f));
    assert(gain.parse(plain + "lamp_gain 8\n") && near(gain.frame.color[1][3], 20) && near(gain.frame.ambient[0], .07f));
    // the lamps of a room joined by a stair keep their own room's gain
    assert(gain.parse(plain + "lamp_gain 1.5\nlamp_gain_from 1 2\n"));
    assert(near(gain.frame.color[0][3], 3) && near(gain.frame.color[1][3], 8) && near(gain.frame.ambient[0], .01f + .055f));
    assert(!gain.parse(plain + "lamp_gain_from 2 2\n"));
    assert(!gain.parse(plain + "lamp_gain .5\n") && !gain.parse(plain + "lamp_gain 9\n"));
  }
  assert(s.valid && s.frame.effects[2] == 1 && s.frame.direction[0][2] == 1);
  Scene cameraRig;
  const std::string cameraText = rig +
      "camera_ambient 0 .001 .002 .003\ncamera_exposure 0 1.4\n"
      "camera_shade 0 1\ncamera_light 0 0 0\n";
  assert(cameraRig.parse(cameraText));
  assert(std::fabs(cameraRig.applyCamera(0, .19f) - 1) < .00001f);
  assert(std::fabs(cameraRig.frame.ambient[0] - .001f) < .00001f &&
         std::fabs(cameraRig.frame.env[1] - 1.4f) < .00001f &&
         cameraRig.frame.color[0][3] == 0);
  assert(std::fabs(cameraRig.applyCamera(4, .7f) - .7f) < .00001f);
  assert(std::fabs(cameraRig.frame.ambient[0] - .01f) < .00001f &&
         cameraRig.frame.env[1] == 2 && cameraRig.frame.color[0][3] == 3);
  assert(std::fabs(cameraRig.applyCamera(0, .19f) - 1) < .00001f &&
         cameraRig.frame.color[0][3] == 0);
  for (const std::string& bad : std::vector<std::string>{
           rig + "camera_light 32 0 0\n", rig + "camera_light 0 1 0\n",
           rig + "camera_light 0 0 -1\n", rig + "camera_shade 0 2\n",
           rig + "camera_ambient .5 .1 .1 .1\n"}) {
    Scene rejected;
    assert(!rejected.parse(bad));
  }
  for (std::string bad : std::vector<std::string>{
           "", "modern_lighting 2\n", rig + "oops 1\n", rig + "exposure nan\n",
           rig + "exposure -1\n", rig + "exposure 1 extra\n",
           rig + "ambient 1 2 3\n",
           rig + "light 0 0 0 -1 1 1 1 1 0 0 10 0\n"}) {
    Scene b;
    assert(!b.parse(bad));
    assert(!b.valid);
  }
  std::string many = "modern_lighting 1\n";
  for (int i = 0; i < MaxLights + 1; ++i)
    many += "light 0 0 0 2000 1 1 1 1 0 0 40 0\n";
  assert(!s.parse(many));
  many = "modern_lighting 1\n";
  for (int i = 0; i < MaxLights; ++i)
    many += "light 0 0 0 2000 1 1 1 1 .125 1 40 0\n";
  assert(s.parse(many) && s.frame.effects[2] == MaxLights);
  s.frame.env[3] = 2.5f;
  const Frame once = animatedFrame(s.frame), again = animatedFrame(s.frame);
  assert(once.color[MaxLights-1][3] == again.color[MaxLights-1][3]);
  assert(once.shape[MaxLights-1][0] == 0 && s.frame.shape[MaxLights-1][0] == .125f);
  assert(s.frame.color[MaxLights-1][3] == 1 &&
         std::fabs(once.color[MaxLights-1][3] - 1) <= .125f);
  assert(s.parse(rig));
  assert(s.trace({0, 0, 0}, {0, 0, 1}, 1000) == 1000);
  s.geometry({{{-500, -500, 500}, {500, -500, 500}, {500, 500, 500}},
              {{-500, -500, 500}, {500, 500, 500}, {-500, 500, 500}}});
  assert(std::fabs(s.trace({0, 0, 0}, {0, 0, 1}, 1000) - 500) < .001f);
  assert(std::fabs(s.trace({0, 0, 1000}, {0, 0, -1}, 1000) - 500) <
         .001f); // two-sided blocker
  assert(s.trace({800, 0, 0}, {0, 0, 1}, 1000) == 1000);
  assert(s.trace({0, 0, 0}, {0, 1, 0}, 1000) == 1000); // parallel ray/box slabs
  const V axes[] = {V(1, 0, 0),  V(-1, 0, 0), V(0, 1, 0),
                    V(0, -1, 0), V(0, 0, 1),  V(0, 0, -1)};
  for (int i = 0; i < 6; ++i)
    assert(Scene::cubeDirection(i, 0, 0).dot(axes[i]) > .999f);
  auto pixels = s.shadowAtlas();
  assert(pixels.size() ==
         (size_t)(6 * ShadowSize) * (MaxLights * ShadowSize) * 4);
  int x = 4 * ShadowSize + ShadowSize / 2, y = ShadowSize / 2;
  size_t off = ((size_t)y * 6 * ShadowSize + x) * 4;
  float hit = ((pixels[off] << 8) + pixels[off + 1]) / 65535.f * 2000;
  assert(std::fabs(hit - 500) < 1);
  Scene unshadowed;
  assert(unshadowed.parse(rig + "static_shadow 0 0\n"));
  assert(animatedFrame(unshadowed.frame).shape[0][3] == -1);
  unshadowed.geometry({{{-500, -500, 500}, {500, -500, 500}, {500, 500, 500}},
                       {{-500, -500, 500}, {500, 500, 500}, {-500, 500, 500}}});
  auto clearAtlas = unshadowed.shadowAtlas();
  assert(clearAtlas[off] == 255 && clearAtlas[off + 1] == 255);
  assert(unshadowed.parse(rig + "static_shadow 0 1\n"));
  assert(unshadowed.frame.shape[0][3] == 0);
  for(const std::string& bad : {"static_shadow 1 0\n", "static_shadow 0 0.5\n",
                                "static_shadow 0 -1\n", "static_shadow 0 2\n"}) {
    Scene rejected;assert(!rejected.parse(rig + bad));
  }
  Scene empty;
  assert(empty.ao({0, 0, 0}, {0, 0, 1}) == 1);
  assert(s.ao({0, 0, 400}, {0, 0, 1}) < .6f);
  assert(s.ao({0, 0, 400}, {0, 0, -1}) > .95f);
  // Median BVH and nearest-hit traversal must agree with a known stack of
  // planes.
  std::vector<Tri> planes;
  for (int i = 0; i < 100; ++i) {
    float z = 100.f + i * 5;
    planes.push_back({{-100, -100, z}, {100, -100, z}, {0, 100, z}});
  }
  s.geometry(planes);
  assert(std::fabs(s.trace({0, 0, 0}, {0, 0, 1}, 1000) - 100) < .001f);
  assert(s.parse(rig));
  assert(s.frame.effects[3] == 0 &&
         s.frame.env[3] == 0); // no actor/time leakage on reload
  std::cout << "Modern lighting: parser, ranges, nearest hits, BVH, six cube "
               "faces, shadow "
               "encoding, AO and reload pass.\n";
}
