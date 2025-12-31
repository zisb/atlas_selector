"""
UV Atlas Selector - A tool for creating UV coordinate atlases for Arma Reforger plant textures.

This tool allows you to:
- Load texture atlas images
- Create rectangular selections with mouse
- Toggle pixel snapping for precise selection
- Manage selections (select, resize, delete)
- Export UV coordinates in Arma Reforger format
"""

import tkinter as tk
from tkinter import filedialog, ttk
from PIL import Image, ImageTk
from dataclasses import dataclass, field
from typing import Optional, List, Tuple
import os


@dataclass
class Selection:
    """Represents a rectangular selection on the canvas."""
    x1: float  # Left edge in pixels
    y1: float  # Top edge in pixels
    x2: float  # Right edge in pixels
    y2: float  # Bottom edge in pixels
    canvas_id: int = 0  # Canvas rectangle ID
    handle_ids: List[int] = field(default_factory=list)  # Corner handle IDs

    def normalize(self):
        """Ensure x1 < x2 and y1 < y2."""
        if self.x1 > self.x2:
            self.x1, self.x2 = self.x2, self.x1
        if self.y1 > self.y2:
            self.y1, self.y2 = self.y2, self.y1

    def get_uv(self, img_width: int, img_height: int) -> Tuple[float, float, float, float]:
        """
        Convert pixel coordinates to UV coordinates.
        UV origin is bottom-left (0,0), top-right is (1,1).
        Returns: (start_u, end_u, start_v, end_v) = (x, y, z, w)
        """
        self.normalize()
        start_u = self.x1 / img_width
        end_u = self.x2 / img_width
        # Flip Y axis: screen top (y=0) = UV top (v=1), screen bottom = UV bottom (v=0)
        start_v = 1.0 - (self.y2 / img_height)  # Bottom of selection = lower V
        end_v = 1.0 - (self.y1 / img_height)    # Top of selection = higher V
        return (start_u, end_u, start_v, end_v)

    def contains_point(self, x: float, y: float, margin: float = 5) -> bool:
        """Check if point is inside the selection."""
        self.normalize()
        return (self.x1 - margin <= x <= self.x2 + margin and
                self.y1 - margin <= y <= self.y2 + margin)

    def get_corner_at(self, x: float, y: float, threshold: float = 8) -> Optional[str]:
        """Check if point is near a corner. Returns corner name or None."""
        self.normalize()
        corners = {
            'nw': (self.x1, self.y1),
            'ne': (self.x2, self.y1),
            'sw': (self.x1, self.y2),
            'se': (self.x2, self.y2),
        }
        for name, (cx, cy) in corners.items():
            if abs(x - cx) < threshold and abs(y - cy) < threshold:
                return name
        return None


class AtlasSelectorApp:
    """Main application class for the UV Atlas Selector."""

    HANDLE_SIZE = 6
    SELECTION_COLOR = '#00FF00'
    SELECTED_COLOR = '#FFFF00'
    HANDLE_COLOR = '#FFFFFF'

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("UV Atlas Selector")
        self.root.geometry("1000x800")

        # State
        self.image: Optional[Image.Image] = None
        self.photo_image: Optional[ImageTk.PhotoImage] = None
        self.img_width = 0
        self.img_height = 0
        self.selections: List[Selection] = []
        self.selected_index: Optional[int] = None
        self.pixel_snap = tk.BooleanVar(value=True)

        # Drag state
        self.dragging = False
        self.drag_start = (0, 0)
        self.drag_mode: Optional[str] = None  # 'create', 'move', 'resize_XX', 'pan'
        self.resize_corner: Optional[str] = None
        self.current_selection: Optional[Selection] = None

        # Canvas offset for image display
        self.canvas_offset_x = 0
        self.canvas_offset_y = 0

        # Zoom and pan state
        self.zoom_level = 1.0
        self.min_zoom = 0.1
        self.max_zoom = 10.0
        self.pan_start = (0, 0)

        self._setup_ui()
        self._bind_events()

    def _setup_ui(self):
        """Set up the user interface."""
        # Top toolbar
        toolbar = ttk.Frame(self.root, padding=5)
        toolbar.pack(fill=tk.X)

        ttk.Button(toolbar, text="Load Image", command=self._load_image).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Clear All", command=self._clear_selections).pack(side=tk.LEFT, padx=2)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=10, fill=tk.Y)
        ttk.Checkbutton(toolbar, text="Pixel Snap", variable=self.pixel_snap).pack(side=tk.LEFT, padx=2)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=10, fill=tk.Y)
        ttk.Button(toolbar, text="Delete Selected", command=self._delete_selected).pack(side=tk.LEFT, padx=2)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=10, fill=tk.Y)
        ttk.Button(toolbar, text="Reset Zoom", command=self._reset_zoom).pack(side=tk.LEFT, padx=2)
        self.zoom_label = ttk.Label(toolbar, text="100%")
        self.zoom_label.pack(side=tk.LEFT, padx=5)

        # Main content area with paned window
        paned = ttk.PanedWindow(self.root, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Canvas frame
        canvas_frame = ttk.Frame(paned)
        paned.add(canvas_frame, weight=3)

        # Canvas with scrollbars
        self.canvas = tk.Canvas(canvas_frame, bg='#333333', cursor='crosshair')
        v_scroll = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL, command=self.canvas.yview)
        h_scroll = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL, command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Bottom panel
        bottom_frame = ttk.Frame(paned)
        paned.add(bottom_frame, weight=1)

        # Selection list
        list_frame = ttk.LabelFrame(bottom_frame, text="Selections", padding=5)
        list_frame.pack(fill=tk.BOTH, expand=True, side=tk.LEFT, padx=(0, 5))

        self.selection_listbox = tk.Listbox(list_frame, height=5)
        self.selection_listbox.pack(fill=tk.BOTH, expand=True)
        self.selection_listbox.bind('<<ListboxSelect>>', self._on_listbox_select)

        # Output frame
        output_frame = ttk.LabelFrame(bottom_frame, text="UV Coordinates Output", padding=5)
        output_frame.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        # Output text with scrollbar
        text_frame = ttk.Frame(output_frame)
        text_frame.pack(fill=tk.BOTH, expand=True)

        self.output_text = tk.Text(text_frame, height=6, width=40, state=tk.DISABLED)
        output_scroll = ttk.Scrollbar(text_frame, orient=tk.VERTICAL, command=self.output_text.yview)
        self.output_text.configure(yscrollcommand=output_scroll.set)

        output_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.output_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Copy button
        ttk.Button(output_frame, text="Copy to Clipboard", command=self._copy_to_clipboard).pack(pady=(5, 0))

        # Status bar
        self.status_var = tk.StringVar(value="Load an image to begin")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)

    def _bind_events(self):
        """Bind mouse and keyboard events."""
        self.canvas.bind('<ButtonPress-1>', self._on_mouse_down)
        self.canvas.bind('<B1-Motion>', self._on_mouse_drag)
        self.canvas.bind('<ButtonRelease-1>', self._on_mouse_up)
        self.canvas.bind('<Motion>', self._on_mouse_move)
        self.root.bind('<Delete>', lambda e: self._delete_selected())
        self.root.bind('<BackSpace>', lambda e: self._delete_selected())

        # Zoom with Ctrl+scroll
        self.canvas.bind('<Control-MouseWheel>', self._on_zoom)  # Windows
        self.canvas.bind('<Control-Button-4>', self._on_zoom)    # Linux scroll up
        self.canvas.bind('<Control-Button-5>', self._on_zoom)    # Linux scroll down

        # Pan with middle mouse button
        self.canvas.bind('<ButtonPress-2>', self._on_pan_start)
        self.canvas.bind('<B2-Motion>', self._on_pan_drag)
        self.canvas.bind('<ButtonRelease-2>', self._on_pan_end)
        # Also bind Button-3 for systems where middle click is Button-3
        self.canvas.bind('<ButtonPress-3>', self._on_pan_start)
        self.canvas.bind('<B3-Motion>', self._on_pan_drag)
        self.canvas.bind('<ButtonRelease-3>', self._on_pan_end)

    def _load_image(self):
        """Open file dialog and load an image."""
        filetypes = [
            ("Image files", "*.png *.jpg *.jpeg *.tga *.bmp *.gif"),
            ("PNG files", "*.png"),
            ("TGA files", "*.tga"),
            ("All files", "*.*")
        ]
        filepath = filedialog.askopenfilename(filetypes=filetypes)
        if not filepath:
            return

        try:
            self.image = Image.open(filepath)
            # Convert to RGBA for consistent handling
            if self.image.mode != 'RGBA':
                self.image = self.image.convert('RGBA')

            self.img_width, self.img_height = self.image.size

            # Reset zoom level
            self.zoom_level = 1.0

            # Clear previous content
            self.canvas.delete('all')
            self.selections.clear()
            self.selected_index = None

            # Create the photo image at current zoom
            self._update_photo_image()

            # Calculate centering offset and display
            self._update_canvas_view()

            filename = os.path.basename(filepath)
            self.status_var.set(f"Loaded: {filename} ({self.img_width}x{self.img_height})")
            self._update_output()

        except Exception as e:
            self.status_var.set(f"Error loading image: {e}")

    def _canvas_to_image(self, cx: float, cy: float) -> Tuple[float, float]:
        """Convert canvas coordinates to image coordinates (accounting for zoom)."""
        ix = (cx - self.canvas_offset_x) / self.zoom_level
        iy = (cy - self.canvas_offset_y) / self.zoom_level
        return ix, iy

    def _image_to_canvas(self, ix: float, iy: float) -> Tuple[float, float]:
        """Convert image coordinates to canvas coordinates (accounting for zoom)."""
        cx = ix * self.zoom_level + self.canvas_offset_x
        cy = iy * self.zoom_level + self.canvas_offset_y
        return cx, cy

    def _update_photo_image(self):
        """Update the photo image based on current zoom level."""
        if self.image is None:
            return

        # Calculate scaled size
        new_width = max(1, int(self.img_width * self.zoom_level))
        new_height = max(1, int(self.img_height * self.zoom_level))

        # Resize image using appropriate resampling
        if self.zoom_level >= 1.0:
            # When zooming in, use NEAREST for pixel-perfect display
            resample = Image.NEAREST
        else:
            # When zooming out, use LANCZOS for better quality
            resample = Image.LANCZOS

        scaled_image = self.image.resize((new_width, new_height), resample)
        self.photo_image = ImageTk.PhotoImage(scaled_image)

    def _update_canvas_view(self):
        """Update the canvas display after zoom or image load."""
        if self.image is None:
            return

        # Calculate scaled dimensions
        scaled_width = int(self.img_width * self.zoom_level)
        scaled_height = int(self.img_height * self.zoom_level)

        # Get canvas size
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()

        # Calculate offset to center small images
        self.canvas_offset_x = max(0, (canvas_width - scaled_width) // 2)
        self.canvas_offset_y = max(0, (canvas_height - scaled_height) // 2)

        # Remove old image and redraw
        self.canvas.delete('image')
        self.canvas.create_image(
            self.canvas_offset_x, self.canvas_offset_y,
            anchor=tk.NW, image=self.photo_image, tags='image'
        )

        # Configure scroll region for panning
        scroll_width = max(canvas_width, scaled_width + 2 * self.canvas_offset_x)
        scroll_height = max(canvas_height, scaled_height + 2 * self.canvas_offset_y)
        self.canvas.configure(scrollregion=(0, 0, scroll_width, scroll_height))

        # Redraw selections at new zoom level
        self._redraw_all_selections()

    def _on_zoom(self, event):
        """Handle zoom with Ctrl+scroll wheel."""
        if self.image is None:
            return

        # Get mouse position in canvas coordinates
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)

        # Get image coordinates before zoom
        ix, iy = self._canvas_to_image(cx, cy)

        # Determine zoom direction
        if hasattr(event, 'delta'):
            # Windows
            if event.delta > 0:
                zoom_factor = 1.2
            else:
                zoom_factor = 1 / 1.2
        else:
            # Linux
            if event.num == 4:
                zoom_factor = 1.2
            else:
                zoom_factor = 1 / 1.2

        # Calculate new zoom level
        old_zoom = self.zoom_level
        self.zoom_level = max(self.min_zoom, min(self.max_zoom, self.zoom_level * zoom_factor))

        if self.zoom_level == old_zoom:
            return  # No change

        # Update the photo image
        self._update_photo_image()

        # Get canvas size
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()

        # Calculate new scaled dimensions
        scaled_width = int(self.img_width * self.zoom_level)
        scaled_height = int(self.img_height * self.zoom_level)

        # Adjust offset to keep mouse position stable
        self.canvas_offset_x = int(cx - ix * self.zoom_level)
        self.canvas_offset_y = int(cy - iy * self.zoom_level)

        # Center if image is smaller than canvas
        if scaled_width < canvas_width:
            self.canvas_offset_x = (canvas_width - scaled_width) // 2
        if scaled_height < canvas_height:
            self.canvas_offset_y = (canvas_height - scaled_height) // 2

        # Redraw
        self.canvas.delete('image')
        self.canvas.create_image(
            self.canvas_offset_x, self.canvas_offset_y,
            anchor=tk.NW, image=self.photo_image, tags='image'
        )

        # Update scroll region
        scroll_width = max(canvas_width, scaled_width + abs(self.canvas_offset_x) * 2)
        scroll_height = max(canvas_height, scaled_height + abs(self.canvas_offset_y) * 2)
        self.canvas.configure(scrollregion=(
            min(0, self.canvas_offset_x),
            min(0, self.canvas_offset_y),
            scroll_width,
            scroll_height
        ))

        self._redraw_all_selections()
        self._update_zoom_label()

    def _on_pan_start(self, event):
        """Start panning with middle mouse button."""
        if self.image is None:
            return
        self.pan_start = (event.x, event.y)
        self.canvas.configure(cursor='fleur')

    def _on_pan_drag(self, event):
        """Handle panning drag."""
        if self.image is None:
            return

        dx = event.x - self.pan_start[0]
        dy = event.y - self.pan_start[1]

        self.canvas_offset_x += dx
        self.canvas_offset_y += dy
        self.pan_start = (event.x, event.y)

        # Move the image
        self.canvas.delete('image')
        self.canvas.create_image(
            self.canvas_offset_x, self.canvas_offset_y,
            anchor=tk.NW, image=self.photo_image, tags='image'
        )

        self._redraw_all_selections()

    def _on_pan_end(self, event):
        """End panning."""
        self.canvas.configure(cursor='crosshair')

    def _reset_zoom(self):
        """Reset zoom to 100%."""
        if self.image is None:
            return

        self.zoom_level = 1.0
        self._update_photo_image()
        self._update_canvas_view()
        self._update_zoom_label()

    def _update_zoom_label(self):
        """Update the zoom level display."""
        self.zoom_label.configure(text=f"{self.zoom_level:.0%}")

    def _snap_to_pixel(self, x: float, y: float) -> Tuple[float, float]:
        """Snap coordinates to pixel boundaries if enabled."""
        if self.pixel_snap.get():
            x = round(x)
            y = round(y)
        return x, y

    def _clamp_to_image(self, x: float, y: float) -> Tuple[float, float]:
        """Clamp coordinates to image boundaries."""
        x = max(0, min(x, self.img_width))
        y = max(0, min(y, self.img_height))
        return x, y

    def _on_mouse_down(self, event):
        """Handle mouse button press."""
        if self.image is None:
            return

        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        ix, iy = self._canvas_to_image(cx, cy)

        # Check if clicking on a resize handle of selected selection
        if self.selected_index is not None:
            sel = self.selections[self.selected_index]
            corner = sel.get_corner_at(ix, iy)
            if corner:
                self.dragging = True
                self.drag_mode = f'resize_{corner}'
                self.resize_corner = corner
                self.drag_start = (ix, iy)
                return

        # Check if clicking on an existing selection
        for i, sel in enumerate(self.selections):
            if sel.contains_point(ix, iy):
                self._select_selection(i)
                self.dragging = True
                self.drag_mode = 'move'
                self.drag_start = (ix, iy)
                return

        # Start creating new selection
        ix, iy = self._clamp_to_image(ix, iy)
        ix, iy = self._snap_to_pixel(ix, iy)

        self.dragging = True
        self.drag_mode = 'create'
        self.drag_start = (ix, iy)

        # Create temporary selection
        self.current_selection = Selection(ix, iy, ix, iy)
        self._deselect_all()

    def _on_mouse_drag(self, event):
        """Handle mouse drag."""
        if not self.dragging or self.image is None:
            return

        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        ix, iy = self._canvas_to_image(cx, cy)
        ix, iy = self._clamp_to_image(ix, iy)
        ix, iy = self._snap_to_pixel(ix, iy)

        if self.drag_mode == 'create' and self.current_selection:
            # Update current selection being created
            self.current_selection.x2 = ix
            self.current_selection.y2 = iy
            self._redraw_temp_selection()

        elif self.drag_mode == 'move' and self.selected_index is not None:
            # Move selected selection
            sel = self.selections[self.selected_index]
            dx = ix - self.drag_start[0]
            dy = iy - self.drag_start[1]

            # Calculate new position
            new_x1 = sel.x1 + dx
            new_y1 = sel.y1 + dy
            new_x2 = sel.x2 + dx
            new_y2 = sel.y2 + dy

            # Clamp to image bounds
            if new_x1 < 0:
                new_x2 -= new_x1
                new_x1 = 0
            if new_y1 < 0:
                new_y2 -= new_y1
                new_y1 = 0
            if new_x2 > self.img_width:
                new_x1 -= (new_x2 - self.img_width)
                new_x2 = self.img_width
            if new_y2 > self.img_height:
                new_y1 -= (new_y2 - self.img_height)
                new_y2 = self.img_height

            sel.x1, sel.y1 = self._snap_to_pixel(new_x1, new_y1)
            sel.x2, sel.y2 = self._snap_to_pixel(new_x2, new_y2)

            self.drag_start = (ix, iy)
            self._redraw_all_selections()

        elif self.drag_mode and self.drag_mode.startswith('resize_') and self.selected_index is not None:
            # Resize selected selection
            sel = self.selections[self.selected_index]
            corner = self.resize_corner

            if corner == 'nw':
                sel.x1, sel.y1 = ix, iy
            elif corner == 'ne':
                sel.x2, sel.y1 = ix, iy
            elif corner == 'sw':
                sel.x1, sel.y2 = ix, iy
            elif corner == 'se':
                sel.x2, sel.y2 = ix, iy

            self._redraw_all_selections()

        self._update_status(ix, iy)

    def _on_mouse_up(self, event):
        """Handle mouse button release."""
        if not self.dragging:
            return

        if self.drag_mode == 'create' and self.current_selection:
            self.current_selection.normalize()

            # Only add if selection has meaningful size
            width = abs(self.current_selection.x2 - self.current_selection.x1)
            height = abs(self.current_selection.y2 - self.current_selection.y1)

            if width >= 2 and height >= 2:
                self.selections.append(self.current_selection)
                self._select_selection(len(self.selections) - 1)
            else:
                self.canvas.delete('temp_selection')

            self.current_selection = None

        elif self.drag_mode == 'move' or (self.drag_mode and self.drag_mode.startswith('resize_')):
            if self.selected_index is not None:
                self.selections[self.selected_index].normalize()

        self.dragging = False
        self.drag_mode = None
        self.resize_corner = None
        self._redraw_all_selections()
        self._update_output()

    def _on_mouse_move(self, event):
        """Handle mouse move for cursor changes and status updates."""
        if self.image is None:
            return

        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        ix, iy = self._canvas_to_image(cx, cy)

        # Update cursor based on position
        cursor = 'crosshair'

        if self.selected_index is not None:
            sel = self.selections[self.selected_index]
            corner = sel.get_corner_at(ix, iy)
            if corner:
                cursor_map = {'nw': 'top_left_corner', 'ne': 'top_right_corner',
                             'sw': 'bottom_left_corner', 'se': 'bottom_right_corner'}
                cursor = cursor_map.get(corner, 'crosshair')
            elif sel.contains_point(ix, iy):
                cursor = 'fleur'
        else:
            for sel in self.selections:
                if sel.contains_point(ix, iy):
                    cursor = 'hand2'
                    break

        self.canvas.configure(cursor=cursor)
        self._update_status(ix, iy)

    def _update_status(self, ix: float, iy: float):
        """Update status bar with current position info."""
        if self.image is None:
            return

        # Clamp to valid range for display
        ix = max(0, min(ix, self.img_width))
        iy = max(0, min(iy, self.img_height))

        u = ix / self.img_width if self.img_width > 0 else 0
        v = 1.0 - (iy / self.img_height) if self.img_height > 0 else 0

        self.status_var.set(f"Pixel: ({int(ix)}, {int(iy)})  UV: ({u:.4f}, {v:.4f})  |  Selections: {len(self.selections)}")

    def _redraw_temp_selection(self):
        """Redraw the temporary selection being created."""
        self.canvas.delete('temp_selection')

        if self.current_selection is None:
            return

        sel = self.current_selection
        cx1, cy1 = self._image_to_canvas(sel.x1, sel.y1)
        cx2, cy2 = self._image_to_canvas(sel.x2, sel.y2)

        self.canvas.create_rectangle(
            cx1, cy1, cx2, cy2,
            outline=self.SELECTION_COLOR, width=2,
            tags='temp_selection'
        )

    def _redraw_all_selections(self):
        """Redraw all selections on the canvas."""
        self.canvas.delete('selection')
        self.canvas.delete('handle')
        self.canvas.delete('temp_selection')

        for i, sel in enumerate(self.selections):
            is_selected = (i == self.selected_index)
            color = self.SELECTED_COLOR if is_selected else self.SELECTION_COLOR

            cx1, cy1 = self._image_to_canvas(sel.x1, sel.y1)
            cx2, cy2 = self._image_to_canvas(sel.x2, sel.y2)

            # Draw rectangle
            sel.canvas_id = self.canvas.create_rectangle(
                cx1, cy1, cx2, cy2,
                outline=color, width=2,
                tags='selection'
            )

            # Draw corner handles for selected selection
            if is_selected:
                sel.handle_ids = []
                for corner_x, corner_y in [(cx1, cy1), (cx2, cy1), (cx1, cy2), (cx2, cy2)]:
                    handle_id = self.canvas.create_rectangle(
                        corner_x - self.HANDLE_SIZE, corner_y - self.HANDLE_SIZE,
                        corner_x + self.HANDLE_SIZE, corner_y + self.HANDLE_SIZE,
                        fill=self.HANDLE_COLOR, outline=color,
                        tags='handle'
                    )
                    sel.handle_ids.append(handle_id)

        self._update_listbox()

    def _select_selection(self, index: int):
        """Select a selection by index."""
        self.selected_index = index
        self._redraw_all_selections()

        # Update listbox selection
        self.selection_listbox.selection_clear(0, tk.END)
        if index is not None and 0 <= index < len(self.selections):
            self.selection_listbox.selection_set(index)
            self.selection_listbox.see(index)

    def _deselect_all(self):
        """Deselect all selections."""
        self.selected_index = None
        self._redraw_all_selections()
        self.selection_listbox.selection_clear(0, tk.END)

    def _on_listbox_select(self, event):
        """Handle listbox selection change."""
        selection = self.selection_listbox.curselection()
        if selection:
            self._select_selection(selection[0])
        else:
            self._deselect_all()

    def _update_listbox(self):
        """Update the selection listbox."""
        current_selection = self.selection_listbox.curselection()
        self.selection_listbox.delete(0, tk.END)

        for i, sel in enumerate(self.selections):
            uv = sel.get_uv(self.img_width, self.img_height)
            text = f"#{i+1}: {uv[0]:.3f} {uv[1]:.3f} {uv[2]:.3f} {uv[3]:.3f}"
            self.selection_listbox.insert(tk.END, text)

        # Restore selection
        if current_selection and current_selection[0] < len(self.selections):
            self.selection_listbox.selection_set(current_selection[0])

    def _update_output(self):
        """Update the output text box with UV coordinates."""
        self.output_text.configure(state=tk.NORMAL)
        self.output_text.delete(1.0, tk.END)

        if self.selections:
            lines = ["DistributionAtlasUVs {"]
            for sel in self.selections:
                uv = sel.get_uv(self.img_width, self.img_height)
                # Format with consistent precision
                lines.append(f"  {uv[0]:.6g} {uv[1]:.6g} {uv[2]:.6g} {uv[3]:.6g}")
            lines.append("}")
            self.output_text.insert(tk.END, '\n'.join(lines))

        self.output_text.configure(state=tk.DISABLED)

    def _copy_to_clipboard(self):
        """Copy output to clipboard."""
        self.output_text.configure(state=tk.NORMAL)
        content = self.output_text.get(1.0, tk.END).strip()
        self.output_text.configure(state=tk.DISABLED)

        if content:
            self.root.clipboard_clear()
            self.root.clipboard_append(content)
            self.status_var.set("Copied to clipboard!")

    def _delete_selected(self):
        """Delete the selected selection."""
        if self.selected_index is not None and 0 <= self.selected_index < len(self.selections):
            del self.selections[self.selected_index]
            self.selected_index = None
            self._redraw_all_selections()
            self._update_output()
            self.status_var.set(f"Selection deleted. {len(self.selections)} selections remaining.")

    def _clear_selections(self):
        """Clear all selections."""
        self.selections.clear()
        self.selected_index = None
        self._redraw_all_selections()
        self._update_output()
        self.status_var.set("All selections cleared.")


def main():
    root = tk.Tk()
    app = AtlasSelectorApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
