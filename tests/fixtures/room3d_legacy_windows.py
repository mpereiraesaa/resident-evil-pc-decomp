"""Frozen pre-opt-in window methods from main39e8c9e.
Only these two methods are frozen: current shell, objects, palette, art helpers
and all other authoring code stay shared. Used to verify that inactive opt-in
branches retain geometry/material/paint-input bytes across all room readings.
"""
from room3d_reading import SIDES, _SwapXZ, arch_ring, math, wall_rect

def legacy_openings(self):
    """(side, line, a, b, bottom, top) of every door: the holes the walls
    go round (computed once, on each door's own level)."""
    if getattr(self, "_door_openings", None) is None:
        self._door_openings = []
        for d in self.reading.get("door", []):
            self._level = d.get("level", 0)
            side, (a, b) = d["wall"], d["span"]
            line = d.get("line", self._wall_line(side, (a + b) / 2))
            self._door_openings.append((side, line, a, b, d.get("bottom", self._level_floor()), d.get("top", -3300)))
        for w in self.reading.get("window", []):
            # A recessed window is an opening too: the wall goes round it.
            if w.get("kind") != "rect" or not w.get("recess"):
                continue
            self._level = w.get("level", 0)
            side, along, half = w["wall"], w["at"], w.get("half", 1200)
            line = w.get("line", self._wall_line(side, along))
            self._door_openings.append((side, line, along - half, along + half, w["sill"],
                                        w["sill"] - w.get("height", 2400)))
        self._level = 0
    return self._door_openings

def legacy_windows(self):
    mesh = self.mesh
    for w in self.items("window"):
        side, kind = w["wall"], w.get("kind", "arch")
        along = w["at"]
        line = w.get("line", self._wall_line(side, along))
        d = SIDES[side]
        stone = self.use(w.get("frame", "stone"))
        if kind == "fanlight":
            glass = self.use(w.get("glass", "fanlight"))
            r, sill = w["radius"], w["sill"]
            z = line + d[2] * 60
            n = 16
            if self.reading.get("static_paint") and w.get("art"):
                # The half disc, tracery and all, one picture from the art.
                origin = (along + r, sill, z) if d[2] > 0 else (along - r, sill, z)
                eu = (-1, 0, 0) if d[2] > 0 else (1, 0, 0)
                glass = self._art_leaf(origin, eu, (0, -1, 0), 2 * r, r, dict(w, mirror=False), "fanlight")
            arc = [(along + r * math.cos(t * math.pi / n), sill - r * math.sin(t * math.pi / n), z) for t in range(n + 1)]
            mesh.poly(list(reversed(arc)) if d[2] > 0 else arc, glass)
            mesh.box((along - r - 380, sill, min(line, z)), (along + r + 380, sill + 300, max(line, z) + 200), stone)
            arch_ring(mesh, along, sill, r, r + 380, line, z + d[2] * 40, stone)
        elif kind == "fan":  # 10B-style round arched window drawn in one texture
            glass = self.use("window_fan")
            r, sill = w["radius"], w["sill"]
            if side in ("north", "south"):
                z = line + d[2] * 40
                origin = (along - r - 150, sill, z) if d[2] < 0 else (along + r + 150, sill, z)
                eu = (1, 0, 0) if d[2] < 0 else (-1, 0, 0)
                mesh.rect(origin, eu, (0, -1, 0), 2 * r + 300, r + 150, glass)
                mesh.box((along - r - 150, sill, min(line, z) - 50), (along + r + 150, sill + 90, max(line, z)), self.use("wood"))
        elif kind == "rect" and w.get("recess"):
            # Set into the wall's thickness: the wall is cut round the
            # opening (_openings), reveals line it, and the sash (frame,
            # mullions, transom, glass) stands at the back; a sill board
            # projects into the room under it.
            glass = self.use(w.get("glass", "glass"))
            frame = self.use(w.get("frame", "wood"))
            reveal = self.use(w.get("reveal", w.get("frame", "wood")))
            half, sill, height = w.get("half", 1200), w["sill"], w.get("height", 2400)
            top, depth, t = sill - height, w["recess"], 30
            self._wall_box(side, line, -half - t, -half, top - t, sill + t, -depth, 0, reveal, along=along)
            self._wall_box(side, line, half, half + t, top - t, sill + t, -depth, 0, reveal, along=along)
            self._wall_box(side, line, -half, half, top - t, top, -depth, 0, reveal, along=along)
            self._wall_box(side, line, -half, half, sill, sill + t, -depth, 0, reveal, along=along)
            self._wall_box(side, line, -half - 90, half + 90, sill, sill + 70, -depth + t, 150, frame, along=along)
            back = -depth + 60
            if self.reading.get("static_paint") and w.get("art"):
                # The glass and what shows through it, one picture from the art.
                glass = self._wall_art(side, line + (d[0] + d[2]) * (back - 20), along - half, along + half,
                                       sill, top, w, w.get("glass", "glass"))
            wall_rect(mesh, side, line + (d[0] + d[2]) * (back - 20), along - half, along + half, sill, top, glass)
            bar = w.get("bar", 90)
            for u0, u1 in ((-half, -half + bar), (half - bar, half)):
                self._wall_box(side, line, u0, u1, top, sill, back, back + 80, frame, along=along)
            self._wall_box(side, line, -half, half, top, top + bar, back, back + 80, frame, along=along)
            self._wall_box(side, line, -half, half, sill - bar, sill, back, back + 80, frame, along=along)
            panes = w.get("panes", 3)
            for k in range(1, panes):
                u = -half + 2 * half * k / panes
                self._wall_box(side, line, u - 30, u + 30, top, sill, back, back + 60, frame, along=along)
            if w.get("transom"):
                self._wall_box(side, line, -half, half, w["transom"] - 30, w["transom"] + 30, back, back + 60, frame, along=along)
        elif kind == "rect":  # square-headed window with mullions and a deep frame
            glass = self.use(w.get("glass", "glass"))
            frame = self.use(w.get("frame", "wood"))
            half, sill, height = w.get("half", 1200), w["sill"], w.get("height", 2400)
            top = sill - height
            wall_rect(mesh, side, line + (d[0] + d[2]) * 30, along - half, along + half, sill, top, glass)
            bar = w.get("bar", 110)
            deep = w.get("frame_depth", 160)          # how far the casing stands into the room
            self._wall_box(side, line, -half - bar, half + bar, top - bar, top, 0, deep, frame, along=along)
            self._wall_box(side, line, -half - bar - 60, half + bar + 60, sill, sill + 140, 0, deep + 100, frame, along=along)
            for u in (-half - bar, half):
                self._wall_box(side, line, u, u + bar, top, sill, 0, deep, frame, along=along)
            panes = w.get("panes", 3)
            for k in range(1, panes):
                u = -half + 2 * half * k / panes
                self._wall_box(side, line, u - 40, u + 40, top, sill, 0, 90, frame, along=along)
            if w.get("transom"):
                self._wall_box(side, line, -half, half, w["transom"] - 40, w["transom"] + 40, 0, 90, frame, along=along)
        else:  # tall arched window (glass: any material, e.g. "night" for a dark arch)
            glass = self.use(w.get("glass", "glass"))
            half, sill, height = w.get("half", 1200), w["sill"], w.get("height", 4200)
            top = sill - height
            z = line + d[2] * 50 if side in ("north", "south") else None
            if side in ("north", "south"):
                origin = (along + half, sill, z) if d[2] < 0 else (along - half, sill, z)
                eu = (-1, 0, 0) if d[2] < 0 else (1, 0, 0)
                if self.reading.get("static_paint") and w.get("art"):
                    # Static paint: the whole window, one picture from the art.
                    glass = self._art_leaf(origin, eu, (0, -1, 0), 2 * half, height, w, "glass")
                mesh.rect(origin, eu, (0, -1, 0), 2 * half, height - half, glass)
                n = 10
                arch = [(along + half * math.cos(math.pi * t / n), top + half - half * math.sin(math.pi * t / n), z) for t in range(n + 1)]
                mesh.poly(list(reversed(arch)) if d[2] < 0 else arch, glass)
                for xa in (along - half - 160, along + half):
                    mesh.box((xa, top + half, min(line, z) - 90), (xa + 160, sill, max(line, z)), stone)
                arch_ring(mesh, along, top + half, half, half + 160, line, z + d[2] * 90, stone, segments=n, closed=True)
                mesh.box((along - half - 260, sill, min(line, z) - 170), (along + half + 260, sill + 180, max(line, z)), stone)
            elif w.get("arched"):
                # The north/south head on a west/east wall: built with x and z
                # swapped (poly_away and box keep their facing).
                x = line + d[0] * 50
                origin = (x, sill, along - half) if d[0] > 0 else (x, sill, along + half)
                eu = (0, 0, 1) if d[0] > 0 else (0, 0, -1)
                if self.reading.get("static_paint") and w.get("art"):
                    glass = self._art_leaf(origin, eu, (0, -1, 0), 2 * half, height, w, "glass")
                if w.get("pointed"):
                    self._pointed_side_window(w, side, line, along, half, sill, height, x, d, glass, stone)
                    continue
                mesh.rect(origin, eu, (0, -1, 0), 2 * half, height - half, glass)
                n = 10
                arch = [(x, top + half - half * math.sin(math.pi * t / n), along + half * math.cos(math.pi * t / n))
                        for t in range(n + 1)]
                mesh.poly_away(arch, glass, (x - d[0] * 50, top + half - half / 2, along))
                swapped = _SwapXZ(mesh)
                for za in (along - half - 160, along + half):
                    swapped.box((za, top + half, min(line, x) - 90), (za + 160, sill, max(line, x) + 90), stone)
                arch_ring(swapped, along, top + half, half, half + 160, line, x + d[0] * 90, stone, segments=n, closed=True)
                swapped.box((along - half - 260, sill, min(line, x) - 170), (along + half + 260, sill + 180, max(line, x) + 170),
                            stone)
            else:
                x = line + d[0] * 40
                origin = (x, sill, along - half) if d[0] > 0 else (x, sill, along + half)
                eu = (0, 0, 1) if d[0] > 0 else (0, 0, -1)
                mesh.rect(origin, eu, (0, -1, 0), 2 * half, height, glass)
                for za in (along - half - 120, along + half):
                    mesh.box((min(line, x) - 100, top - 120, za), (max(line, x) + 100, sill, za + 120), stone)
