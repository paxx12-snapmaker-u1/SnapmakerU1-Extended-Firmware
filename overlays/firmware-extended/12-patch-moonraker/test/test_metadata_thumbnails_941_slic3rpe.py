"""Behavioural harness for the #941 sibling in Cura.parse_thumbnails.

Loads the ACTUAL metadata.py under test (path given as argv[1]) with
Pillow and any Moonraker-internal imports stubbed, then drives the real
``Cura.parse_thumbnails`` -- the UFP-extracted-thumbnail fallback path
-- through the scenarios Pass 1 must prove.

    python3 test_metadata_thumbnails_941_slic3rpe.py <path/to/metadata.py>

The UFP branch only reports thumbnails when a thumbnail file already
sits at ``<gcodes root>/.thumbs/<subdir>/<name>.png`` (the on-disk
layout the rest of Moonraker assumes: see file_manager
``_move_thumbnails`` / ``_remove_thumbs``). The harness seeds that
file, then checks the reported ``relative_path`` resolves from the
G-code file's own directory to the thumbnail on disk, for a root file,
a one-level subdir, and a nested subdir, and that a file with no
thumbnail on disk returns None.

Negative control (proves the harness catches the bug):

    python3 test_metadata_thumbnails_941_slic3rpe.py <UNPATCHED metadata.py> --expect-buggy

In --expect-buggy mode the subdir assertions are inverted to the old
doubled values (``.thumbs/tools/<name>``). The unpatched file must
PASS in that mode (bug reproduced exactly) and FAIL in default mode;
the patched file must PASS in default mode.

No live printer, no flashing: everything happens in a temp dir.
Stdlib only.
"""
import ast
import base64
import importlib.util
import os
import posixpath
import shutil
import sys
import tempfile
import types

# 1x1 transparent PNG (real bytes, so os.path.isfile / getsize work).
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
    "z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


# ---------------------------------------------------------------- stubs
class _Magic:
    """Attribute/callable dummy for stubbed Moonraker-internal imports."""

    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, *args, **kwargs):
        return _Magic()

    def __getattr__(self, name):
        return _Magic()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _magic_module(name):
    mod = types.ModuleType(name)
    mod.__getattr__ = lambda n: _Magic()  # noqa: E731  (py3.7+ only)
    mod.__path__ = []
    return mod


class _FakeImage:
    def __init__(self, width=300, height=300):
        self.width = width
        self.height = height

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def copy(self):
        return _FakeImage(self.width, self.height)

    def thumbnail(self, size, resample=None):
        self.width = min(self.width, size[0])
        self.height = min(self.height, size[1])

    def save(self, path, format=None):  # noqa: A002 - matches PIL's kwarg
        with open(path, "wb") as f:
            f.write(b"FAKEPNG")


class _FakeResampling:
    LANCZOS = 1


def _install_stubs():
    """Stub packages so metadata.py loads without Moonraker/Pillow."""
    for name in (
        "moonraker",
        "moonraker.components",
        "moonraker.components.file_manager",
    ):
        if name not in sys.modules:
            sys.modules[name] = _magic_module(name)
    pil = types.ModuleType("PIL")
    pil.__path__ = []
    pil.Image = types.ModuleType("PIL.Image")
    pil.Image.open = lambda path: _FakeImage()
    pil.Image.Resampling = _FakeResampling
    sys.modules["PIL"] = pil
    sys.modules["PIL.Image"] = pil.Image


def load_metadata(path):
    with open(path) as f:
        src = f.read()
    assert "def parse_thumbnails" in src, "not a metadata.py with thumbnails"
    tree = ast.parse(src)
    cls_node = None
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "Cura":
            cls_node = node
            break
    assert cls_node, "no Cura class in metadata.py"
    assert any(
        isinstance(n, ast.FunctionDef) and n.name == "parse_thumbnails"
        for n in cls_node.body
    ), "Cura does not define parse_thumbnails"

    _install_stubs()
    dotted = "moonraker.components.file_manager.metadata"
    for attempt in range(10):
        try:
            spec = importlib.util.spec_from_file_location(dotted, path)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[dotted] = mod
            spec.loader.exec_module(mod)
            break
        except (ImportError, ModuleNotFoundError) as e:
            missing = getattr(e, "name", None) or str(e).split()[-1].strip("'")
            if missing in sys.modules:
                raise
            print(f"  [stub] import {missing} (attempt {attempt + 1})")
            parts = missing.split(".")
            for i in range(1, len(parts) + 1):
                sub = ".".join(parts[:i])
                if sub not in sys.modules:
                    sys.modules[sub] = _magic_module(sub)
    else:
        raise RuntimeError("could not load metadata.py after stubbing")
    return getattr(mod, "Cura"), src


# ------------------------------------------------------------- scenarios
def fluidd_url(root, file_subdir, relative_path):
    """Mirror Fluidd's createFileUrl + the browser's '..' normalisation.

    Fluidd concatenates <root>/<file dir>/<relative_path> (per-segment
    percent-encoding leaves '.' untouched) and the browser normalises
    dot segments before the request is sent.
    """
    filepath = f"{root}/{file_subdir}/{relative_path}" if file_subdir else \
        f"{root}/{relative_path}"
    return "/server/files/" + posixpath.normpath(filepath)


def run_case(cls, gcodes_root, subdir, expect_buggy, results):
    """One G-code file with a UFP-extracted thumbnail already on disk."""
    name = "foo"
    file_dir = os.path.join(gcodes_root, subdir) if subdir else gcodes_root
    os.makedirs(file_dir, exist_ok=True)
    gcode_path = os.path.join(file_dir, f"{name}.gcode")
    with open(gcode_path, "w") as f:
        # Cura file, no embedded thumbnails: the BaseSlicer super() call
        # returns None and the UFP fallback branch runs.
        f.write("; Cura_SteamEngine 5.0\n; test gcode\n")

    # Seed the extracted thumbnail where parse_thumbnails reads it:
    # <gcodes root>/.thumbs/<subdir>/<name>.png
    thumb_dir = os.path.join(gcodes_root, ".thumbs", subdir) if subdir \
        else os.path.join(gcodes_root, ".thumbs")
    os.makedirs(thumb_dir, exist_ok=True)
    with open(os.path.join(thumb_dir, f"{name}.png"), "wb") as f:
        f.write(PNG_1X1)

    obj = cls.__new__(cls)
    obj.path = gcode_path
    obj.header_data = "; Cura_SteamEngine 5.0\n"
    obj.footer_data = ""
    thumbs = obj.parse_thumbnails()
    assert thumbs, f"{subdir or '.'}: expected thumbnails, got {thumbs!r}"

    # Full thumb keeps the fake 300x300; the medium is thumbnail()ed to
    # 32x32 by the stock code (filename stays <name>-96x96.png).
    by_file = {os.path.basename(t["relative_path"]): t for t in thumbs}
    assert f"{name}.png" in by_file, (
        f"{subdir or '.'}: no full thumb: {thumbs!r}"
    )
    assert f"{name}-96x96.png" in by_file, (
        f"{subdir or '.'}: no medium thumb: {thumbs!r}"
    )
    rel = os.path.relpath(file_dir, gcodes_root)
    rel = "" if rel == "." else rel
    for fname, thumb in sorted(by_file.items()):
        if expect_buggy and subdir:
            expected = posixpath.join(".thumbs", rel, fname)
        elif subdir:
            ups = "/".join([".."] * len(subdir.split(os.sep)))
            expected = posixpath.join(ups, ".thumbs", rel, fname)
        else:
            expected = posixpath.join(".thumbs", fname)
        got = thumb["relative_path"].replace(os.sep, "/")
        check(
            results,
            f"{subdir or '.'} {fname} relative_path",
            got == expected,
            f"got {got!r}, expected {expected!r}",
        )
        # Invariant: the reported path, resolved from the G-code file's
        # own directory, must be the thumbnail file on disk. In buggy
        # mode the bug's signature is exactly that it does NOT resolve
        # (the doubled path dangles), so the expectation is inverted.
        on_disk = os.path.normpath(os.path.join(file_dir, thumb["relative_path"]))
        exists = os.path.isfile(on_disk)
        if expect_buggy and subdir:
            check(
                results,
                f"{subdir or '.'} {fname} reported path dangles (bug)",
                not exists,
                f"{on_disk} unexpectedly exists",
            )
        else:
            check(
                results,
                f"{subdir or '.'} {fname} resolves to on-disk file",
                exists,
                f"{on_disk} does not exist",
            )
        # Fluidd URL for this thumbnail.
        url = fluidd_url("gcodes", subdir, thumb["relative_path"])
        if expect_buggy and subdir:
            want_url = (
                f"/server/files/gcodes/{subdir}/.thumbs/{rel}/"
                f"{fname}"
            )
        else:
            want_url = (
                f"/server/files/gcodes/.thumbs/{rel + '/' if rel else ''}"
                f"{fname}"
            )
        check(
            results,
            f"{subdir or '.'} {fname} Fluidd URL",
            url == want_url,
            f"got {url}, expected {want_url}",
        )
    return thumbs


def check(results, label, ok, detail=""):
    results.append((label, ok, detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok and detail:
        print(f"         {detail}")


def main(argv):
    if len(argv) < 2 or argv[1].startswith("-"):
        print(__doc__)
        return 2
    target = argv[1]
    expect_buggy = "--expect-buggy" in argv[2:]
    cls, src = load_metadata(target)
    marker = "rel_path_full = os.path.relpath(thumb_path, file_dir)"
    if expect_buggy:
        assert marker not in src, (
            "target looks PATCHED but --expect-buggy was given; "
            "run the negative control against the unpatched file"
        )
    else:
        assert marker in src, (
            "target does not contain the fix "
            f"({marker!r}); run it against the patched file, or use "
            "--expect-buggy for the unpatched negative control"
        )
    print(f"loaded {cls.__name__}.parse_thumbnails from {target}")
    print(f"mode: {'NEGATIVE CONTROL (expect buggy)' if expect_buggy else 'patched'}")

    results = []
    tmp = tempfile.mkdtemp(prefix="thumbs941slic3rpe-")
    try:
        gcodes = os.path.join(tmp, "gcodes")
        os.makedirs(gcodes)
        print("case: root file")
        run_case(cls, gcodes, "", expect_buggy, results)
        print("case: one-level subdir (tools/foo.gcode)")
        run_case(cls, gcodes, "tools", expect_buggy, results)
        print("case: nested subdir (a/b/foo.gcode)")
        run_case(cls, gcodes, os.path.join("a", "b"), expect_buggy, results)

        print("case: file with no thumbnail on disk")
        obj = cls.__new__(cls)
        obj.path = os.path.join(gcodes, "plain.gcode")
        obj.header_data = "; Cura_SteamEngine 5.0\n"
        obj.footer_data = ""
        no_thumb_result = obj.parse_thumbnails()
        check(
            results,
            "no-thumb returns None",
            no_thumb_result is None,
            f"got {no_thumb_result!r}",
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        print("FAILED:")
        for label, _, detail in failed:
            print(f"  - {label}: {detail}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
