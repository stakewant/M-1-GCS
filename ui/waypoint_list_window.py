"""Waypoint List Window.

Cockpit UI 테마에 맞춘 Waypoint 편집 창.

역할:
- Editing Mission의 waypoint 목록 표시
- waypoint 선택
- lat / lon / alt 수정
- waypoint 삭제
- waypoint 순서 변경
- waypoint 추가
- 지도 클릭으로 waypoint 위치 재지정
- Editing Mission 저장 / 불러오기
- 지도에 다시 표시

주의:
- Mission 데이터 처리는 parent 또는 MissionController가 담당한다.
- 이 창은 UI와 사용자 입력 검증을 담당한다.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from ui import cockpit_theme as theme


class WaypointListWindow(tk.Toplevel):
    """Waypoint List / Editor 팝업."""

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent

        self.title("Waypoint Editor")
        self.geometry("860x720")
        self.minsize(780, 620)
        self.configure(bg=theme.BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide)

        self.selected_index = None

        # ------------------------------------------------------------
        # Vars
        # ------------------------------------------------------------
        self.header_state_var = tk.StringVar(value="MISSION: -")
        self.header_wp_var = tk.StringVar(value="WP: 0")

        self.name_var = tk.StringVar(value="-")
        self.source_var = tk.StringVar(value="-")
        self.altitude_var = tk.StringVar(value="-")
        self.return_var = tk.StringVar(value="-")
        self.distance_var = tk.StringVar(value="-")

        self.index_var = tk.StringVar(value="-")
        self.lat_var = tk.StringVar(value="")
        self.lon_var = tk.StringVar(value="")
        self.alt_var = tk.StringVar(value="")
        self.role_var = tk.StringVar(value="-")

        self.status_var = tk.StringVar(value="Select a waypoint.")

        self._build_ui()
        self.withdraw()

    # ============================================================
    # Window Control
    # ============================================================
    def hide(self) -> None:
        self.withdraw()

    def show(self) -> None:
        self.deiconify()
        self.lift()
        self.refresh()

    def toggle(self) -> None:
        if self.winfo_viewable():
            self.hide()
        else:
            self.show()

    # ============================================================
    # App / Mission Resolver
    # ============================================================
    def _get_mission_controller(self):
        return getattr(self.parent, "mission_controller", None)

    def _get_editing_mission(self):
        mc = self._get_mission_controller()

        if mc and hasattr(mc, "editing_mission"):
            return mc.editing_mission

        return getattr(self.parent, "editing_mission", None)

    # ============================================================
    # UI Build
    # ============================================================
    def _build_ui(self) -> None:
        self._build_header()
        self._build_main_area()
        self._build_bottom_bar()

    def _build_header(self) -> None:
        header = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=62,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        title_box = tk.Frame(header, bg=theme.BG_DARK)
        title_box.pack(side="left", fill="y", padx=14)

        tk.Label(
            title_box,
            text="WAYPOINT EDITOR",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 20, "bold"),
            anchor="w",
        ).pack(anchor="w", pady=(8, 0))

        tk.Label(
            title_box,
            text="Editing Mission / START / WP / END",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9),
            anchor="w",
        ).pack(anchor="w")

        badge_box = tk.Frame(header, bg=theme.BG_DARK)
        badge_box.pack(side="right", padx=12)

        tk.Label(
            badge_box,
            textvariable=self.header_state_var,
            bg=theme.ACCENT_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
            padx=10,
            pady=4,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        ).pack(side="top", fill="x", pady=(8, 3))

        tk.Label(
            badge_box,
            textvariable=self.header_wp_var,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MAIN,
            font=("Consolas", 10, "bold"),
            padx=10,
            pady=4,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        ).pack(side="top", fill="x", pady=(0, 8))

    def _build_main_area(self) -> None:
        body = tk.Frame(self, bg=theme.BG_MAIN)
        body.pack(fill="both", expand=True, padx=10, pady=10)

        left = tk.Frame(
            body,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))

        right = tk.Frame(
            body,
            bg=theme.BG_PANEL,
            width=270,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        self._build_table_area(left)
        self._build_editor_area(right)

    def _build_table_area(self, parent) -> None:
        top = tk.Frame(parent, bg=theme.BG_PANEL)
        top.pack(fill="x", padx=10, pady=(10, 6))

        tk.Label(
            top,
            text="WAYPOINT LIST",
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=("Consolas", 13, "bold"),
            anchor="w",
        ).pack(side="left")

        self._small_button(
            top,
            "REFRESH",
            self.refresh,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            width=10,
        ).pack(side="right")

        summary = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        summary.pack(fill="x", padx=10, pady=(0, 8))

        self._summary_row(summary, "NAME", self.name_var)
        self._summary_row(summary, "SOURCE", self.source_var)
        self._summary_row(summary, "ALTITUDE", self.altitude_var)
        self._summary_row(summary, "RETURN", self.return_var)
        self._summary_row(summary, "DISTANCE", self.distance_var)

        table_frame = tk.Frame(parent, bg=theme.BG_PANEL)
        table_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self._configure_tree_style()

        columns = ("index", "role", "lat", "lon", "alt")
        self.tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
            height=18,
        )

        self.tree.heading("index", text="Index")
        self.tree.heading("role", text="Role")
        self.tree.heading("lat", text="Latitude")
        self.tree.heading("lon", text="Longitude")
        self.tree.heading("alt", text="Altitude")

        self.tree.column("index", width=70, anchor="center")
        self.tree.column("role", width=80, anchor="center")
        self.tree.column("lat", width=160, anchor="center")
        self.tree.column("lon", width=160, anchor="center")
        self.tree.column("alt", width=90, anchor="center")

        yscroll = ttk.Scrollbar(
            table_frame,
            orient="vertical",
            command=self.tree.yview,
        )
        self.tree.configure(yscrollcommand=yscroll.set)

        self.tree.pack(side="left", fill="both", expand=True)
        yscroll.pack(side="right", fill="y")

        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>", self._on_tree_double_click)

    def _build_editor_area(self, parent) -> None:
        tk.Label(
            parent,
            text="WAYPOINT DETAIL",
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=("Consolas", 13, "bold"),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(10, 6))

        detail = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        detail.pack(fill="x", padx=10, pady=(0, 10))

        self._detail_label(detail, "INDEX", self.index_var)
        self._detail_label(detail, "ROLE", self.role_var)

        self._entry_row(detail, "LAT", self.lat_var)
        self._entry_row(detail, "LON", self.lon_var)
        self._entry_row(detail, "ALT", self.alt_var)

        self._small_button(
            detail,
            "APPLY UPDATE",
            self.apply_update,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
        ).pack(fill="x", padx=10, pady=(8, 4))

        self._small_button(
            detail,
            "RELOCATE ON MAP",
            self.start_relocate,
            bg=theme.PURPLE,
            fg="white",
        ).pack(fill="x", padx=10, pady=(4, 10))

        actions = self._section(parent, "WAYPOINT ACTIONS")

        self._button_row(
            actions,
            [
                ("ADD AFTER", self.add_after, theme.INFO, "white"),
                ("DELETE", self.delete_selected, theme.ERROR, "white"),
            ],
        )

        self._button_row(
            actions,
            [
                ("MOVE UP", lambda: self.move_selected(-1), theme.BG_DARK, theme.ACCENT),
                ("MOVE DOWN", lambda: self.move_selected(1), theme.BG_DARK, theme.ACCENT),
            ],
        )

        mission_tools = self._section(parent, "MISSION TOOLS")

        self._small_button(
            mission_tools,
            "SHOW ON MAP",
            self.show_on_map,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
        ).pack(fill="x", padx=10, pady=4)

        self._small_button(
            mission_tools,
            "SAVE JSON",
            self.save_json,
            bg=theme.INFO,
            fg="white",
        ).pack(fill="x", padx=10, pady=4)

        self._small_button(
            mission_tools,
            "LOAD JSON",
            self.load_json,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
        ).pack(fill="x", padx=10, pady=4)

        self._small_button(
            mission_tools,
            "MISSION CONTROL",
            self.open_mission_control,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
        ).pack(fill="x", padx=10, pady=(4, 10))

        status_box = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        status_box.pack(fill="x", padx=10, pady=(0, 10))

        tk.Label(
            status_box,
            text="STATUS",
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
            anchor="w",
        ).pack(fill="x", padx=8, pady=(8, 2))

        tk.Label(
            status_box,
            textvariable=self.status_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_SMALL,
            wraplength=230,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=8, pady=(0, 8))

    def _build_bottom_bar(self) -> None:
        bottom = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=48,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        bottom.pack(side="bottom", fill="x")
        bottom.pack_propagate(False)

        self._small_button(
            bottom,
            "REFRESH",
            self.refresh,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            width=12,
        ).pack(side="left", padx=12, pady=8)

        self._small_button(
            bottom,
            "SHOW ON MAP",
            self.show_on_map,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
            width=14,
        ).pack(side="left", padx=4, pady=8)

        self._small_button(
            bottom,
            "CLOSE",
            self.hide,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            width=12,
        ).pack(side="right", padx=12, pady=8)

    # ============================================================
    # Widget Helpers
    # ============================================================
    def _configure_tree_style(self) -> None:
        style = ttk.Style()

        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(
            "Treeview",
            background=theme.BG_DARK,
            foreground=theme.TEXT_MAIN,
            fieldbackground=theme.BG_DARK,
            rowheight=28,
            bordercolor=theme.BORDER_DIM,
            borderwidth=1,
            font=("Consolas", 9),
        )

        style.configure(
            "Treeview.Heading",
            background=theme.ACCENT_DARK,
            foreground=theme.ACCENT,
            font=("Consolas", 9, "bold"),
            relief="solid",
        )

        style.map(
            "Treeview",
            background=[("selected", theme.ACCENT_DIM)],
            foreground=[("selected", theme.TEXT_MAIN)],
        )

    def _summary_row(self, parent, key: str, var: tk.StringVar) -> None:
        row = tk.Frame(parent, bg=theme.BG_CARD)
        row.pack(side="left", fill="x", expand=True, padx=5, pady=8)

        tk.Label(
            row,
            text=key,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8, "bold"),
            anchor="center",
        ).pack(fill="x")

        tk.Label(
            row,
            textvariable=var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MAIN,
            font=("Consolas", 8),
            anchor="center",
        ).pack(fill="x")

    def _section(self, parent, title: str) -> tk.Frame:
        section = tk.Frame(
            parent,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        section.pack(fill="x", padx=10, pady=(0, 10))

        tk.Label(
            section,
            text=title,
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(8, 4))

        tk.Frame(
            section,
            bg=theme.BORDER_DIM,
            height=1,
        ).pack(fill="x", padx=10, pady=(0, 6))

        return section

    def _detail_label(self, parent, key: str, var: tk.StringVar) -> None:
        row = tk.Frame(parent, bg=theme.BG_CARD)
        row.pack(fill="x", padx=10, pady=2)

        tk.Label(
            row,
            text=key,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9, "bold"),
            width=8,
            anchor="w",
        ).pack(side="left")

        tk.Label(
            row,
            textvariable=var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MAIN,
            font=("Consolas", 9),
            anchor="e",
        ).pack(side="right", fill="x", expand=True)

    def _entry_row(self, parent, key: str, var: tk.StringVar) -> None:
        row = tk.Frame(parent, bg=theme.BG_CARD)
        row.pack(fill="x", padx=10, pady=4)

        tk.Label(
            row,
            text=key,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9, "bold"),
            width=8,
            anchor="w",
        ).pack(side="left")

        entry = tk.Entry(
            row,
            textvariable=var,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            justify="right",
            font=("Consolas", 9),
        )
        entry.pack(side="right", fill="x", expand=True)

    def _small_button(
        self,
        parent,
        text: str,
        command,
        bg: str,
        fg: str,
        width: int | None = None,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            width=width,
            bg=bg,
            fg=fg,
            activebackground=theme.ACCENT,
            activeforeground=theme.BG_MAIN,
            disabledforeground=theme.TEXT_DIM,
            font=theme.FONT_BUTTON_SMALL,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightcolor=theme.BORDER_NEON,
            highlightthickness=1,
            cursor="hand2",
            padx=4,
            pady=4,
        )

    def _button_row(self, parent, buttons: list[tuple[str, object, str, str]]) -> None:
        row = tk.Frame(parent, bg=theme.BG_PANEL)
        row.pack(fill="x", padx=10, pady=4)

        for idx, (text, command, bg, fg) in enumerate(buttons):
            self._small_button(
                row,
                text=text,
                command=command,
                bg=bg,
                fg=fg,
            ).pack(
                side="left",
                fill="x",
                expand=True,
                padx=(0 if idx == 0 else 4, 0 if idx == len(buttons) - 1 else 4),
            )

    # ============================================================
    # Refresh
    # ============================================================
    def refresh(self) -> None:
        mission = self._get_editing_mission()

        self._clear_tree()

        if not mission:
            self.header_state_var.set("MISSION: NONE")
            self.header_wp_var.set("WP: 0")

            self.name_var.set("-")
            self.source_var.set("-")
            self.altitude_var.set("-")
            self.return_var.set("-")
            self.distance_var.set("-")

            self._clear_detail()
            self.status_var.set("Editing Mission이 없습니다. Draw Path 또는 Load JSON을 먼저 실행하세요.")
            return

        waypoints = mission.get("waypoints", []) or []
        name = mission.get("name", "-")
        source = mission.get("source", "-")
        altitude = mission.get("altitude_m", "-")
        return_mode = mission.get("return_mode", "-")
        meta = mission.get("meta", {}) or {}
        distance = meta.get("distance_m")

        self.header_state_var.set("MISSION: EDITING")
        self.header_wp_var.set(f"WP: {len(waypoints)}")

        self.name_var.set(str(name))
        self.source_var.set(str(source))
        self.altitude_var.set(f"{altitude} m")
        self.return_var.set(str(return_mode))

        if distance is None:
            self.distance_var.set("-")
        else:
            try:
                self.distance_var.set(f"{float(distance):.1f} m")
            except Exception:
                self.distance_var.set(str(distance))

        for wp in waypoints:
            index = wp.get("index", "")
            role = wp.get("role", "WP")
            lat = wp.get("lat", "")
            lon = wp.get("lon", "")
            alt = wp.get("alt", altitude)

            try:
                lat_text = f"{float(lat):.7f}"
            except Exception:
                lat_text = str(lat)

            try:
                lon_text = f"{float(lon):.7f}"
            except Exception:
                lon_text = str(lon)

            try:
                alt_text = f"{float(alt):.1f}"
            except Exception:
                alt_text = str(alt)

            item_id = str(index)

            self.tree.insert(
                "",
                "end",
                iid=item_id,
                values=(index, role, lat_text, lon_text, alt_text),
            )

        if self.selected_index is not None:
            self._reselect_current()

        self.status_var.set("Waypoint list refreshed.")

    def _clear_tree(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

    def _clear_detail(self) -> None:
        self.selected_index = None
        self.index_var.set("-")
        self.role_var.set("-")
        self.lat_var.set("")
        self.lon_var.set("")
        self.alt_var.set("")

    def _reselect_current(self) -> None:
        iid = str(self.selected_index)

        if iid in self.tree.get_children():
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)
            self._load_detail_from_tree(iid)
        else:
            self._clear_detail()

    # ============================================================
    # Selection
    # ============================================================
    def _on_tree_select(self, _event=None) -> None:
        selection = self.tree.selection()

        if not selection:
            return

        iid = selection[0]
        self._load_detail_from_tree(iid)

    def _on_tree_double_click(self, _event=None) -> None:
        self.show_selected_on_map()

    def _load_detail_from_tree(self, iid: str) -> None:
        values = self.tree.item(iid, "values")

        if not values:
            return

        index, role, lat, lon, alt = values

        try:
            self.selected_index = int(index)
        except Exception:
            self.selected_index = None

        self.index_var.set(str(index))
        self.role_var.set(str(role))
        self.lat_var.set(str(lat))
        self.lon_var.set(str(lon))
        self.alt_var.set(str(alt))

        mc = self._get_mission_controller()

        if mc and self.selected_index is not None:
            try:
                mc.selected_editing_wp_index = self.selected_index
            except Exception:
                pass

        self.status_var.set(f"Selected WP{index}")

        if hasattr(self.parent, "show_editing_mission"):
            try:
                self.parent.show_editing_mission()
            except Exception:
                pass

    # ============================================================
    # Actions
    # ============================================================
    def apply_update(self) -> None:
        if self.selected_index is None:
            messagebox.showinfo("Waypoint", "수정할 waypoint를 먼저 선택하세요.")
            return

        try:
            lat = float(self.lat_var.get())
            lon = float(self.lon_var.get())
            alt = float(self.alt_var.get())

            if not (-90 <= lat <= 90):
                raise ValueError("Latitude 범위는 -90 ~ 90 입니다.")

            if not (-180 <= lon <= 180):
                raise ValueError("Longitude 범위는 -180 ~ 180 입니다.")

            if alt <= 0:
                raise ValueError("Altitude는 0보다 커야 합니다.")

            if hasattr(self.parent, "update_editing_waypoint"):
                self.parent.update_editing_waypoint(
                    self.selected_index,
                    lat=lat,
                    lon=lon,
                    alt=alt,
                )
            else:
                raise AttributeError("parent.update_editing_waypoint 메서드가 없습니다.")

            self.status_var.set(f"WP{self.selected_index} updated.")
            self.refresh()
            self.show_on_map()

        except Exception as exc:
            messagebox.showerror("Waypoint Update Error", str(exc))

    def delete_selected(self) -> None:
        if self.selected_index is None:
            messagebox.showinfo("Waypoint", "삭제할 waypoint를 먼저 선택하세요.")
            return

        confirm = messagebox.askyesno(
            "Delete Waypoint",
            f"WP{self.selected_index}를 삭제하시겠습니까?",
        )

        if not confirm:
            return

        try:
            if hasattr(self.parent, "delete_editing_waypoint"):
                self.parent.delete_editing_waypoint(self.selected_index)
            else:
                raise AttributeError("parent.delete_editing_waypoint 메서드가 없습니다.")

            self.status_var.set(f"WP{self.selected_index} deleted.")
            self.selected_index = None
            self.refresh()
            self.show_on_map()

        except Exception as exc:
            messagebox.showerror("Waypoint Delete Error", str(exc))

    def add_after(self) -> None:
        mission = self._get_editing_mission()

        if not mission:
            messagebox.showinfo("Waypoint", "Editing Mission이 없습니다.")
            return

        if self.selected_index is None:
            messagebox.showinfo("Waypoint", "기준 waypoint를 먼저 선택하세요.")
            return

        try:
            lat = float(self.lat_var.get())
            lon = float(self.lon_var.get())
            alt = float(self.alt_var.get())

            if hasattr(self.parent, "add_editing_waypoint_after"):
                self.parent.add_editing_waypoint_after(
                    self.selected_index,
                    lat=lat,
                    lon=lon,
                    alt=alt,
                )
            else:
                raise AttributeError("parent.add_editing_waypoint_after 메서드가 없습니다.")

            self.status_var.set(f"New waypoint added after WP{self.selected_index}.")
            self.refresh()
            self.show_on_map()

        except Exception as exc:
            messagebox.showerror("Waypoint Add Error", str(exc))

    def move_selected(self, direction: int) -> None:
        if self.selected_index is None:
            messagebox.showinfo("Waypoint", "이동할 waypoint를 먼저 선택하세요.")
            return

        try:
            if hasattr(self.parent, "move_editing_waypoint"):
                self.parent.move_editing_waypoint(self.selected_index, direction)
            else:
                raise AttributeError("parent.move_editing_waypoint 메서드가 없습니다.")

            self.status_var.set("Waypoint order changed.")
            self.refresh()
            self.show_on_map()

        except Exception as exc:
            messagebox.showerror("Waypoint Move Error", str(exc))

    def start_relocate(self) -> None:
        if self.selected_index is None:
            messagebox.showinfo("Waypoint", "위치를 변경할 waypoint를 먼저 선택하세요.")
            return

        if not hasattr(self.parent, "start_relocate_waypoint_on_map"):
            messagebox.showerror(
                "Relocate Error",
                "parent.start_relocate_waypoint_on_map 메서드가 없습니다.",
            )
            return

        self.parent.start_relocate_waypoint_on_map(self.selected_index)
        self.status_var.set(f"WP{self.selected_index}: 지도에서 새 위치를 클릭하세요.")
        self.hide()

    def show_selected_on_map(self) -> None:
        mission = self._get_editing_mission()

        if not mission or self.selected_index is None:
            return

        for wp in mission.get("waypoints", []):
            if int(wp.get("index", -1)) == int(self.selected_index):
                try:
                    self.parent.map_widget.set_position(float(wp["lat"]), float(wp["lon"]))
                    self.status_var.set(f"Map centered on WP{self.selected_index}.")
                except Exception:
                    pass
                break

        self.show_on_map()

    def show_on_map(self) -> None:
        if hasattr(self.parent, "show_editing_mission"):
            try:
                self.parent.show_editing_mission()
                self.status_var.set("Editing Mission displayed on map.")
            except Exception as exc:
                messagebox.showerror("Show Mission Error", str(exc))

    def save_json(self) -> None:
        if not hasattr(self.parent, "save_editing_mission"):
            messagebox.showerror("Save Error", "parent.save_editing_mission 메서드가 없습니다.")
            return

        try:
            self.parent.save_editing_mission()
            self.status_var.set("Mission saved.")
            self.refresh()
        except Exception as exc:
            messagebox.showerror("Save Error", str(exc))

    def load_json(self) -> None:
        if not hasattr(self.parent, "load_editing_mission"):
            messagebox.showerror("Load Error", "parent.load_editing_mission 메서드가 없습니다.")
            return

        file_path = filedialog.askopenfilename(
            title="Load Mission JSON",
            filetypes=[
                ("Mission JSON", "*.json"),
                ("All Files", "*.*"),
            ],
        )

        if not file_path:
            return

        try:
            self.parent.load_editing_mission(file_path)
            self.status_var.set("Mission loaded.")
            self.refresh()
            self.show_on_map()
        except Exception as exc:
            messagebox.showerror("Load Error", str(exc))

    def open_mission_control(self) -> None:
        if hasattr(self.parent, "open_mission_manager_window"):
            self.parent.open_mission_manager_window()

    # ============================================================
    # Compatibility
    # ============================================================
    def update_table(self) -> None:
        """기존 코드 호환용."""
        self.refresh()