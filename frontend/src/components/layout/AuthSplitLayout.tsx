import type { ReactNode } from "react";
import { ArrowUpRight } from "lucide-react";
import loginHeroFood from "../../assets/login-hero-food.jpg";

export function AuthSplitLayout({ children }: { children: ReactNode }) {
  return (
    <div
      className="min-h-screen w-full overflow-x-hidden bg-[#FFFFFF] text-[#252525]"
      style={{
        backgroundImage:
          "radial-gradient(circle at 100% 0%, rgba(244, 119, 69, 0.24) 0%, rgba(255, 248, 240, 0.65) 28%, rgba(255, 255, 255, 0) 56%)",
      }}
    >
      <div className="mx-auto grid min-h-screen w-full grid-cols-1 md:grid-cols-2">
        {/* LEFT SIDE - FOOD BRANDING & HERO PHOTOGRAPH */}
        <div className="p-3 sm:p-4 lg:p-5 md:flex md:items-center md:justify-center">
          <div className="relative h-64 w-full overflow-hidden rounded-2xl shadow-[0_20px_50px_-22px_rgba(37,37,37,0.32)] sm:h-72 md:h-[calc(100vh-2rem)] md:max-h-[900px] md:min-h-[560px] lg:h-[calc(100vh-2.5rem)] lg:rounded-[26px]">
            <img
              src={loginHeroFood}
              alt="Warm sunlit wooden tabletop with artisan bread, naan, cherry tomatoes, olive oil, and Indian dishes"
              className="absolute inset-0 h-full w-full object-cover object-center"
            />

            {/* Top subtle contrast wash + bottom warm orange editorial overlay */}
            <div
              className="pointer-events-none absolute inset-0"
              style={{
                background:
                  "linear-gradient(180deg, rgba(25, 16, 10, 0.28) 0%, rgba(25, 16, 10, 0.04) 26%, rgba(244, 119, 69, 0.16) 54%, rgba(244, 119, 69, 0.86) 78%, rgba(233, 106, 50, 0.97) 100%)",
              }}
            />

            {/* Top Branding */}
            <div className="absolute inset-x-5 top-4 flex items-center justify-end sm:inset-x-8 sm:top-6">
              <span className="text-lg font-bold tracking-tight text-[#FFE390] drop-shadow-xs sm:text-xl">
                Twiggy-Genie
              </span>
            </div>

            {/* Bottom Headline Stack */}
            <div className="absolute inset-x-5 bottom-5 text-white sm:inset-x-8 sm:bottom-8 lg:inset-x-10 lg:bottom-10">
              <p className="text-xs font-medium tracking-wide text-white/95 sm:text-sm">
                Fresh food, fast.
              </p>
              <h2 className="mt-1 text-2xl font-extrabold leading-[1.1] tracking-tight text-white sm:text-4xl lg:text-[2.65rem]">
                Your favourite food
              </h2>
              <div className="mt-2.5 flex items-center gap-3 sm:mt-3.5">
                <span className="inline-flex shrink-0 items-center" aria-hidden="true">
                  <span className="h-7 w-7 rounded-full border border-white/85 sm:h-8 sm:w-8" />
                  <span className="-ml-3 flex h-7 w-7 items-center justify-center rounded-full bg-white text-[#E96A32] shadow-xs sm:h-8 sm:w-8">
                    <ArrowUpRight className="h-4 w-4 stroke-[2.5]" />
                  </span>
                </span>
                <p className="text-base font-bold leading-snug text-white sm:text-lg lg:text-xl">
                  Delivered hot, right to your door.
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* RIGHT SIDE - CLEAN CENTERED AUTH FORM */}
        <main className="flex items-center justify-center px-6 py-8 sm:px-10 md:px-10 lg:px-16">
          <div className="w-full max-w-[420px]">{children}</div>
        </main>
      </div>
    </div>
  );
}
