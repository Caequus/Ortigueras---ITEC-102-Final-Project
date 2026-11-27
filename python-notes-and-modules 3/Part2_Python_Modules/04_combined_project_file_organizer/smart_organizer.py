"""Smart Downloads Organizer using os, fnmatch, shutil, and json.

Put files in Messy_Downloads next to this script and run the program. It plans
to sort every file directly inside that folder, then asks before applying the
plan. Temporary files are moved into Deleted_Backup so they can be restored.
The most recent organization can also be undone.
"""
import os
import fnmatch
import shutil
import json


# BASE is the folder containing this script. The organizer only reads files
# directly inside DOWNLOADS and moves them into category subfolders there.
BASE = os.path.dirname(os.path.abspath(__file__))
DOWNLOADS = os.path.join(BASE, "Messy_Downloads")
RECOVERY_BACKUP = os.path.join(BASE, "Deleted_Backup")
HISTORY_FILE = os.path.join(BASE, "organization_history.json")

# The first matching category rule wins. Names are lower-cased before matching.
RULES = [
    ("School_Work", ["assessment_task_*", "activity_*", "module_[0-9]*"]),
    ("Screenshots", ["screenshot_*.png", "screenshot *.png"]),
    ("Images",      ["*.jpg", "*.jpeg", "*.png", "*.gif"]),
    ("Documents",   ["*.pdf", "*.docx", "*.txt", "*.pptx"]),
    ("Videos",      ["*.mp4", "*.mkv"]),
    ("Music",       ["*.mp3", "*.wav"]),
    ("Code",        ["*.py", "*.js", "*.html"]),
    ("Archives",    ["*.zip", "*.rar"]),
]
JUNK_PATTERNS = ["*.tmp", "*.crdownload", "~$*"]


def matches_any(filename, patterns):
    """Return True if a lower-case filename matches one of the patterns."""
    return any(fnmatch.fnmatchcase(filename.lower(), pattern) for pattern in patterns)


def find_category(filename):
    """Choose the first matching category, or Others if none matches."""
    for folder_name, patterns in RULES:
        if matches_any(filename, patterns):
            return folder_name
    return "Others"


def is_junk(filename):
    return matches_any(filename, JUNK_PATTERNS)


def safe_destination(folder, filename):
    """Choose an unused destination name so an existing file is not overwritten."""
    destination = os.path.join(folder, filename)
    if not os.path.exists(destination):
        return destination

    name, extension = os.path.splitext(filename)
    counter = 1
    while True:
        new_name = f"{name} ({counter}){extension}"
        destination = os.path.join(folder, new_name)
        if not os.path.exists(destination):
            return destination
        counter += 1


def create_organization_plan():
    """Return the moves needed to organize files directly inside DOWNLOADS."""
    plan = []
    for filename in sorted(os.listdir(DOWNLOADS)):
        source = os.path.join(DOWNLOADS, filename)
        if not os.path.isfile(source):
            continue

        if is_junk(filename):
            kind = "backup"
            folder = None
            target_folder = RECOVERY_BACKUP
        else:
            kind = "category"
            folder = find_category(filename)
            target_folder = os.path.join(DOWNLOADS, folder)

        destination = safe_destination(target_folder, filename)
        plan.append({
            "kind": kind,
            "folder": folder,
            "original_name": filename,
            "stored_name": os.path.basename(destination),
        })
    return plan


def apply_organization_plan(plan):
    """Perform a plan and return counts, undo history, and any errors."""
    completed_moves = []
    failures = []
    moved = 0
    backed_up = 0

    for item in plan:
        filename = item["original_name"]
        source = os.path.join(DOWNLOADS, filename)
        if not os.path.isfile(source):
            failures.append(f"{filename}: file no longer exists")
            continue

        if item["kind"] == "backup":
            target_folder = RECOVERY_BACKUP
        else:
            target_folder = os.path.join(DOWNLOADS, item["folder"])

        # Recheck the destination so a file added after the preview is safe too.
        destination = safe_destination(target_folder, filename)
        try:
            os.makedirs(target_folder, exist_ok=True)
            shutil.move(source, destination)
        except OSError as error:
            failures.append(f"{filename}: {error}")
            continue

        completed_moves.append({
            "kind": item["kind"],
            "folder": item["folder"],
            "original_name": filename,
            "stored_name": os.path.basename(destination),
        })
        if item["kind"] == "backup":
            backed_up += 1
        else:
            moved += 1

    return moved, backed_up, completed_moves, failures


def save_history(completed_moves):
    """Save the moves from the latest organization run for the undo option."""
    with open(HISTORY_FILE, "w", encoding="utf-8") as history_file:
        json.dump({"moves": completed_moves}, history_file, indent=2)


def list_backed_up_files():
    """Return the names of backed-up files, or an empty list if none exist."""
    if not os.path.isdir(RECOVERY_BACKUP):
        return []
    return sorted(
        name for name in os.listdir(RECOVERY_BACKUP)
        if os.path.isfile(os.path.join(RECOVERY_BACKUP, name))
    )


def restore_backup_file(filename):
    """Restore one named backup and return its destination path."""
    if (
        not isinstance(filename, str)
        or not filename
        or os.path.basename(filename) != filename
        or "/" in filename
        or "\\" in filename
    ):
        raise ValueError("Invalid file name.")

    source = os.path.join(RECOVERY_BACKUP, filename)
    if not os.path.isfile(source):
        raise FileNotFoundError(filename)

    destination = safe_destination(DOWNLOADS, filename)
    shutil.move(source, destination)
    return destination


def create_undo_plan():
    """Return available reverse moves and descriptions of skipped history."""
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as history_file:
            history = json.load(history_file)
    except FileNotFoundError:
        raise FileNotFoundError("There is no organization history to undo yet.")
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("Could not read the organization history file.") from error

    if not isinstance(history, dict) or not isinstance(history.get("moves"), list):
        raise ValueError("The organization history file has an invalid format.")

    categories = {folder_name for folder_name, _ in RULES} | {"Others"}
    plan = []
    skipped = []
    for move in reversed(history["moves"]):
        if not isinstance(move, dict):
            skipped.append("Invalid history entry")
            continue

        kind = move.get("kind")
        folder = move.get("folder")
        original_name = move.get("original_name")
        stored_name = move.get("stored_name")
        safe_names = all(
            isinstance(name, str)
            and name
            and os.path.basename(name) == name
            and "/" not in name
            and "\\" not in name
            for name in (original_name, stored_name)
        )
        if not safe_names:
            skipped.append("Invalid file name in history")
            continue

        if kind == "backup" and folder is None:
            source_folder = RECOVERY_BACKUP
        elif kind == "category" and isinstance(folder, str) and folder in categories:
            source_folder = os.path.join(DOWNLOADS, folder)
        else:
            skipped.append(f"Invalid history entry for {stored_name}")
            continue

        source = os.path.join(source_folder, stored_name)
        if not os.path.isfile(source):
            skipped.append(f"{stored_name}: file not found")
            continue

        destination = safe_destination(DOWNLOADS, original_name)
        plan.append({
            "source": source,
            "stored_name": stored_name,
            "original_name": original_name,
            "destination_name": os.path.basename(destination),
        })
    return plan, skipped


def apply_undo_plan(plan):
    """Perform planned reverse moves and return restored count and errors."""
    restored = 0
    failures = []
    for item in plan:
        source = item["source"]
        if not os.path.isfile(source):
            failures.append(f"{item['stored_name']}: file no longer exists")
            continue

        destination = safe_destination(DOWNLOADS, item["original_name"])
        try:
            shutil.move(source, destination)
        except OSError as error:
            failures.append(f"{item['stored_name']}: {error}")
            continue
        restored += 1

    # Consume the undo history so the same run cannot be undone twice.
    save_history([])
    return restored, failures


def organize_downloads():
    """Preview and organize the files directly inside DOWNLOADS."""
    plan = create_organization_plan()
    if not plan:
        print("No files to organize. Put files in this folder and run again.")
        return

    print("PLAN:")
    planned_moved = sum(item["kind"] == "category" for item in plan)
    planned_backed_up = sum(item["kind"] == "backup" for item in plan)
    for item in plan:
        if item["kind"] == "backup":
            destination_label = f"Deleted_Backup/{item['stored_name']}"
            action = "BACKUP"
        else:
            destination_label = f"{item['folder']}/{item['stored_name']}"
            action = "MOVE"
        print(f"  {action:<7} {item['original_name']:<28} -> {destination_label}")
    print(f"\nPlanned moves: {planned_moved} | Files to back up: {planned_backed_up}")

    answer = input("Apply this plan? (y/n): ").strip().lower()
    if answer != "y":
        print("Cancelled. No files were changed.")
        return

    print("\nWORKING:")
    moved, backed_up, completed_moves, failures = apply_organization_plan(plan)
    save_history(completed_moves)
    print(f"\nFinished. Files moved: {moved} | Files backed up: {backed_up}")
    for failure in failures:
        print(f"  ERROR   {failure}")
    if completed_moves:
        print("You can undo this run from the main menu.")


def restore_from_backup():
    """Let the user choose one backed-up file to restore to DOWNLOADS."""
    backup_files = list_backed_up_files()
    if not backup_files:
        print("There are no backed-up files yet.")
        return

    print("Backed-up files:")
    for number, filename in enumerate(backup_files, start=1):
        print(f"  {number}. {filename}")

    choice = input("Enter a number to restore, or q to cancel: ").strip().lower()
    if choice == "q":
        print("Restore cancelled.")
        return

    try:
        index = int(choice) - 1
    except ValueError:
        print("Please enter a listed number or q.")
        return

    if index < 0 or index >= len(backup_files):
        print("That number is not in the list.")
        return

    filename = backup_files[index]
    destination = restore_backup_file(filename)
    print(f"Restored to Messy_Downloads/{os.path.basename(destination)}")


def undo_last_organization():
    """Preview and reverse the moves saved from the latest organization run."""
    try:
        plan, skipped = create_undo_plan()
    except (FileNotFoundError, ValueError) as error:
        print(error)
        return

    print("UNDO PLAN:")
    for item in plan:
        print(
            f"  UNDO    {item['stored_name']:<28} -> "
            f"Messy_Downloads/{item['destination_name']}"
        )
    for item in skipped:
        print(f"  SKIP    {item}")

    if not plan:
        print("No available files from the last run can be undone.")
        return

    answer = input("Apply this undo plan? (y/n): ").strip().lower()
    if answer != "y":
        print("Undo cancelled. No files were changed.")
        return

    restored, failures = apply_undo_plan(plan)
    for failure in failures:
        print(f"  SKIP    {failure}")
    print(f"\nUndo complete. Files returned: {restored}")


def main():
    # Create an empty input folder if needed. Existing contents are preserved.
    os.makedirs(DOWNLOADS, exist_ok=True)
    print("=== SMART DOWNLOADS ORGANIZER ===")
    print(f"Input folder: {DOWNLOADS}")
    print(f"Recovery folder: {RECOVERY_BACKUP}\n")
    print("1. Organize files")
    print("2. Restore a backed-up file")
    print("3. Undo the last organization")

    choice = input("Choose an option (1, 2, or 3): ").strip()
    if choice == "1":
        organize_downloads()
    elif choice == "2":
        restore_from_backup()
    elif choice == "3":
        undo_last_organization()
    else:
        print("Please choose 1, 2, or 3.")


if __name__ == "__main__":
    main()
