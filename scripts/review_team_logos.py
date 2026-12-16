#!/usr/bin/env python3
"""Review every team and stored logo in a small Tkinter table."""

from __future__ import annotations

import base64
import json
import subprocess
import tempfile
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox
from urllib.parse import urlparse


DATABASE_QUERY = """
SELECT COALESCE(
    json_agg(
        json_build_object(
            'team_id', team_id,
            'team_name', team_name,
            'logo_mime_type', logo_mime_type,
            'logo_base64',
                CASE WHEN logo_image IS NULL THEN NULL
                     ELSE encode(logo_image, 'base64')
                END,
            'license', logo_license,
            'attribution', logo_attribution,
            'source_url', logo_source_url
        )
        ORDER BY (logo_image IS NULL), team_name
    )::text,
    '[]'
)
FROM football.teams
"""

CONTAINER = "football-db"
DATABASE = "football"
DB_USER = "football"
THUMBNAIL_SIZE = 64
BACKGROUND = "#202124"
FOREGROUND = "#f1f3f4"
WHITE = "#292a2d"
HEADER_BACKGROUND = "#3c4043"
ROW_HEIGHT = 78
HEADER_HEIGHT = 36
COLUMNS = (
    ("Logo", 86),
    ("Team", 270),
    ("License", 150),
    ("Attribution", 220),
    ("Status", 120),
)
TABLE_WIDTH = sum(width for _, width in COLUMNS)


def fetch_teams() -> list[dict]:
    result = subprocess.run(
        [
            "docker",
            "exec",
            CONTAINER,
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            DB_USER,
            "-d",
            DATABASE,
            "-Atc",
            DATABASE_QUERY,
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    rows = json.loads(result.stdout)
    if not isinstance(rows, list):
        raise ValueError("Database returned an invalid team list")
    return rows


class TeamLogoReviewApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Football-O-Metry — Team Logo Review")
        self.root.geometry("1040x760")
        self.root.minsize(760, 500)
        self.root.configure(background=BACKGROUND)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.rows: list[dict] = []
        self.visible_rows: list[dict] = []
        self.image_by_team: dict[str, tk.PhotoImage] = {}
        self.temp_dir = tempfile.TemporaryDirectory(prefix="football-logo-review-")
        self.content_width = TABLE_WIDTH
        self.selected_team_id: str | None = None
        self.source_url: str | None = None
        self.search_var = tk.StringVar()
        self.only_missing_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Connecting to football-db…")
        self.detail_var = tk.StringVar(value="Select a team to view logo details.")

        self.build_widgets()
        self.load_data()

    def build_widgets(self) -> None:
        toolbar = tk.Frame(self.root, background=BACKGROUND, padx=10, pady=10)
        toolbar.pack(fill="x")

        tk.Label(
            toolbar,
            text="Filter teams:",
            background=BACKGROUND,
            foreground=FOREGROUND,
            font=("Helvetica", 12),
        ).pack(side="left")
        search = tk.Entry(
            toolbar,
            textvariable=self.search_var,
            width=30,
            background=WHITE,
            foreground=FOREGROUND,
            insertbackground=FOREGROUND,
            relief="solid",
            borderwidth=1,
        )
        search.pack(side="left", padx=(7, 14))
        self.search_var.trace_add("write", self.render_rows)

        tk.Checkbutton(
            toolbar,
            text="Show only teams missing logos",
            variable=self.only_missing_var,
            command=self.render_rows,
            background=BACKGROUND,
            foreground=FOREGROUND,
            activebackground=BACKGROUND,
            activeforeground=FOREGROUND,
            selectcolor=WHITE,
            font=("Helvetica", 12),
        ).pack(side="left")
        tk.Button(
            toolbar,
            text="Refresh",
            command=self.load_data,
            background="#3c4043",
            foreground=FOREGROUND,
            activebackground="#4b4f53",
            relief="raised",
            padx=12,
        ).pack(side="right")

        table_frame = tk.Frame(self.root, background=WHITE)
        table_frame.pack(fill="both", expand=True, padx=10)
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            table_frame,
            background=WHITE,
            highlightthickness=1,
            highlightbackground="#5f6368",
            borderwidth=0,
        )
        vertical_scroll = tk.Scrollbar(
            table_frame,
            orient="vertical",
            command=self.canvas.yview,
            troughcolor="#3c4043",
        )
        horizontal_scroll = tk.Scrollbar(
            table_frame,
            orient="horizontal",
            command=self.canvas.xview,
            troughcolor="#3c4043",
        )
        self.canvas.configure(
            yscrollcommand=vertical_scroll.set,
            xscrollcommand=horizontal_scroll.set,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vertical_scroll.grid(row=0, column=1, sticky="ns")
        horizontal_scroll.grid(row=1, column=0, sticky="ew")
        self.canvas.bind("<Configure>", self.on_canvas_resize)
        self.canvas.bind("<Button-1>", self.on_table_click)
        self.canvas.bind("<MouseWheel>", self.on_mousewheel)

        footer = tk.Frame(self.root, background=BACKGROUND, padx=10, pady=9)
        footer.pack(fill="x")
        tk.Label(
            footer,
            textvariable=self.status_var,
            background=BACKGROUND,
            foreground=FOREGROUND,
            anchor="w",
            font=("Helvetica", 11),
        ).pack(fill="x")
        details = tk.Frame(footer, background=BACKGROUND)
        details.pack(fill="x", pady=(6, 0))
        tk.Label(
            details,
            textvariable=self.detail_var,
            background=BACKGROUND,
            foreground=FOREGROUND,
            anchor="w",
            justify="left",
            wraplength=800,
            font=("Helvetica", 11),
        ).pack(side="left", fill="x", expand=True)
        self.open_source_button = tk.Button(
            details,
            text="Open source page",
            command=self.open_source,
            state="disabled",
            background="#3c4043",
            foreground=FOREGROUND,
            activebackground="#4b4f53",
            relief="raised",
            padx=10,
        )
        self.open_source_button.pack(side="right", padx=(10, 0))

    def load_data(self) -> None:
        self.status_var.set("Loading team and logo data from PostgreSQL…")
        self.root.update_idletasks()
        try:
            rows = fetch_teams()
        except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError) as error:
            self.status_var.set("Could not load team data.")
            messagebox.showerror(
                "Team logo review",
                "Could not read football.teams. Make sure Docker and "
                f"football-db are running.\n\n{error}",
                parent=self.root,
            )
            return

        self.rows = rows
        self.visible_rows = self.filtered_rows()
        self.image_by_team.clear()
        self.temp_dir.cleanup()
        self.temp_dir = tempfile.TemporaryDirectory(prefix="football-logo-review-")
        self.selected_team_id = None
        self.detail_var.set("Select a team to view logo details.")
        self.source_url = None
        self.draw_table(reset_scroll=True)

    def filtered_rows(self) -> list[dict]:
        query = self.search_var.get().strip().casefold()
        only_missing = self.only_missing_var.get()
        return [
            row
            for row in self.rows
            if (not only_missing or not row.get("logo_base64"))
            and query in row.get("team_name", "").casefold()
        ]

    def render_rows(self, *_: object) -> None:
        self.visible_rows = self.filtered_rows()
        self.selected_team_id = None
        self.detail_var.set("Select a team to view logo details.")
        self.source_url = None
        self.open_source_button.configure(state="disabled")
        self.draw_table(reset_scroll=True)

    def on_canvas_resize(self, event: tk.Event) -> None:
        width = max(TABLE_WIDTH, event.width)
        if width != self.content_width:
            self.content_width = width
            self.draw_table()

    def draw_table(self, reset_scroll: bool = False) -> None:
        if not hasattr(self, "canvas"):
            return
        self.canvas.delete("all")
        self.canvas.create_rectangle(
            0,
            0,
            self.content_width,
            HEADER_HEIGHT,
            fill=HEADER_BACKGROUND,
            outline="#5f6368",
        )
        x = 0
        for heading, width in COLUMNS:
            self.canvas.create_text(
                x + 10,
                HEADER_HEIGHT / 2,
                anchor="w",
                text=heading,
                fill=FOREGROUND,
                font=("Helvetica", 11, "bold"),
            )
            x += width

        for index, row in enumerate(self.visible_rows):
            y = HEADER_HEIGHT + index * ROW_HEIGHT
            team_id = str(row["team_id"])
            selected = team_id == self.selected_team_id
            background = "#3b4b60" if selected else (
                WHITE if index % 2 == 0 else "#303134"
            )
            self.canvas.create_rectangle(
                0,
                y,
                self.content_width,
                y + ROW_HEIGHT,
                fill=background,
                outline="#44464a",
            )

            photo = self.get_thumbnail(team_id, row)
            if photo is not None:
                self.canvas.create_image(
                    COLUMNS[0][1] / 2,
                    y + ROW_HEIGHT / 2,
                    image=photo,
                )
            else:
                label = "Missing" if not row.get("logo_base64") else "No preview"
                self.canvas.create_text(
                    COLUMNS[0][1] / 2,
                    y + ROW_HEIGHT / 2,
                    text=label,
                    fill="#ff9d9d" if label == "Missing" else "#bdc1c6",
                    font=("Helvetica", 10),
                )

            values = (
                row.get("team_name", ""),
                row.get("license") or "—",
                row.get("attribution") or "—",
                "Logo stored" if row.get("logo_base64") else "Missing",
            )
            x = COLUMNS[0][1]
            for (_, width), value in zip(COLUMNS[1:], values):
                self.canvas.create_text(
                    x + 10,
                    y + ROW_HEIGHT / 2,
                    anchor="w",
                    text=value,
                    fill=FOREGROUND,
                    font=("Helvetica", 11),
                )
                x += width

        total_height = HEADER_HEIGHT + len(self.visible_rows) * ROW_HEIGHT
        self.canvas.configure(
            scrollregion=(0, 0, self.content_width, max(total_height, HEADER_HEIGHT))
        )
        if reset_scroll:
            self.canvas.yview_moveto(0)
        missing = sum(not row.get("logo_base64") for row in self.rows)
        self.status_var.set(
            f"Showing {len(self.visible_rows):,} of {len(self.rows):,} teams; "
            f"{missing:,} missing logos."
        )

    def get_thumbnail(self, team_id: str, row: dict) -> tk.PhotoImage | None:
        if not row.get("logo_base64"):
            return None
        if team_id in self.image_by_team:
            return self.image_by_team[team_id]

        mime_type = row.get("logo_mime_type") or "image/png"
        extension = {
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/webp": ".webp",
            "image/svg+xml": ".svg",
        }.get(mime_type)
        if extension is None:
            return None

        source = Path(self.temp_dir.name) / f"{team_id}{extension}"
        thumbnail = Path(self.temp_dir.name) / f"{team_id}.gif"
        source.write_bytes(base64.b64decode(row["logo_base64"]))
        result = subprocess.run(
            [
                "/usr/bin/sips",
                "-s",
                "format",
                "gif",
                "-Z",
                str(THUMBNAIL_SIZE),
                str(source),
                "--out",
                str(thumbnail),
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            return None
        try:
            photo = tk.PhotoImage(file=str(thumbnail))
        except tk.TclError:
            return None
        self.image_by_team[team_id] = photo
        return photo

    def on_table_click(self, event: tk.Event) -> None:
        y = self.canvas.canvasy(event.y)
        if y < HEADER_HEIGHT:
            return
        row_index = int((y - HEADER_HEIGHT) // ROW_HEIGHT)
        if row_index < 0 or row_index >= len(self.visible_rows):
            return
        row = self.visible_rows[row_index]
        self.selected_team_id = str(row["team_id"])
        details = [row["team_name"]]
        if row.get("license"):
            details.append(f"License: {row['license']}")
        if row.get("attribution"):
            details.append(f"Attribution: {row['attribution']}")
        self.detail_var.set("  |  ".join(details))
        self.source_url = row.get("source_url")
        parsed = urlparse(self.source_url or "")
        self.open_source_button.configure(
            state="normal"
            if parsed.scheme == "https" and parsed.netloc == "commons.wikimedia.org"
            else "disabled"
        )
        self.draw_table()

    def on_mousewheel(self, event: tk.Event) -> None:
        direction = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(direction, "units")

    def open_source(self) -> None:
        if self.source_url:
            webbrowser.open_new_tab(self.source_url)

    def close(self) -> None:
        self.temp_dir.cleanup()
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    TeamLogoReviewApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
