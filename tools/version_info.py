"""Generate a PyInstaller VSVersionInfo file from core/updates.py and tools/desktop_release.py."""
from __future__ import annotations

import ast
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def read_constants(path: Path, keys: tuple[str, ...]) -> dict[str, str]:
    values: dict[str, str] = {}
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = getattr(node.targets[0], "id", None)
            if name in keys:
                values[name] = ast.literal_eval(node.value)
    missing = set(keys) - set(values)
    if missing:
        raise ValueError(f"Missing constants in {path}: {sorted(missing)}")
    return values


def render(version: str, product: str, exe: str) -> str:
    parts = tuple(int(part) for part in version.split("."))
    if len(parts) != 3 or any(p < 0 or p > 65535 for p in parts):
        raise ValueError(f"Expected a three-part version, got {version!r}")
    internal = exe[:-4] if exe.lower().endswith(".exe") else exe
    ver_quad = (parts[0], parts[1], parts[2], 0)
    return (
        "VSVersionInfo(\n"
        "  ffi=FixedFileInfo(\n"
        f"    filevers={ver_quad},\n"
        f"    prodvers={ver_quad},\n"
        "    mask=0x3F,\n"
        "    flags=0x0,\n"
        "    OS=0x40004,\n"
        "    fileType=0x1,\n"
        "    subtype=0x0,\n"
        "    date=(0, 0),\n"
        "  ),\n"
        "  kids=[\n"
        "    StringFileInfo([\n"
        "      StringTable(\n"
        "        '040904B0',\n"
        "        [\n"
        "          StringStruct('CompanyName', 'Limdex'),\n"
        f"          StringStruct('FileDescription', {product!r}),\n"
        f"          StringStruct('FileVersion', {version + '.0'!r}),\n"
        f"          StringStruct('InternalName', {internal!r}),\n"
        "          StringStruct('LegalCopyright', 'Copyright (c) Limdex contributors. MIT License.'),\n"
        f"          StringStruct('OriginalFilename', {exe!r}),\n"
        f"          StringStruct('ProductName', {product!r}),\n"
        f"          StringStruct('ProductVersion', {version!r}),\n"
        "        ],\n"
        "      )\n"
        "    ]),\n"
        "    VarFileInfo([VarStruct('Translation', [0x0409, 1200])]),\n"
        "  ],\n"
        ")\n"
    )


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "version_info.txt"
    version = read_constants(ROOT / "core" / "updates.py", ("VERSION",))["VERSION"]
    trade = (ROOT / "scripts" / "package_app.py").is_file()
    exe = "UnifiedApp.exe" if trade else "RolimonsApp.exe"
    product = "Limdex Trades" if trade else "Limdex Market"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(version, product, exe), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
