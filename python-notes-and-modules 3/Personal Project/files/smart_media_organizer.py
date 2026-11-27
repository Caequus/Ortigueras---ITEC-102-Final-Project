"""Smart Media Organizer: backend logic.

Sorts loose video, audio, and image files into an editing-ready project
folder. Nothing is ever deleted: duplicates are set aside in a backup
folder, and the latest run can always be undone.

Project layout that gets built:

    <Project>/
        01_Footage/    Camera_Originals/<date>/   Clips/<date>/
        02_Audio/      Music/  SFX/  Voice/  Other/
        03_Images/     Camera_Originals/<date>/   Photos/<date>/   Graphics/
        04_Exports/    Video/  Audio/  Images/
"""

import datetime
import hashlib
import json
import os
import re
import shutil

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SOURCE = os.path.join(APP_DIR, "Messy_Media")
HISTORY_FILE = os.path.join(APP_DIR, "organizer_history.json")
BACKUP_FOLDER = "_Duplicates_Backup"

# ---------------------------------------------------------------------------
# File types. Add an extension to a set to teach the organizer a new format.
# ---------------------------------------------------------------------------
VIDEO_EXTS = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mts", ".m2ts",
    ".mpg", ".mpeg", ".wmv", ".flv", ".3gp",
}
CAMERA_RAW_VIDEO_EXTS = {".braw", ".r3d", ".mxf", ".ari", ".crm", ".nraw"}
AUDIO_EXTS = {".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a", ".aiff", ".aif", ".wma", ".opus"}
PHOTO_EXTS = {".jpg", ".jpeg", ".heic", ".heif", ".tif", ".tiff"}
CAMERA_RAW_PHOTO_EXTS = {".cr2", ".cr3", ".nef", ".arw", ".dng", ".raf", ".orf", ".rw2"}
GRAPHIC_EXTS = {".png", ".svg", ".psd", ".ai", ".eps", ".gif", ".webp", ".bmp", ".xcf", ".kra"}

# Names that look like they came straight out of a camera or phone.
CAMERA_NAME = re.compile(
    r"(?:DSC[FN]?|IMG|MVI|GOPR|GX|GH|GL|DJI|PXL|VID|MOV|C|P)[_\-]?\d{3,}",
    re.IGNORECASE,
)
# Words that suggest a finished render instead of source material.
EXPORT_HINT = re.compile(
    r"(?<![a-z])(final|export|exported|render|rendered|output|master|mixdown|bounce)(?![a-z])",
    re.IGNORECASE,
)
VOICE_HINT = re.compile(
    r"(?<![a-z])(voice|vo|voiceover|narration|dialogue|dialog|vox|rec|recording)(?![a-z])",
    re.IGNORECASE,
)
SFX_HINT = re.compile(
    r"(?<![a-z])(sfx|fx|whoosh|swoosh|impact|hit|riser|foley|click|pop|boom|transition)(?![a-z])",
    re.IGNORECASE,
)
MUSIC_HINT = re.compile(
    r"(?<![a-z])(music|bgm|song|track|theme|beat|instrumental|loop|score)(?![a-z])",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Classifying files
# ---------------------------------------------------------------------------
def sanitize_project_name(name):
    """Make a project name safe to use as a folder name and file prefix."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().strip(".")
    return re.sub(r"\s+", "_", cleaned)


def _result(media, parts, tag, dated):
    return {"media": media, "parts": parts, "tag": tag, "dated": dated}


def classify(filename, split_camera=True):
    """Decide where a file belongs. Returns None for non-media files."""
    stem, ext = os.path.splitext(filename)
    ext = ext.lower()
    is_export = bool(EXPORT_HINT.search(stem))
    is_camera = bool(CAMERA_NAME.match(stem))

    if ext in VIDEO_EXTS or ext in CAMERA_RAW_VIDEO_EXTS:
        raw = ext in CAMERA_RAW_VIDEO_EXTS
        if is_export and not raw:
            return _result("Video", ["04_Exports", "Video"], "EXP-VID", False)
        if split_camera and (raw or is_camera):
            return _result("Video", ["01_Footage", "Camera_Originals"], "VID-CAM", True)
        return _result("Video", ["01_Footage", "Clips"], "VID", True)

    if ext in AUDIO_EXTS:
        if is_export:
            return _result("Audio", ["04_Exports", "Audio"], "EXP-AUD", False)
        if VOICE_HINT.search(stem):
            return _result("Audio", ["02_Audio", "Voice"], "AUD-VO", False)
        if SFX_HINT.search(stem):
            return _result("Audio", ["02_Audio", "SFX"], "AUD-SFX", False)
        if MUSIC_HINT.search(stem):
            return _result("Audio", ["02_Audio", "Music"], "AUD-MUS", False)
        return _result("Audio", ["02_Audio", "Other"], "AUD", False)

    if ext in PHOTO_EXTS or ext in CAMERA_RAW_PHOTO_EXTS:
        raw = ext in CAMERA_RAW_PHOTO_EXTS
        if is_export and not raw:
            return _result("Image", ["04_Exports", "Images"], "EXP-IMG", False)
        if split_camera and (raw or is_camera):
            return _result("Image", ["03_Images", "Camera_Originals"], "IMG-CAM", True)
        return _result("Image", ["03_Images", "Photos"], "IMG", True)

    if ext in GRAPHIC_EXTS:
        if is_export:
            return _result("Image", ["04_Exports", "Images"], "EXP-IMG", False)
        return _result("Image", ["03_Images", "Graphics"], "GFX", False)

    return None


def get_file_date(path):
    """Date the file was shot: EXIF 'date taken' if Pillow is installed,
    otherwise the file's modified date."""
    if os.path.splitext(path)[1].lower() in (".jpg", ".jpeg"):
        try:
            from PIL import Image

            with Image.open(path) as image:
                exif = image.getexif()
                taken = exif.get_ifd(0x8769).get(36867) or exif.get(306)
            if taken:
                return datetime.datetime.strptime(str(taken)[:19], "%Y:%m:%d %H:%M:%S")
        except Exception:
            pass  # No Pillow, no EXIF, or odd data: fall back below.
    return datetime.datetime.fromtimestamp(os.path.getmtime(path))


# ---------------------------------------------------------------------------
# Duplicate detection
# ---------------------------------------------------------------------------
def file_hash(path, chunk_size=1024 * 1024):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while True:
            block = file.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _index_sizes(folder):
    """Map file size -> paths for everything already filed in a folder."""
    index = {}
    for root, _dirs, files in os.walk(folder):
        for name in files:
            path = os.path.join(root, name)
            try:
                index.setdefault(os.path.getsize(path), []).append(path)
            except OSError:
                continue
    return index


def _find_duplicates(candidates, existing_index):
    """Return {path: name_of_copy_we_keep} for files that are exact copies.

    Only files with matching sizes get hashed, so big videos that are
    clearly different are never read in full.
    """
    by_size = {}
    for name, path in candidates:
        try:
            by_size.setdefault(os.path.getsize(path), []).append((name, path))
        except OSError:
            continue

    duplicates = {}
    for size, group in by_size.items():
        existing = existing_index.get(size, [])
        if size == 0 or (len(group) < 2 and not existing):
            continue
        seen = {}  # hash -> name of the copy that stays
        for existing_path in existing:
            try:
                seen.setdefault(file_hash(existing_path), os.path.basename(existing_path))
            except OSError:
                continue
        # Keep the copy with the shortest name ("clip.mp4" beats "clip (1).mp4").
        for name, path in sorted(group, key=lambda item: (len(item[0]), item[0].lower())):
            try:
                digest = file_hash(path)
            except OSError:
                continue
            if digest in seen:
                duplicates[path] = seen[digest]
            else:
                seen[digest] = name
    return duplicates


# ---------------------------------------------------------------------------
# Building the plan
# ---------------------------------------------------------------------------
def _is_taken(path, reserved):
    return os.path.normcase(path) in reserved or os.path.exists(path)


def _unique_path(folder, filename, reserved):
    """A path in `folder` that doesn't exist yet and isn't already planned."""
    stem, ext = os.path.splitext(filename)
    path = os.path.join(folder, filename)
    number = 1
    while _is_taken(path, reserved):
        number += 1
        path = os.path.join(folder, f"{stem} ({number}){ext}")
    reserved.add(os.path.normcase(path))
    return path


def _numbered_name(project, info, date, ext, original_stem, folder, counters, reserved):
    """Build a name like Project_VID-CAM_20261022_001.mp4."""
    base = f"{project}_{info['tag']}"
    if info["dated"]:
        base += "_" + date.strftime("%Y%m%d")
    number = counters.get(base, 0)
    while True:
        number += 1
        name = f"{base}_{number:03d}"
        if original_stem:
            name += "_" + original_stem
        name += ext.lower()
        if not _is_taken(os.path.join(folder, name), reserved):
            break
    counters[base] = number
    return name


def create_organization_plan(
    source,
    project,
    rename=True,
    keep_original=False,
    date_folders=True,
    split_camera=True,
    find_duplicates=True,
):
    """Work out what would happen, without touching any file.

    Returns (plan, skipped) where skipped lists non-media files left alone.
    """
    project = sanitize_project_name(project)
    if not project:
        raise ValueError("Enter a project name first.")

    project_dir = os.path.join(source, project)
    backup_dir = os.path.join(source, BACKUP_FOLDER)

    candidates = []
    skipped = []
    for name in sorted(os.listdir(source), key=str.lower):
        path = os.path.join(source, name)
        if name.startswith(".") or not os.path.isfile(path):
            continue
        info = classify(name, split_camera)
        if info is None:
            skipped.append(name)
        else:
            candidates.append((name, path, info))

    duplicates = {}
    if find_duplicates:
        duplicates = _find_duplicates(
            [(name, path) for name, path, _info in candidates],
            _index_sizes(project_dir),
        )

    plan = []
    reserved = set()
    counters = {}
    for name, path, info in candidates:
        if path in duplicates:
            dest = _unique_path(backup_dir, name, reserved)
            plan.append({
                "kind": "duplicate",
                "original_name": name,
                "media": info["media"],
                "source_path": path,
                "dest_path": dest,
                "shown_destination": os.path.relpath(dest, source),
                "note": f"copy of {duplicates[path]}",
            })
            continue

        stem, ext = os.path.splitext(name)
        date = get_file_date(path)
        parts = list(info["parts"])
        if date_folders and info["dated"]:
            parts.append(date.strftime("%Y-%m-%d"))
        folder = os.path.join(project_dir, *parts)

        if rename:
            new_name = _numbered_name(
                project, info, date, ext,
                stem if keep_original else None,
                folder, counters, reserved,
            )
        else:
            new_name = name
        dest = _unique_path(folder, new_name, reserved)
        plan.append({
            "kind": "move",
            "original_name": name,
            "media": info["media"],
            "source_path": path,
            "dest_path": dest,
            "shown_destination": os.path.relpath(dest, source),
            "note": "",
        })
    return plan, skipped


def apply_organization_plan(plan):
    """Carry out an organization plan. Never overwrites an existing file.

    Returns (moved, flagged, completed, failures).
    """
    moved = 0
    flagged = 0
    completed = []
    failures = []
    for item in plan:
        try:
            if not os.path.isfile(item["source_path"]):
                raise FileNotFoundError("the file is no longer there")
            if os.path.exists(item["dest_path"]):
                raise FileExistsError("a file with that name already exists")
            os.makedirs(os.path.dirname(item["dest_path"]), exist_ok=True)
            shutil.move(item["source_path"], item["dest_path"])
        except OSError as error:
            failures.append((item["original_name"], str(error)))
            continue
        completed.append({
            "kind": item["kind"],
            "original_path": item["source_path"],
            "new_path": item["dest_path"],
        })
        if item["kind"] == "duplicate":
            flagged += 1
        else:
            moved += 1
    return moved, flagged, completed, failures


# ---------------------------------------------------------------------------
# Undo
# ---------------------------------------------------------------------------
def save_history(completed):
    """Remember the latest run so it can be undone. Skips empty runs so a
    finished run's history isn't wiped by a run that did nothing."""
    if not completed:
        return
    data = {
        "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "items": completed,
    }
    temp_path = HISTORY_FILE + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
    os.replace(temp_path, HISTORY_FILE)


def _load_history():
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as file:
            return json.load(file)["items"]
    except FileNotFoundError:
        raise FileNotFoundError("There is no previous run to undo.") from None
    except (ValueError, KeyError, TypeError):
        raise ValueError("The undo history file is damaged and cannot be read.") from None


def create_undo_plan():
    """Plan how to put the latest run's files back where they came from.

    Returns (plan, skipped) where skipped lists files that can't be undone.
    """
    plan = []
    skipped = []
    reserved = set()
    for item in _load_history():
        try:
            current = item["new_path"]
            original = item["original_path"]
        except (KeyError, TypeError):
            skipped.append("invalid history item")
            continue
        if not os.path.isfile(current):
            skipped.append(os.path.basename(current))
            continue
        dest = _unique_path(os.path.dirname(original), os.path.basename(original), reserved)
        plan.append({
            "current_path": current,
            "dest_path": dest,
            "stored_name": os.path.basename(current),
            "destination_name": os.path.basename(dest),
        })
    return plan, skipped


def _remove_empty_folders(folder, stop):
    """Remove folders left empty by an undo, walking up until `stop`."""
    stop = os.path.normcase(os.path.abspath(stop))
    folder = os.path.abspath(folder)
    while os.path.normcase(folder).startswith(stop + os.sep):
        try:
            os.rmdir(folder)
        except OSError:
            break  # Not empty (or in use): leave it.
        folder = os.path.dirname(folder)


def apply_undo_plan(plan):
    """Move files back. Returns (restored, failures)."""
    restored = 0
    failures = []
    for item in plan:
        try:
            if not os.path.isfile(item["current_path"]):
                raise FileNotFoundError("the file is no longer there")
            if os.path.exists(item["dest_path"]):
                raise FileExistsError("a file with that name already exists")
            os.makedirs(os.path.dirname(item["dest_path"]), exist_ok=True)
            shutil.move(item["current_path"], item["dest_path"])
        except OSError as error:
            failures.append((item["stored_name"], str(error)))
            continue
        restored += 1
        _remove_empty_folders(
            os.path.dirname(item["current_path"]), os.path.dirname(item["dest_path"])
        )
    return restored, failures


# ---------------------------------------------------------------------------
# Duplicate backups
# ---------------------------------------------------------------------------
def backup_folder(source):
    return os.path.join(source, BACKUP_FOLDER)


def list_backed_up_files(source):
    folder = backup_folder(source)
    if not os.path.isdir(folder):
        return []
    names = [n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n))]
    return sorted(names, key=str.lower)


def restore_backup_file(source, filename):
    """Move one backed-up duplicate back into the messy folder."""
    if os.path.basename(filename) != filename:
        raise ValueError("That is not a valid backup file name.")
    path = os.path.join(backup_folder(source), filename)
    if not os.path.isfile(path):
        raise ValueError("That backup file no longer exists.")
    destination = _unique_path(source, filename, set())
    shutil.move(path, destination)
    try:
        os.rmdir(backup_folder(source))  # Tidy up once the folder is empty.
    except OSError:
        pass
    return destination
