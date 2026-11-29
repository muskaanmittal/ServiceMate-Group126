
"""
ServiceMate - Book Catalogue Preprocessing

Group: 126
Variant: V19
Domain: Library Services

Transforms the original Kaggle book catalogue into
a cleaned dataset suitable for SQLite integration.
"""

from pathlib import Path

import pandas as pd


# --------------------------------------------------
# 1. Configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_DATA_PATH = (
    PROJECT_ROOT / "data" / "raw" / "BooksDatasetClean.csv"
)

OUTPUT_DATA_PATH = (
    PROJECT_ROOT / "data" / "processed" / "books.csv"
)

REFERENCE_YEAR = 2026

COLUMN_MAPPING = {
    "Title": "title",
    "Authors": "authors",
    "Description": "description",
    "Category": "category",
    "Publisher": "publisher",
    "Publish Date (Year)": "publish_year"
}

INVALID_TEXT_VALUES = {
    "",
    "unknown",
    "n/a",
    "none",
    "nan",
    "null"
}


# --------------------------------------------------
# 2. Load the original dataset
# --------------------------------------------------

def load_data(file_path):
    """Load and check the original catalogue."""

    if not file_path.exists():
        raise FileNotFoundError(
            f"Dataset not found: {file_path}"
        )

    df = pd.read_csv(file_path, low_memory=False)

    missing_columns = set(COLUMN_MAPPING) - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Required columns missing: {missing_columns}"
        )

    print(f"Original records: {len(df):,}")
    print(f"Original columns: {len(df.columns)}")

    return df


# --------------------------------------------------
# 3. Select and rename relevant columns
# --------------------------------------------------

def select_columns(df):
    """Retain attributes relevant to library services."""

    return (
        df[list(COLUMN_MAPPING.keys())]
        .rename(columns=COLUMN_MAPPING)
        .copy()
    )


# --------------------------------------------------
# 4. Clean text fields
# --------------------------------------------------

def clean_text(series):
    """Normalise whitespace and missing placeholders."""

    series = (
        series.astype("string")
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )

    invalid_mask = (
        series.str.lower().isin(INVALID_TEXT_VALUES)
    )

    return series.mask(invalid_mask, pd.NA)


def clean_text_columns(df):
    """Apply text cleaning to catalogue attributes."""

    text_columns = [
        "title",
        "authors",
        "description",
        "category",
        "publisher"
    ]

    for column in text_columns:
        df[column] = clean_text(df[column])

    return df


# --------------------------------------------------
# 5. Clean author information
# --------------------------------------------------

def clean_authors(df):
    """Remove author prefixes and invalid placeholders."""

    df["authors"] = (
        df["authors"]
        .str.replace(
            r"^By(?:\s+|$)",
            "",
            regex=True,
            case=False
        )
        .str.strip()
    )

    df["authors"] = clean_text(df["authors"])

    print(
        "Missing authors after cleaning:",
        df["authors"].isna().sum()
    )

    return df


# --------------------------------------------------
# 6. Clean category information
# --------------------------------------------------

def clean_categories(df):
    """Preserve detailed categories and extract hierarchy."""

    df["category"] = (
        df["category"]
        .str.replace(r"\s*,\s*", ", ", regex=True)
        .str.strip(" ,")
    )

    df["category"] = clean_text(df["category"])

    category_parts = df["category"].str.split(
        ", ",
        n=1,
        expand=True
    ).reindex(columns=[0, 1])

    df["primary_category"] = (
        category_parts[0]
        .astype("string")
        .fillna("Unknown")
    )

    df["subcategory"] = (
        category_parts[1].astype("string")
    )

    print(
        "Records with unknown categories:",
        df["primary_category"].eq("Unknown").sum()
    )

    return df


# --------------------------------------------------
# 7. Validate publication years
# --------------------------------------------------

def clean_publish_year(df):
    """Convert invalid publication years to missing values."""

    years = pd.to_numeric(
        df["publish_year"],
        errors="coerce"
    )

    invalid_mask = (
        years.isna()
        | ~years.between(1, REFERENCE_YEAR)
        | years.mod(1).ne(0)
    )

    print(
        "Missing or invalid publication years:",
        invalid_mask.sum()
    )

    df["publish_year"] = (
        years.mask(invalid_mask)
        .astype("Int64")
    )

    return df


# --------------------------------------------------
# 8. Remove records without usable titles
# --------------------------------------------------

def remove_invalid_titles(df):
    """A usable title is essential for book identification."""

    before_count = len(df)

    df = df.dropna(subset=["title"]).copy()

    print(
        "Records removed due to missing titles:",
        before_count - len(df)
    )

    return df


# --------------------------------------------------
# 9. Remove redundant catalogue records
# --------------------------------------------------

def remove_duplicates(df):
    """
    Remove equivalent operational catalogue records
    while preserving potentially different editions.
    """

    before_count = len(df)

    comparison_columns = [
        "title",
        "authors",
        "publisher",
        "publish_year",
        "category",
        "description"
    ]

    comparison = df[comparison_columns].copy()

    for column in comparison.select_dtypes(
        include=["string", "object"]
    ).columns:
        comparison[column] = (
            comparison[column].str.casefold()
        )

    # Avoid merging records with missing bibliographic
    # identifiers because their identity is uncertain.

    complete_identity = df[
        ["title", "authors", "publisher", "publish_year"]
    ].notna().all(axis=1)

    duplicate_mask = pd.Series(False, index=df.index)

    duplicate_mask.loc[complete_identity] = (
        comparison.loc[complete_identity]
        .duplicated(keep="first")
    )

    df = df.loc[~duplicate_mask].copy()

    print(
        "Redundant catalogue records removed:",
        before_count - len(df)
    )

    return df


# --------------------------------------------------
# 10. Generate unique book identifiers
# --------------------------------------------------

def generate_book_ids(df):
    """Assign reproducible IDs for the same cleaned input."""

    df = df.sort_values(
        by=["title", "authors", "publish_year", "publisher"],
        na_position="last",
        kind="stable"
    ).reset_index(drop=True)

    df.insert(
        0,
        "book_id",
        [
            f"B{i:06d}"
            for i in range(1, len(df) + 1)
        ]
    )

    return df


# --------------------------------------------------
# 11. Validate the cleaned catalogue
# --------------------------------------------------

def validate_catalogue(df):
    """Check essential catalogue quality constraints."""

    if df.empty:
        raise ValueError("Cleaned catalogue is empty")

    if df["book_id"].isna().any():
        raise ValueError("Missing book IDs detected")

    if not df["book_id"].is_unique:
        raise ValueError("Duplicate book IDs detected")

    if df["title"].isna().any():
        raise ValueError("Missing book titles detected")

    if df["primary_category"].isna().any():
        raise ValueError("Missing primary categories")

    valid_years = df["publish_year"].dropna()

    if not valid_years.between(1, REFERENCE_YEAR).all():
        raise ValueError("Invalid publication years detected")

    print("Catalogue validation passed")


# --------------------------------------------------
# 12. Export cleaned data
# --------------------------------------------------

def save_catalogue(df, output_path):
    """Save the processed catalogue as a CSV file."""

    final_columns = [
        "book_id",
        "title",
        "authors",
        "description",
        "category",
        "primary_category",
        "subcategory",
        "publisher",
        "publish_year"
    ]

    df = df[final_columns]

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    df.to_csv(
        output_path,
        index=False,
        encoding="utf-8"
    )

    print(f"\nCleaned catalogue saved to: {output_path}")

    return df


# --------------------------------------------------
# 13. Main preprocessing pipeline
# --------------------------------------------------

def main():

    print("=" * 55)
    print("ServiceMate - Book Catalogue Preprocessing")
    print("=" * 55)

    df = load_data(RAW_DATA_PATH)

    original_count = len(df)

    df = select_columns(df)
    df = clean_text_columns(df)
    df = clean_authors(df)
    df = clean_categories(df)
    df = clean_publish_year(df)
    df = remove_invalid_titles(df)
    df = remove_duplicates(df)
    df = generate_book_ids(df)

    validate_catalogue(df)

    df = save_catalogue(df, OUTPUT_DATA_PATH)

    print("\nPreprocessing Summary")
    print("-" * 55)

    print(f"Original records: {original_count:,}")
    print(f"Final records: {len(df):,}")
    print(f"Records removed: {original_count - len(df):,}")
    print(f"Final columns: {len(df.columns)}")

    print("\nMissing values after preprocessing:")
    print(df.isna().sum())

    print("\nTop 10 primary categories:")
    print(df["primary_category"].value_counts().head(10))

    print("\nSample cleaned records:")

    print(
        df[
            [
                "book_id",
                "title",
                "authors",
                "primary_category",
                "publish_year"
            ]
        ].head().to_string(index=False)
    )

    print("\nPreprocessing completed successfully.")


if __name__ == "__main__":
    main()
