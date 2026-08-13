"""Collect Qt GUI plugins except TIFF, whose wheel binary needs libtiff.so.5."""

from PyInstaller.utils.hooks.qt import add_qt6_dependencies


hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
binaries = [
    entry
    for entry in binaries
    if "libqtiff.so" not in str(entry[0]) and "libqtiff.so" not in str(entry[1])
]
