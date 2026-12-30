import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import {
  authenticatedFetch,
  readApiError,
  loginUser,
  loginWithGoogle as authenticateWithGoogle,
  logoutUser,
  checkRefreshSession,
  refreshAccessToken,
  registerUser,
  clearAccessToken,
} from "../api/auth";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [profile, setProfile] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [wishlistItems, setWishlistItems] = useState([]);
  const [wishlistIds, setWishlistIds] = useState(new Set());
  const [wishlistLoading, setWishlistLoading] = useState(false);
  const [wishlistError, setWishlistError] = useState("");
  const [cartItems, setCartItems] = useState([]);
  const [cartTotal, setCartTotal] = useState("0");
  const [cartLoading, setCartLoading] = useState(false);
  const [cartError, setCartError] = useState("");

  const loadProfile = useCallback(async () => {
    const response = await authenticatedFetch("/api/users/profile/");
    if (!response.ok) {
      setProfile(null);
      return null;
    }
    const data = await response.json();
    setProfile(data);
    return data;
  }, []);

  const loadWishlist = useCallback(async () => {
    setWishlistLoading(true);
    setWishlistError("");
    try {
      const response = await authenticatedFetch("/api/users/wishlist/");
      if (!response.ok) throw new Error(await readApiError(response));
      const data = await response.json();
      const items = Array.isArray(data) ? data : [];
      setWishlistItems(items);
      setWishlistIds(new Set(items
        .map((item) => item.product?.id)
        .filter((productId) => productId != null)));
      return items;
    } catch (error) {
      setWishlistItems([]);
      setWishlistIds(new Set());
      setWishlistError(error instanceof Error ? error.message : "Unable to load wishlist.");
      return [];
    } finally {
      setWishlistLoading(false);
    }
  }, []);

  const toggleWishlist = useCallback(async (productId) => {
    if (!profile) throw new Error("Please login to use your wishlist.");
    if (profile.role !== "BUYER") throw new Error("Buyer account required.");

    if (wishlistIds.has(productId)) {
      const response = await authenticatedFetch(`/api/users/wishlist/${productId}/`, {
        method: "DELETE",
      });
      if (!response.ok) throw new Error(await readApiError(response));
    } else {
      const response = await authenticatedFetch("/api/users/wishlist/", {
        method: "POST",
        body: JSON.stringify({ product_id: productId }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
    }

    await loadWishlist();
  }, [profile, wishlistIds, loadWishlist]);

  const loadCart = useCallback(async () => {
    setCartLoading(true);
    setCartError("");
    try {
      const response = await authenticatedFetch("/api/users/cart/");
      if (!response.ok) throw new Error(await readApiError(response));
      const data = await response.json();
      setCartItems(Array.isArray(data.items) ? data.items : []);
      setCartTotal(data.total || "0");
      return data;
    } catch (error) {
      setCartItems([]);
      setCartTotal("0");
      setCartError(error instanceof Error ? error.message : "Unable to load cart.");
      return { items: [], total: "0" };
    } finally {
      setCartLoading(false);
    }
  }, []);

  const addToCart = useCallback(async (productId, quantity = 1) => {
    if (!profile) throw new Error("Please login to add items to your cart.");
    if (profile.role !== "BUYER") throw new Error("Buyer account required.");

    const response = await authenticatedFetch("/api/users/cart/", {
      method: "POST",
      body: JSON.stringify({ product_id: productId, quantity }),
    });
    if (!response.ok) throw new Error(await readApiError(response));
    await loadCart();
  }, [profile, loadCart]);

  const updateCartQuantity = useCallback(async (productId, quantity) => {
    const response = await authenticatedFetch(`/api/users/cart/${productId}/`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    });
    if (!response.ok) throw new Error(await readApiError(response));
    await loadCart();
  }, [loadCart]);

  const removeFromCart = useCallback(async (productId) => {
    const response = await authenticatedFetch(`/api/users/cart/${productId}/`, {
      method: "DELETE",
    });
    if (!response.ok) throw new Error(await readApiError(response));
    await loadCart();
  }, [loadCart]);

  useEffect(() => {
    let cancelled = false;

    async function restoreSession() {
      try {
        if (await checkRefreshSession()) {
          await refreshAccessToken();
          if (!cancelled) await loadProfile();
        } else {
          clearAccessToken();
        }
      } catch {
        if (!cancelled) setProfile(null);
      } finally {
        if (!cancelled) setAuthLoading(false);
      }
    }

    restoreSession();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (profile?.role === "BUYER") {
      loadWishlist();
      loadCart();
    } else if (profile) {
      setWishlistItems([]);
      setWishlistIds(new Set());
      setWishlistError("");
      setCartItems([]);
      setCartTotal("0");
      setCartError("");
    }
  }, [profile, loadWishlist, loadCart]);

  const login = useCallback(async (email, password, remember) => {
    const data = await loginUser(email, password, remember);
    const nextProfile = await loadProfile();
    return { ...data, profile: nextProfile };
  }, [loadProfile]);

  const loginWithGoogle = useCallback(async (credential, role, remember = true) => {
    const data = await authenticateWithGoogle(credential, role, remember);
    const nextProfile = await loadProfile();
    return { ...data, profile: nextProfile };
  }, [loadProfile]);

  const register = useCallback(async (payload) => registerUser(payload), []);

  const logout = useCallback(async () => {
    await logoutUser();
    clearAccessToken();
    setProfile(null);
    setWishlistItems([]);
    setWishlistIds(new Set());
    setWishlistError("");
    setCartItems([]);
    setCartTotal("0");
    setCartError("");
  }, []);

  const value = useMemo(() => ({
    profile,
    authLoading,
    wishlistItems,
    wishlistIds,
    wishlistLoading,
    wishlistError,
    cartItems,
    cartTotal,
    cartLoading,
    cartError,
    login,
    loginWithGoogle,
    register,
    logout,
    loadProfile,
    loadWishlist,
    toggleWishlist,
    loadCart,
    addToCart,
    updateCartQuantity,
    removeFromCart,
  }), [profile, authLoading, wishlistItems, wishlistIds, wishlistLoading, wishlistError, cartItems, cartTotal, cartLoading, cartError, login, loginWithGoogle, register, logout, loadProfile, loadWishlist, toggleWishlist, loadCart, addToCart, updateCartQuantity, removeFromCart]);

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
}
