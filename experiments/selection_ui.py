from __future__ import annotations

import html
import io
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import ipywidgets as widgets
from IPython import display as _ipython_display
from IPython.display import clear_output
from PIL import Image as PILImage, ImageOps

from comfyui_image_scorer.domain.graph.node_proxy import NodeProxy
from informative_pairs import image_detail_lines

BORDER_WIDTH = 5
display_ui: Any = getattr(_ipython_display, "display")


def thumbnail(
    filename: str,
    path_for: Callable[[str], Path | str | None],
    size: int,
) -> widgets.Image | None:
    path = path_for(filename)
    if path is None:
        return None
    with PILImage.open(path) as handle:
        image = handle.convert("RGB")
    image = ImageOps.contain(image, (size, size), method=PILImage.Resampling.LANCZOS)
    canvas = PILImage.new("RGB", (size, size), (32, 32, 32))
    canvas.paste(image, ((size - image.width) // 2, (size - image.height) // 2))
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG")
    return widgets.Image(
        value=buffer.getvalue(),
        format="png",
        layout=widgets.Layout(
            width=f"{size}px",
            height=f"{size}px",
            border=f"{BORDER_WIDTH}px solid gray",
        ),
    )


def image_caption(node: NodeProxy, column: int, width: int) -> widgets.HTML:
    details = "<br>".join(
        [f"image {column} · {html.escape(node.filename)}", *image_detail_lines(node)]
    )
    return widgets.HTML(
        value=(
            f"<div style='font-size:11px;line-height:1.25;white-space:normal;"
            f"overflow-wrap:anywhere;word-break:break-word;max-width:{width}px'>"
            f"{details}</div>"
        ),
        tooltip=node.filename,
    )


def make_choice_handler(
    index: int,
    side: int,
    choices: dict[int, int],
    panels: dict[
        int, tuple[widgets.Image, widgets.Image, widgets.Button, widgets.Button]
    ],
) -> Callable[[widgets.Button], None]:
    def handler(_: widgets.Button) -> None:
        choices[index] = side
        left_image, right_image, left_button, right_button = panels[index]
        left_layout: Any = getattr(left_image, "layout")
        right_layout: Any = getattr(right_image, "layout")
        left_layout.border = (
            f"{BORDER_WIDTH}px solid green" if side == 0 else f"{BORDER_WIDTH}px solid red"
        )
        right_layout.border = (
            f"{BORDER_WIDTH}px solid green" if side == 1 else f"{BORDER_WIDTH}px solid red"
        )
        left_button.button_style = "success" if side == 0 else ""
        right_button.button_style = "success" if side == 1 else ""

    return handler


def selected_pairs(
    ranked: Sequence[tuple[NodeProxy, NodeProxy, int]],
    choices: dict[int, int],
) -> list[tuple[NodeProxy, NodeProxy]]:
    selected: list[tuple[NodeProxy, NodeProxy]] = []
    for index, (loser, winner, _cascade) in enumerate(ranked):
        side = choices.get(index)
        if side is None:
            continue
        if side == 0:
            selected.append((loser, winner))
        else:
            selected.append((winner, loser))
    return selected


def show_selector(
    ranked: Sequence[tuple[NodeProxy, NodeProxy, int]],
    cascade_ranges: Sequence[tuple[int, int]],
    path_for: Callable[[str], Path | str | None],
    image_size: int,
    ready_pairs: list[tuple[NodeProxy, NodeProxy]],
) -> None:
    choices: dict[int, int] = {}
    panels: dict[
        int, tuple[widgets.Image, widgets.Image, widgets.Button, widgets.Button]
    ] = {}
    rows: list[widgets.Widget] = []

    for index, (loser, winner, _cascade) in enumerate(ranked):
        left = thumbnail(loser.filename, path_for, image_size)
        right = thumbnail(winner.filename, path_for, image_size)
        if left is None or right is None:
            continue
        low, high = cascade_ranges[index]
        info = widgets.HTML(
            value=f"<b>Pair {index + 1}/{len(ranked)}</b> | cascade {low}-{high}"
        )
        left_button = widgets.Button(description="image0 wins")
        right_button = widgets.Button(description="image1 wins")
        panels[index] = (left, right, left_button, right_button)
        left_click: Any = getattr(left_button, "on_click")
        right_click: Any = getattr(right_button, "on_click")
        left_click(make_choice_handler(index, 0, choices, panels))
        right_click(make_choice_handler(index, 1, choices, panels))
        rows.append(
            widgets.VBox(
                [
                    info,
                    widgets.HBox(
                        [
                            widgets.VBox([image_caption(loser, 0, image_size), left]),
                            widgets.VBox([image_caption(winner, 1, image_size), right]),
                        ]
                    ),
                    widgets.HBox([left_button, right_button]),
                ]
            )
        )

    confirm_button = widgets.Button(
        description="Confirm selections", button_style="primary"
    )
    status = widgets.Output()

    def confirm(_: widgets.Button) -> None:
        chosen = selected_pairs(ranked, choices)
        ready_pairs.clear()
        ready_pairs.extend(chosen)
        with status:
            clear_output()
            print(f"Confirmed {len(chosen)} pairs; unselected pairs ignored")

    confirm_click: Any = getattr(confirm_button, "on_click")
    confirm_click(confirm)
    display_ui(
        widgets.HTML(
            value="<b>ready_pairs lives only in this kernel session; restarting the kernel clears it.</b>"
        )
    )
    display_ui(widgets.VBox(rows + [confirm_button, status]))
