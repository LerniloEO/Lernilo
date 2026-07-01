import sys
from pathlib import Path

DEFAULT_SUFFIXES = {".py", ".md", ".js", ".toml"}

GROUPS = ("lernilo", "lernilo_cli", "docs", "scripts")


def list_grouped_file_lengths(base_path: Path, valid_suffixes=None):
    if valid_suffixes is None:
        valid_suffixes = DEFAULT_SUFFIXES

    for group_name in GROUPS:
        group_path = base_path / group_name
        if not group_path.exists():
            continue

        lines = []
        for path in group_path.rglob("*"):
            if path.is_file() and path.suffix in valid_suffixes:
                lines.append(len(path.read_text("utf-8").splitlines()))

        if lines:
            print(f"{group_name}/ {sum(lines)}")


def main():
    path = Path.cwd()
    if len(sys.argv) > 1:
        list_grouped_file_lengths(path, sys.argv[1:])
    else:
        list_grouped_file_lengths(path)


if __name__ == '__main__':
    main()
