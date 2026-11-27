"""
Data cleaning, feature engineering, and analytical engine for the Amazon Products Dashboard.

All metrics, distributions, sentiment scores, and business insights are computed
dynamically from the raw CSV dataset using Pandas and NumPy without mutating
the source file.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


# Curated e-commerce review sentiment lexicons with negation support
POSITIVE_WORDS = {
    "good", "great", "best", "excellent", "awesome", "amazing", "nice", "love",
    "loved", "loving", "fast", "quick", "durable", "sturdy", "reliable", "worth",
    "satisfied", "happy", "perfect", "super", "superb", "smooth", "clean", "easy",
    "comfortable", "compact", "powerful", "bright", "clear", "solid", "value",
    "recommend", "recommended", "fine", "working", "works", "original", "genuine",
    "affordable", "efficient", "impressive", "fantastic", "wonderful", "brilliant",
    "quality", "strong", "stable", "helpful", "decent", "pleasant", "neat",
}

NEGATIVE_WORDS = {
    "bad", "worst", "poor", "slow", "faulty", "defective", "broken", "waste",
    "disappointed", "disappointing", "useless", "cheap", "pathetic", "horrible",
    "terrible", "awful", "issue", "issues", "problem", "problems", "stopped",
    "stop", "fails", "failed", "fail", "missing", "damaged", "damage", "leak",
    "leaking", "heating", "overheating", "hot", "noise", "noisy", "loose",
    "weak", "fragile", "hard", "difficult", "delay", "delayed", "refund",
    "return", "returned", "fake", "duplicate", "complains", "complaint", "lag",
    "lagging", "hang", "hanging", "dead", "burn", "burnt", "incompatible",
    "uncomfortable", "average", "mediocre", "overpriced", "regret", "flimsy",
}

NEGATIONS = {"not", "no", "never", "neither", "nor", "hardly", "barely", "dont", "don't", "didnt", "didn't", "doesnt", "doesn't", "isnt", "isn't", "wasnt", "wasn't", "cant", "can't", "wont", "won't"}

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "was", "are", "but", "have",
    "has", "had", "not", "you", "your", "from", "they", "very", "just", "all",
    "can", "will", "its", "it's", "one", "out", "use", "used", "using", "also",
    "after", "only", "when", "then", "than", "more", "much", "well", "too",
    "really", "product", "amazon", "bought", "buy", "got", "get", "like", "been",
    "would", "could", "there", "their", "what", "which", "about", "some", "even",
    "time", "days", "month", "months", "year", "years", "price", "money",
}


def format_category_label(raw_cat: str) -> str:
    """Insert readable spaces around '&' and CamelCase boundaries in Amazon category names."""
    if not isinstance(raw_cat, str) or not raw_cat:
        return "Uncategorized"
    spaced = raw_cat.replace("&", " & ")
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", spaced)
    spaced = re.sub(r"\s+", " ", spaced).strip()
    return spaced


def score_text_sentiment(text: str) -> Tuple[float, str, int, int]:
    """
    Compute a deterministic negation-aware sentiment score in [-1.0, 1.0].

    Returns:
        (compound_score, label ['Positive' | 'Neutral' | 'Negative'], pos_hits, neg_hits)
    """
    if not isinstance(text, str) or not text.strip():
        return 0.0, "Neutral", 0, 0

    tokens = re.findall(r"[a-z']+", text.lower())
    if not tokens:
        return 0.0, "Neutral", 0, 0

    pos_score = 0.0
    neg_score = 0.0
    pos_hits = 0
    neg_hits = 0

    for idx, token in enumerate(tokens):
        # Check up to 2 preceding tokens for negation ("not very good", "no complains")
        window = tokens[max(0, idx - 2):idx]
        negated = any(w in NEGATIONS for w in window)

        if token in POSITIVE_WORDS:
            if negated:
                neg_score += 1.0
                neg_hits += 1
            else:
                pos_score += 1.0
                pos_hits += 1
        elif token in NEGATIVE_WORDS:
            if negated:
                # e.g., "no complains", "not bad"
                pos_score += 0.6
                pos_hits += 1
            else:
                neg_score += 1.0
                neg_hits += 1

    total_hits = pos_score + neg_score
    if total_hits == 0:
        return 0.0, "Neutral", 0, 0

    compound = float(np.clip((pos_score - neg_score) / (total_hits + 1.5), -1.0, 1.0))
    if compound >= 0.12:
        label = "Positive"
    elif compound <= -0.05:
        label = "Negative"
    else:
        label = "Neutral"
    return round(compound, 4), label, pos_hits, neg_hits


def _clean_currency(series: pd.Series) -> pd.Series:
    """Strip currency symbols, commas, and whitespace from price strings and coerce to float."""
    cleaned = series.astype(str).str.replace(r"[₹$€£,\s]", "", regex=True)
    return pd.to_numeric(cleaned, errors="coerce")


def _clean_percentage(series: pd.Series) -> pd.Series:
    """Strip '%' and whitespace from discount strings and coerce to float."""
    cleaned = series.astype(str).str.replace(r"[%\s]", "", regex=True)
    return pd.to_numeric(cleaned, errors="coerce")


def _clean_rating_count(series: pd.Series) -> pd.Series:
    """Remove thousands separators from rating counts and coerce to numeric float."""
    cleaned = series.astype(str).str.replace(r"[,\s]", "", regex=True)
    return pd.to_numeric(cleaned, errors="coerce")


def clean_amazon_dataframe(df_raw: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Clean raw Amazon dataset without deleting valid or duplicate records.

    Steps performed:
      1. Copy raw DataFrame so original data remains untouched.
      2. Clean currency symbols/commas from discounted_price and actual_price.
      3. Convert discount_percentage, rating, and rating_count into numeric values.
      4. Compute savings_amount and derived discount verification.
      5. Split hierarchical '|' categories into Level 1, Level 2, Level 3, leaf, and depth.
      6. Investigate and flag duplicate product_id rows without dropping them.
      7. Score combined review titles and content for sentiment analysis.
    """
    df = df_raw.copy()
    raw_row_count = int(len(df))

    # 1. Numeric conversions for prices, discount, rating, and rating_count
    df["discounted_price_num"] = _clean_currency(df["discounted_price"])
    df["actual_price_num"] = _clean_currency(df["actual_price"])
    df["discount_pct_num"] = _clean_percentage(df["discount_percentage"])

    # Coerce non-numeric rating values (such as '|') to NaN
    raw_invalid_rating_mask = pd.to_numeric(df["rating"], errors="coerce").isna()
    df["rating_num"] = pd.to_numeric(df["rating"], errors="coerce")

    df["rating_count_num"] = _clean_rating_count(df["rating_count"])

    # Derived financial fields
    df["savings_amount"] = (df["actual_price_num"] - df["discounted_price_num"]).clip(lower=0)
    df["computed_discount_pct"] = np.where(
        df["actual_price_num"] > 0,
        np.round(((df["actual_price_num"] - df["discounted_price_num"]) / df["actual_price_num"]) * 100, 1),
        0.0,
    )

    # 2. Handle missing text fields safely without distorting numeric aggregates
    text_cols = [
        "product_name", "category", "about_product",
        "user_id", "user_name", "review_id", "review_title", "review_content",
        "img_link", "product_link",
    ]
    for col in text_cols:
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str).str.strip()

    # 3. Split hierarchical category strings ("A|B|C|...") into meaningful levels
    split_cats = df["category"].str.split("|")
    df["category_level_1"] = split_cats.apply(lambda parts: parts[0].strip() if len(parts) >= 1 and parts[0].strip() else "Uncategorized")
    df["category_level_2"] = split_cats.apply(lambda parts: parts[1].strip() if len(parts) >= 2 and parts[1].strip() else "General")
    df["category_level_3"] = split_cats.apply(lambda parts: parts[2].strip() if len(parts) >= 3 and parts[2].strip() else "General")
    df["category_leaf"] = split_cats.apply(lambda parts: parts[-1].strip() if parts and parts[-1].strip() else "Uncategorized")
    df["category_depth"] = split_cats.apply(lambda parts: len([p for p in parts if p.strip()]))

    df["category_l1_label"] = df["category_level_1"].apply(format_category_label)
    df["category_l2_label"] = df["category_level_2"].apply(format_category_label)
    df["category_leaf_label"] = df["category_leaf"].apply(format_category_label)

    # 4. Investigate duplicate product_ids without deleting valid records
    pid_counts = df["product_id"].value_counts()
    df["product_id_occurrences"] = df["product_id"].map(pid_counts).astype(int)
    df["is_duplicate_product_id"] = df["product_id_occurrences"] > 1
    df["duplicate_sequence"] = df.groupby("product_id").cumcount() + 1

    # Inspect which columns actually differ inside duplicate product_id groups
    dup_groups = df[df["is_duplicate_product_id"]].groupby("product_id")
    differing_columns: Dict[str, int] = {}
    inspect_cols = [
        "product_name", "category", "discounted_price_num", "actual_price_num",
        "discount_pct_num", "rating_num", "rating_count_num", "review_content",
        "img_link", "product_link",
    ]
    for col in inspect_cols:
        diff_count = int((dup_groups[col].nunique(dropna=False) > 1).sum())
        if diff_count > 0:
            differing_columns[col] = diff_count

    # 5. Review sentiment scoring on combined review titles + content
    combined_reviews = (df["review_title"] + " " + df["review_content"]).str.strip()
    sentiment_tuples = combined_reviews.apply(score_text_sentiment)
    df["sentiment_score"] = [s[0] for s in sentiment_tuples]
    df["sentiment_label"] = [s[1] for s in sentiment_tuples]
    df["positive_term_hits"] = [s[2] for s in sentiment_tuples]
    df["negative_term_hits"] = [s[3] for s in sentiment_tuples]
    df["review_char_length"] = df["review_content"].str.len()
    df["review_snippet_count"] = df["review_id"].apply(
        lambda s: len([x for x in s.split(",") if x.strip()]) if s else 0
    )

    # Build transparent data cleaning & quality report
    cleaning_report: Dict[str, Any] = {
        "raw_rows": raw_row_count,
        "cleaned_rows": int(len(df)),
        "unique_product_ids": int(df["product_id"].nunique()),
        "duplicate_product_id_groups": int((pid_counts > 1).sum()),
        "extra_duplicate_rows": int(raw_row_count - df["product_id"].nunique()),
        "duplicate_differing_columns": differing_columns,
        "invalid_ratings_coerced": int(raw_invalid_rating_mask.sum()),
        "missing_rating_count_rows": int(df["rating_count_num"].isna().sum()),
        "missing_discounted_price": int(df["discounted_price_num"].isna().sum()),
        "missing_actual_price": int(df["actual_price_num"].isna().sum()),
        "category_l1_count": int(df["category_level_1"].nunique()),
        "category_full_path_count": int(df["category"].nunique()),
        "category_min_depth": int(df["category_depth"].min()),
        "category_max_depth": int(df["category_depth"].max()),
    }

    return df, cleaning_report


def _safe_float(val: Any, decimals: int = 2) -> Optional[float]:
    """Convert NumPy/Pandas scalar to Python float or None if NaN."""
    if val is None or (isinstance(val, float) and np.isnan(val)) or pd.isna(val):
        return None
    return round(float(val), decimals)


def _safe_int(val: Any) -> int:
    """Convert NumPy/Pandas scalar to Python int, returning 0 if NaN."""
    if val is None or pd.isna(val):
        return 0
    return int(round(float(val)))


class AmazonAnalyzer:
    """Stateful analytics service backed by cleaned Pandas DataFrame."""

    def __init__(self, csv_path: str) -> None:
        if not os.path.exists(csv_path):
            raise FileNotFoundError(f"Dataset not found at: {csv_path}")

        self.csv_path = csv_path
        self.raw_df = pd.read_csv(csv_path, encoding="utf-8", dtype=str)
        self.df, self.cleaning_report = clean_amazon_dataframe(self.raw_df)

    def _deduplicate_df(self, frame: pd.DataFrame) -> pd.DataFrame:
        """
        Return one representative record per unique product_id, preferring the
        listing with the highest rating_count so product rankings never double-count.
        """
        if frame.empty:
            return frame
        ordered = frame.sort_values(
            by=["rating_count_num", "rating_num", "duplicate_sequence"],
            ascending=[False, False, True],
            na_position="last",
        )
        return ordered.drop_duplicates(subset=["product_id"], keep="first")

    def filter_dataframe(
        self,
        category: Optional[str] = None,
        subcategory: Optional[str] = None,
        search: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        min_rating: Optional[float] = None,
        deduplicate: bool = False,
    ) -> pd.DataFrame:
        """Filter the cleaned dataset according to user-supplied query parameters."""
        filtered = self.df

        if category and category.lower() != "all":
            filtered = filtered[filtered["category_level_1"] == category]

        if subcategory and subcategory.lower() != "all":
            filtered = filtered[filtered["category_level_2"] == subcategory]

        if search and search.strip():
            term = search.strip().lower()
            mask = (
                filtered["product_name"].str.lower().str.contains(term, regex=False)
                | filtered["product_id"].str.lower().str.contains(term, regex=False)
                | filtered["category"].str.lower().str.contains(term, regex=False)
                | filtered["about_product"].str.lower().str.contains(term, regex=False)
            )
            filtered = filtered[mask]

        if min_price is not None:
            filtered = filtered[filtered["discounted_price_num"] >= min_price]

        if max_price is not None:
            filtered = filtered[filtered["discounted_price_num"] <= max_price]

        if min_rating is not None:
            filtered = filtered[filtered["rating_num"].fillna(-1) >= min_rating]

        if deduplicate:
            filtered = self._deduplicate_df(filtered)

        return filtered

    def get_filter_options(self) -> Dict[str, Any]:
        """Return category metadata, price/rating bounds, and cleaning report."""
        cat_counts = (
            self.df.groupby(["category_level_1", "category_l1_label"], as_index=False)
            .agg(
                count=("product_id", "count"),
                unique_count=("product_id", "nunique"),
            )
            .sort_values("count", ascending=False)
        )
        categories = [
            {
                "value": row["category_level_1"],
                "label": row["category_l1_label"],
                "count": int(row["count"]),
                "unique_count": int(row["unique_count"]),
            }
            for _, row in cat_counts.iterrows()
        ]
        return {
            "categories": categories,
            "price_min": _safe_float(self.df["discounted_price_num"].min(), 0),
            "price_max": _safe_float(self.df["discounted_price_num"].max(), 0),
            "rating_min": _safe_float(self.df["rating_num"].min(), 1),
            "rating_max": _safe_float(self.df["rating_num"].max(), 1),
            "cleaning_report": self.cleaning_report,
        }

    def get_overview_data(
        self,
        category: Optional[str] = None,
        deduplicate: bool = False,
    ) -> Dict[str, Any]:
        """Compute Overview KPIs and chart series for the filtered dataset."""
        frame = self.filter_dataframe(category=category, deduplicate=deduplicate)

        if frame.empty:
            return {
                "kpis": {
                    "total_products": 0,
                    "unique_products": 0,
                    "total_categories": 0,
                    "total_subcategories": 0,
                    "avg_rating": 0.0,
                    "avg_discount": 0.0,
                    "avg_price": 0.0,
                    "median_price": 0.0,
                    "total_rating_count": 0,
                },
                "charts": {},
                "top_products": [],
                "cleaning_report": self.cleaning_report,
            }

        # Dynamic KPIs computed strictly from Pandas/NumPy
        kpis = {
            "total_products": int(len(frame)),
            "unique_products": int(frame["product_id"].nunique()),
            "total_categories": int(frame["category_level_1"].nunique()),
            "total_subcategories": int(frame["category"].nunique()),
            "avg_rating": _safe_float(frame["rating_num"].mean(), 2) or 0.0,
            "avg_discount": _safe_float(frame["discount_pct_num"].mean(), 1) or 0.0,
            "avg_price": _safe_float(frame["discounted_price_num"].mean(), 2) or 0.0,
            "median_price": _safe_float(frame["discounted_price_num"].median(), 2) or 0.0,
            "total_rating_count": _safe_int(frame["rating_count_num"].sum()),
        }

        # Category breakdowns (Level 1 if unfiltered, Level 2 if filtered to a single category)
        use_l2 = bool(category and category.lower() != "all")
        group_col = "category_l2_label" if use_l2 else "category_l1_label"

        cat_agg = (
            frame.groupby(group_col, as_index=False)
            .agg(
                product_count=("product_id", "count"),
                unique_count=("product_id", "nunique"),
                avg_rating=("rating_num", "mean"),
                avg_discount=("discount_pct_num", "mean"),
                avg_price=("discounted_price_num", "mean"),
            )
            .sort_values("product_count", ascending=False)
        )
        if use_l2:
            cat_agg = cat_agg.head(12)

        products_by_category = {
            "labels": cat_agg[group_col].tolist(),
            "counts": [int(v) for v in cat_agg["product_count"].tolist()],
            "unique_counts": [int(v) for v in cat_agg["unique_count"].tolist()],
            "level": "Subcategory" if use_l2 else "Category",
        }

        rating_sorted = cat_agg.dropna(subset=["avg_rating"]).sort_values("avg_rating", ascending=False)
        avg_rating_by_category = {
            "labels": rating_sorted[group_col].tolist(),
            "avg_ratings": [round(float(v), 2) for v in rating_sorted["avg_rating"].tolist()],
            "counts": [int(v) for v in rating_sorted["product_count"].tolist()],
        }

        # Price distribution across meaningful INR brackets
        price_bins = [0, 500, 1000, 2500, 5000, 15000, np.inf]
        price_labels = ["< ₹500", "₹500–999", "₹1K–2.5K", "₹2.5K–5K", "₹5K–15K", "₹15K+"]
        price_binned = pd.cut(
            frame["discounted_price_num"],
            bins=price_bins,
            labels=price_labels,
            right=False,
        )
        price_counts = price_binned.value_counts().reindex(price_labels, fill_value=0)
        price_distribution = {
            "labels": price_labels,
            "counts": [int(v) for v in price_counts.tolist()],
            "raw_values": [round(float(v), 2) for v in frame["discounted_price_num"].dropna().tolist()],
        }

        # Discount distribution across percentage bands
        disc_bins = [0, 20, 40, 60, 80, 101]
        disc_labels = ["0–19%", "20–39%", "40–59%", "60–79%", "80–100%"]
        disc_binned = pd.cut(
            frame["discount_pct_num"],
            bins=disc_bins,
            labels=disc_labels,
            right=False,
        )
        disc_counts = disc_binned.value_counts().reindex(disc_labels, fill_value=0)
        discount_distribution = {
            "labels": disc_labels,
            "counts": [int(v) for v in disc_counts.tolist()],
            "raw_values": [round(float(v), 1) for v in frame["discount_pct_num"].dropna().tolist()],
        }

        # Top 10 unique products by rating_count (deduplicated so duplicate listings don't repeat)
        deduped = self._deduplicate_df(frame)
        top10_df = deduped.dropna(subset=["rating_count_num"]).sort_values(
            by=["rating_count_num", "rating_num"], ascending=[False, False]
        ).head(10)

        top_products = [
            {
                "product_id": row["product_id"],
                "product_name": row["product_name"],
                "short_name": (row["product_name"][:48] + "...") if len(row["product_name"]) > 48 else row["product_name"],
                "category": row["category_l1_label"],
                "rating": _safe_float(row["rating_num"], 1),
                "rating_count": _safe_int(row["rating_count_num"]),
                "discounted_price": _safe_float(row["discounted_price_num"], 0),
                "actual_price": _safe_float(row["actual_price_num"], 0),
                "discount_percentage": _safe_float(row["discount_pct_num"], 0),
                "product_link": row["product_link"],
                "img_link": row["img_link"],
            }
            for _, row in top10_df.iterrows()
        ]

        return {
            "kpis": kpis,
            "charts": {
                "products_by_category": products_by_category,
                "avg_rating_by_category": avg_rating_by_category,
                "price_distribution": price_distribution,
                "discount_distribution": discount_distribution,
            },
            "top_products": top_products,
            "cleaning_report": self.cleaning_report,
        }

    def get_products_data(
        self,
        search: str = "",
        category: str = "all",
        sort_by: str = "rating_count",
        sort_order: str = "desc",
        min_rating: Optional[float] = None,
        deduplicate: bool = False,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]:
        """Search, filter, sort, and paginate products with rich detail fields."""
        frame = self.filter_dataframe(
            category=category,
            search=search,
            min_rating=min_rating,
            deduplicate=deduplicate,
        )

        sort_map = {
            "rating_count": "rating_count_num",
            "rating": "rating_num",
            "price": "discounted_price_num",
            "actual_price": "actual_price_num",
            "discount": "discount_pct_num",
            "name": "product_name",
        }
        sort_col = sort_map.get(sort_by, "rating_count_num")
        ascending = sort_order.lower() == "asc"

        if not frame.empty:
            frame = frame.sort_values(by=sort_col, ascending=ascending, na_position="last")

        total_matches = int(len(frame))
        per_page = max(1, min(per_page, 100))
        total_pages = max(1, int(np.ceil(total_matches / per_page)))
        page = max(1, min(page, total_pages))

        start = (page - 1) * per_page
        page_df = frame.iloc[start:start + per_page]

        items = [self._serialize_product(row) for _, row in page_df.iterrows()]

        summary = {
            "total_matches": total_matches,
            "unique_matches": int(frame["product_id"].nunique()) if not frame.empty else 0,
            "avg_price": _safe_float(frame["discounted_price_num"].mean(), 2) if not frame.empty else 0.0,
            "avg_rating": _safe_float(frame["rating_num"].mean(), 2) if not frame.empty else 0.0,
            "avg_discount": _safe_float(frame["discount_pct_num"].mean(), 1) if not frame.empty else 0.0,
        }

        return {
            "items": items,
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total_matches": total_matches,
                "total_pages": total_pages,
            },
            "summary": summary,
        }

    def compare_products(self, product_ids: List[str]) -> Dict[str, Any]:
        """Return detailed comparison metrics for selected product IDs (max 4)."""
        clean_ids = [pid.strip() for pid in product_ids if pid and pid.strip()][:4]
        if not clean_ids:
            return {"products": []}

        subset = self.df[self.df["product_id"].isin(clean_ids)]
        subset = self._deduplicate_df(subset)

        # Preserve requested order
        order_map = {pid: i for i, pid in enumerate(clean_ids)}
        subset = subset.assign(_order=subset["product_id"].map(order_map)).sort_values("_order")

        return {
            "products": [self._serialize_product(row) for _, row in subset.iterrows()]
        }

    def _serialize_product(self, row: pd.Series) -> Dict[str, Any]:
        """Serialize a DataFrame product row into a JSON-safe dictionary."""
        return {
            "product_id": row["product_id"],
            "product_name": row["product_name"],
            "category": row["category"],
            "category_l1": row["category_level_1"],
            "category_l1_label": row["category_l1_label"],
            "category_l2_label": row["category_l2_label"],
            "category_leaf_label": row["category_leaf_label"],
            "discounted_price": _safe_float(row["discounted_price_num"], 2),
            "actual_price": _safe_float(row["actual_price_num"], 2),
            "savings_amount": _safe_float(row["savings_amount"], 2),
            "discount_percentage": _safe_float(row["discount_pct_num"], 1),
            "rating": _safe_float(row["rating_num"], 1),
            "rating_count": _safe_int(row["rating_count_num"]) if pd.notna(row["rating_count_num"]) else None,
            "about_product": row["about_product"],
            "review_title": row["review_title"],
            "review_content": row["review_content"],
            "sentiment_score": _safe_float(row["sentiment_score"], 3),
            "sentiment_label": row["sentiment_label"],
            "img_link": row["img_link"],
            "product_link": row["product_link"],
            "is_duplicate_product_id": bool(row["is_duplicate_product_id"]),
            "product_id_occurrences": int(row["product_id_occurrences"]),
        }

    def get_categories_data(self, category: Optional[str] = None, deduplicate: bool = False) -> Dict[str, Any]:
        """Compute category-level and subcategory-level product, price, rating, and discount metrics."""
        frame = self.filter_dataframe(deduplicate=deduplicate)

        l1_agg = (
            frame.groupby(["category_level_1", "category_l1_label"], as_index=False)
            .agg(
                product_count=("product_id", "count"),
                unique_products=("product_id", "nunique"),
                avg_discounted_price=("discounted_price_num", "mean"),
                median_discounted_price=("discounted_price_num", "median"),
                avg_actual_price=("actual_price_num", "mean"),
                avg_rating=("rating_num", "mean"),
                avg_discount=("discount_pct_num", "mean"),
                total_rating_count=("rating_count_num", "sum"),
                avg_savings=("savings_amount", "mean"),
            )
            .sort_values("product_count", ascending=False)
        )

        categories_table = [
            {
                "category_key": r["category_level_1"],
                "category_label": r["category_l1_label"],
                "product_count": int(r["product_count"]),
                "unique_products": int(r["unique_products"]),
                "avg_discounted_price": _safe_float(r["avg_discounted_price"], 2) or 0.0,
                "median_discounted_price": _safe_float(r["median_discounted_price"], 2) or 0.0,
                "avg_actual_price": _safe_float(r["avg_actual_price"], 2) or 0.0,
                "avg_rating": _safe_float(r["avg_rating"], 2) or 0.0,
                "avg_discount": _safe_float(r["avg_discount"], 1) or 0.0,
                "total_rating_count": _safe_int(r["total_rating_count"]),
                "avg_savings": _safe_float(r["avg_savings"], 2) or 0.0,
            }
            for _, r in l1_agg.iterrows()
        ]

        # Level 2 breakdown (either for selected category or top 15 overall)
        sub_frame = frame if (not category or category.lower() == "all") else frame[frame["category_level_1"] == category]
        l2_agg = (
            sub_frame.groupby(["category_l1_label", "category_l2_label"], as_index=False)
            .agg(
                product_count=("product_id", "count"),
                avg_discounted_price=("discounted_price_num", "mean"),
                avg_rating=("rating_num", "mean"),
                avg_discount=("discount_pct_num", "mean"),
                total_rating_count=("rating_count_num", "sum"),
            )
            .sort_values("product_count", ascending=False)
            .head(15)
        )

        subcategories = [
            {
                "parent_label": r["category_l1_label"],
                "subcategory_label": r["category_l2_label"],
                "full_label": f"{r['category_l1_label']} > {r['category_l2_label']}",
                "product_count": int(r["product_count"]),
                "avg_discounted_price": _safe_float(r["avg_discounted_price"], 2) or 0.0,
                "avg_rating": _safe_float(r["avg_rating"], 2) or 0.0,
                "avg_discount": _safe_float(r["avg_discount"], 1) or 0.0,
                "total_rating_count": _safe_int(r["total_rating_count"]),
            }
            for _, r in l2_agg.iterrows()
        ]

        return {
            "categories": categories_table,
            "subcategories": subcategories,
        }

    def get_pricing_data(self, category: Optional[str] = None, deduplicate: bool = False) -> Dict[str, Any]:
        """Compute pricing analytics: actual vs discounted prices, top discounts, category discounts, and distributions."""
        frame = self.filter_dataframe(category=category, deduplicate=deduplicate)
        valid_prices = frame.dropna(subset=["actual_price_num", "discounted_price_num"])

        if valid_prices.empty:
            return {"kpis": {}, "scatter": {}, "highest_discounts": [], "category_discounts": {}, "price_boxes": []}

        # Correlation & regression trend between actual_price and discounted_price
        x_vals = valid_prices["actual_price_num"].to_numpy(dtype=float)
        y_vals = valid_prices["discounted_price_num"].to_numpy(dtype=float)
        corr = float(np.corrcoef(x_vals, y_vals)[0, 1]) if len(x_vals) > 1 else 0.0
        slope, intercept = np.polyfit(x_vals, y_vals, 1) if len(x_vals) > 1 else (1.0, 0.0)
        x_min, x_max = float(x_vals.min()), float(x_vals.max())

        scatter_points = {
            "actual_prices": [round(float(v), 2) for v in valid_prices["actual_price_num"].tolist()],
            "discounted_prices": [round(float(v), 2) for v in valid_prices["discounted_price_num"].tolist()],
            "discounts": [round(float(v), 1) for v in valid_prices["discount_pct_num"].fillna(0).tolist()],
            "ratings": [round(float(v), 1) if pd.notna(v) else None for v in valid_prices["rating_num"].tolist()],
            "names": [
                (n[:50] + "...") if len(n) > 50 else n
                for n in valid_prices["product_name"].tolist()
            ],
            "categories": valid_prices["category_l1_label"].tolist(),
            "trendline": {
                "x": [round(x_min, 2), round(x_max, 2)],
                "y": [round(float(slope * x_min + intercept), 2), round(float(slope * x_max + intercept), 2)],
                "slope": round(float(slope), 4),
                "correlation": round(corr, 4),
            },
        }

        # Highest discount products (unique by product_id)
        deduped = self._deduplicate_df(valid_prices)
        top_disc_df = deduped.sort_values(
            by=["discount_pct_num", "savings_amount", "rating_count_num"],
            ascending=[False, False, False],
            na_position="last",
        ).head(15)

        highest_discounts = [self._serialize_product(row) for _, row in top_disc_df.iterrows()]

        # Average discount by category (Level 1 or Level 2 when filtered)
        group_col = "category_l2_label" if (category and category.lower() != "all") else "category_l1_label"
        disc_cat = (
            valid_prices.groupby(group_col, as_index=False)
            .agg(
                avg_discount=("discount_pct_num", "mean"),
                median_discount=("discount_pct_num", "median"),
                max_discount=("discount_pct_num", "max"),
                avg_savings=("savings_amount", "mean"),
                count=("product_id", "count"),
            )
            .sort_values("avg_discount", ascending=False)
        )
        if category and category.lower() != "all":
            disc_cat = disc_cat.head(12)

        category_discounts = {
            "labels": disc_cat[group_col].tolist(),
            "avg_discounts": [round(float(v), 1) for v in disc_cat["avg_discount"].tolist()],
            "median_discounts": [round(float(v), 1) for v in disc_cat["median_discount"].tolist()],
            "avg_savings": [round(float(v), 2) for v in disc_cat["avg_savings"].tolist()],
            "counts": [int(v) for v in disc_cat["count"].tolist()],
        }

        # Price distribution tiers + box summary by top categories
        price_bins = [0, 500, 1000, 2500, 5000, 15000, np.inf]
        price_labels = ["< ₹500", "₹500–999", "₹1K–2.5K", "₹2.5K–5K", "₹5K–15K", "₹15K+"]
        disc_binned = pd.cut(valid_prices["discounted_price_num"], bins=price_bins, labels=price_labels, right=False)
        act_binned = pd.cut(valid_prices["actual_price_num"], bins=price_bins, labels=price_labels, right=False)

        price_distribution = {
            "labels": price_labels,
            "discounted_counts": [int(v) for v in disc_binned.value_counts().reindex(price_labels, fill_value=0).tolist()],
            "actual_counts": [int(v) for v in act_binned.value_counts().reindex(price_labels, fill_value=0).tolist()],
        }

        top_cats = valid_prices["category_l1_label"].value_counts().head(4).index.tolist()
        price_boxes = [
            {
                "category": cat_name,
                "prices": [
                    round(float(v), 2)
                    for v in valid_prices.loc[valid_prices["category_l1_label"] == cat_name, "discounted_price_num"].tolist()
                ],
            }
            for cat_name in top_cats
        ]

        kpis = {
            "avg_actual_price": _safe_float(valid_prices["actual_price_num"].mean(), 2) or 0.0,
            "avg_discounted_price": _safe_float(valid_prices["discounted_price_num"].mean(), 2) or 0.0,
            "avg_savings": _safe_float(valid_prices["savings_amount"].mean(), 2) or 0.0,
            "max_discount": _safe_float(valid_prices["discount_pct_num"].max(), 1) or 0.0,
            "median_discount": _safe_float(valid_prices["discount_pct_num"].median(), 1) or 0.0,
            "price_correlation": round(corr, 3),
        }

        return {
            "kpis": kpis,
            "scatter": scatter_points,
            "highest_discounts": highest_discounts,
            "category_discounts": category_discounts,
            "price_distribution": price_distribution,
            "price_boxes": price_boxes,
        }

    def get_reviews_data(self, category: Optional[str] = None, deduplicate: bool = False) -> Dict[str, Any]:
        """Compute rating distributions, most reviewed products, review keyword themes, and sentiment."""
        frame = self.filter_dataframe(category=category, deduplicate=deduplicate)
        if frame.empty:
            return {"kpis": {}, "rating_distribution": {}, "sentiment": {}, "keywords": {}, "most_reviewed": [], "sample_reviews": {}}

        valid_ratings = frame["rating_num"].dropna()

        # Rating bucket distribution & exact score histogram
        rating_bins = [0, 3.0, 3.5, 4.0, 4.5, 5.1]
        rating_labels = ["< 3.0", "3.0–3.4", "3.5–3.9", "4.0–4.4", "4.5–5.0"]
        rat_binned = pd.cut(valid_ratings, bins=rating_bins, labels=rating_labels, right=False)
        rat_bucket_counts = rat_binned.value_counts().reindex(rating_labels, fill_value=0)

        exact_counts = valid_ratings.round(1).value_counts().sort_index()

        # Product-level sentiment counts
        sent_counts = frame["sentiment_label"].value_counts().reindex(["Positive", "Neutral", "Negative"], fill_value=0)

        # Individual review-snippet level sentiment (splitting comma-separated review titles)
        snippet_sentiments = Counter({"Positive": 0, "Neutral": 0, "Negative": 0})
        pos_word_counts: Counter = Counter()
        neg_word_counts: Counter = Counter()
        overall_word_counts: Counter = Counter()

        for _, row in frame.iterrows():
            titles = [t.strip() for t in row["review_title"].split(",") if t.strip()]
            for t in titles:
                _, s_label, _, _ = score_text_sentiment(t)
                snippet_sentiments[s_label] += 1

            combined_tokens = re.findall(r"[a-z]{3,}", (row["review_title"] + " " + row["review_content"]).lower())
            for tok in combined_tokens:
                if tok not in STOPWORDS:
                    overall_word_counts[tok] += 1
                if tok in POSITIVE_WORDS:
                    pos_word_counts[tok] += 1
                elif tok in NEGATIVE_WORDS:
                    neg_word_counts[tok] += 1

        # Sentiment by Level-1 category
        sent_by_cat_df = (
            frame.groupby(["category_l1_label", "sentiment_label"])
            .size()
            .unstack(fill_value=0)
            .reindex(columns=["Positive", "Neutral", "Negative"], fill_value=0)
        )
        sent_by_cat_df["Total"] = sent_by_cat_df.sum(axis=1)
        sent_by_cat_df = sent_by_cat_df.sort_values("Total", ascending=False).head(8)

        # Sentiment vs Rating tier
        frame_with_tier = frame.dropna(subset=["rating_num"]).copy()
        frame_with_tier["rating_tier"] = pd.cut(
            frame_with_tier["rating_num"], bins=rating_bins, labels=rating_labels, right=False
        )
        sent_vs_rating = (
            frame_with_tier.groupby("rating_tier", observed=False)["sentiment_score"]
            .mean()
            .reindex(rating_labels)
        )

        # Most reviewed unique products
        deduped = self._deduplicate_df(frame)
        most_reviewed_df = deduped.dropna(subset=["rating_count_num"]).sort_values(
            by=["rating_count_num", "rating_num"], ascending=[False, False]
        ).head(12)
        most_reviewed = [self._serialize_product(row) for _, row in most_reviewed_df.iterrows()]

        # Authentic positive and negative review examples from actual records
        top_pos = deduped.sort_values(["sentiment_score", "rating_num"], ascending=[False, False]).head(4)
        top_neg = deduped.sort_values(["sentiment_score", "rating_num"], ascending=[True, True]).head(4)

        sample_reviews = {
            "positive": [
                {
                    "product_id": r["product_id"],
                    "product_name": r["product_name"],
                    "rating": _safe_float(r["rating_num"], 1),
                    "sentiment_score": _safe_float(r["sentiment_score"], 3),
                    "review_title": r["review_title"][:160],
                    "review_content": r["review_content"][:280],
                }
                for _, r in top_pos.iterrows()
            ],
            "negative": [
                {
                    "product_id": r["product_id"],
                    "product_name": r["product_name"],
                    "rating": _safe_float(r["rating_num"], 1),
                    "sentiment_score": _safe_float(r["sentiment_score"], 3),
                    "review_title": r["review_title"][:160],
                    "review_content": r["review_content"][:280],
                }
                for _, r in top_neg.iterrows()
            ],
        }

        total_snippets = sum(snippet_sentiments.values()) or 1
        kpis = {
            "total_rating_count": _safe_int(frame["rating_count_num"].sum()),
            "avg_rating": _safe_float(valid_ratings.mean(), 2) or 0.0,
            "avg_sentiment_score": _safe_float(frame["sentiment_score"].mean(), 3) or 0.0,
            "positive_product_share": round(float(sent_counts["Positive"]) / len(frame) * 100, 1),
            "negative_product_share": round(float(sent_counts["Negative"]) / len(frame) * 100, 1),
            "positive_snippet_share": round(snippet_sentiments["Positive"] / total_snippets * 100, 1),
            "total_snippets_analyzed": int(sum(snippet_sentiments.values())),
        }

        return {
            "kpis": kpis,
            "rating_distribution": {
                "bucket_labels": rating_labels,
                "bucket_counts": [int(v) for v in rat_bucket_counts.tolist()],
                "exact_scores": [float(k) for k in exact_counts.index.tolist()],
                "exact_counts": [int(v) for v in exact_counts.tolist()],
            },
            "sentiment": {
                "product_counts": {k: int(v) for k, v in sent_counts.items()},
                "snippet_counts": {k: int(v) for k, v in snippet_sentiments.items()},
                "by_category": {
                    "labels": sent_by_cat_df.index.tolist(),
                    "positive": [int(v) for v in sent_by_cat_df["Positive"].tolist()],
                    "neutral": [int(v) for v in sent_by_cat_df["Neutral"].tolist()],
                    "negative": [int(v) for v in sent_by_cat_df["Negative"].tolist()],
                },
                "by_rating_tier": {
                    "labels": rating_labels,
                    "avg_scores": [
                        round(float(v), 3) if pd.notna(v) else 0.0
                        for v in sent_vs_rating.tolist()
                    ],
                },
            },
            "keywords": {
                "positive": [{"word": w, "count": int(c)} for w, c in pos_word_counts.most_common(12)],
                "negative": [{"word": w, "count": int(c)} for w, c in neg_word_counts.most_common(12)],
                "overall": [{"word": w, "count": int(c)} for w, c in overall_word_counts.most_common(15)],
            },
            "most_reviewed": most_reviewed,
            "sample_reviews": sample_reviews,
        }

    def get_insights_data(self) -> Dict[str, Any]:
        """
        Generate data-driven business insights computed strictly from actual records.
        """
        df = self.df
        deduped = self._deduplicate_df(df)

        # 1. Category Rating Leaders (distinguish statistically meaningful categories n >= 10)
        cat_stats = (
            df.groupby(["category_level_1", "category_l1_label"], as_index=False)
            .agg(
                count=("product_id", "count"),
                avg_rating=("rating_num", "mean"),
                avg_discount=("discount_pct_num", "mean"),
                avg_price=("discounted_price_num", "mean"),
                total_reviews=("rating_count_num", "sum"),
            )
        )
        major_cats = cat_stats[cat_stats["count"] >= 10].sort_values("avg_rating", ascending=False)
        if major_cats.empty:
            major_cats = cat_stats.sort_values("avg_rating", ascending=False)
        top_cat = major_cats.iloc[0]
        lowest_major_cat = major_cats.iloc[-1]

        # 2. High-Discount, Low-Rating Risk Products (discount >= 60% and rating <= 3.5)
        risk_mask = (deduped["discount_pct_num"] >= 60) & (deduped["rating_num"] <= 3.5)
        risk_df = deduped[risk_mask].sort_values(
            by=["rating_num", "discount_pct_num"], ascending=[True, False]
        )

        # 3. High-Volume Market Leaders & Review Concentration
        valid_rc = deduped.dropna(subset=["rating_count_num"]).sort_values("rating_count_num", ascending=False)
        total_unique_rc = float(valid_rc["rating_count_num"].sum()) or 1.0
        top10_rc_sum = float(valid_rc.head(10)["rating_count_num"].sum())
        top10_share_pct = round(top10_rc_sum / total_unique_rc * 100, 1)
        top_product = valid_rc.iloc[0]

        # 4. Pricing Improvement Opportunities:
        #    Case A: High rating (>= 4.3), high demand (>= median rating_count), steep discount (>= 60%)
        median_rc = float(valid_rc["rating_count_num"].median())
        margin_opp_df = deduped[
            (deduped["rating_num"] >= 4.3)
            & (deduped["rating_count_num"] >= median_rc)
            & (deduped["discount_pct_num"] >= 60)
        ].sort_values(by=["rating_count_num", "discount_pct_num"], ascending=[False, False])

        #    Case B: Low discount (<= 20%) and underperforming rating (< 3.8)
        promo_opp_df = deduped[
            (deduped["discount_pct_num"] <= 20)
            & (deduped["rating_num"] < 3.8)
        ].sort_values(by=["rating_num", "discounted_price_num"], ascending=[True, False])

        # 5. Statistical Correlations
        corr_df = df.dropna(subset=["rating_num", "discount_pct_num", "discounted_price_num", "rating_count_num"])
        disc_rating_corr = round(float(corr_df["discount_pct_num"].corr(corr_df["rating_num"])), 4)
        price_rating_corr = round(float(corr_df["discounted_price_num"].corr(corr_df["rating_num"])), 4)
        price_disc_corr = round(float(corr_df["discounted_price_num"].corr(corr_df["discount_pct_num"])), 4)

        # 6. Duplicate Product ID investigation details
        dup_summary_rows = (
            df[df["is_duplicate_product_id"]]
            .groupby("product_id", as_index=False)
            .agg(
                product_name=("product_name", "first"),
                occurrences=("product_id", "count"),
                distinct_links=("product_link", "nunique"),
                distinct_rating_counts=("rating_count_num", "nunique"),
                distinct_prices=("discounted_price_num", "nunique"),
            )
            .sort_values("occurrences", ascending=False)
            .head(10)
        )

        insight_cards = [
            {
                "id": "top-category",
                "tag": "Category Performance",
                "severity": "positive",
                "title": f"{top_cat['category_l1_label']} leads major categories in customer satisfaction",
                "metric": f"{round(float(top_cat['avg_rating']), 2)} ★",
                "detail": (
                    f"Among categories with 10+ products, {top_cat['category_l1_label']} "
                    f"(n={int(top_cat['count'])}) achieves the highest average rating at "
                    f"{round(float(top_cat['avg_rating']), 2)} while averaging only "
                    f"{round(float(top_cat['avg_discount']), 1)}% discount. By contrast, "
                    f"{lowest_major_cat['category_l1_label']} (n={int(lowest_major_cat['count'])}) "
                    f"averages {round(float(lowest_major_cat['avg_rating']), 2)} ★ with "
                    f"{round(float(lowest_major_cat['avg_discount']), 1)}% discount."
                ),
            },
            {
                "id": "discount-risk",
                "tag": "Quality & Margin Risk",
                "severity": "warning",
                "title": f"{len(risk_df)} unique products carry ≥60% discounts yet score ≤3.5 ★",
                "metric": f"{len(risk_df)} SKUs",
                "detail": (
                    f"Heavy markdowns are not rescuing low-rated items. These {len(risk_df)} products "
                    f"average {_safe_float(risk_df['discount_pct_num'].mean(), 1) or 0.0}% off but only "
                    f"{_safe_float(risk_df['rating_num'].mean(), 2) or 0.0} ★, signaling product quality or "
                    f"listing-expectation gaps rather than price sensitivity."
                ),
            },
            {
                "id": "demand-concentration",
                "tag": "Demand Concentration",
                "severity": "info",
                "title": f"Top 10 products drive {top10_share_pct}% of all unique-SKU rating volume",
                "metric": f"{top10_share_pct}%",
                "detail": (
                    f"Across {len(valid_rc):,} unique products with rating counts, the top 10 products "
                    f"account for {int(top10_rc_sum):,} of {int(total_unique_rc):,} total ratings. "
                    f"Leader: {top_product['product_name'][:55]}... ({int(top_product['rating_count_num']):,} ratings)."
                ),
            },
            {
                "id": "margin-recovery",
                "tag": "Pricing Opportunity",
                "severity": "positive",
                "title": f"{len(margin_opp_df)} high-demand, ≥4.3 ★ products may be over-discounted",
                "metric": f"{len(margin_opp_df)} SKUs",
                "detail": (
                    f"These {len(margin_opp_df)} unique products maintain ratings ≥4.3 ★ and above-median "
                    f"review volume (≥{int(median_rc):,} ratings) while discounted ≥60%. Testing a 5–10% "
                    f"markdown reduction could recover margin without eroding conversion."
                ),
            },
            {
                "id": "correlation-check",
                "tag": "Pricing Elasticity",
                "severity": "neutral",
                "title": (
                    f"Discount depth shows {'weak' if abs(disc_rating_corr) < 0.25 else 'moderate'} "
                    f"{'negative' if disc_rating_corr < 0 else 'positive'} correlation with rating"
                ),
                "metric": f"r = {disc_rating_corr}",
                "detail": (
                    f"Across {len(corr_df):,} complete records, discount % vs. rating correlation is "
                    f"{disc_rating_corr}, and discounted price vs. rating is {price_rating_corr}. "
                    f"Steeper discounts alone do not predict higher customer satisfaction."
                ),
            },
            {
                "id": "duplicate-audit",
                "tag": "Data Integrity",
                "severity": "info",
                "title": f"{self.cleaning_report['duplicate_product_id_groups']} product IDs appear across {self.cleaning_report['extra_duplicate_rows']} extra listing rows",
                "metric": f"{self.cleaning_report['unique_product_ids']:,} / {self.cleaning_report['raw_rows']:,}",
                "detail": (
                    f"All {self.cleaning_report['raw_rows']:,} rows are preserved. Repeated product_ids "
                    f"represent distinct search-result/referral snapshots (all {self.cleaning_report['duplicate_product_id_groups']} "
                    f"groups vary in product_link, and {self.cleaning_report['duplicate_differing_columns'].get('rating_count_num', 0)} "
                    f"vary in rating_count). Deduplicating rankings avoids double-counting top SKUs."
                ),
            },
        ]

        return {
            "insight_cards": insight_cards,
            "correlations": {
                "discount_vs_rating": disc_rating_corr,
                "price_vs_rating": price_rating_corr,
                "price_vs_discount": price_disc_corr,
            },
            "high_discount_low_rating": [self._serialize_product(r) for _, r in risk_df.head(15).iterrows()],
            "margin_recovery_candidates": [self._serialize_product(r) for _, r in margin_opp_df.head(15).iterrows()],
            "promo_review_candidates": [self._serialize_product(r) for _, r in promo_opp_df.head(10).iterrows()],
            "duplicate_investigation": [
                {
                    "product_id": r["product_id"],
                    "product_name": r["product_name"],
                    "occurrences": int(r["occurrences"]),
                    "distinct_links": int(r["distinct_links"]),
                    "distinct_rating_counts": int(r["distinct_rating_counts"]),
                    "distinct_prices": int(r["distinct_prices"]),
                }
                for _, r in dup_summary_rows.iterrows()
            ],
            "cleaning_report": self.cleaning_report,
        }
