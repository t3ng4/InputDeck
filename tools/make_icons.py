import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
OUT = ROOT / "inputdeck" / "data" / "icons"
SIZES = (16, 22, 24, 32, 48, 64, 96, 128, 256, 512)


def render(source: Path, size: int, target: Path) -> None:
    subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", str(target), str(source)],
                   check=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        render(TOOLS / ("icon-small.svg" if size < 32 else "icon.svg"), size, OUT / f"inputdeck-{size}.png")
    render(TOOLS / "icon.svg", 1024, TOOLS / "icon-master.png")
    print("wrote", ", ".join(str(s) for s in SIZES))


if __name__ == "__main__":
    main()
