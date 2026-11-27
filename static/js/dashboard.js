/**
 * Amazon Analytics Dashboard — Interactive Frontend Controller
 * Fetches real analytical payloads from Flask APIs and renders Plotly.js charts.
 */

const PALETTE = {
  sidebar: "#263B35",
  forest: "#3D5C53",
  primary: "#789B83",
  secondary: "#A9C5A8",
  accent: "#D9E6D5",
  text: "#29352F",
  muted: "#5F6F66",
  grid: "#E6ECE4",
  warn: "#C47D5B",
  danger: "#B56558",
  series: ["#263B35", "#4D7065", "#789B83", "#A9C5A8", "#C2D7BF", "#8DA89C", "#5E7E73", "#D9E6D5", "#C47D5B"],
};

const PLOTLY_CONFIG = {
  responsive: true,
  displaylogo: false,
  modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
};

const BASE_LAYOUT = {
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  font: {
    family: 'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
    color: PALETTE.text,
    size: 12,
  },
  margin: { t: 18, r: 18, b: 48, l: 56 },
  hoverlabel: {
    bgcolor: "#263B35",
    bordercolor: "#263B35",
    font: { color: "#FFFFFF", size: 12 },
  },
};

const AppState = {
  category: "all",
  deduplicate: false,
  compareIds: [],
  productsPage: 1,
};

function fmtInt(n) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
  return Number(n).toLocaleString("en-IN");
}

function fmtINR(n, decimals = 0) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
  return "₹" + Number(n).toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

function fmtPct(n, decimals = 1) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
  return Number(n).toFixed(decimals) + "%";
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function sentimentBadgeClass(label) {
  if (label === "Positive") return "badge-positive";
  if (label === "Negative") return "badge-warning";
  return "badge-neutral";
}

async function fetchJSON(url) {
  const res = await fetch(url);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err.error) msg = err.error;
    } catch (_) {
      // ignore non-JSON error
    }
    throw new Error(msg);
  }
  return res.json();
}

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value;
}

function showError(containerId, message) {
  const el = document.getElementById(containerId);
  if (el) {
    el.innerHTML = `<div class="error-box">Unable to load data: ${escapeHtml(message)}</div>`;
  }
}

function mergeLayout(overrides = {}) {
  return {
    ...BASE_LAYOUT,
    ...overrides,
    xaxis: {
      gridcolor: PALETTE.grid,
      zerolinecolor: PALETTE.grid,
      ...(overrides.xaxis || {}),
    },
    yaxis: {
      gridcolor: PALETTE.grid,
      zerolinecolor: PALETTE.grid,
      ...(overrides.yaxis || {}),
    },
  };
}

/* --------------------------------------------------------------------------
   Global Navigation & Shared Filter Initialization
   -------------------------------------------------------------------------- */

function initSidebarNavigation() {
  const toggleBtn = document.getElementById("menu-toggle");
  const sidebar = document.getElementById("sidebar");
  const overlay = document.getElementById("sidebar-overlay");

  if (!toggleBtn || !sidebar || !overlay) return;

  const closeSidebar = () => {
    sidebar.classList.remove("open");
    overlay.classList.remove("open");
  };

  toggleBtn.addEventListener("click", () => {
    sidebar.classList.toggle("open");
    overlay.classList.toggle("open");
  });

  overlay.addEventListener("click", closeSidebar);
}

async function initGlobalFilters(onChangeCallback) {
  const catSelect = document.getElementById("global-category-filter");
  const dedupToggle = document.getElementById("global-dedup-toggle");

  try {
    const data = await fetchJSON("/api/filters");
    if (catSelect && Array.isArray(data.categories)) {
      const optionsHtml = [
        `<option value="all">All Categories (${fmtInt(data.cleaning_report.raw_rows)})</option>`,
        ...data.categories.map(
          (c) => `<option value="${escapeHtml(c.value)}">${escapeHtml(c.label)} (${fmtInt(c.count)})</option>`
        ),
      ].join("");
      catSelect.innerHTML = optionsHtml;
      catSelect.value = AppState.category;

      catSelect.addEventListener("change", () => {
        AppState.category = catSelect.value;
        AppState.productsPage = 1;
        if (onChangeCallback) onChangeCallback();
      });
    }

    if (dedupToggle) {
      dedupToggle.checked = AppState.deduplicate;
      dedupToggle.addEventListener("change", () => {
        AppState.deduplicate = dedupToggle.checked;
        AppState.productsPage = 1;
        if (onChangeCallback) onChangeCallback();
      });
    }

    const footerStats = document.getElementById("sidebar-dataset-meta");
    if (footerStats && data.cleaning_report) {
      footerStats.textContent = `${fmtInt(data.cleaning_report.cleaned_rows)} listings · ${fmtInt(data.cleaning_report.unique_product_ids)} unique IDs`;
    }
  } catch (err) {
    console.error("Failed to load global filters:", err);
  }
}

/* --------------------------------------------------------------------------
   1. Overview Page
   -------------------------------------------------------------------------- */

async function loadOverviewPage() {
  const qs = new URLSearchParams({
    category: AppState.category,
    deduplicate: String(AppState.deduplicate),
  });

  try {
    const data = await fetchJSON(`/api/overview?${qs.toString()}`);
    const k = data.kpis;

    setText("kpi-total-products", fmtInt(k.total_products));
    setText("kpi-total-products-sub", `${fmtInt(k.unique_products)} unique product IDs`);
    setText("kpi-total-categories", fmtInt(k.total_categories));
    setText("kpi-total-categories-sub", `${fmtInt(k.total_subcategories)} full category paths`);
    setText("kpi-avg-rating", `${Number(k.avg_rating).toFixed(2)} ★`);
    setText("kpi-avg-discount", fmtPct(k.avg_discount, 1));
    setText("kpi-avg-price", fmtINR(k.avg_price, 0));
    setText("kpi-avg-price-sub", `Median: ${fmtINR(k.median_price, 0)}`);
    setText("kpi-total-rating-count", fmtInt(k.total_rating_count));

    const charts = data.charts;

    // 1. Products by Category (horizontal bar)
    const pbc = charts.products_by_category;
    setText("cat-chart-badge", pbc.level || "Category");
    Plotly.newPlot(
      "chart-products-by-category",
      [
        {
          type: "bar",
          orientation: "h",
          y: [...pbc.labels].reverse(),
          x: [...pbc.counts].reverse(),
          marker: { color: PALETTE.sidebar, borderRadius: 4 },
          text: [...pbc.counts].reverse().map((v) => fmtInt(v)),
          textposition: "outside",
          hovertemplate: "<b>%{y}</b><br>Listings: %{x:,}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 12, r: 45, b: 36, l: 175 },
        xaxis: { title: "Product Count" },
        yaxis: { automargin: true },
      }),
      PLOTLY_CONFIG
    );

    // 2. Average Rating by Category
    const arc = charts.avg_rating_by_category;
    Plotly.newPlot(
      "chart-avg-rating-by-category",
      [
        {
          type: "bar",
          x: arc.labels,
          y: arc.avg_ratings,
          customdata: arc.counts,
          marker: { color: PALETTE.primary },
          text: arc.avg_ratings.map((v) => v.toFixed(2)),
          textposition: "outside",
          hovertemplate: "<b>%{x}</b><br>Avg Rating: %{y:.2f} ★<br>Sample size: %{customdata:,}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 22, r: 18, b: 92, l: 48 },
        xaxis: { tickangle: -28 },
        yaxis: { title: "Average Rating", range: [0, 5.3] },
      }),
      PLOTLY_CONFIG
    );

    // 3. Price Distribution
    const pd = charts.price_distribution;
    Plotly.newPlot(
      "chart-price-distribution",
      [
        {
          type: "bar",
          x: pd.labels,
          y: pd.counts,
          marker: { color: PALETTE.forest },
          text: pd.counts.map((v) => fmtInt(v)),
          textposition: "outside",
          hovertemplate: "<b>%{x}</b><br>Products: %{y:,}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 22, r: 18, b: 48, l: 50 },
        xaxis: { title: "Discounted Price Bracket (₹)" },
        yaxis: { title: "Products" },
      }),
      PLOTLY_CONFIG
    );

    // 4. Discount Distribution
    const dd = charts.discount_distribution;
    Plotly.newPlot(
      "chart-discount-distribution",
      [
        {
          type: "bar",
          x: dd.labels,
          y: dd.counts,
          marker: { color: PALETTE.secondary },
          text: dd.counts.map((v) => fmtInt(v)),
          textposition: "outside",
          hovertemplate: "<b>%{x}</b><br>Products: %{y:,}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 22, r: 18, b: 48, l: 50 },
        xaxis: { title: "Discount Band" },
        yaxis: { title: "Products" },
      }),
      PLOTLY_CONFIG
    );

    // 5. Top 10 Products by Rating Count
    const top10 = data.top_products || [];
    const revTop10 = [...top10].reverse();
    Plotly.newPlot(
      "chart-top10-products",
      [
        {
          type: "bar",
          orientation: "h",
          y: revTop10.map((p) => p.short_name),
          x: revTop10.map((p) => p.rating_count),
          customdata: revTop10.map((p) => [p.rating, p.discounted_price, p.category]),
          marker: { color: PALETTE.primary },
          text: revTop10.map((p) => fmtInt(p.rating_count)),
          textposition: "outside",
          hovertemplate:
            "<b>%{y}</b><br>Rating Count: %{x:,}<br>Rating: %{customdata[0]} ★<br>Price: ₹%{customdata[1]:,}<br>%{customdata[2]}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 12, r: 68, b: 40, l: 255 },
        xaxis: { title: "Total Customer Ratings" },
        yaxis: { automargin: true },
      }),
      PLOTLY_CONFIG
    );

    const tbody = document.getElementById("top10-table-body");
    if (tbody) {
      tbody.innerHTML = top10
        .map(
          (p, i) => `
          <tr>
            <td class="tabular">${i + 1}</td>
            <td>
              <div style="font-weight:600;">${escapeHtml(p.short_name)}</div>
              <div style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(p.product_id)} · ${escapeHtml(p.category)}</div>
            </td>
            <td class="num">${fmtINR(p.discounted_price)}</td>
            <td class="num"><span class="badge">${fmtPct(p.discount_percentage, 0)} off</span></td>
            <td class="num">${p.rating !== null ? p.rating.toFixed(1) + " ★" : "—"}</td>
            <td class="num" style="font-weight:600;">${fmtInt(p.rating_count)}</td>
          </tr>`
        )
        .join("");
    }
  } catch (err) {
    showError("overview-error", err.message);
  }
}

/* --------------------------------------------------------------------------
   2. Products Analysis Page
   -------------------------------------------------------------------------- */

let productsCache = {};

async function loadProductsPage() {
  const searchEl = document.getElementById("product-search-input");
  const sortByEl = document.getElementById("product-sort-by");
  const sortOrderEl = document.getElementById("product-sort-order");
  const minRatingEl = document.getElementById("product-min-rating");

  const qs = new URLSearchParams({
    search: searchEl ? searchEl.value.trim() : "",
    category: AppState.category,
    sort_by: sortByEl ? sortByEl.value : "rating_count",
    sort_order: sortOrderEl ? sortOrderEl.value : "desc",
    min_rating: minRatingEl ? minRatingEl.value : "",
    deduplicate: String(AppState.deduplicate),
    page: String(AppState.productsPage),
    per_page: "18",
  });

  const gridEl = document.getElementById("products-grid");
  if (!gridEl) return;

  try {
    const data = await fetchJSON(`/api/products?${qs.toString()}`);
    const s = data.summary;

    setText("prod-stat-matches", `${fmtInt(s.total_matches)} listings (${fmtInt(s.unique_matches)} unique)`);
    setText("prod-stat-price", fmtINR(s.avg_price, 0));
    setText("prod-stat-rating", s.avg_rating ? `${s.avg_rating.toFixed(2)} ★` : "—");
    setText("prod-stat-discount", fmtPct(s.avg_discount, 1));

    if (!data.items.length) {
      gridEl.innerHTML = `<div class="card empty-state" style="grid-column:1/-1;">No products matched your current search and filter criteria.</div>`;
    } else {
      data.items.forEach((item) => {
        productsCache[item.product_id] = item;
      });

      gridEl.innerHTML = data.items
        .map((p) => {
          const checked = AppState.compareIds.includes(p.product_id) ? "checked" : "";
          return `
            <article class="product-card">
              <div class="product-card-top">
                <img class="product-thumb" src="${escapeHtml(p.img_link)}" alt="${escapeHtml(p.product_name)}" loading="lazy"
                     onerror="this.style.visibility='hidden'">
                <div style="min-width:0;flex:1;">
                  <div class="product-name" title="${escapeHtml(p.product_name)}">${escapeHtml(p.product_name)}</div>
                  <div style="font-size:11.5px;color:var(--text-muted);margin-top:4px;">
                    ${escapeHtml(p.category_l1_label)} · <span class="tabular">${escapeHtml(p.product_id)}</span>
                  </div>
                </div>
              </div>

              <div class="product-meta-row">
                <div class="price-block">
                  <span class="price-current">${fmtINR(p.discounted_price)}</span>
                  <span class="price-original">${fmtINR(p.actual_price)}</span>
                </div>
                <span class="badge">${fmtPct(p.discount_percentage, 0)} off</span>
              </div>

              <div class="product-meta-row" style="font-size:12.5px;">
                <span>
                  <strong>${p.rating !== null ? p.rating.toFixed(1) + " ★" : "No rating"}</strong>
                  <span style="color:var(--text-muted);">(${fmtInt(p.rating_count)})</span>
                </span>
                <span class="badge ${sentimentBadgeClass(p.sentiment_label)}">${escapeHtml(p.sentiment_label)}</span>
              </div>

              <div class="product-card-actions">
                <label class="compare-check">
                  <input type="checkbox" class="compare-checkbox" data-pid="${escapeHtml(p.product_id)}" ${checked}>
                  Compare
                </label>
                <button class="btn btn-secondary btn-sm view-detail-btn" data-pid="${escapeHtml(p.product_id)}">Details</button>
              </div>
            </article>`;
        })
        .join("");
    }

    // Pagination
    const pag = data.pagination;
    setText("pagination-info", `Page ${pag.page} of ${pag.total_pages} (${fmtInt(pag.total_matches)} results)`);
    const prevBtn = document.getElementById("prev-page-btn");
    const nextBtn = document.getElementById("next-page-btn");
    if (prevBtn) prevBtn.disabled = pag.page <= 1;
    if (nextBtn) nextBtn.disabled = pag.page >= pag.total_pages;

    // Bind card events
    gridEl.querySelectorAll(".view-detail-btn").forEach((btn) => {
      btn.addEventListener("click", () => openProductModal(btn.dataset.pid));
    });

    gridEl.querySelectorAll(".compare-checkbox").forEach((cb) => {
      cb.addEventListener("change", () => toggleCompareProduct(cb.dataset.pid, cb.checked, cb));
    });
  } catch (err) {
    showError("products-error", err.message);
  }
}

function openProductModal(productId) {
  const p = productsCache[productId];
  const modal = document.getElementById("product-detail-modal");
  const body = document.getElementById("modal-product-body");
  if (!p || !modal || !body) return;

  setText("modal-product-title", p.product_name);
  const dupNote = p.is_duplicate_product_id
    ? `<span class="badge badge-info">Listed ${p.product_id_occurrences}× in CSV</span>`
    : "";

  body.innerHTML = `
    <div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:16px;">
      <img src="${escapeHtml(p.img_link)}" alt="" style="width:110px;height:110px;object-fit:contain;border:1px solid var(--border-color);border-radius:10px;padding:6px;background:#fff;" onerror="this.style.display='none'">
      <div style="flex:1;min-width:220px;display:flex;flex-direction:column;gap:8px;">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <span class="badge">${escapeHtml(p.category_l1_label)}</span>
          <span class="badge badge-neutral">${escapeHtml(p.category_l2_label)}</span>
          <span class="badge ${sentimentBadgeClass(p.sentiment_label)}">${escapeHtml(p.sentiment_label)} (${p.sentiment_score})</span>
          ${dupNote}
        </div>
        <div class="price-block">
          <span class="price-current" style="font-size:22px;">${fmtINR(p.discounted_price)}</span>
          <span class="price-original">${fmtINR(p.actual_price)}</span>
          <span class="badge badge-positive">Save ${fmtINR(p.savings_amount)} (${fmtPct(p.discount_percentage, 0)})</span>
        </div>
        <div style="font-size:13px;color:var(--text-muted);">
          Product ID: <strong>${escapeHtml(p.product_id)}</strong> ·
          Rating: <strong>${p.rating !== null ? p.rating.toFixed(1) + " ★" : "N/A"}</strong> ·
          Rating Count: <strong>${fmtInt(p.rating_count)}</strong>
        </div>
        ${p.product_link ? `<div><a class="btn btn-primary btn-sm" href="${escapeHtml(p.product_link)}" target="_blank" rel="noopener noreferrer">Open on Amazon.in ↗</a></div>` : ""}
      </div>
    </div>

    <div style="margin-top:18px;">
      <h4 style="margin:0 0 6px;font-size:13.5px;">Category Hierarchy</h4>
      <div style="font-size:12.5px;color:var(--text-muted);word-break:break-word;">${escapeHtml(p.category.replace(/\|/g, "  ›  "))}</div>
    </div>

    <div style="margin-top:16px;">
      <h4 style="margin:0 0 6px;font-size:13.5px;">About Product</h4>
      <div style="font-size:13px;color:var(--text-main);line-height:1.6;background:var(--bg-subtle);padding:12px;border-radius:8px;">
        ${escapeHtml(p.about_product || "No description available.")}
      </div>
    </div>

    <div style="margin-top:16px;">
      <h4 style="margin:0 0 6px;font-size:13.5px;">Customer Review Titles & Content Excerpt</h4>
      <div style="font-size:12.5px;font-weight:600;margin-bottom:6px;color:var(--sidebar-bg);">
        ${escapeHtml(p.review_title)}
      </div>
      <div style="font-size:12.5px;color:var(--text-muted);line-height:1.55;max-height:160px;overflow-y:auto;border:1px solid var(--border-color);padding:10px;border-radius:8px;">
        ${escapeHtml(p.review_content)}
      </div>
    </div>
  `;
  modal.classList.add("open");
}

function toggleCompareProduct(productId, isChecked, checkboxEl) {
  if (isChecked) {
    if (AppState.compareIds.length >= 4) {
      if (checkboxEl) checkboxEl.checked = false;
      alert("You can compare up to 4 products at a time.");
      return;
    }
    if (!AppState.compareIds.includes(productId)) {
      AppState.compareIds.push(productId);
    }
  } else {
    AppState.compareIds = AppState.compareIds.filter((id) => id !== productId);
  }
  refreshComparisonPanel();
}

async function refreshComparisonPanel() {
  const panel = document.getElementById("compare-panel");
  const chipsEl = document.getElementById("compare-chips");
  const tableEl = document.getElementById("compare-table-wrapper");
  if (!panel || !chipsEl || !tableEl) return;

  if (!AppState.compareIds.length) {
    panel.style.display = "none";
    return;
  }

  panel.style.display = "block";
  try {
    const data = await fetchJSON(`/api/products/compare?ids=${encodeURIComponent(AppState.compareIds.join(","))}`);
    const products = data.products || [];

    chipsEl.innerHTML = products
      .map(
        (p) => `
        <span class="compare-chip">
          ${escapeHtml(p.product_name.slice(0, 32))}${p.product_name.length > 32 ? "..." : ""}
          <button type="button" data-remove-pid="${escapeHtml(p.product_id)}" title="Remove">×</button>
        </span>`
      )
      .join("");

    chipsEl.querySelectorAll("button[data-remove-pid]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pid = btn.dataset.removePid;
        AppState.compareIds = AppState.compareIds.filter((id) => id !== pid);
        const cb = document.querySelector(`.compare-checkbox[data-pid="${CSS.escape(pid)}"]`);
        if (cb) cb.checked = false;
        refreshComparisonPanel();
      });
    });

    const rows = [
      ["Product ID", (p) => escapeHtml(p.product_id)],
      ["Category", (p) => escapeHtml(p.category_l1_label)],
      ["Discounted Price", (p) => `<strong>${fmtINR(p.discounted_price)}</strong>`],
      ["Actual Price", (p) => fmtINR(p.actual_price)],
      ["Savings", (p) => fmtINR(p.savings_amount)],
      ["Discount %", (p) => fmtPct(p.discount_percentage, 0)],
      ["Rating", (p) => (p.rating !== null ? `${p.rating.toFixed(1)} ★` : "—")],
      ["Rating Count", (p) => fmtInt(p.rating_count)],
      ["Review Sentiment", (p) => `<span class="badge ${sentimentBadgeClass(p.sentiment_label)}">${escapeHtml(p.sentiment_label)} (${p.sentiment_score})</span>`],
    ];

    tableEl.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Attribute</th>
            ${products.map((p) => `<th>${escapeHtml(p.product_name.slice(0, 38))}${p.product_name.length > 38 ? "..." : ""}</th>`).join("")}
          </tr>
        </thead>
        <tbody>
          ${rows
            .map(
              ([label, fn]) => `
            <tr>
              <td style="font-weight:600;color:var(--text-muted);">${label}</td>
              ${products.map((p) => `<td class="tabular">${fn(p)}</td>`).join("")}
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;

    if (products.length >= 2) {
      Plotly.newPlot(
        "chart-product-compare",
        [
          {
            type: "bar",
            name: "Discounted Price (₹)",
            x: products.map((p) => p.product_name.slice(0, 22) + "..."),
            y: products.map((p) => p.discounted_price),
            marker: { color: PALETTE.sidebar },
          },
          {
            type: "bar",
            name: "Actual Price (₹)",
            x: products.map((p) => p.product_name.slice(0, 22) + "..."),
            y: products.map((p) => p.actual_price),
            marker: { color: PALETTE.secondary },
          },
        ],
        mergeLayout({
          barmode: "group",
          margin: { t: 24, r: 16, b: 56, l: 60 },
          yaxis: { title: "Price (₹)" },
        }),
        PLOTLY_CONFIG
      );
    } else {
      Plotly.purge("chart-product-compare");
      const chartBox = document.getElementById("chart-product-compare");
      if (chartBox) {
        chartBox.innerHTML = `<div class="empty-state">Select at least 2 products to visualize side-by-side price comparison.</div>`;
      }
    }
  } catch (err) {
    console.error(err);
  }
}

function bindProductsPageControls() {
  const searchInput = document.getElementById("product-search-input");
  const searchBtn = document.getElementById("product-search-btn");
  const sortBy = document.getElementById("product-sort-by");
  const sortOrder = document.getElementById("product-sort-order");
  const minRating = document.getElementById("product-min-rating");
  const prevBtn = document.getElementById("prev-page-btn");
  const nextBtn = document.getElementById("next-page-btn");
  const clearCompareBtn = document.getElementById("clear-compare-btn");
  const modal = document.getElementById("product-detail-modal");
  const modalClose = document.getElementById("modal-close-btn");

  let debounceTimer = null;
  if (searchInput) {
    searchInput.addEventListener("input", () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        AppState.productsPage = 1;
        loadProductsPage();
      }, 280);
    });
    searchInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        clearTimeout(debounceTimer);
        AppState.productsPage = 1;
        loadProductsPage();
      }
    });
  }

  if (searchBtn) {
    searchBtn.addEventListener("click", () => {
      AppState.productsPage = 1;
      loadProductsPage();
    });
  }

  [sortBy, sortOrder, minRating].forEach((el) => {
    if (el) {
      el.addEventListener("change", () => {
        AppState.productsPage = 1;
        loadProductsPage();
      });
    }
  });

  if (prevBtn) {
    prevBtn.addEventListener("click", () => {
      if (AppState.productsPage > 1) {
        AppState.productsPage -= 1;
        loadProductsPage();
      }
    });
  }

  if (nextBtn) {
    nextBtn.addEventListener("click", () => {
      AppState.productsPage += 1;
      loadProductsPage();
    });
  }

  if (clearCompareBtn) {
    clearCompareBtn.addEventListener("click", () => {
      AppState.compareIds = [];
      document.querySelectorAll(".compare-checkbox").forEach((cb) => {
        cb.checked = false;
      });
      refreshComparisonPanel();
    });
  }

  if (modal && modalClose) {
    modalClose.addEventListener("click", () => modal.classList.remove("open"));
    modal.addEventListener("click", (e) => {
      if (e.target === modal) modal.classList.remove("open");
    });
  }
}

/* --------------------------------------------------------------------------
   3. Category Analysis Page
   -------------------------------------------------------------------------- */

async function loadCategoriesPage() {
  const qs = new URLSearchParams({
    category: AppState.category,
    deduplicate: String(AppState.deduplicate),
  });

  try {
    const data = await fetchJSON(`/api/categories?${qs.toString()}`);
    const cats = data.categories || [];
    const subs = data.subcategories || [];

    // 1. Products Count per Category
    Plotly.newPlot(
      "chart-cat-counts",
      [
        {
          type: "bar",
          x: cats.map((c) => c.category_label),
          y: cats.map((c) => c.product_count),
          marker: { color: PALETTE.sidebar },
          text: cats.map((c) => fmtInt(c.product_count)),
          textposition: "outside",
          hovertemplate: "<b>%{x}</b><br>Listings: %{y:,}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 22, r: 16, b: 96, l: 55 },
        xaxis: { tickangle: -28 },
        yaxis: { title: "Product Count" },
      }),
      PLOTLY_CONFIG
    );

    // 2. Average Price per Category (Actual vs Discounted)
    Plotly.newPlot(
      "chart-cat-prices",
      [
        {
          type: "bar",
          name: "Avg Actual Price",
          x: cats.map((c) => c.category_label),
          y: cats.map((c) => c.avg_actual_price),
          marker: { color: PALETTE.secondary },
        },
        {
          type: "bar",
          name: "Avg Discounted Price",
          x: cats.map((c) => c.category_label),
          y: cats.map((c) => c.avg_discounted_price),
          marker: { color: PALETTE.sidebar },
        },
      ],
      mergeLayout({
        barmode: "group",
        margin: { t: 24, r: 16, b: 96, l: 64 },
        xaxis: { tickangle: -28 },
        yaxis: { title: "Average Price (₹)" },
        legend: { orientation: "h", y: 1.12 },
      }),
      PLOTLY_CONFIG
    );

    // 3. Average Rating per Category
    const sortedByRating = [...cats].sort((a, b) => b.avg_rating - a.avg_rating);
    Plotly.newPlot(
      "chart-cat-ratings",
      [
        {
          type: "bar",
          x: sortedByRating.map((c) => c.category_label),
          y: sortedByRating.map((c) => c.avg_rating),
          customdata: sortedByRating.map((c) => c.product_count),
          marker: { color: PALETTE.primary },
          text: sortedByRating.map((c) => c.avg_rating.toFixed(2)),
          textposition: "outside",
          hovertemplate: "<b>%{x}</b><br>Avg Rating: %{y:.2f} ★<br>Products: %{customdata:,}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 24, r: 16, b: 96, l: 52 },
        xaxis: { tickangle: -28 },
        yaxis: { title: "Average Rating", range: [0, 5.2] },
      }),
      PLOTLY_CONFIG
    );

    // 4. Discount Comparison Between Categories
    const sortedByDisc = [...cats].sort((a, b) => b.avg_discount - a.avg_discount);
    Plotly.newPlot(
      "chart-cat-discounts",
      [
        {
          type: "bar",
          x: sortedByDisc.map((c) => c.category_label),
          y: sortedByDisc.map((c) => c.avg_discount),
          customdata: sortedByDisc.map((c) => c.avg_savings),
          marker: { color: PALETTE.forest },
          text: sortedByDisc.map((c) => c.avg_discount.toFixed(1) + "%"),
          textposition: "outside",
          hovertemplate: "<b>%{x}</b><br>Avg Discount: %{y:.1f}%<br>Avg Savings: ₹%{customdata:,.0f}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 24, r: 16, b: 96, l: 52 },
        xaxis: { tickangle: -28 },
        yaxis: { title: "Average Discount (%)", range: [0, 75] },
      }),
      PLOTLY_CONFIG
    );

    // 5. Top Subcategories (Level 2 Drill-down)
    const revSubs = [...subs].reverse();
    Plotly.newPlot(
      "chart-subcategories",
      [
        {
          type: "bar",
          orientation: "h",
          y: revSubs.map((s) => s.full_label),
          x: revSubs.map((s) => s.product_count),
          customdata: revSubs.map((s) => [s.avg_rating, s.avg_discount, s.avg_discounted_price]),
          marker: { color: PALETTE.primary },
          text: revSubs.map((s) => fmtInt(s.product_count)),
          textposition: "outside",
          hovertemplate:
            "<b>%{y}</b><br>Products: %{x:,}<br>Avg Rating: %{customdata[0]:.2f} ★<br>Avg Discount: %{customdata[1]:.1f}%<br>Avg Price: ₹%{customdata[2]:,.0f}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 12, r: 46, b: 36, l: 290 },
        xaxis: { title: "Products" },
        yaxis: { automargin: true },
      }),
      PLOTLY_CONFIG
    );

    const tbody = document.getElementById("categories-table-body");
    if (tbody) {
      tbody.innerHTML = cats
        .map(
          (c) => `
          <tr>
            <td style="font-weight:600;">${escapeHtml(c.category_label)}</td>
            <td class="num">${fmtInt(c.product_count)}</td>
            <td class="num">${fmtInt(c.unique_products)}</td>
            <td class="num">${fmtINR(c.avg_discounted_price)}</td>
            <td class="num">${fmtINR(c.median_discounted_price)}</td>
            <td class="num">${fmtINR(c.avg_actual_price)}</td>
            <td class="num">${fmtPct(c.avg_discount, 1)}</td>
            <td class="num">${c.avg_rating.toFixed(2)} ★</td>
            <td class="num">${fmtInt(c.total_rating_count)}</td>
          </tr>`
        )
        .join("");
    }
  } catch (err) {
    showError("categories-error", err.message);
  }
}

/* --------------------------------------------------------------------------
   4. Pricing Analysis Page
   -------------------------------------------------------------------------- */

async function loadPricingPage() {
  const qs = new URLSearchParams({
    category: AppState.category,
    deduplicate: String(AppState.deduplicate),
  });

  try {
    const data = await fetchJSON(`/api/pricing?${qs.toString()}`);
    const k = data.kpis || {};

    setText("price-kpi-actual", fmtINR(k.avg_actual_price));
    setText("price-kpi-discounted", fmtINR(k.avg_discounted_price));
    setText("price-kpi-savings", fmtINR(k.avg_savings));
    setText("price-kpi-max-disc", fmtPct(k.max_discount, 0));
    setText("price-kpi-median-disc", fmtPct(k.median_discount, 0));
    setText("price-kpi-corr", k.price_correlation !== undefined ? k.price_correlation.toFixed(3) : "—");

    // 1. Actual Price vs Discounted Price Scatter + Regression Line
    const sc = data.scatter;
    Plotly.newPlot(
      "chart-actual-vs-discounted",
      [
        {
          type: "scatter",
          mode: "markers",
          name: "Products",
          x: sc.actual_prices,
          y: sc.discounted_prices,
          text: sc.names,
          customdata: sc.discounts.map((d, i) => [d, sc.categories[i]]),
          marker: {
            size: 7,
            opacity: 0.72,
            color: sc.discounts,
            colorscale: [
              [0, "#D9E6D5"],
              [0.5, "#789B83"],
              [1, "#263B35"],
            ],
            colorbar: { title: "Disc %", thickness: 12 },
          },
          hovertemplate:
            "<b>%{text}</b><br>Category: %{customdata[1]}<br>Actual: ₹%{x:,.0f}<br>Discounted: ₹%{y:,.0f}<br>Discount: %{customdata[0]}%<extra></extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: `OLS Trend (r=${sc.trendline.correlation})`,
          x: sc.trendline.x,
          y: sc.trendline.y,
          line: { color: PALETTE.warn, width: 2.2, dash: "dash" },
        },
      ],
      mergeLayout({
        margin: { t: 20, r: 20, b: 50, l: 64 },
        xaxis: { title: "Actual Price (₹)" },
        yaxis: { title: "Discounted Price (₹)" },
        legend: { orientation: "h", y: 1.1 },
      }),
      PLOTLY_CONFIG
    );

    // 2. Average Discount by Category
    const cd = data.category_discounts;
    Plotly.newPlot(
      "chart-pricing-cat-discount",
      [
        {
          type: "bar",
          name: "Average Discount %",
          x: cd.labels,
          y: cd.avg_discounts,
          marker: { color: PALETTE.primary },
          text: cd.avg_discounts.map((v) => v.toFixed(1) + "%"),
          textposition: "outside",
        },
        {
          type: "bar",
          name: "Median Discount %",
          x: cd.labels,
          y: cd.median_discounts,
          marker: { color: PALETTE.secondary },
        },
      ],
      mergeLayout({
        barmode: "group",
        margin: { t: 24, r: 16, b: 96, l: 52 },
        xaxis: { tickangle: -28 },
        yaxis: { title: "Discount (%)", range: [0, 85] },
        legend: { orientation: "h", y: 1.12 },
      }),
      PLOTLY_CONFIG
    );

    // 3. Price Distribution (Actual vs Discounted Brackets)
    const pd = data.price_distribution;
    Plotly.newPlot(
      "chart-pricing-distribution",
      [
        {
          type: "bar",
          name: "Discounted Price",
          x: pd.labels,
          y: pd.discounted_counts,
          marker: { color: PALETTE.sidebar },
        },
        {
          type: "bar",
          name: "Actual (MRP) Price",
          x: pd.labels,
          y: pd.actual_counts,
          marker: { color: PALETTE.secondary },
        },
      ],
      mergeLayout({
        barmode: "group",
        margin: { t: 22, r: 16, b: 48, l: 52 },
        xaxis: { title: "Price Tier (₹)" },
        yaxis: { title: "Products" },
        legend: { orientation: "h", y: 1.12 },
      }),
      PLOTLY_CONFIG
    );

    // 4. Price Spread Box Plot by Top Categories
    const boxes = data.price_boxes || [];
    Plotly.newPlot(
      "chart-pricing-boxes",
      boxes.map((b, idx) => ({
        type: "box",
        name: b.category,
        y: b.prices,
        marker: { color: PALETTE.series[idx % PALETTE.series.length] },
        boxpoints: false,
      })),
      mergeLayout({
        margin: { t: 20, r: 16, b: 64, l: 64 },
        yaxis: { title: "Discounted Price (₹, log scale)", type: "log" },
        showlegend: false,
      }),
      PLOTLY_CONFIG
    );

    // 5. Highest Discount Products Table
    const tbody = document.getElementById("highest-discount-body");
    if (tbody) {
      tbody.innerHTML = (data.highest_discounts || [])
        .map(
          (p, i) => `
          <tr>
            <td class="tabular">${i + 1}</td>
            <td>
              <div style="font-weight:600;">${escapeHtml(p.product_name.slice(0, 62))}${p.product_name.length > 62 ? "..." : ""}</div>
              <div style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(p.product_id)} · ${escapeHtml(p.category_l1_label)}</div>
            </td>
            <td class="num">${fmtINR(p.actual_price)}</td>
            <td class="num" style="font-weight:600;">${fmtINR(p.discounted_price)}</td>
            <td class="num">${fmtINR(p.savings_amount)}</td>
            <td class="num"><span class="badge badge-positive">${fmtPct(p.discount_percentage, 0)}</span></td>
            <td class="num">${p.rating !== null ? p.rating.toFixed(1) + " ★" : "—"}</td>
          </tr>`
        )
        .join("");
    }
  } catch (err) {
    showError("pricing-error", err.message);
  }
}

/* --------------------------------------------------------------------------
   5. Customer Reviews & Sentiment Page
   -------------------------------------------------------------------------- */

async function loadReviewsPage() {
  const qs = new URLSearchParams({
    category: AppState.category,
    deduplicate: String(AppState.deduplicate),
  });

  try {
    const data = await fetchJSON(`/api/reviews?${qs.toString()}`);
    const k = data.kpis || {};

    setText("rev-kpi-total", fmtInt(k.total_rating_count));
    setText("rev-kpi-rating", `${Number(k.avg_rating || 0).toFixed(2)} ★`);
    setText("rev-kpi-sentiment", k.avg_sentiment_score !== undefined ? k.avg_sentiment_score.toFixed(3) : "—");
    setText("rev-kpi-pos-share", fmtPct(k.positive_product_share, 1));
    setText("rev-kpi-neg-share", fmtPct(k.negative_product_share, 1));
    setText("rev-kpi-snippets", `${fmtInt(k.total_snippets_analyzed)} (${fmtPct(k.positive_snippet_share, 1)} pos)`);

    // 1. Rating Distribution (Exact Star Scores)
    const rd = data.rating_distribution;
    Plotly.newPlot(
      "chart-rating-distribution",
      [
        {
          type: "bar",
          x: rd.exact_scores.map((s) => s.toFixed(1)),
          y: rd.exact_counts,
          marker: { color: PALETTE.sidebar },
          hovertemplate: "Rating %{x} ★<br>Products: %{y:,}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 20, r: 16, b: 48, l: 52 },
        xaxis: { title: "Star Rating" },
        yaxis: { title: "Products" },
      }),
      PLOTLY_CONFIG
    );

    // 2. Sentiment Breakdown (Product-level & Review-Snippet level)
    const sent = data.sentiment;
    Plotly.newPlot(
      "chart-sentiment-donut",
      [
        {
          type: "pie",
          hole: 0.56,
          labels: ["Positive", "Neutral", "Negative"],
          values: [
            sent.snippet_counts.Positive || 0,
            sent.snippet_counts.Neutral || 0,
            sent.snippet_counts.Negative || 0,
          ],
          marker: {
            colors: [PALETTE.primary, PALETTE.accent, PALETTE.warn],
          },
          textinfo: "label+percent",
          hovertemplate: "<b>%{label}</b><br>Review Snippets: %{value:,}<extra></extra>",
        },
      ],
      mergeLayout({
        margin: { t: 16, r: 16, b: 16, l: 16 },
        showlegend: true,
        legend: { orientation: "h", y: -0.05 },
      }),
      PLOTLY_CONFIG
    );

    // 3. Sentiment by Category (Stacked Bar)
    const sbc = sent.by_category;
    Plotly.newPlot(
      "chart-sentiment-category",
      [
        {
          type: "bar",
          name: "Positive",
          x: sbc.labels,
          y: sbc.positive,
          marker: { color: PALETTE.primary },
        },
        {
          type: "bar",
          name: "Neutral",
          x: sbc.labels,
          y: sbc.neutral,
          marker: { color: PALETTE.accent },
        },
        {
          type: "bar",
          name: "Negative",
          x: sbc.labels,
          y: sbc.negative,
          marker: { color: PALETTE.warn },
        },
      ],
      mergeLayout({
        barmode: "stack",
        margin: { t: 24, r: 16, b: 92, l: 52 },
        xaxis: { tickangle: -25 },
        yaxis: { title: "Products" },
        legend: { orientation: "h", y: 1.12 },
      }),
      PLOTLY_CONFIG
    );

    // 4. Average Sentiment Score by Rating Tier
    const srt = sent.by_rating_tier;
    Plotly.newPlot(
      "chart-sentiment-vs-rating",
      [
        {
          type: "bar",
          x: srt.labels,
          y: srt.avg_scores,
          marker: { color: PALETTE.forest },
          text: srt.avg_scores.map((v) => v.toFixed(3)),
          textposition: "outside",
        },
      ],
      mergeLayout({
        margin: { t: 24, r: 16, b: 48, l: 54 },
        xaxis: { title: "Star Rating Tier" },
        yaxis: { title: "Mean Sentiment Score" },
      }),
      PLOTLY_CONFIG
    );

    // 5. Positive vs Negative Keywords
    const posKw = [...(data.keywords.positive || [])].reverse();
    const negKw = [...(data.keywords.negative || [])].reverse();

    Plotly.newPlot(
      "chart-keywords-positive",
      [
        {
          type: "bar",
          orientation: "h",
          y: posKw.map((k2) => k2.word),
          x: posKw.map((k2) => k2.count),
          marker: { color: PALETTE.primary },
          text: posKw.map((k2) => fmtInt(k2.count)),
          textposition: "outside",
        },
      ],
      mergeLayout({
        margin: { t: 12, r: 48, b: 36, l: 96 },
        xaxis: { title: "Mentions" },
      }),
      PLOTLY_CONFIG
    );

    Plotly.newPlot(
      "chart-keywords-negative",
      [
        {
          type: "bar",
          orientation: "h",
          y: negKw.map((k2) => k2.word),
          x: negKw.map((k2) => k2.count),
          marker: { color: PALETTE.warn },
          text: negKw.map((k2) => fmtInt(k2.count)),
          textposition: "outside",
        },
      ],
      mergeLayout({
        margin: { t: 12, r: 48, b: 36, l: 106 },
        xaxis: { title: "Mentions" },
      }),
      PLOTLY_CONFIG
    );

    // 6. Sample Positive & Negative Reviews
    const posBox = document.getElementById("sample-positive-reviews");
    const negBox = document.getElementById("sample-negative-reviews");
    if (posBox) {
      posBox.innerHTML = (data.sample_reviews.positive || [])
        .map(
          (r) => `
          <div class="review-snippet-card">
            <div style="display:flex;justify-content:space-between;gap:8px;">
              <strong style="font-size:12.5px;">${escapeHtml(r.product_name.slice(0, 56))}...</strong>
              <span class="badge badge-positive">${r.rating} ★ · ${r.sentiment_score}</span>
            </div>
            <div style="font-size:12px;font-weight:600;color:var(--sidebar-bg);">${escapeHtml(r.review_title)}</div>
            <div style="font-size:12px;color:var(--text-muted);">${escapeHtml(r.review_content)}...</div>
          </div>`
        )
        .join("");
    }
    if (negBox) {
      negBox.innerHTML = (data.sample_reviews.negative || [])
        .map(
          (r) => `
          <div class="review-snippet-card">
            <div style="display:flex;justify-content:space-between;gap:8px;">
              <strong style="font-size:12.5px;">${escapeHtml(r.product_name.slice(0, 56))}...</strong>
              <span class="badge badge-warning">${r.rating} ★ · ${r.sentiment_score}</span>
            </div>
            <div style="font-size:12px;font-weight:600;color:var(--warn-text);">${escapeHtml(r.review_title)}</div>
            <div style="font-size:12px;color:var(--text-muted);">${escapeHtml(r.review_content)}...</div>
          </div>`
        )
        .join("");
    }

    // 7. Most Reviewed Products Table
    const tbody = document.getElementById("most-reviewed-body");
    if (tbody) {
      tbody.innerHTML = (data.most_reviewed || [])
        .map(
          (p, i) => `
          <tr>
            <td class="tabular">${i + 1}</td>
            <td>
              <div style="font-weight:600;">${escapeHtml(p.product_name.slice(0, 62))}${p.product_name.length > 62 ? "..." : ""}</div>
              <div style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(p.category_l1_label)}</div>
            </td>
            <td class="num">${fmtINR(p.discounted_price)}</td>
            <td class="num">${p.rating !== null ? p.rating.toFixed(1) + " ★" : "—"}</td>
            <td class="num" style="font-weight:700;">${fmtInt(p.rating_count)}</td>
            <td><span class="badge ${sentimentBadgeClass(p.sentiment_label)}">${escapeHtml(p.sentiment_label)} (${p.sentiment_score})</span></td>
          </tr>`
        )
        .join("");
    }
  } catch (err) {
    showError("reviews-error", err.message);
  }
}

/* --------------------------------------------------------------------------
   6. Business Insights Page
   -------------------------------------------------------------------------- */

async function loadInsightsPage() {
  try {
    const data = await fetchJSON("/api/insights");
    const cardsEl = document.getElementById("insights-cards-grid");

    if (cardsEl) {
      cardsEl.innerHTML = (data.insight_cards || [])
        .map((c) => {
          const badgeCls =
            c.severity === "positive"
              ? "badge-positive"
              : c.severity === "warning"
              ? "badge-warning"
              : c.severity === "info"
              ? "badge-info"
              : "badge-neutral";
          return `
            <article class="insight-card">
              <div class="insight-card-header">
                <span class="badge ${badgeCls}">${escapeHtml(c.tag)}</span>
                <span class="insight-metric">${escapeHtml(c.metric)}</span>
              </div>
              <h3 class="insight-title">${escapeHtml(c.title)}</h3>
              <p class="insight-detail">${escapeHtml(c.detail)}</p>
            </article>`;
        })
        .join("");
    }

    const corr = data.correlations || {};
    setText("corr-disc-rating", corr.discount_vs_rating !== undefined ? corr.discount_vs_rating.toFixed(4) : "—");
    setText("corr-price-rating", corr.price_vs_rating !== undefined ? corr.price_vs_rating.toFixed(4) : "—");
    setText("corr-price-disc", corr.price_vs_discount !== undefined ? corr.price_vs_discount.toFixed(4) : "—");

    const cr = data.cleaning_report || {};
    setText("audit-raw-rows", fmtInt(cr.raw_rows));
    setText("audit-unique-ids", fmtInt(cr.unique_product_ids));
    setText("audit-dup-groups", `${fmtInt(cr.duplicate_product_id_groups)} (${fmtInt(cr.extra_duplicate_rows)} extra rows)`);
    setText("audit-coerced-ratings", fmtInt(cr.invalid_ratings_coerced));
    setText("audit-missing-rc", fmtInt(cr.missing_rating_count_rows));

    // Risk table (High discount >= 60%, low rating <= 3.5)
    const riskBody = document.getElementById("risk-products-body");
    if (riskBody) {
      riskBody.innerHTML = (data.high_discount_low_rating || [])
        .map(
          (p) => `
          <tr>
            <td>
              <div style="font-weight:600;">${escapeHtml(p.product_name.slice(0, 56))}${p.product_name.length > 56 ? "..." : ""}</div>
              <div style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(p.product_id)} · ${escapeHtml(p.category_l1_label)}</div>
            </td>
            <td class="num">${fmtINR(p.discounted_price)}</td>
            <td class="num"><span class="badge badge-warning">${fmtPct(p.discount_percentage, 0)}</span></td>
            <td class="num" style="font-weight:600;">${p.rating !== null ? p.rating.toFixed(1) + " ★" : "—"}</td>
            <td class="num">${fmtInt(p.rating_count)}</td>
          </tr>`
        )
        .join("");
    }

    // Margin recovery candidates
    const marginBody = document.getElementById("margin-candidates-body");
    if (marginBody) {
      marginBody.innerHTML = (data.margin_recovery_candidates || [])
        .map(
          (p) => `
          <tr>
            <td>
              <div style="font-weight:600;">${escapeHtml(p.product_name.slice(0, 56))}${p.product_name.length > 56 ? "..." : ""}</div>
              <div style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(p.product_id)} · ${escapeHtml(p.category_l1_label)}</div>
            </td>
            <td class="num">${fmtINR(p.discounted_price)}</td>
            <td class="num"><span class="badge badge-positive">${fmtPct(p.discount_percentage, 0)}</span></td>
            <td class="num" style="font-weight:600;">${p.rating !== null ? p.rating.toFixed(1) + " ★" : "—"}</td>
            <td class="num">${fmtInt(p.rating_count)}</td>
          </tr>`
        )
        .join("");
    }

    // Duplicate investigation table
    const dupBody = document.getElementById("duplicate-audit-body");
    if (dupBody) {
      dupBody.innerHTML = (data.duplicate_investigation || [])
        .map(
          (d) => `
          <tr>
            <td class="tabular" style="font-weight:600;">${escapeHtml(d.product_id)}</td>
            <td>${escapeHtml(d.product_name.slice(0, 62))}${d.product_name.length > 62 ? "..." : ""}</td>
            <td class="num">${fmtInt(d.occurrences)}</td>
            <td class="num">${fmtInt(d.distinct_links)}</td>
            <td class="num">${fmtInt(d.distinct_rating_counts)}</td>
            <td class="num">${fmtInt(d.distinct_prices)}</td>
          </tr>`
        )
        .join("");
    }
  } catch (err) {
    showError("insights-error", err.message);
  }
}

/* --------------------------------------------------------------------------
   Bootstrap per active page
   -------------------------------------------------------------------------- */

document.addEventListener("DOMContentLoaded", async () => {
  initSidebarNavigation();
  const page = document.body.dataset.page;

  const reloadMap = {
    overview: loadOverviewPage,
    products: loadProductsPage,
    categories: loadCategoriesPage,
    pricing: loadPricingPage,
    reviews: loadReviewsPage,
    insights: null,
  };

  await initGlobalFilters(reloadMap[page] || null);

  if (page === "overview") {
    loadOverviewPage();
  } else if (page === "products") {
    bindProductsPageControls();
    loadProductsPage();
  } else if (page === "categories") {
    loadCategoriesPage();
  } else if (page === "pricing") {
    loadPricingPage();
  } else if (page === "reviews") {
    loadReviewsPage();
  } else if (page === "insights") {
    loadInsightsPage();
  }
});
