// Port-only: the modern camera's view as it is drawn. The game ticks at 30 Hz
// and each tick is presented twice, first with the actors half-way between two
// ticks (TmdRenderer's pose replay). The room, the effects and the shadows must
// be drawn from the camera half-way there too, or the actors tremble against
// the room whenever the camera moves. A cut is never blended.
#pragma once

// Changes whenever the view jumps (new shot, new room, control returned).
unsigned int ModernCamera_CutId(void);
// The renderer brackets each replay: 0.5 is the midpoint, 1 the tick itself.
void ModernCamera_SetRenderAlpha(float alpha);
// The view to draw at that point. False when a fixed camera is in charge.
bool ModernCamera_RenderView(float from[3], float to[3]);
// Current view space (right, down, forward) to the drawn one: p' = R p + t.
// False when they are the same.
bool ModernCamera_RenderDelta(float R[9], float t[3]);
// The tick has been presented: the next midpoint starts from this view.
void ModernCamera_Presented(void);
