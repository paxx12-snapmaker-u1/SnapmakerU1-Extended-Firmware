"""Behavioural harness for #941 (.thumbs broken for G-code in subdirs).

Loads the ACTUAL metadata.py under test (path given as argv[1]) with
Pillow and any Moonraker-internal imports stubbed, then drives the real
``parse_thumbnails`` through the scenarios Pass 1 must prove.

    python3 test_metadata_thumbnails_941.py <path/to/metadata.py>

Passes when the reported ``relative_path`` resolves from the G-code
file's own directory to the thumbnail file on disk, for a root file,
a one-level subdir, and a nested subdir, and when a file with no
embedded thumbnails returns None.

Negative control (proves the harness catches the bug):

    python3 test_metadata_thumbnails_941.py <UNPATCHED metadata.py> --expect-buggy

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

# 1x1 transparent PNG (bytes); the header declares len(b64) as its size.
PNG_B64 = base64.b64encode(
    base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
        "z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )
).decode()


def make_header(size=300):
    return (
        f"; thumbnail begin {size}x{size} {len(PNG_B64)}\n"
        f"; {PNG_B64}\n"
        "; thumbnail end\n"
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

    def thumbnail(self, size):
        self.width = min(self.width, size[0])
        self.height = min(self.height, size[1])

    def save(self, path, format=None):  # noqa: A002 - matches PIL's kwarg
        with open(path, "wb") as f:
            f.write(b"FAKEPNG")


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
    sys.modules["PIL"] = pil
    sys.modules["PIL.Image"] = pil.Image


def load_metadata(path):
    with open(path) as f:
        src = f.read()
    assert "def parse_thumbnails" in src, "not a metadata.py with thumbnails"
    tree = ast.parse(src)
    cls_name = None
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and any(
            isinstance(n, ast.FunctionDef) and n.name == "parse_thumbnails"
            for n in node.body
        ):
            cls_name = node.name
            break
    assert cls_name, "no class defines parse_thumbnails"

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
    return getattr(mod, cls_name), src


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
    """One G-code file; returns its reported thumbnails."""
    name = "foo"
    file_dir = os.path.join(gcodes_root, subdir) if subdir else gcodes_root
    os.makedirs(file_dir, exist_ok=True)
    gcode_path = os.path.join(file_dir, f"{name}.gcode")
    with open(gcode_path, "w") as f:
        f.write("; test gcode\n")

    obj = cls.__new__(cls)
    obj.path = gcode_path
    obj.header_data = make_header(300)
    obj.footer_data = ""
    thumbs = obj.parse_thumbnails()
    assert thumbs, f"{subdir or '.'}: expected thumbnails, got {thumbs!r}"

    by_size = {(t["width"], t["height"]): t for t in thumbs}
    assert (300, 300) in by_size, f"{subdir or '.'}: no 300x300 thumb: {thumbs!r}"
    assert (96, 96) in by_size, (
        f"{subdir or '.'}: synthesised 96x96 missing (only 300x300 "
        f"embedded, so it must be synthesised): {thumbs!r}"
    )
    rel = os.path.relpath(file_dir, gcodes_root)
    rel = "" if rel == "." else rel
    for (w, h), thumb in sorted(by_size.items()):
        if expect_buggy and subdir:
            expected = posixpath.join(".thumbs", rel, f"{name}-{w}x{h}.png")
        elif subdir:
            ups = "/".join([".."] * len(subdir.split(os.sep)))
            expected = posixpath.join(ups, ".thumbs", rel, f"{name}-{w}x{h}.png")
        else:
            expected = posixpath.join(".thumbs", f"{name}-{w}x{h}.png")
        got = thumb["relative_path"].replace(os.sep, "/")
        check(
            results,
            f"{subdir or '.'} {w}x{h} relative_path",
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
                f"{subdir or '.'} {w}x{h} reported path dangles (bug)",
                not exists,
                f"{on_disk} unexpectedly exists",
            )
        else:
            check(
                results,
                f"{subdir or '.'} {w}x{h} resolves to on-disk file",
                exists,
                f"{on_disk} does not exist",
            )
        # Fluidd URL for this thumbnail.
        url = fluidd_url("gcodes", subdir, thumb["relative_path"])
        if expect_buggy and subdir:
            want_url = (
                f"/server/files/gcodes/{subdir}/.thumbs/{rel}/"
                f"{name}-{w}x{h}.png"
            )
        else:
            want_url = (
                f"/server/files/gcodes/.thumbs/{rel + '/' if rel else ''}"
                f"{name}-{w}x{h}.png"
            )
        check(
            results,
            f"{subdir or '.'} {w}x{h} Fluidd URL",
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
    marker = "os.path.relpath(thumb_path, file_dir)"
    if expect_buggy:
        assert marker not in src, (
            "target looks PATCHED but --expect-buggy was given; "
            "run the negative control against the unpatched file"
        )
    else:
        assert marker in src, (
            "target does not contain the #941 fix "
            f"({marker!r}); run it against the patched file, or use "
            "--expect-buggy for the unpatched negative control"
        )
    print(f"loaded {cls.__name__}.parse_thumbnails from {target}")
    print(f"mode: {'NEGATIVE CONTROL (expect buggy)' if expect_buggy else 'patched'}")

    results = []
    tmp = tempfile.mkdtemp(prefix="thumbs941-")
    try:
        gcodes = os.path.join(tmp, "gcodes")
        os.makedirs(gcodes)
        print("case: root file")
        run_case(cls, gcodes, "", expect_buggy, results)
        print("case: one-level subdir (tools/foo.gcode, the #941 report)")
        run_case(cls, gcodes, "tools", expect_buggy, results)
        print("case: nested subdir (a/b/foo.gcode)")
        run_case(cls, gcodes, os.path.join("a", "b"), expect_buggy, results)

        print("case: file with no thumbnails")
        obj = cls.__new__(cls)
        obj.path = os.path.join(gcodes, "plain.gcode")
        obj.header_data = "; no thumbnails here\n; filament used [g] = 10\n"
        obj.footer_data = ""
        no_thumb_result = obj.parse_thumbnails()
        check(
            results,
            "no-thumbs returns None",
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
