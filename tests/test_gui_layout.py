"""GUI regression checks for input and output picker placement."""
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))
import audio_normalizer as app_module


def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


def main():
    app = app_module.App()
    try:
        app.update_idletasks()
        buttons = {
            widget.cget("text"): widget
            for widget in walk(app)
            if isinstance(widget, ttk.Button)
        }
        assert "Add folder" in buttons
        assert "Add files" in buttons
        assert "Choose output" in buttons

        add_folder = buttons["Add folder"]
        add_files = buttons["Add files"]
        choose_output = buttons["Choose output"]

        # The input actions share one parent and the same grid row.
        assert add_folder.master is add_files.master
        assert add_folder.grid_info()["row"] == add_files.grid_info()["row"] == 0
        assert add_folder.grid_info()["column"] == 0
        assert add_files.grid_info()["column"] == 1

        # Output selection is on the output-field row, not the input row.
        assert choose_output.grid_info()["row"] == 2
        assert choose_output.grid_info()["column"] == 2
        assert choose_output.master is not add_folder.master

        # The two input buttons split the action area equally; together they
        # occupy essentially the same width as the full-width output button.
        app.update_idletasks()
        assert abs(add_folder.winfo_width() - add_files.winfo_width()) <= 2
        input_group_width = add_folder.master.winfo_width()
        assert abs(input_group_width - choose_output.winfo_width()) <= 2
        assert choose_output.winfo_width() > 2 * max(
            add_folder.winfo_width(), add_files.winfo_width()
        ) - 10

        # Picker buttons must not be taller than the white path-entry fields.
        path_entries = [
            widget for widget in walk(app)
            if isinstance(widget, ttk.Entry)
        ]
        input_entry = next(
            entry for entry in path_entries
            if entry.cget("textvariable") == str(app.in_dir_var)
        )
        output_entry = next(
            entry for entry in path_entries
            if entry.cget("textvariable") == str(app.out_dir_var)
        )
        assert add_folder.winfo_height() <= input_entry.winfo_height()
        assert add_files.winfo_height() <= input_entry.winfo_height()
        assert choose_output.winfo_height() <= output_entry.winfo_height()
        for button, entry in (
            (add_folder, input_entry),
            (add_files, input_entry),
            (choose_output, output_entry),
        ):
            button_center = button.winfo_rooty() + button.winfo_height() / 2
            entry_center = entry.winfo_rooty() + entry.winfo_height() / 2
            assert abs(button_center - entry_center) <= 1

        print(
            "PASSED: picker widths are aligned and button heights do not exceed "
            "the corresponding path-entry fields."
        )
    finally:
        app.destroy()


if __name__ == "__main__":
    main()
