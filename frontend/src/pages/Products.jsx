
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import ProductCard from "../components/ProductCard";
import { imageConfig } from "../data/imageConfig";

import { API_BASE_URL } from "../api/config";

const categoryMap = {
  Jewellery: "Jewelry & Accessories",
  Crochet: "Clothing & Fabrics",
  Paintings: "Art & Stationery",
  Pottery: "Home & Living",
  "Home Decor": "Home & Living",
};

const categoryFallbackImages = {
  "Home & Living": imageConfig.categories["Home & Living"],
  "Jewelry & Accessories": imageConfig.categories["Jewelry & Accessories"],
  "Clothing & Fabrics": imageConfig.categories["Clothing & Fabrics"],
  "Art & Stationery": imageConfig.categories["Art & Stationery"],
  "Festive & Gifts": imageConfig.categories["Festive & Gifts"],
};

const apiPromiseCache = new Map();

function fetchJson(url) {
  if (!apiPromiseCache.has(url)) {
    const promise = fetch(url)
      .then((response) => {
        if (!response.ok) {
          throw new Error(`API request failed (${response.status})`);
        }
        return response.json();
      })
      .catch((error) => {
        apiPromiseCache.delete(url);
        throw error;
      });
    apiPromiseCache.set(url, promise);
  }
  return apiPromiseCache.get(url);
}

async function fetchAllProducts() {
  let nextUrl = `${API_BASE_URL}/api/products/`;
  const products = [];

  while (nextUrl) {
    const page = await fetchJson(nextUrl);
    products.push(...(Array.isArray(page.results) ? page.results : []));
    if (typeof page.next === "string" && page.next) {
      nextUrl = /^https?:\/\//i.test(page.next)
        ? page.next
        : `${API_BASE_URL}${page.next.startsWith("/") ? "" : "/"}${page.next}`;
    } else {
      nextUrl = null;
    }
  }

  return products;
}

function resolveProductImage(image, category) {
  if (typeof image === "string" && image.trim()) {
    if (/^https?:\/\//i.test(image)) return image;
    if (image.startsWith("/")) return `${API_BASE_URL}${image}`;
  }
  return categoryFallbackImages[category] || imageConfig.hero.detail;
}

const MAIN_CATEGORIES = [
  "All",
  "Home & Living",
  "Jewelry & Accessories",
  "Clothing & Fabrics",
  "Art & Stationery",
  "Festive & Gifts",
];

function Products() {
  const [search, setSearch] = useState("");
  const [searchParams, setSearchParams] = useSearchParams();
  const initialCategory = searchParams.get("category") || "All";
  const [category, setCategory] = useState(initialCategory);
  const [sort, setSort] = useState("featured");
  const [priceRange, setPriceRange] = useState("all");
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retryCount, setRetryCount] = useState(0);
  const categories = MAIN_CATEGORIES;

  useEffect(() => {
    let cancelled = false;

    async function loadProducts() {
      setLoading(true);
      setError("");

      try {
        const [categoryResponse, artisanResponse, apiProducts] = await Promise.all([
          fetchJson(`${API_BASE_URL}/api/products/categories/`),
          fetchJson(`${API_BASE_URL}/api/users/artisans/`),
          fetchAllProducts(),
        ]);

        const categoryNames = new Map(
          categoryResponse.map((item) => [item.id, item.name])
        );
        const artisanNames = new Map(
          artisanResponse.map((item) => [
            item.id,
            item.store_name?.trim() || item.username,
          ])
        );

        const normalizedProducts = apiProducts.map((product) => {
          const backendCategoryName = categoryNames.get(product.category);
          const displayCategory = backendCategoryName
            ? categoryMap[backendCategoryName] || "Uncategorized"
            : "Uncategorized";
          const artisanName = product.artisan
            ? artisanNames.get(product.artisan) || "Artisan not listed"
            : "Artisan not listed";

          return {
            id: product.id,
            name: product.name,
            description: product.description,
            price: Number(product.price),
            available: Number(product.stock) > 0,
            created_at: product.created_at,
            category: displayCategory,
            artisan: artisanName,
            image: resolveProductImage(product.image, displayCategory),
          };
        });

        if (!cancelled) setProducts(normalizedProducts);
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Unable to load products.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadProducts();
    return () => {
      cancelled = true;
    };
  }, [retryCount]);

  const visibleProducts = useMemo(() => {
    const query = search.trim().toLowerCase();
    let result = products.filter((product) =>
      (category === "All" || product.category === category) &&
      (priceRange === "all" || (priceRange === "under2500" && product.price < 2500) || (priceRange === "2500to4000" && product.price >= 2500 && product.price <= 4000) || (priceRange === "above4000" && product.price > 4000)) &&
      (!query || `${product.name} ${product.category} ${product.artisan}`.toLowerCase().includes(query))
      );
    if (sort === "low") result = [...result].sort((a, b) => a.price - b.price);
    if (sort === "high") result = [...result].sort((a, b) => b.price - a.price);
    if (sort === "newest") result = [...result].sort((a, b) =>
      String(b.created_at || "").localeCompare(String(a.created_at || ""))
    );
    return result;
  }, [search, category, sort, priceRange, products]);

  const chooseCategory = (item) => {
    setCategory(item);
    if (item === "All") setSearchParams({});
    else setSearchParams({ category: item });
  };

  return (
    <div className="catalog-page">
      <header className="catalog-header">
        <p className="eyebrow">The handmade collection</p>
        <h1>Find Something Beautiful</h1>
        <p>Discover unique handmade creations made slowly by independent Indian artisans.</p>
      </header>
      <section className="catalog-controls">
        <label className="search-field">
          <span>Search</span>
          <div className="catalog-search-input">
            <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4 4"/></svg>
            <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search handmade treasures..." aria-label="Search handmade treasures" />
          </div>
        </label>
        <label className="sort-field"><span>Sort by</span><select value={sort} onChange={(event) => setSort(event.target.value)}><option value="featured">Featured</option><option value="low">Price: low to high</option><option value="high">Price: high to low</option><option value="newest">Newest</option></select></label>
        <label className="sort-field"><span>Price range</span><select value={priceRange} onChange={(event) => setPriceRange(event.target.value)}><option value="all">All prices</option><option value="under2500">Under ₹2,500</option><option value="2500to4000">₹2,500–₹4,000</option><option value="above4000">Above ₹4,000</option></select></label>
      </section>
      <div className="category-pills" aria-label="Product categories">
        {categories.map((item) => <button type="button" className={category === item ? "active" : ""} onClick={() => chooseCategory(item)} key={item}>{item}</button>)}
      </div>
      {loading ? (
        <div className="empty-state"><p className="eyebrow">Loading</p><h2>Gathering the collection</h2><p>Please wait while we load the handmade pieces.</p></div>
      ) : error ? (
        <div className="empty-state"><p className="eyebrow">Could not load products</p><h2>Something went wrong</h2><p>{error}</p><button type="button" className="btn btn-primary" onClick={() => setRetryCount((value) => value + 1)}>Try again</button></div>
      ) : visibleProducts.length ? (
        <><p className="results-count">{visibleProducts.length} pieces found</p><div className="product-grid catalog-grid">{visibleProducts.map((product) => <ProductCard product={product} key={product.id} />)}</div></>
      ) : (
        <div className="empty-state"><p className="eyebrow">No matches</p><h2>We could not find that piece</h2><p>Try another search or explore the full collection.</p><button type="button" className="btn btn-primary" onClick={() => { setSearch(""); setCategory("All"); setSearchParams({}); setPriceRange("all"); }}>Clear filters</button></div>
      )}
    </div>
  );
}

export default Products;
