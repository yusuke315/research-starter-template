"""配布リストに明記した合成例と採用記録を、ルート相対のパスでZIPに保存する。"""

from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "experiments/distribution-files.txt"
OUTPUT = ROOT / "dist/research-starter.zip"


def package():
    paths = INVENTORY.read_text(encoding="utf-8").splitlines()
    OUTPUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as folder:
        staged = Path(folder) / OUTPUT.name
        with ZipFile(staged, "w", compression=ZIP_DEFLATED) as archive:
            for name in paths:
                source = ROOT / name
                if not source.is_file() or source.resolve() != source or Path(name).is_absolute():
                    raise ValueError(f"expected a project file: {name}")
                archive.write(source, name)
        staged.replace(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    package()
