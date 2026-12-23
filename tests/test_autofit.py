"""print-server/brother-ql-autofit: orientation and size of the printed label.

Runs the real filter with a stand-in for brother_ql that keeps the image it is
given. Needs ImageMagick's `convert`, which the filter itself uses.

Run:  python3 -m pytest tests/test_autofit.py -q
"""

import pathlib
import shutil
import subprocess

import pytest

FILTER = pathlib.Path(__file__).resolve().parents[1] / "print-server/brother-ql-autofit"

pytestmark = pytest.mark.skipif(not shutil.which("convert"), reason="needs ImageMagick")

STUB = """#!/bin/bash
case "$*" in
  *discover*) echo usb://0x04f9:0x20a7 ;;
  *status) [ -n "$LOADED" ] || { echo "no reply" >&2; exit 1; }
           echo "Media size: $LOADED mm" ;;
  *) cp "${@: -1}" "$OUT_PNG"; echo "$*" > "$OUT_PNG.args" ;;
esac
"""


def size(path, *ops):
    out = subprocess.check_output(["convert", str(path), *ops, "-format", "%w %h", "info:"], text=True)
    return tuple(map(int, out.split()))


def print_page(tmp_path, art, options="", loaded=""):
    """Print a portrait page carrying a black box of size `art`; return the label image."""
    stub = tmp_path / "brother_ql"
    stub.write_text(STUB)
    stub.chmod(0o755)
    page, out = tmp_path / "page.png", tmp_path / "out.png"
    subprocess.run(["convert", "-size", "850x1100", "xc:white", "(", "-size", art, "xc:black", ")",
                    "-gravity", "north", "-geometry", "+0+50", "-composite", str(page)], check=True)
    subprocess.run(["bash", str(FILTER), "1", "u", "t", "1", options, str(page)], check=True,
                   env={"PATH": "/usr/bin:/bin", "BROTHER_QL": str(stub), "OUT_PNG": str(out), "LOADED": loaded})
    return out


def label_used(out):
    args = pathlib.Path(f"{out}.args").read_text().split()
    return args[args.index("-l") + 1]


@pytest.mark.parametrize("art", ["400x600", "600x400"])
@pytest.mark.parametrize("loaded,canvas,ink", [
    ("102 x 153", (1164, 1660), (1107, 1660)),
    ("102 x 51", (1164, 526), (789, 526)),
])
def test_artwork_fills_label(tmp_path, art, loaded, canvas, ink):
    out = print_page(tmp_path, art, loaded=loaded)
    assert size(out) == canvas
    got = size(out, "-fuzz", "5%", "-trim")
    assert all(abs(g - i) <= 4 for g, i in zip(got, ink)), got


@pytest.mark.parametrize("art,height", [("400x600", 1044), ("600x400", 464)])
def test_endless_tape_keeps_orientation(tmp_path, art, height):
    assert size(print_page(tmp_path, art, loaded="62 x 0")) == (696, height)


@pytest.mark.parametrize("loaded,options,label", [
    ("62 x 100", "", "62x100"),
    ("62 x 100", "PageSize=102x152", "62x100"),  # the loaded roll wins
    ("102 x 153", "PageSize=w176h842", "102x152"),
    ("102 x 152", "", "102x152"),
    ("38 x 90", "", "39x90"),
    ("60 x 87", "", "60x86"),
    ("104 x 164", "", "103x164"),
    ("104 x 0", "", "103"),
    ("29 x 0", "", "29"),
    ("", "PageSize=62x100", "62x100"),           # no answer: the job's size
    ("", "", "102x152"),                         # no answer, no size: the default
    ("0 x 0", "PageSize=62x100", "62x100"),      # nothing loaded
    ("24 x 24", "PageSize=62x100", "62x100"),    # a roll the filter does not know
])
def test_label_choice(tmp_path, loaded, options, label):
    assert label_used(print_page(tmp_path, "400x600", options, loaded)) == label
