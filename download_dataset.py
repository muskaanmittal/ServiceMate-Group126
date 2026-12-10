from pathlib import Path
from urllib.request import urlretrieve

BOOKS_PATH = (
    Path(__file__).resolve().parent
    / "data"
    / "processed"
    / "books.csv"
)

DATASET_URL = (
    "https://raw.githubusercontent.com/"
    "muskaanmittal/ServiceMate-Group126/"
    "assignment-1/data/processed/books.csv"
)


def download_dataset():
    if BOOKS_PATH.exists():
        print("Book catalogue already exists.")
        return

    BOOKS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = BOOKS_PATH.with_suffix(".tmp")

    print("Downloading the complete book catalogue...")

    try:
        urlretrieve(DATASET_URL, temp_path)
        temp_path.replace(BOOKS_PATH)

        print("Dataset downloaded successfully.")
        print(f"Saved to: {BOOKS_PATH}")

    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    download_dataset()
