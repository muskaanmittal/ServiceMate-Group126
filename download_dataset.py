from pathlib import Path
from urllib.request import urlretrieve
import hashlib
import json

ROOT = Path(__file__).resolve().parent

BOOKS_PATH = ROOT / "data/processed/books.csv"

MANIFEST_PATH = ROOT / "evaluation/baseline_manifest.json"

DATASET_URL = (
    "https://raw.githubusercontent.com/"
    "muskaanmittal/ServiceMate-Group126/"
    "assignment-1/data/processed/books.csv"
)


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def restore_checksum(data, expected):
    if checksum(data) == expected:
        return data

    lf_data = data.replace(b"\r\n", b"\n")
    crlf_data = lf_data.replace(b"\n", b"\r\n")

    for candidate in (lf_data, crlf_data):
        if checksum(candidate) == expected:
            return candidate

    raise ValueError(
        "Original checksum could not be restored."
    )


def download_dataset():
    manifest = json.loads(
        MANIFEST_PATH.read_text(encoding="utf-8")
    )

    if not BOOKS_PATH.exists():
        BOOKS_PATH.parent.mkdir(
            parents=True, exist_ok=True
        )

        temp_path = BOOKS_PATH.with_suffix(".tmp")

        try:
            print("Downloading complete book catalogue...")

            urlretrieve(DATASET_URL, temp_path)

            expected = manifest["sha256"][
                "data\\processed\\books.csv"
            ]

            data = restore_checksum(
                temp_path.read_bytes(), expected
            )

            temp_path.write_bytes(data)
            temp_path.replace(BOOKS_PATH)

        finally:
            temp_path.unlink(missing_ok=True)

    print("\nValidating all baseline files...")

    for relative_path, expected in manifest["sha256"].items():

        path = ROOT / relative_path.replace("\\", "/")

        if not path.exists():
            raise FileNotFoundError(path)

        original = path.read_bytes()

        try:
            restored = restore_checksum(
                original, expected
            )
        except ValueError as exc:
            raise ValueError(
                f"Checksum mismatch: {relative_path}"
            ) from exc

        if restored != original:
            path.write_bytes(restored)
            print(f"RESTORED: {relative_path}")
        else:
            print(f"PASS: {relative_path}")

    print("\nAll baseline checksums validated successfully.")


if __name__ == "__main__":
    download_dataset()
