#!/usr/bin/env python3
import os
import sys
import gi
import threading
from PIL import Image, ImageDraw

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib, Gdk

try:
    from pystray import Icon, Menu, MenuItem
    TRAY_AVAILABLE = True
except ImportError:
    TRAY_AVAILABLE = False
    print("Warning: pystray not installed. System tray icon disabled.", file=sys.stderr)
    print("Install it with: pip install pystray pillow", file=sys.stderr)

APP_ID = "org.clipboard.monitor"
HISTORY_SIZE = 10
SAVE_FILE = os.path.expanduser("~/.local/share/clipboard_history.txt")


class ClipboardMonitorApp(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title("Clipboard Monitor")
        self.set_default_size(500, 400)

        self.history = []
        self.last_text = None

        # Handle window close
        self.connect("close-request", self.on_close_request)

        # Ensure the directory for the file exists
        os.makedirs(os.path.dirname(SAVE_FILE), exist_ok=True)

        # Load previous history
        self.load_history()

        # Get clipboard
        self.clipboard = Gdk.Display.get_default().get_clipboard()

        # Build UI
        self.build_ui()

        # Poll clipboard every 1 second
        GLib.timeout_add(1000, self.check_clipboard)

    def on_close_request(self, widget):
        """Hide window on close instead of exiting (minimize to tray)."""
        self.set_visible(False)
        return True  # Prevent default close behavior

    def build_ui(self):
        """Build the application UI with header bar and list view."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_child(box)

        # Header bar
        header = Gtk.HeaderBar()
        header.set_title_widget(Gtk.Label(label="Clipboard History"))
        box.append(header)

        # Button box
        button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        button_box.set_margin_top(6)
        button_box.set_margin_start(6)
        button_box.set_margin_end(6)

        clear_btn = Gtk.Button(label="Clear History")
        clear_btn.connect("clicked", self.on_clear_history)
        button_box.append(clear_btn)

        refresh_btn = Gtk.Button(label="Refresh")
        refresh_btn.connect("clicked", self.on_refresh)
        button_box.append(refresh_btn)

        box.append(button_box)

        # Scrolled window for list
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_hexpand(True)
        box.append(scroll)

        # List box for history items
        self.list_box = Gtk.ListBox()
        self.list_box.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list_box.connect("row-selected", self.on_item_selected)
        scroll.set_child(self.list_box)

        self.update_list()

    def load_history(self):
        """Load clipboard history from file."""
        if not os.path.exists(SAVE_FILE):
            return
        try:
            with open(SAVE_FILE, "r", encoding="utf-8") as f:
                lines = [line.rstrip("\n") for line in f.readlines()]
            # Take max HISTORY_SIZE from the end
            self.history = lines[-HISTORY_SIZE:]
            if self.history:
                self.last_text = self.history[-1]
        except Exception as e:
            print(f"Failed to load history: {e}", file=sys.stderr)

    def save_history(self):
        """Save clipboard history to file."""
        try:
            with open(SAVE_FILE, "w", encoding="utf-8") as f:
                for item in self.history:
                    f.write(item.replace("\n", " ") + "\n")
        except Exception as e:
            print(f"Failed to save history: {e}", file=sys.stderr)

    def check_clipboard(self):
        """Monitor clipboard for changes."""
        try:
            self.clipboard.read_text_async(None, self.on_clipboard_text_ready)
        except Exception as e:
            print(f"Error reading clipboard: {e}", file=sys.stderr)
        return True

    def on_clipboard_text_ready(self, clipboard, result):
        """Handle clipboard text read operation."""
        try:
            text = clipboard.read_text_finish(result)
            if text is not None:
                text = text.strip()
            # If new and not empty
            if text and text != self.last_text:
                self.last_text = text
                self.add_to_history(text)
        except Exception:
            # Clipboard might not have text or be inaccessible
            pass

    def add_to_history(self, text):
        """Add text to clipboard history."""
        # Remove duplicate if already in list
        if text in self.history:
            self.history.remove(text)
        self.history.append(text)
        # Trim to size
        if len(self.history) > HISTORY_SIZE:
            self.history = self.history[-HISTORY_SIZE:]
        # Save to file
        self.save_history()
        # Update UI
        self.update_list()

    def update_list(self):
        """Refresh the history list display."""
        # Clear existing items
        while True:
            row = self.list_box.get_first_child()
            if row is None:
                break
            self.list_box.remove(row)

        # Add entries from history (newest first)
        if not self.history:
            label = Gtk.Label(label="No clipboard entries")
            label.set_sensitive(False)
            self.list_box.append(label)
        else:
            for text in reversed(self.history):
                label = text
                if len(label) > 60:
                    label = label[:57] + "..."
                row_label = Gtk.Label(label=label, wrap=True)
                row_label.set_xalign(0)
                self.list_box.append(row_label)

    def on_item_selected(self, list_box, row):
        """Handle history item selection - copy to clipboard."""
        if row is None:
            return
        index = row.get_index()
        if 0 <= index < len(self.history):
            text = list(reversed(self.history))[index]
            self.clipboard.set_text(text)

    def on_clear_history(self, button):
        """Clear all clipboard history."""
        self.history.clear()
        self.last_text = None
        self.save_history()
        self.update_list()

    def on_refresh(self, button):
        """Manually refresh the list display."""
        self.update_list()


class ClipboardMonitorApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.connect("activate", self.on_activate)
        self.window = None
        self.tray_icon = None

    def on_activate(self, app):
        """Activate the application window."""
        if self.window is None:
            self.window = ClipboardMonitorApp(app)
        self.window.present()

    def create_tray_icon(self):
        """Create a simple tray icon image."""
        # Create a simple clipboard icon
        img = Image.new('RGB', (64, 64), color='white')
        draw = ImageDraw.Draw(img)
        # Draw a simple clipboard shape
        draw.rectangle([10, 15, 54, 55], outline='black', width=2)
        draw.rectangle([15, 10, 49, 20], outline='black', width=2)
        return img

    def on_tray_quit(self, icon, item):
        """Quit from tray menu."""
        if self.window:
            self.window.close()
        Gtk.main_quit()

    def on_tray_show(self, icon, item):
        """Show window from tray menu."""
        if self.window:
            self.window.present()

    def setup_tray(self):
        """Setup system tray icon with menu."""
        if not TRAY_AVAILABLE:
            return

        menu_items = [
            MenuItem("Show", self.on_tray_show),
            MenuItem("Quit", self.on_tray_quit),
        ]
        menu = Menu(*menu_items)
        icon_image = self.create_tray_icon()
        self.tray_icon = Icon("Clipboard Monitor", icon_image, menu=menu)

    def run_tray(self):
        """Run the tray icon in a separate thread."""
        if self.tray_icon:
            self.tray_icon.run()


def main():
    app = ClipboardMonitorApplication()
    
    # Setup tray if available
    if TRAY_AVAILABLE:
        app.setup_tray()
        tray_thread = threading.Thread(target=app.run_tray, daemon=True)
        tray_thread.start()
    
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
