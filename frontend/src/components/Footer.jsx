
import { Link } from "react-router-dom";

function Footer() {
    return (
        <footer className="footer">
          <div className="footer-main">
            <div className="footer-brand">
              <Link to="/" className="brand footer-logo"><span>Kaarigar Hub</span><small>Artisan Market</small></Link>
              <p>A considered marketplace for handmade objects and the independent Indian artisans behind them.</p>
            </div>
            <div className="footer-links">
              <div><h3>Explore</h3><Link to="/products">Shop all</Link><Link to="/artisans">Meet artisans</Link><Link to="/about">About Us</Link></div>
              <div><h3>Account</h3><Link to="/login">Login</Link><Link to="/register">Register</Link><Link to="/">Contact</Link></div>
              <div><h3>Follow</h3><a href="#instagram">Instagram</a><a href="#pinterest">Pinterest</a><a href="#facebook">Facebook</a></div>
            </div>
          </div>
          <div className="footer-bottom">
            <p>© 2026 Kaarigar Hub. All rights reserved.</p>
            <div><Link to="/">Privacy</Link><Link to="/">Terms</Link></div>
          </div>
        </footer>
    );
}

export default Footer;
