
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import ProductCard from "../components/ProductCard";
import { categories } from "../data";
import { homeImages } from "../data/homeImages";

import { API_BASE_URL } from "../api/config";

function resolveMediaUrl(image) {
    if (typeof image === "string" && image.trim()) {
        if (/^https?:\/\//i.test(image)) return image;
        if (image.startsWith("/")) return `${API_BASE_URL}${image}`;
    }
    return "";
}

async function fetchJson(url, label) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`${label} API request failed (${response.status})`);
    return response.json();
}

function Home() {
    const [featuredProducts, setFeaturedProducts] = useState([]);
    const [featuredLoading, setFeaturedLoading] = useState(true);
    const [featuredError, setFeaturedError] = useState("");
    const [featuredArtisans, setFeaturedArtisans] = useState([]);
    const [featuredArtisansLoading, setFeaturedArtisansLoading] = useState(true);
    const [featuredArtisansError, setFeaturedArtisansError] = useState("");

    useEffect(() => {
        let cancelled = false;

        async function loadFeaturedProducts() {
            try {
                const artisansRequest = fetchJson("/api/users/artisans/", "Artisan")
                    .then((publicArtisans) => {
                        if (!cancelled) {
                            setFeaturedArtisans(
                                Array.isArray(publicArtisans) ? publicArtisans.slice(0, 3) : [],
                            );
                            setFeaturedArtisansLoading(false);
                        }
                        return publicArtisans;
                    })
                    .catch((requestError) => {
                        if (!cancelled) {
                            setFeaturedArtisansError(
                                requestError instanceof Error
                                    ? requestError.message
                                    : "Unable to load artisans.",
                            );
                            setFeaturedArtisansLoading(false);
                        }
                        throw requestError;
                    });
                const [productsResult, artisansResult, categoriesResult] = await Promise.allSettled([
                    fetchJson("/api/products/?page_size=6", "Product"),
                    artisansRequest,
                    fetchJson("/api/products/categories/", "Category"),
                ]);

                if (cancelled) return;

                const publicArtisans = artisansResult.status === "fulfilled"
                    ? artisansResult.value
                    : [];

                if (productsResult.status === "rejected") throw productsResult.reason;
                if (categoriesResult.status === "rejected") throw categoriesResult.reason;

                const productsPage = productsResult.value;
                const publicCategories = categoriesResult.value;

                const artisanNames = new Map(
                    (Array.isArray(publicArtisans) ? publicArtisans : []).map((artisan) => [
                        artisan.id,
                        artisan.store_name?.trim() || artisan.username,
                    ])
                );
                const categoryNames = new Map(
                    (Array.isArray(publicCategories) ? publicCategories : []).map((category) => [
                        category.id,
                        category.name,
                    ])
                );
                const categoryMap = {
                    Jewellery: "Jewelry & Accessories",
                    Crochet: "Clothing & Fabrics",
                    Paintings: "Art & Stationery",
                    Pottery: "Home & Living",
                    "Home Decor": "Home & Living",
                };

                const normalized = (Array.isArray(productsPage.results) ? productsPage.results : []).map((product) => {
                    const backendCategory = categoryNames.get(product.category);
                    const category = backendCategory ? (categoryMap[backendCategory] || backendCategory) : "";
                    const image = typeof product.image === "string" && product.image.trim()
                        ? (/^https?:\/\//i.test(product.image) ? product.image : `${API_BASE_URL}${product.image}`)
                        : homeImages.featuredProducts[1];

                    return {
                        id: product.id,
                        name: product.name,
                        description: product.description,
                        price: Number(product.price),
                        available: Number(product.stock) > 0,
                        category,
                        artisan: product.artisan ? (artisanNames.get(product.artisan) || "Independent artisan") : "Independent artisan",
                        image,
                    };
                });

                if (!cancelled) setFeaturedProducts(normalized);
            } catch (error) {
                if (!cancelled) {
                    setFeaturedError(error instanceof Error ? error.message : "Unable to load featured creations.");
                }
            } finally {
                if (!cancelled) setFeaturedLoading(false);
            }
        }

        loadFeaturedProducts();
        return () => {
            cancelled = true;
        };
    }, []);

    return (
        <div className="home-page">
            <section className="hero-section">
                <div className="hero-content">
                    <p className="eyebrow"><span></span> Handmade with love</p>
                    <h1>
                        Every Creation<br /><em>Has a Story</em>
                    </h1>
                    <p>
                        Discover beautiful handmade treasures, crafted with passion by talented artisans. Bring home something unique and support the hands behind every creation.
                    </p>
                    <div className="hero-buttons">
                        <Link to="/products" className="btn btn-primary">Explore Collection</Link>
                        <Link to="/artisans" className="hero-link-editorial">Meet Our Artisans <span>↗</span></Link>
                    </div>
                    <div className="hero-edition"><span>01</span><p>Curated Indian craft<br />New seasonal collection</p></div>
                </div>
                <div className="hero-visual">
                    <div className="hero-photo">
                        <img src={homeImages.hero.primary} alt="Hand-thrown terracotta pottery collection" />
                    </div>
                    <div className="hero-detail-photo">
                        <img src={homeImages.hero.detail} alt="Detailed handmade ceramic vessel" />
                    </div>
                    <aside className="hero-note"><span>“</span><p>Made slowly.<br />Kept forever.</p></aside>
                </div>
            </section>

            <section className="section category-section">
                <div className="section-heading"><div><p className="eyebrow">Curated collections</p><h2>Shop by Category</h2><p className="section-subtitle">Objects made for rituals, rooms and everyday moments.</p></div><Link to="/products" className="text-link">Shop all categories</Link></div>
                <div className="category-grid">
                    {categories.map((category) => (
                        <Link to={`/products?category=${encodeURIComponent(category.filter)}`} className="category-card" key={category.name}>
                            <img src={homeImages.categories[category.name]} alt={category.name} />
                            <div><h3>{category.name}</h3><p>{category.description}</p><span>Explore</span></div>
                        </Link>
                    ))}
                </div>
            </section>

            <section className="section featured-section">
                <div className="section-heading"><div><p className="eyebrow">Our favourites</p><h2>Featured Creations</h2><p className="section-subtitle">Discover creations that deserve a special place in your life.</p></div><Link to="/products" className="text-link">View all products</Link></div>
                {featuredLoading ? (
                    <div className="empty-state"><p className="eyebrow">Loading</p><h2>Gathering featured creations</h2></div>
                ) : featuredError ? (
                    <div className="empty-state"><p className="eyebrow">Could not load products</p><h2>Something went wrong</h2><p>{featuredError}</p></div>
                ) : featuredProducts.length ? (
                    <div className="product-grid">{featuredProducts.map((product) => <ProductCard product={product} key={product.id} />)}</div>
                ) : (
                    <div className="empty-state"><p className="eyebrow">Featured collection</p><h2>No products available yet</h2><p>Artisans will appear here as they add new creations.</p></div>
                )}
                <div className="view-all-wrap"><Link to="/products" className="btn btn-primary">View All Products</Link></div>
            </section>

            <section className="section artisans-section">
                <div className="section-heading"><div><p className="eyebrow">The makers</p><h2>Meet the Artisans</h2><p className="section-subtitle">Every creation begins with a person, a practice and a place.</p></div><Link to="/artisans" className="text-link">Discover Artisans</Link></div>
                {featuredArtisansLoading ? (
                    <div className="empty-state"><p className="eyebrow">Loading</p><h2>Gathering artisan profiles</h2></div>
                ) : featuredArtisansError ? (
                    <div className="empty-state"><p className="eyebrow">Could not load artisans</p><h2>Something went wrong</h2><p>{featuredArtisansError}</p></div>
                ) : featuredArtisans.length ? (
                    <div className="artisan-grid">
                        {featuredArtisans.map((artisan) => {
                            const artisanName = artisan.store_name?.trim() || artisan.username;
                            const profilePhoto = resolveMediaUrl(artisan.profile_photo);
                            const initial = artisanName?.trim()?.charAt(0)?.toUpperCase() || "?";

                            return (
                                <Link to={`/artisans/${artisan.id}`} className="artisan-card" key={artisan.id}>
                                    <div className={`artisan-card-image ${profilePhoto ? "" : "artisan-card-image-placeholder"}`}>
                                        {profilePhoto
                                            ? <img src={profilePhoto} alt={artisanName} />
                                            : <span aria-label={`${artisanName} profile image not added`}>{initial}</span>}
                                    </div>
                                    <h3>{artisanName}</h3>
                                    <p className="artisan-speciality">{artisan.craft_specialisation}</p>
                                    <p className="artisan-story-short">{artisan.bio}</p>
                                    <span>{artisan.location}</span>
                                    <span className="artisan-view-link">View Profile <b>↗</b></span>
                                </Link>
                            );
                        })}
                    </div>
                ) : (
                    <div className="empty-state"><p className="eyebrow">Meet the makers</p><h2>No artisan profiles available yet</h2><p>Artisan profiles will appear here when they are published.</p></div>
                )}
            </section>

            <section className="why-section">
                <div className="section-heading"><div><p className="eyebrow">Our difference</p><h2>Why Choose Kaarigar Hub</h2></div></div>
                <div className="why-grid">
                    <article><span>01</span><h3>Made with Love</h3><p>Every product reflects individual craftsmanship.</p></article>
                    <article><span>02</span><h3>Direct Artisan Connection</h3><p>Meet the people and traditions behind every piece.</p></article>
                    <article><span>03</span><h3>Unique Creations</h3><p>Discover objects that are personal and not mass-produced.</p></article>
                    <article><span>04</span><h3>Custom Requests</h3><p>Request personalised pieces directly from independent creators.</p></article>
                </div>
            </section>

            <section className="promo-section">
                <div className="promo-image"><img src={homeImages.promotional.meaningfulHome} alt="Thoughtfully curated handmade home decor" /></div>
                <div className="promo-copy"><p className="eyebrow">The handmade edit</p><h2>Bring Home<br /><em>Something Meaningful</em></h2><Link to="/products" className="btn btn-light">Explore Collection</Link></div>
            </section>
        </div>
    );
}

export default Home;
