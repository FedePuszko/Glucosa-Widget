"""Genera el archivo de metadatos de version (recurso VERSIONINFO) que PyInstaller
incrusta en glucosa_widget.exe.

Uso:
    python installer/make_version_info.py 1.2.3 version_info.txt

SignPath exige que los binarios firmados tengan el nombre del producto igual al del
proyecto y la misma estructura de version en cada compilacion.
"""
import re
import sys

PRODUCT = "Glucosa-Widget"
COMPANY = "Fede Puszko"
DESCRIPTION = "Widget de escritorio para ver la glucemia desde LibreLinkUp"
COPYRIGHT = "Copyright (c) 2026 Fede Puszko"
INTERNAL_NAME = "glucosa_widget"
ORIGINAL_FILENAME = "glucosa_widget.exe"


def numeric_version(texto):
    """'1.2.3' -> (1, 2, 3, 0). Cualquier sufijo ('-dev', '-rc1') se ignora."""
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", texto)
    nums = tuple(int(x) for x in m.groups()) if m else (0, 0, 0)
    return nums + (0,)


def build(version_text):
    v = numeric_version(version_text)
    dotted = ".".join(str(n) for n in v)
    strings = [
        ("CompanyName", COMPANY),
        ("FileDescription", DESCRIPTION),
        ("FileVersion", dotted),
        ("InternalName", INTERNAL_NAME),
        ("LegalCopyright", COPYRIGHT),
        ("OriginalFilename", ORIGINAL_FILENAME),
        ("ProductName", PRODUCT),
        ("ProductVersion", dotted),
    ]
    filas = ",\n".join(f"        StringStruct({k!r}, {val!r})" for k, val in strings)
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={v!r},
    prodvers={v!r},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
{filas}
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Uso: make_version_info.py <version> <archivo_salida>")
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(build(sys.argv[1]))
