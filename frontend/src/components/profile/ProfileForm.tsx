import { useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Save, ShieldCheck } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useGenie } from "../../context/GenieContext";
import type { DietType } from "../../types/api";
import { ALLERGEN_OPTIONS, CITY_OPTIONS, DIET_OPTIONS } from "../../utils/format";
import { Badge, dietTone } from "../ui/Badge";

export function ProfileForm() {
  const { user, effectiveFoodMode, updateProfile } = useAuth();
  const { cart, orderPreview, invalidatePreviewOnProfileChange } = useGenie();

  const [city, setCity] = useState(user?.profile.city ?? "Bengaluru");
  const [address, setAddress] = useState(user?.profile.delivery_address ?? "");
  const [diet, setDiet] = useState<DietType>(user?.profile.diet ?? "veg");
  const [allergens, setAllergens] = useState<string[]>(user?.profile.allergens ?? []);
  const [budget, setBudget] = useState<string>(
    user?.profile.default_budget ? String(user.profile.default_budget) : "",
  );
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    setCity(user.profile.city);
    setAddress(user.profile.delivery_address ?? "");
    setDiet(user.profile.diet);
    setAllergens(user.profile.allergens);
    setBudget(user.profile.default_budget ? String(user.profile.default_budget) : "");
  }, [user]);

  if (!user) return null;

  const toggleAllergen = (item: string) => {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item],
    );
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSavedNotice(null);

    const parsedBudget = budget.trim() ? Number(budget) : undefined;
    if (parsedBudget !== undefined && (Number.isNaN(parsedBudget) || parsedBudget <= 0)) {
      setError("Default budget must be a positive amount in INR.");
      setSaving(false);
      return;
    }

    const hadPreview = Boolean(orderPreview);
    try {
      await updateProfile({
        city,
        address: address.trim() || undefined,
        diet,
        allergens,
        ...(parsedBudget !== undefined ? { budget: parsedBudget } : {}),
      });
      await invalidatePreviewOnProfileChange();
      setSavedNotice(
        hadPreview
          ? "Preferences updated and your active cart was revalidated. Previous order previews were cleared for safety."
          : "Preferences saved and your active cart was revalidated against the backend.",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Active Security Restriction Banner */}
      <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="h-5 w-5 text-emerald-700" />
            <div>
              <h2 className="text-base font-bold text-stone-900">
                Saved Food Preferences &amp; Allergies
              </h2>
              <p className="text-xs text-stone-500">
                Your saved default diet and allergy exclusions are applied across browsing, cart, and orders.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={dietTone(user.profile.diet)}>Saved default: {user.profile.diet}</Badge>
            {user.profile.active_food_mode && (
              <Badge tone="brand">Active mode: {effectiveFoodMode}</Badge>
            )}
            <Badge tone="neutral">City: {user.profile.city}</Badge>
            {user.profile.allergens.length > 0 ? (
              user.profile.allergens.map((a) => (
                <Badge key={a} tone="danger">
                  No {a}
                </Badge>
              ))
            ) : (
              <Badge tone="neutral">No restricted allergens</Badge>
            )}
          </div>
        </div>

        {cart && !cart.is_valid && cart.validation_errors.length > 0 && (
          <div className="mt-4 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-semibold">Your current cart is invalid under updated preferences:</p>
              <ul className="mt-1 list-disc pl-4">
                {cart.validation_errors.map((err, i) => (
                  <li key={i}>{err}</li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>

      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-5 rounded-2xl border border-stone-200 bg-white p-6 shadow-sm"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-semibold text-stone-600">Full Name</label>
            <input
              type="text"
              disabled
              value={user.name}
              className="mt-1 w-full rounded-xl border border-stone-200 bg-stone-50 px-3.5 py-2 text-sm text-stone-500"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-stone-600">Email</label>
            <input
              type="email"
              disabled
              value={user.email}
              className="mt-1 w-full rounded-xl border border-stone-200 bg-stone-50 px-3.5 py-2 text-sm text-stone-500"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="profile-city" className="block text-xs font-semibold text-stone-700">
              City
            </label>
            <select
              id="profile-city"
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
            <label htmlFor="profile-budget" className="block text-xs font-semibold text-stone-700">
              Default Budget (INR)
            </label>
            <input
              id="profile-budget"
              type="number"
              min={1}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              placeholder="e.g. 500"
              className="mt-1 w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm focus:border-[#E85D04] focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label htmlFor="profile-address" className="block text-xs font-semibold text-stone-700">
            Delivery Address
          </label>
          <input
            id="profile-address"
            type="text"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="Street, apartment, landmark"
            className="mt-1 w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm focus:border-[#E85D04] focus:outline-none"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-stone-700">Dietary Preference</label>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            {DIET_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                data-testid={`diet-option-${opt.value}`}
                onClick={() => setDiet(opt.value)}
                className={`rounded-xl border p-3 text-left transition ${
                  diet === opt.value
                    ? "border-[#E85D04] bg-[#FFF1E6]"
                    : "border-stone-200 bg-white hover:border-stone-300"
                }`}
              >
                <div className="text-sm font-semibold text-stone-900">{opt.label}</div>
                <div className="text-xs text-stone-500">{opt.desc}</div>
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-stone-700">
            Allergens to Strictly Exclude
          </label>
          <div className="mt-2 flex flex-wrap gap-2">
            {ALLERGEN_OPTIONS.map((item) => {
              const checked = allergens.includes(item);
              return (
                <button
                  key={item}
                  type="button"
                  data-testid={`allergen-toggle-${item}`}
                  onClick={() => toggleAllergen(item)}
                  className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold capitalize transition ${
                    checked
                      ? "border-rose-300 bg-rose-50 text-rose-800"
                      : "border-stone-200 bg-stone-50 text-stone-600 hover:border-stone-300"
                  }`}
                >
                  {checked ? `Excluded: ${item}` : item}
                </button>
              );
            })}
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
            {error}
          </div>
        )}
        {savedNotice && (
          <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs font-medium text-emerald-800">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            {savedNotice}
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-xl bg-[#E85D04] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#D9480F] disabled:opacity-60"
          >
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
            Save Preferences
          </button>
        </div>
      </form>
    </div>
  );
}
