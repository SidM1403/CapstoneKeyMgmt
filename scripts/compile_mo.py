"""Pure-Python GNU gettext .po to .mo compiler for environments without msgfmt."""

from __future__ import annotations

import array
import ast
import pathlib
import struct


def compile_po_to_mo(po_path: pathlib.Path, mo_path: pathlib.Path) -> None:
    """Compile a UTF-8 .po message catalog into a GNU gettext .mo binary."""
    messages: dict[str, str] = {}
    current_id: list[str] = []
    current_str: list[str] = []
    section: str | None = None

    def flush() -> None:
        if current_id or current_str:
            msgid = "".join(current_id)
            msgstr = "".join(current_str)
            if msgstr or msgid == "":
                messages[msgid] = msgstr
        current_id.clear()
        current_str.clear()

    for raw_line in po_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("msgid "):
            flush()
            section = "id"
            current_id.append(ast.literal_eval(line[6:].strip()))
        elif line.startswith("msgstr "):
            section = "str"
            current_str.append(ast.literal_eval(line[7:].strip()))
        elif line.startswith('"'):
            fragment = ast.literal_eval(line)
            if section == "id":
                current_id.append(fragment)
            elif section == "str":
                current_str.append(fragment)
    flush()

    keys = sorted(messages.keys())
    offsets: list[tuple[int, int, int, int]] = []
    ids = b""
    strs = b""
    for key in keys:
        k_bytes = key.encode("utf-8")
        v_bytes = messages[key].encode("utf-8")
        offsets.append((len(ids), len(k_bytes), len(strs), len(v_bytes)))
        ids += k_bytes + b"\x00"
        strs += v_bytes + b"\x00"

    keystart = 7 * 4 + 16 * len(keys)
    valuestart = keystart + len(ids)
    koffsets: list[int] = []
    voffsets: list[int] = []
    for o1, l1, o2, l2 in offsets:
        koffsets.extend([l1, o1 + keystart])
        voffsets.extend([l2, o2 + valuestart])
    table = koffsets + voffsets
    output = (
        struct.pack(
            "Iiiiiii",
            0x950412DE,
            0,
            len(keys),
            7 * 4,
            7 * 4 + len(keys) * 8,
            0,
            0,
        )
        + array.array("i", table).tobytes()
        + ids
        + strs
    )
    mo_path.parent.mkdir(parents=True, exist_ok=True)
    mo_path.write_bytes(output)


def main() -> None:
    """Compile all django.po catalogs under locale/."""
    root = pathlib.Path(__file__).resolve().parent.parent / "locale"
    for po_file in sorted(root.glob("*/LC_MESSAGES/django.po")):
        mo_file = po_file.with_suffix(".mo")
        compile_po_to_mo(po_file, mo_file)
        print(f"Compiled {mo_file.relative_to(root.parent)}")


if __name__ == "__main__":
    main()
