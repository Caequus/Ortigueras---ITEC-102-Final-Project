"""Tkinter interface for the Smart Media Organizer."""

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import smart_media_organizer as organizer


class MediaOrganizerWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("Smart Media Organizer")
        self.root.geometry("980x700")
        self.root.minsize(820, 560)

        self.current_plan = []
        self.plan_type = None
        self.status = tk.StringVar(value="Ready. Enter a project name, then preview.")

        self.source = tk.StringVar(value=organizer.DEFAULT_SOURCE)
        self.project = tk.StringVar()
        self.rename = tk.BooleanVar(value=True)
        self.keep_original = tk.BooleanVar(value=False)
        self.date_folders = tk.BooleanVar(value=True)
        self.split_camera = tk.BooleanVar(value=True)
        self.find_duplicates = tk.BooleanVar(value=True)

        self._build_window()

        # An old preview no longer matches once any setting changes.
        for variable in (
            self.source, self.project, self.rename, self.keep_original,
            self.date_folders, self.split_camera, self.find_duplicates,
        ):
            variable.trace_add("write", self._settings_changed)

    def _build_window(self):
        main = ttk.Frame(self.root, padding=22)
        main.pack(fill="both", expand=True)

        ttk.Label(
            main,
            text="Smart Media Organizer",
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            main,
            text="Sort video, audio, and images into a clean editing project. Nothing is ever deleted.",
        ).pack(anchor="w", pady=(4, 14))

        settings = ttk.LabelFrame(main, text="Project", padding=12)
        settings.pack(fill="x", pady=(0, 12))
        settings.columnconfigure(1, weight=1)

        ttk.Label(settings, text="Project name:", font=("TkDefaultFont", 10, "bold")).grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        ttk.Entry(settings, textvariable=self.project).grid(row=0, column=1, columnspan=2, sticky="ew")

        ttk.Label(settings, text="Messy folder:", font=("TkDefaultFont", 10, "bold")).grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=(8, 0)
        )
        ttk.Label(settings, textvariable=self.source).grid(row=1, column=1, sticky="w", pady=(8, 0))
        ttk.Button(settings, text="Browse…", command=self.choose_source).grid(
            row=1, column=2, padx=(8, 0), pady=(8, 0)
        )

        options = ttk.Frame(settings)
        options.grid(row=2, column=0, columnspan=3, sticky="w", pady=(10, 0))
        checks = [
            ("Rename with project name + numbering", self.rename),
            ("Keep original name in the new name", self.keep_original),
            ("Date subfolders", self.date_folders),
            ("Separate camera originals", self.split_camera),
            ("Flag duplicates", self.find_duplicates),
        ]
        for index, (text, variable) in enumerate(checks):
            ttk.Checkbutton(options, text=text, variable=variable).grid(
                row=index // 2, column=index % 2, sticky="w", padx=(0, 28), pady=2
            )

        actions = ttk.Frame(main)
        actions.pack(fill="x", pady=(0, 12))
        ttk.Button(actions, text="Preview Organize", command=self.preview_organization).pack(
            side="left", padx=(0, 8)
        )
        self.apply_button = ttk.Button(
            actions,
            text="Apply Plan",
            command=self.apply_plan,
            state="disabled",
        )
        self.apply_button.pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Restore Duplicate…", command=self.open_restore_window).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(actions, text="Preview Undo", command=self.preview_undo).pack(side="left")

        table_frame = ttk.Frame(main)
        table_frame.pack(fill="both", expand=True)
        columns = ("file", "type", "action", "destination")
        self.file_table = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
        )
        self.file_table.heading("file", text="File")
        self.file_table.heading("type", text="Type")
        self.file_table.heading("action", text="Action")
        self.file_table.heading("destination", text="Destination")
        self.file_table.column("file", width=250, minwidth=140, anchor="w")
        self.file_table.column("type", width=70, minwidth=60, anchor="center")
        self.file_table.column("action", width=110, minwidth=90, anchor="center")
        self.file_table.column("destination", width=470, minwidth=200, anchor="w")
        self.file_table.tag_configure("duplicate", foreground="#b45309")

        scrollbar = ttk.Scrollbar(
            table_frame, orient="vertical", command=self.file_table.yview
        )
        self.file_table.configure(yscrollcommand=scrollbar.set)
        self.file_table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        ttk.Separator(main).pack(fill="x", pady=(12, 8))
        ttk.Label(main, textvariable=self.status, wraplength=920).pack(anchor="w")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _show_rows(self, rows):
        for item_id in self.file_table.get_children():
            self.file_table.delete(item_id)
        for filename, media, action, destination in rows:
            tags = ("duplicate",) if action == "Flag duplicate" else ()
            self.file_table.insert(
                "", "end", values=(filename, media, action, destination), tags=tags
            )

    def _set_plan(self, plan, plan_type):
        self.current_plan = plan
        self.plan_type = plan_type if plan else None
        self.apply_button.configure(state="normal" if plan else "disabled")

    def _settings_changed(self, *_args):
        if self.plan_type == "organize":
            self._show_rows([])
            self._set_plan([], None)
            self.status.set("Settings changed. Preview again to update the plan.")

    def choose_source(self):
        folder = filedialog.askdirectory(
            parent=self.root,
            initialdir=self.source.get(),
            title="Choose the messy media folder",
        )
        if folder:
            self.source.set(os.path.normpath(folder))

    # ------------------------------------------------------------------
    # Organize
    # ------------------------------------------------------------------
    def preview_organization(self):
        try:
            plan, skipped = organizer.create_organization_plan(
                self.source.get(),
                self.project.get(),
                rename=self.rename.get(),
                keep_original=self.keep_original.get(),
                date_folders=self.date_folders.get(),
                split_camera=self.split_camera.get(),
                find_duplicates=self.find_duplicates.get(),
            )
        except ValueError as error:
            messagebox.showwarning("Project name needed", str(error), parent=self.root)
            return
        except OSError as error:
            self._show_rows([])
            self._set_plan([], None)
            self.status.set("Could not read the messy media folder.")
            messagebox.showerror("Could not scan folder", str(error), parent=self.root)
            return

        rows = []
        for item in plan:
            if item["kind"] == "duplicate":
                action = "Flag duplicate"
                destination = f"{item['shown_destination']}  ({item['note']})"
            else:
                action = "Move"
                destination = item["shown_destination"]
            rows.append((item["original_name"], item["media"], action, destination))

        self._show_rows(rows)
        self._set_plan(plan, "organize")
        if plan:
            duplicates = sum(1 for item in plan if item["kind"] == "duplicate")
            message = (
                f"Preview ready: {len(plan) - duplicates} to move, "
                f"{duplicates} duplicate(s) flagged. Review the plan, then apply it."
            )
        else:
            message = "No media files to organize. Add files to the messy folder and preview again."
        if skipped:
            message += f" {len(skipped)} non-media file(s) will be left alone."
        self.status.set(message)

    # ------------------------------------------------------------------
    # Undo
    # ------------------------------------------------------------------
    def preview_undo(self):
        try:
            plan, skipped = organizer.create_undo_plan()
        except (FileNotFoundError, ValueError) as error:
            self._show_rows([])
            self._set_plan([], None)
            self.status.set(str(error))
            return

        rows = [
            (
                item["stored_name"],
                "",
                "Undo",
                os.path.join(os.path.dirname(item["dest_path"]), item["destination_name"]),
            )
            for item in plan
        ]
        self._show_rows(rows)
        self._set_plan(plan, "undo")
        if plan:
            message = f"Undo preview ready: {len(plan)} file(s). Review the plan, then apply it."
            if skipped:
                message += f" Skipped {len(skipped)} unavailable or invalid history item(s)."
            self.status.set(message)
        else:
            self.status.set("No available files from the latest run can be undone.")

    # ------------------------------------------------------------------
    # Apply
    # ------------------------------------------------------------------
    def apply_plan(self):
        if not self.current_plan or self.plan_type is None:
            return

        if self.plan_type == "organize":
            prompt = (
                "Move the files shown in this plan?\n\n"
                "Duplicates are set aside in a backup folder, not deleted."
            )
            title = "Confirm organization"
        else:
            prompt = "Return the files shown in this plan to where they came from?"
            title = "Confirm undo"
        if not messagebox.askyesno(title, prompt, parent=self.root):
            self.status.set("Cancelled. No files were changed.")
            return

        try:
            if self.plan_type == "organize":
                moved, flagged, completed, failures = organizer.apply_organization_plan(
                    self.current_plan
                )
                organizer.save_history(completed)
                self.status.set(
                    f"Finished. Files moved: {moved} | Duplicates set aside: {flagged}"
                )
            else:
                restored, failures = organizer.apply_undo_plan(self.current_plan)
                self.status.set(f"Undo complete. Files returned: {restored}")
        except OSError as error:
            messagebox.showerror("File operation failed", str(error), parent=self.root)
            self.status.set(
                "The operation may have moved files, but its undo history could not be saved."
            )
            self._set_plan([], None)
            return

        if failures:
            self.status.set(f"{self.status.get()} | Skipped {len(failures)} file(s).")
        self._set_plan([], None)

    # ------------------------------------------------------------------
    # Restore a flagged duplicate
    # ------------------------------------------------------------------
    def open_restore_window(self):
        self._set_plan([], None)
        self._show_rows([])
        source = self.source.get()
        backup_files = organizer.list_backed_up_files(source)
        if not backup_files:
            messagebox.showinfo(
                "No backups", "There are no backed-up duplicates to restore.", parent=self.root
            )
            return

        window = tk.Toplevel(self.root)
        window.title("Restore a duplicate")
        window.geometry("460x360")
        window.transient(self.root)
        window.grab_set()

        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Choose a file to put back in the messy folder:").pack(
            anchor="w", pady=(0, 10)
        )

        list_frame = ttk.Frame(frame)
        list_frame.pack(fill="both", expand=True)
        file_list = tk.Listbox(list_frame, exportselection=False)
        file_scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=file_list.yview)
        file_list.configure(yscrollcommand=file_scrollbar.set)
        file_list.pack(side="left", fill="both", expand=True)
        file_scrollbar.pack(side="right", fill="y")
        for filename in backup_files:
            file_list.insert("end", filename)

        def restore_selected():
            selection = file_list.curselection()
            if not selection:
                messagebox.showinfo("Choose a file", "Select a backup first.", parent=window)
                return
            filename = backup_files[selection[0]]
            if not messagebox.askyesno(
                "Confirm restore",
                f"Restore {filename} to the messy folder?",
                parent=window,
            ):
                return
            try:
                destination = organizer.restore_backup_file(source, filename)
            except (OSError, ValueError) as error:
                messagebox.showerror("Could not restore file", str(error), parent=window)
                return
            self.status.set(f"Restored {os.path.basename(destination)} to the messy folder.")
            window.destroy()

        ttk.Button(frame, text="Restore selected file", command=restore_selected).pack(
            anchor="e", pady=(12, 0)
        )


def main():
    os.makedirs(organizer.DEFAULT_SOURCE, exist_ok=True)
    root = tk.Tk()
    MediaOrganizerWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
