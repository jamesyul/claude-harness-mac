"""Copy the finished flow document to the user's delivery folder without overwriting anything.

Usage:
  python deliver_doc.py <file.docx> [--dest <folder>]

Default --dest: the user's Documentation folder (user decision 2026-10-03). If a file with the same name already
exists there, the copy gets a suffix " (2)", " (3)", ... and the script says so. Only the given file is written;
the destination folder must already exist (nothing else is created there).
"""
import argparse
import os
import shutil
import sys

# the company OneDrive Desktop on the work laptop; ~/Desktop/Documentation on a machine without it
_ONEDRIVE_DESKTOP = os.path.join(os.path.expanduser("~"), "OneDrive - {{tenant:company-101}}", "Desktop")
DEFAULT_DEST = os.path.join(_ONEDRIVE_DESKTOP if os.path.isdir(_ONEDRIVE_DESKTOP) else os.path.join(os.path.expanduser("~"), "Desktop"), "Documentation")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("docx")
    ap.add_argument("--dest", default=DEFAULT_DEST)
    a = ap.parse_args()
    src = os.path.abspath(a.docx)
    if not os.path.isfile(src):
        sys.exit("Source not found: %s" % src)
    if os.path.splitext(src)[1].lower() != ".docx":
        sys.exit("Only .docx files are delivered: %s" % src)
    if not os.path.isdir(a.dest):
        sys.exit("Delivery folder not found (not created): %s" % a.dest)
    base, ext = os.path.splitext(os.path.basename(src))
    target = os.path.join(a.dest, base + ext)
    n = 2
    while os.path.exists(target):
        target = os.path.join(a.dest, "%s (%d)%s" % (base, n, ext))
        n += 1
    shutil.copy2(src, target)
    if n > 2:
        print("NOTE: a file named %s%s already existed; saved with a suffix instead." % (base, ext))
    print("DELIVERED: %s" % target)


if __name__ == "__main__":
    main()
