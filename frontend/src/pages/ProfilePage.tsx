import { ProfileForm } from "../components/profile/ProfileForm";

export function ProfilePage() {
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div>
        <h1 className="text-xl font-bold text-stone-900">Profile &amp; Dietary Safety</h1>
        <p className="text-xs text-stone-500">
          Changes save directly to MongoDB via `/api/me` and revalidate your live cart.
        </p>
      </div>
      <ProfileForm />
    </div>
  );
}
