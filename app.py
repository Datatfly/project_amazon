"""
Flask backend for the Amazon Products Analytics Dashboard.

Serves the six multi-page BI templates and exposes REST JSON API endpoints
backed by the Pandas/NumPy analysis engine.
"""

from __future__ import annotations

import os
from typing import Optional

from flask import Flask, jsonify, render_template, request

from analysis.analysis import AmazonAnalyzer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "data", "amazon.csv")

app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False

# Initialize analyzer once at startup so CSV cleaning runs dynamically on boot
try:
    analyzer = AmazonAnalyzer(DATA_PATH)
    startup_error: Optional[str] = None
except Exception as exc:  # pragma: no cover - defensive startup guard
    analyzer = None
    startup_error = str(exc)


def _parse_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_optional_float(value: Optional[str]) -> Optional[float]:
    if value is None or not value.strip():
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"Invalid numeric parameter: {value!r}") from exc


def _parse_positive_int(value: Optional[str], default: int) -> int:
    if value is None or not value.strip():
        return default
    try:
        parsed = int(value)
        return parsed if parsed > 0 else default
    except ValueError as exc:
        raise ValueError(f"Invalid integer parameter: {value!r}") from exc


def _require_analyzer() -> AmazonAnalyzer:
    if analyzer is None:
        raise RuntimeError(startup_error or "Dataset analyzer failed to initialize.")
    return analyzer


# ---------------------------------------------------------------------------
# HTML Page Routes
# ---------------------------------------------------------------------------


@app.route("/")
def index_page():
    """Render Overview dashboard page."""
    return render_template("index.html", active_page="overview")


@app.route("/products")
def products_page():
    """Render Products Analysis page."""
    return render_template("products.html", active_page="products")


@app.route("/categories")
def categories_page():
    """Render Category Analysis page."""
    return render_template("categories.html", active_page="categories")


@app.route("/pricing")
def pricing_page():
    """Render Pricing Analysis page."""
    return render_template("pricing.html", active_page="pricing")


@app.route("/reviews")
def reviews_page():
    """Render Customer Reviews & Sentiment Analysis page."""
    return render_template("reviews.html", active_page="reviews")


@app.route("/insights")
def insights_page():
    """Render Business Insights & Data Quality page."""
    return render_template("insights.html", active_page="insights")


# ---------------------------------------------------------------------------
# JSON API Endpoints
# ---------------------------------------------------------------------------


@app.route("/api/filters", methods=["GET"])
def api_filters():
    """Return available categories, bounds, and data cleaning report."""
    engine = _require_analyzer()
    return jsonify(engine.get_filter_options())


@app.route("/api/overview", methods=["GET"])
def api_overview():
    """Return Overview KPIs, distribution charts, and Top 10 products."""
    engine = _require_analyzer()
    category = request.args.get("category", "all")
    deduplicate = _parse_bool(request.args.get("deduplicate"), default=False)
    return jsonify(engine.get_overview_data(category=category, deduplicate=deduplicate))


@app.route("/api/products", methods=["GET"])
def api_products():
    """Search, filter, sort, and paginate products."""
    engine = _require_analyzer()
    search = request.args.get("search", "")
    category = request.args.get("category", "all")
    sort_by = request.args.get("sort_by", "rating_count")
    sort_order = request.args.get("sort_order", "desc")
    min_rating = _parse_optional_float(request.args.get("min_rating"))
    deduplicate = _parse_bool(request.args.get("deduplicate"), default=False)
    page = _parse_positive_int(request.args.get("page"), default=1)
    per_page = _parse_positive_int(request.args.get("per_page"), default=20)

    return jsonify(
        engine.get_products_data(
            search=search,
            category=category,
            sort_by=sort_by,
            sort_order=sort_order,
            min_rating=min_rating,
            deduplicate=deduplicate,
            page=page,
            per_page=per_page,
        )
    )


@app.route("/api/products/compare", methods=["GET"])
def api_products_compare():
    """Compare up to 4 products side by side by comma-separated product_ids."""
    engine = _require_analyzer()
    ids_raw = request.args.get("ids", "")
    product_ids = [item.strip() for item in ids_raw.split(",") if item.strip()]
    if not product_ids:
        return jsonify({"error": "Provide at least one product ID via ?ids=..."}), 400
    return jsonify(engine.compare_products(product_ids))


@app.route("/api/categories", methods=["GET"])
def api_categories():
    """Return Level-1 and Level-2 category analytics."""
    engine = _require_analyzer()
    category = request.args.get("category", "all")
    deduplicate = _parse_bool(request.args.get("deduplicate"), default=False)
    return jsonify(engine.get_categories_data(category=category, deduplicate=deduplicate))


@app.route("/api/pricing", methods=["GET"])
def api_pricing():
    """Return pricing scatter, top discounted items, category discounts, and distributions."""
    engine = _require_analyzer()
    category = request.args.get("category", "all")
    deduplicate = _parse_bool(request.args.get("deduplicate"), default=False)
    return jsonify(engine.get_pricing_data(category=category, deduplicate=deduplicate))


@app.route("/api/reviews", methods=["GET"])
def api_reviews():
    """Return rating distribution, most reviewed products, keyword analysis, and sentiment."""
    engine = _require_analyzer()
    category = request.args.get("category", "all")
    deduplicate = _parse_bool(request.args.get("deduplicate"), default=False)
    return jsonify(engine.get_reviews_data(category=category, deduplicate=deduplicate))


@app.route("/api/insights", methods=["GET"])
def api_insights():
    """Return data-driven business insights and duplicate product_id audit."""
    engine = _require_analyzer()
    return jsonify(engine.get_insights_data())


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------


@app.errorhandler(ValueError)
def handle_bad_request(err: ValueError):
    return jsonify({"error": str(err)}), 400


@app.errorhandler(404)
def handle_not_found(err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "API endpoint not found."}), 404
    return render_template("index.html", active_page="overview"), 404


@app.errorhandler(Exception)
def handle_internal_error(err: Exception):
    if request.path.startswith("/api/"):
        return jsonify({"error": f"Server error: {err}"}), 500
    return f"<h2>Application Error</h2><p>{err}</p>", 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
