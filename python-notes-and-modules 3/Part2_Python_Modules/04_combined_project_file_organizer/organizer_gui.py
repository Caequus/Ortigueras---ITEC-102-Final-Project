"""Tkinter interface for the Smart Downloads Organizer."""

import os
import tkinter as tk
from tkinter import messagebox, ttk

import smart_organizer as organizer


class OrganizerWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("Smart Downloads Organizer")
        self.root.geometry("860x590")
        self.root.minsize(700, 480)

        self.current_plan = []
        self.plan_type = None
        self.status = tk.StringVar(value="Ready. Preview files to get started.")

        self._build_window()

    def _build_window(self):
        main = ttk.Frame(self.root, padding=22)
        main.pack(fill="both", expand=True)

        ttk.Label(
            main,
            text="Smart Downloads Organizer",
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            main,
            text="Sort files safely, restore backups, or undo the latest run.",
        ).pack(anchor="w", pady=(4, 16))

        folders = ttk.Frame(main)
        folders.pack(fill="x", pady=(0, 16))
        ttk.Label(folders, text="Organize:", font=("TkDefaultFont", 10, "bold")).grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        ttk.Label(folders, text=organizer.DOWNLOADS).grid(row=0, column=1, sticky="w")
        ttk.Label(folders, text="Backups:", font=("TkDefaultFont", 10, "bold")).grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=(5, 0)
        )
        ttk.Label(folders, text=organizer.RECOVERY_BACKUP).grid(
            row=1, column=1, sticky="w", pady=(5, 0)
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
        ttk.Button(actions, text="Restore Backup…", command=self.open_restore_window).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(actions, text="Preview Undo", command=self.preview_undo).pack(side="left")

        table_frame = ttk.Frame(main)
        table_frame.pack(fill="both", expand=True)
        columns = ("file", "action", "destination")
        self.file_table = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
        )
        self.file_table.heading("file", text="File")
        self.file_table.heading("action", text="Action")
        self.file_table.heading("destination", text="Destination")
        self.file_table.column("file", width=300, minwidth=160, anchor="w")
        self.file_table.column("action", width=110, minwidth=90, anchor="center")
        self.file_table.column("destination", width=360, minwidth=180, anchor="w")

        scrollbar = ttk.Scrollbar(
            table_frame, orient="vertical", command=self.file_table.yview
        )
        self.file_table.configure(yscrollcommand=scrollbar.set)
        self.file_table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        ttk.Separator(main).pack(fill="x", pady=(12, 8))
        ttk.Label(main, textvariable=self.status, wraplength=800).pack(anchor="w")

    def _show_rows(self, rows):
        for item_id in self.file_table.get_children():
            self.file_table.delete(item_id)
        for filename, action, destination in rows:
            self.file_table.insert("", "end", values=(filename, action, destination))

    def _set_plan(self, plan, plan_type):
        self.current_plan = plan
        self.plan_type = plan_type if plan else None
        self.apply_button.configure(state="normal" if plan else "disabled")

    def preview_organization(self):
        try:
            plan = organizer.create_organization_plan()
        except OSError as error:
            self._show_rows([])
            self._set_plan([], None)
            self.status.set("Could not read the Messy_Downloads folder.")
            messagebox.showerror("Could not scan folder", str(error), parent=self.root)
            return

        rows = []
        for item in plan:
            if item["kind"] == "backup":
                action = "Back up"
                destination = f"Deleted_Backup/{item['stored_name']}"
            else:
                action = "Move"
                destination = f"{item['folder']}/{item['stored_name']}"
            rows.append((item["original_name"], action, destination))

        self._show_rows(rows)
        self._set_plan(plan, "organize")
        if plan:
            self.status.set(f"Preview ready: {len(plan)} file(s). Review the plan, then apply it.")
        else:
            self.status.set("No files to organize. Add files to Messy_Downloads and preview again.")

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
                "Undo",
                f"Messy_Downloads/{item['destination_name']}",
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

    def apply_plan(self):
        if not self.current_plan or self.plan_type is None:
            return

        if self.plan_type == "organize":
            prompt = "Move the files shown in this plan?"
            title = "Confirm organization"
        else:
            prompt = "Return the files shown in this plan to Messy_Downloads?"
            title = "Confirm undo"
        if not messagebox.askyesno(title, prompt, parent=self.root):
            self.status.set("Cancelled. No files were changed.")
            return

        try:
            if self.plan_type == "organize":
                moved, backed_up, completed, failures = organizer.apply_organization_plan(
                    self.current_plan
                )
                organizer.save_history(completed)
                self.status.set(
                    f"Finished. Files moved: {moved} | Files backed up: {backed_up}"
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

    def open_restore_window(self):
        self._set_plan([], None)
        self._show_rows([])
        backup_files = organizer.list_backed_up_files()
        if not backup_files:
            messagebox.showinfo("No backups", "There are no backed-up files to restore.", parent=self.root)
            return

        window = tk.Toplevel(self.root)
        window.title("Restore a backup")
        window.geometry("460x360")
        window.transient(self.root)
        window.grab_set()

        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Choose a file to restore to Messy_Downloads:").pack(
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
                f"Restore {filename} to Messy_Downloads?",
                parent=window,
            ):
                return
            try:
                destination = organizer.restore_backup_file(filename)
            except (OSError, ValueError) as error:
                messagebox.showerror("Could not restore file", str(error), parent=window)
                return
            self.status.set(f"Restored {os.path.basename(destination)} to Messy_Downloads.")
            window.destroy()

        ttk.Button(frame, text="Restore selected file", command=restore_selected).pack(
            anchor="e", pady=(12, 0)
        )


def main():
    os.makedirs(organizer.DOWNLOADS, exist_ok=True)
    root = tk.Tk()
    OrganizerWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
