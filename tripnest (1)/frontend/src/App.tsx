import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { useEffect } from "react";
import BookingPage from "./pages/BookingPage";
import HomePage from "./pages/HomePage";
import HotelPage from "./pages/HotelPage";
import MyBookingsPage from "./pages/MyBookingsPage";
import PlanPage from "./pages/PlanPage";
import SearchPage from "./pages/SearchPage";

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

export default function App() {
  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        <div className="container topbar-inner">
          <Link to="/" className="brand" aria-label="TripNest home">
            <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true">
              <rect width="32" height="32" rx="8" fill="currentColor" />
              <path d="M7 20c2-7 16-7 18 0-4 4-14 4-18 0z" fill="#f7f3ea" />
              <circle cx="16" cy="12" r="3" fill="#e4572e" />
            </svg>
            <span>TripNest</span>
          </Link>
          <nav aria-label="Main">
            <NavLink to="/my-bookings">My bookings</NavLink>
          </nav>
        </div>
      </header>
      <ScrollToTop />
      <main id="main" className="container main">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/plan" element={<PlanPage />} />
          <Route path="/hotels/:id" element={<HotelPage />} />
          <Route path="/booking/:reference" element={<BookingPage />} />
          <Route path="/my-bookings" element={<MyBookingsPage />} />
          <Route
            path="*"
            element={
              <div className="empty">
                <h2>Page not found</h2>
                <p>
                  <Link to="/">Go back home</Link>
                </p>
              </div>
            }
          />
        </Routes>
      </main>
      <footer className="footer">
        <div className="container">
          TripNest is a portfolio project. All hotels are fictional and no payment is taken.
        </div>
      </footer>
    </>
  );
}
