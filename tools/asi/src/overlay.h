// Flat shapes drawn over the finished frame (mod_gearhud.cpp draws them in Driver.exe's Present call).
#pragma once
#include <stdint.h>

struct OverlayVertex { float x, y, z, w; uint32_t colour; };
constexpr int kOverlayCorners = 6;                                                      // the most a shape has
constexpr int kOverlayShapeVertices = 3 * (kOverlayCorners - 2) + 6 * kOverlayCorners;  // the most one shape becomes

// A convex shape (corners clockwise on the screen) as triangles, with an edge that fades over one pixel. Returns the vertices written.
int overlay_shape(OverlayVertex* out, const float (*corners)[2], int count, uint32_t colour, uint32_t seams = 0);

// mod_emp: the lock-on brackets, at most kEmpShapes shapes; 0 vertices when nothing locks on.
constexpr int kEmpShapes = 10;
int emp_overlay(OverlayVertex* out, float width, float height);
