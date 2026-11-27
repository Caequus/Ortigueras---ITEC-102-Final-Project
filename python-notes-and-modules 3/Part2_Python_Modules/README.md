# Part 2: Python Modules - `os` + `shutil` + `fnmatch` + `json` + `tkinter`

**Member:** Ortigueras, Charles Jeymel Y.  |  **Modules used:** `os`, `shutil`, `fnmatch`, `json`, `tkinter` (built in)

These modules work as a team for **file and folder automation** in the **Smart Downloads Organizer**. `json` saves the latest move history for undo, and Tkinter provides the desktop window.

| Module | Job in the project |
|---|---|
| `os` | finds folders, lists files, builds paths, checks names |
| `fnmatch` | decides which category each file belongs to |
| `shutil` | moves the files |
| `json` | saves and reads the undo history |
| `tkinter` / `ttk` | displays the desktop interface |

## What is inside
| File | What it is |
|---|---|
| `04_combined_project_file_organizer/smart_organizer.py` | the project |
| `04_combined_project_file_organizer/organizer_gui.py` | the desktop interface |
| `04_combined_project_file_organizer/PROJECT_NOTES.md` | notes: a reference of every function used, the code explained step by step, and how the modules work together |

## How to run
1. Open a terminal inside `Part2_Python_Modules/04_combined_project_file_organizer`.
2. Launch the desktop interface:
   ```
   python3 organizer_gui.py        (use "python" on Windows)
   ```
3. The first run creates a `Messy_Downloads` folder next to the script. Put some files in it and run again.
4. Use **Preview Organize** and **Apply Plan** to sort files, **Restore Backup** to restore a backed-up file, or **Preview Undo** followed by **Apply Plan** to undo the latest run.

To use the original terminal menu, run `python3 smart_organizer.py` instead. If Tkinter is missing from your Python install, try `python -m tkinter` to check it.

Requires **Python 3.8+**. The program uses the `Messy_Downloads` and `Deleted_Backup` folders next to the script and saves `organization_history.json` beside the script for undo.
