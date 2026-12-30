
import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

function Navbar() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const { profile, logout, authLoading, cartItems } = useAuth();
  const closeMenu = () => setOpen(false);
  const handleLogout = async () => {
    closeMenu();
    await logout();
    navigate("/login");
  };

  return (
    <header className="navbar">
      <div className="nav-inner">
        <Link to="/" className="brand" onClick={closeMenu} aria-label="Kaarigar Hub home">
          <span>Kaarigar Hub</span>
          <small>Artisan Market</small>
        </Link>

        <button
          className={`menu-toggle ${open ? "open" : ""}`}
          type="button"
          aria-label="Toggle navigation"
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
        >
          <span></span><span></span><span></span>
        </button>

        <nav className={`nav-content ${open ? "open" : ""}`} aria-label="Main navigation">
          <div className="nav-links">
            <NavLink to="/" end onClick={closeMenu}>Home</NavLink>
            <NavLink to="/products" onClick={closeMenu}>Shop</NavLink>
            <NavLink to="/artisans" onClick={closeMenu}>Artisans</NavLink>
            <NavLink to="/about" onClick={closeMenu}>About Us</NavLink>
          </div>
          <div className="nav-actions">
            <Link to="/products" className="nav-search" aria-label="Search products">
              <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4 4"/></svg>
            </Link>
            {!authLoading && profile ? (
              <>
                {profile.is_staff === true && (
                  <Link to="/admin" className="nav-login" onClick={closeMenu}>
                    Admin dashboard
                  </Link>
                )}
                {profile.role === "ARTISAN" && (
                  <>
                    <Link to="/artisan/dashboard" className="nav-login" onClick={closeMenu}>
                      Dashboard
                    </Link>
                    <Link to="/artisan/requests" className="nav-login" onClick={closeMenu}>
                      Requests
                    </Link>
                  </>
                )}
                {profile.role === "BUYER" && (
                  <>
                    <Link to="/cart" className="nav-cart" onClick={closeMenu} aria-label="Shopping cart">
                      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 4h2l2.4 9.2h8.9l2-6H6.2"/><circle cx="9" cy="18" r="1"/><circle cx="17" cy="18" r="1"/></svg>
                      {cartItems.length > 0 && <span>{cartItems.length}</span>}
                    </Link>
                    <Link to="/my-orders" className="nav-login" onClick={closeMenu}>My Orders</Link>
                    <Link to="/wishlist" className="nav-wishlist" onClick={closeMenu} aria-label="Wishlist">
                      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1.1L12 21.3l7.8-7.8 1.1-1.1a5.5 5.5 0 0 0-.1-7.8Z"/></svg>
                    </Link>
                    <Link to="/my-requests" className="nav-login" onClick={closeMenu}>My Requests</Link>
                  </>
                )}
                {profile.id && (
                  <Link to="/profile/complete" className="nav-login" onClick={closeMenu}>
                    {profile.username}
                  </Link>
                )}
                <button type="button" className="nav-register" onClick={handleLogout}>Logout</button>
              </>
            ) : (
              <>
                <Link to="/login" className="nav-login" onClick={closeMenu}>Login</Link>
                <Link to="/register" className="nav-register" onClick={closeMenu}>Register</Link>
              </>
            )}
          </div>
        </nav>
      </div>
    </header>
  );
}

export default Navbar;
