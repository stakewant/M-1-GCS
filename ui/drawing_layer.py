"""지도 위 자유 경로 그리기 레이어.

Draw Mode가 켜졌을 때 tkintermapview 내부 canvas의 기존 마우스 이벤트를
임시로 저장한 뒤 드로잉 이벤트로 교체한다.

Draw Mode OFF가 되면 기존 지도 이벤트를 복구한다.
"""

import tkinter as tk


class DrawingLayer:
    """TkinterMapView 위에 경로 드로잉 기능을 제공하는 클래스."""

    def __init__(self, parent, map_widget, status_callback=None, hud_callback=None):
        self.parent = parent
        self.map_widget = map_widget
        self.status_callback = status_callback
        self.hud_callback = hud_callback

        self.enabled = False

        self.strokes = []
        self.current_stroke = []
        self.canvas_line_ids = []

        self.saved_bindings = {}
        self.draw_events = [
            "<ButtonPress-1>",
            "<B1-Motion>",
            "<ButtonRelease-1>",
        ]

        self.canvas = self._get_canvas()

    def _get_canvas(self):
        if hasattr(self.map_widget, "canvas"):
            return self.map_widget.canvas
        return None

    def set_enabled(self, enabled: bool):
        """Draw Mode ON/OFF."""
        if enabled == self.enabled:
            return

        self.enabled = enabled

        if self.enabled:
            self._enable_draw_events()
            self._set_status("Draw Mode ON: 지도 이동이 잠기고 경로 그리기가 활성화됩니다.")
        else:
            self._disable_draw_events()
            self._set_status("Draw Mode OFF: 지도 이동 가능")

        self._update_hud()

    def toggle(self):
        self.set_enabled(not self.enabled)
        return self.enabled

    def clear(self):
        """모든 드로잉 경로 삭제."""
        if self.canvas is not None:
            for line_id in self.canvas_line_ids:
                try:
                    self.canvas.delete(line_id)
                except Exception:
                    pass

        self.canvas_line_ids.clear()
        self.strokes.clear()
        self.current_stroke.clear()

        self._set_status("그린 경로를 모두 삭제했습니다.")
        self._update_hud()

    def undo(self):
        """마지막 stroke 삭제."""
        if not self.strokes:
            self._set_status("삭제할 경로가 없습니다.")
            return

        self.strokes.pop()
        self._redraw_all()

        self._set_status("마지막 경로를 취소했습니다.")
        self._update_hud()

    def get_strokes(self):
        return self.strokes

    def get_all_points(self):
        points = []
        for stroke in self.strokes:
            points.extend(stroke)
        return points

    def _enable_draw_events(self):
        """기존 지도 이벤트를 저장하고 드로잉 이벤트로 교체."""
        if self.canvas is None:
            self.canvas = self._get_canvas()

        if self.canvas is None:
            self._set_status("지도 canvas를 찾을 수 없습니다.")
            return

        self.saved_bindings.clear()

        for event_name in self.draw_events:
            self.saved_bindings[event_name] = self.canvas.bind(event_name)

        self.canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)

        self.canvas.config(cursor="crosshair")

    def _disable_draw_events(self):
        """Draw Mode OFF 시 기존 지도 이벤트 복구."""
        if self.canvas is None:
            return

        for event_name, binding_script in self.saved_bindings.items():
            self.canvas.bind(event_name, binding_script)

        self.saved_bindings.clear()

        try:
            self.canvas.config(cursor="")
        except Exception:
            pass

    def _on_mouse_down(self, event):
        if not self.enabled:
            return "break"

        self.current_stroke = [(event.x, event.y)]
        return "break"

    def _on_mouse_drag(self, event):
        if not self.enabled:
            return "break"

        if not self.current_stroke:
            self.current_stroke = [(event.x, event.y)]
            return "break"

        prev_x, prev_y = self.current_stroke[-1]
        cur_x, cur_y = event.x, event.y

        dx = cur_x - prev_x
        dy = cur_y - prev_y

        if (dx * dx + dy * dy) < 9:
            return "break"

        self.current_stroke.append((cur_x, cur_y))

        if self.canvas is not None:
            line_id = self.canvas.create_line(
                prev_x,
                prev_y,
                cur_x,
                cur_y,
                width=3,
                fill="#00b894",
                capstyle=tk.ROUND,
                smooth=True,
            )
            self.canvas_line_ids.append(line_id)

        self._update_hud()
        return "break"

    def _on_mouse_up(self, event):
        if not self.enabled:
            return "break"

        if len(self.current_stroke) >= 2:
            self.strokes.append(self.current_stroke[:])
            self._set_status(
                f"경로 저장 완료: stroke {len(self.strokes)}개, "
                f"점 {len(self.get_all_points())}개"
            )

        self.current_stroke = []
        self._update_hud()
        return "break"

    def _redraw_all(self):
        if self.canvas is None:
            return

        for line_id in self.canvas_line_ids:
            try:
                self.canvas.delete(line_id)
            except Exception:
                pass

        self.canvas_line_ids.clear()

        for stroke in self.strokes:
            if len(stroke) < 2:
                continue

            for i in range(1, len(stroke)):
                x1, y1 = stroke[i - 1]
                x2, y2 = stroke[i]

                line_id = self.canvas.create_line(
                    x1,
                    y1,
                    x2,
                    y2,
                    width=3,
                    fill="#00b894",
                    capstyle=tk.ROUND,
                    smooth=True,
                )
                self.canvas_line_ids.append(line_id)

    def _set_status(self, text):
        if self.status_callback:
            self.status_callback(text)

    def _update_hud(self):
        if not self.hud_callback:
            return

        self.hud_callback(
            {
                "draw_mode": self.enabled,
                "stroke_count": len(self.strokes),
                "point_count": len(self.get_all_points()) + len(self.current_stroke),
            }
        )