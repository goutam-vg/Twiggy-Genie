import { useState, type FormEvent } from "react";
import { AlertCircle, Loader2, UserPlus, UtensilsCrossed } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import type { DietType } from "../types/api";
import { ALLERGEN_OPTIONS, CITY_OPTIONS, DIET_OPTIONS } from "../utils/format";

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState<string>("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState<string>("500");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }

    const parsedBudget = budget.trim() ? Number(budget) : undefined;
    if (parsedBudget !== undefined && (Number.isNaN(parsedBudget) || parsedBudget <= 0)) {
      setError("Default budget must be a positive number.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      await register({
        name: name.trim(),
        email: email.trim(),
        password,
        city,
        address: address.trim() || undefined,
        diet,
        allergens,
        ...(parsedBudget !== undefined ? { budget: parsedBudget } : {}),
      });
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#FAF7F2] px-4 py-10">
      <div className="w-full max-w-2xl rounded-3xl border border-stone-200 bg-white p-7 shadow-lg sm:p-10">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#E85D04] text-white">
            <UtensilsCrossed className="h-5 w-5" />
          </span>
          <div>
            <h1 className="text-xl font-bold text-stone-900">Create your Twiggy Account</h1>
            <p className="text-xs text-stone-500">
              Set your city, dietary preferences, and allergens for Genie protection.
            </p>
          </div>
        </div>

        {error && (
          <div
            data-testid="register-error"
            className="mt-4 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700"
          >
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-6 space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="reg-name" className="block text-xs font-semibold text-stone-700">
                Full Name
              </label>
              <input
                id="reg-name"
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Aarav Sharma"
                className="mt-1 w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm focus:border-[#E85D04] focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="reg-email" className="block text-xs font-semibold text-stone-700">
                Email Address
              </label>
              <input
                id="reg-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="aarav@example.com"
                className="mt-1 w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm focus:border-[#E85D04] focus:outline-none"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="reg-password" className="block text-xs font-semibold text-stone-700">
                Password (min 8 chars)
              </label>
              <input
                id="reg-password"
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm focus:border-[#E85D04] focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="reg-city" className="block text-xs font-semibold text-stone-700">
                City
              </label>
              <select
                id="reg-city"
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="mt-1 w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm focus:border-[#E85D04] focus:outline-none"
              >
                {CITY_OPTIONS.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="reg-budget" className="block text-xs font-semibold text-stone-700">
                Default Budget (INR)
              </label>
              <input
                id="reg-budget"
                type="number"
                min={1}
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                className="mt-1 w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm focus:border-[#E85D04] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="reg-address" className="block text-xs font-semibold text-stone-700">
              Delivery Address (optional)
            </label>
            <input
              id="reg-address"
              type="text"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              placeholder="Indiranagar 100ft Rd"
              className="mt-1 w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm focus:border-[#E85D04] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-stone-700">Diet Preference</label>
            <div className="mt-1.5 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {DIET_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setDiet(opt.value)}
                  className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                    diet === opt.value
                      ? "border-[#E85D04] bg-[#FFF1E6] text-[#C2410C]"
                      : "border-stone-200 bg-white text-stone-700 hover:border-stone-300"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-stone-700">
              Allergens to Exclude
            </label>
            <div className="mt-1.5 flex flex-wrap gap-2">
              {ALLERGEN_OPTIONS.map((item) => {
                const active = allergens.includes(item);
                return (
                  <button
                    key={item}
                    type="button"
                    onClick={() => toggleAllergen(item)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium capitalize ${
                      active
                        ? "border-rose-300 bg-rose-50 text-rose-800"
                        : "border-stone-200 bg-stone-50 text-stone-600"
                    }`}
                  >
                    {item}
                  </button>
                );
              })}
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            data-testid="register-submit-btn"
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#E85D04] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#D9480F] disabled:opacity-60"
          >
            {submitting ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <UserPlus className="h-4 w-4" />
            )}
            {submitting ? "Creating account..." : "Create Account"}
          </button>
        </form>

        <p className="mt-5 text-center text-xs text-stone-600">
          Already have an account?{" "}
          <Link to="/login" className="font-semibold text-[#E85D04] hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
