import { useState } from "react";
import {
  Compass,
  Home,
  LogOut,
  MapPin,
  Menu,
  Package,
  ShoppingBag,
  Sparkles,
  User,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useFoodDiscovery } from "../../context/FoodDiscoveryContext";
import { useGenie } from "../../context/GenieContext";

const NAV_ITEMS = [
  { to: "/", label: "Home", icon: Home },
  { to: "/explore", label: "Explore", icon: Compass },
  { to: "/genie", label: "Genie", icon: Sparkles },
  { to: "/orders", label: "Orders", icon: Package },
  { to: "/profile", label: "Profile", icon: User },
];

export function Navbar() {
  const { user, logout } = useAuth();
  const { selectedCity } = useFoodDiscovery();
  const { cart } = useGenie();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = async () => {
    setMobileOpen(false);
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <header className="sticky top-0 z-40 border-b border-stone-200/80 bg-white/95 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <Link to="/" className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#E85D04] to-[#F48C06] text-white shadow-sm">
            <UtensilsCrossed className="h-5 w-5" />
          </span>
          <div>
            <span className="block text-base font-bold tracking-tight text-[#252525]">TWIGGY</span>
            <span className="block -mt-0.5 text-[11px] font-medium text-[#E96A32]">
              Fresh Food, Fast
            </span>
          </div>
        </Link>

        {/* Desktop Nav */}
        <nav className="hidden items-center gap-1 md:flex" aria-label="Primary Navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-medium transition ${
                  isActive
                    ? "bg-[#FFF1E6] text-[#C2410C]"
                    : "text-stone-600 hover:bg-stone-100 hover:text-stone-900"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        {/* Right Controls */}
        <div className="hidden items-center gap-2.5 md:flex">
          {user && (
            <div className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-[#FFF8F0] px-3 py-1.5 text-xs">
              <MapPin className="h-3.5 w-3.5 text-[#E96A32]" />
              <span className="font-semibold text-[#252525]">{selectedCity}</span>
              <span className="text-stone-300">|</span>
              <span className="text-stone-600">{user.name.split(" ")[0]}</span>
            </div>
          )}

          <Link
            to="/genie"
            aria-label="Open Genie Cart"
            className="relative inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-stone-700 transition hover:border-orange-300 hover:bg-orange-50/50"
          >
            <ShoppingBag className="h-4 w-4 text-[#E85D04]" />
            <span>Cart</span>
            <span
              data-testid="navbar-cart-count"
              className="rounded-full bg-[#E85D04] px-1.5 py-0.5 text-[11px] font-bold text-white"
            >
              {cart?.item_count ?? 0}
            </span>
          </Link>

          <button
            type="button"
            onClick={() => void handleLogout()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 px-3 py-2 text-xs font-medium text-stone-600 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700"
          >
            <LogOut className="h-3.5 w-3.5" />
            Logout
          </button>
        </div>

        {/* Mobile Toggle */}
        <div className="flex items-center gap-2 md:hidden">
          <Link
            to="/genie"
            className="inline-flex items-center gap-1 rounded-xl border border-stone-200 px-2.5 py-1.5 text-xs font-semibold text-stone-700"
          >
            <ShoppingBag className="h-4 w-4 text-[#E85D04]" />
            <span>{cart?.item_count ?? 0}</span>
          </Link>
          <button
            type="button"
            aria-label="Toggle Menu"
            onClick={() => setMobileOpen((v) => !v)}
            className="rounded-xl border border-stone-200 p-2 text-stone-700"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {/* Mobile Dropdown */}
      {mobileOpen && (
        <div className="border-t border-stone-200 bg-white px-4 py-3 md:hidden">
          {user && (
            <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl bg-[#FFF8F0] p-2.5 text-xs">
              <MapPin className="h-3.5 w-3.5 text-[#E96A32]" />
              <span className="font-semibold text-stone-900">{user.name}</span>
              <span className="text-stone-500">• {selectedCity}</span>
            </div>
          )}
          <nav className="grid grid-cols-2 gap-1.5">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-medium ${
                    isActive ? "bg-[#FFF1E6] text-[#C2410C]" : "text-stone-700 hover:bg-stone-100"
                  }`
                }
              >
                <Icon className="h-4 w-4" />
                {label}
              </NavLink>
            ))}
          </nav>
          <button
            type="button"
            onClick={() => void handleLogout()}
            className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm font-medium text-rose-700"
          >
            <LogOut className="h-4 w-4" />
            Logout
          </button>
        </div>
      )}
    </header>
  );
}
