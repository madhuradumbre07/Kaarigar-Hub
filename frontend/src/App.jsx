
import { BrowserRouter, Routes, Route } from "react-router-dom";

import Navbar from "./components/Navbar";
import Footer from "./components/Footer";

import Home from "./pages/Home";
import Products from "./pages/Products";
import ProductDetails from "./pages/ProductDetails";
import ArtisanProfile from "./pages/ArtisanProfile";
import Artisans from "./pages/Artisans";
import Login from "./pages/Login";
import Register from "./pages/Register";
import About from "./pages/About";
import ProfileComplete from "./pages/ProfileComplete";
import ArtisanDashboard from "./pages/ArtisanDashboard";
import AdminPayouts from "./pages/AdminPayouts";
import AdminDashboard from "./pages/AdminDashboard";
import Wishlist from "./pages/Wishlist";
import CustomRequests from "./pages/CustomRequests";
import Cart from "./pages/Cart";
import BuyerOrders from "./pages/BuyerOrders";
import ResetPassword from "./pages/ResetPassword";
import { AuthProvider } from "./context/AuthContext";

import "./App.css";

function App() {
    return (
        <AuthProvider>
            <BrowserRouter>
                <div className="app-shell">
                    <Navbar />

                    <main className="page-content">
                        <Routes>
                            <Route path="/" element={<Home />} />
                            <Route path="/products" element={<Products />} />
                            <Route path="/products/:id" element={<ProductDetails />} />
                            <Route path="/artisans" element={<Artisans />} />
                            <Route path="/artisans/:id" element={<ArtisanProfile />} />
                            <Route path="/login" element={<Login />} />
                            <Route path="/reset-password/:uid/:token" element={<ResetPassword />} />
                            <Route path="/register" element={<Register />} />
                            <Route path="/profile/complete" element={<ProfileComplete />} />
                            <Route path="/artisan/dashboard" element={<ArtisanDashboard />} />
                            <Route path="/admin" element={<AdminDashboard />} />
                            <Route path="/admin/payouts" element={<AdminPayouts />} />
                            <Route path="/wishlist" element={<Wishlist />} />
                            <Route path="/cart" element={<Cart />} />
                            <Route path="/my-orders" element={<BuyerOrders />} />
                            <Route path="/my-orders/:orderId" element={<BuyerOrders />} />
                            <Route path="/my-requests" element={<CustomRequests />} />
                            <Route path="/artisan/requests" element={<CustomRequests />} />
                            <Route path="/custom-requests/:id" element={<CustomRequests />} />
                            <Route path="/about" element={<About />} />
                        </Routes>
                    </main>

                    <Footer />
                </div>
            </BrowserRouter>
        </AuthProvider>
    );
}

export default App;
