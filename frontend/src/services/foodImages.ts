import biryaniMeatImg from "../assets/dishes/biryani_meat.jpg";
import biryaniVegPaneerImg from "../assets/dishes/biryani_veg_paneer.jpg";
import butterChickenRoganImg from "../assets/dishes/butter_chicken_rogan.jpg";
import chettinadChickenImg from "../assets/dishes/chettinad_chicken.jpg";
import chilliPaneerManchurianImg from "../assets/dishes/chilli_paneer_manchurian.jpg";
import chocolateBrownieCustardImg from "../assets/dishes/chocolate_brownie_custard.jpg";
import choleBhatureParathaImg from "../assets/dishes/chole_bhature_paratha.jpg";
import coastalThaliImg from "../assets/dishes/coastal_thali.jpg";
import dalMakhaniRiceImg from "../assets/dishes/dal_makhani_rice.jpg";
import friedRiceImg from "../assets/dishes/fried_rice.jpg";
import gulabJamunRasmalaiImg from "../assets/dishes/gulab_jamun_rasmalai.jpg";
import hakkaNoodlesImg from "../assets/dishes/hakka_noodles.jpg";
import healthySaladBowlImg from "../assets/dishes/healthy_salad_bowl.jpg";
import idliVadaSambarImg from "../assets/dishes/idli_vada_sambar.jpg";
import kathiRollImg from "../assets/dishes/kathi_roll.jpg";
import masalaDosaImg from "../assets/dishes/masala_dosa.jpg";
import paneerButterMasalaImg from "../assets/dishes/paneer_butter_masala.jpg";
import pavBhajiVadaPavImg from "../assets/dishes/pav_bhaji_vada_pav.jpg";
import seafoodPrawnFishImg from "../assets/dishes/seafood_prawn_fish.jpg";
import streetChaatPuriImg from "../assets/dishes/street_chaat_puri.jpg";

export const FOOD_IMAGE_BY_KEY: Record<string, string> = {
  biryani_meat: biryaniMeatImg,
  biryani_veg_paneer: biryaniVegPaneerImg,
  butter_chicken_rogan: butterChickenRoganImg,
  chettinad_chicken: chettinadChickenImg,
  chilli_paneer_manchurian: chilliPaneerManchurianImg,
  chocolate_brownie_custard: chocolateBrownieCustardImg,
  chole_bhature_paratha: choleBhatureParathaImg,
  coastal_thali: coastalThaliImg,
  dal_makhani_rice: dalMakhaniRiceImg,
  fried_rice: friedRiceImg,
  gulab_jamun_rasmalai: gulabJamunRasmalaiImg,
  hakka_noodles: hakkaNoodlesImg,
  healthy_salad_bowl: healthySaladBowlImg,
  idli_vada_sambar: idliVadaSambarImg,
  kathi_roll: kathiRollImg,
  masala_dosa: masalaDosaImg,
  paneer_butter_masala: paneerButterMasalaImg,
  pav_bhaji_vada_pav: pavBhajiVadaPavImg,
  seafood_prawn_fish: seafoodPrawnFishImg,
  street_chaat_puri: streetChaatPuriImg,
};

export function resolveDishImageKey(dishName: string, cuisine = ""): string {
  const n = dishName.toLowerCase();
  const c = cuisine.toLowerCase();

  if (n.includes("biryani")) {
    return n.includes("paneer") || n.includes("veg") ? "biryani_veg_paneer" : "biryani_meat";
  }
  if (n.includes("dosa")) return "masala_dosa";
  if (n.includes("idli") || n.includes("vada sambar") || n.includes("medu vada") || n.includes("rava upma") || n.includes("lemon rice")) {
    return "idli_vada_sambar";
  }
  if (n.includes("chettinad")) return "chettinad_chicken";
  if (n.includes("butter chicken") || n.includes("rogan josh")) return "butter_chicken_rogan";
  if (n.includes("paneer butter masala") || n.includes("kadai paneer")) return "paneer_butter_masala";
  if (n.includes("dal makhani") || n.includes("jeera rice")) return "dal_makhani_rice";
  if (n.includes("chole bhature") || n.includes("aloo paratha")) return "chole_bhature_paratha";
  if (n.includes("noodles")) return "hakka_noodles";
  if (n.includes("fried rice")) return "fried_rice";
  if (n.includes("chilli paneer") || n.includes("manchurian") || n.includes("kung pao")) {
    return "chilli_paneer_manchurian";
  }
  if (n.includes("pani puri") || n.includes("bhel puri") || n.includes("sprouts chaat")) {
    return "street_chaat_puri";
  }
  if (n.includes("pav bhaji") || n.includes("vada pav") || n.includes("dabeli")) {
    return "pav_bhaji_vada_pav";
  }
  if (n.includes("kathi roll")) return "kathi_roll";
  if (n.includes("prawn") || n.includes("fish") || n.includes("crab")) return "seafood_prawn_fish";
  if (n.includes("coastal") || n.includes("thali")) return "coastal_thali";
  if (n.includes("grilled chicken bowl") || n.includes("millet") || n.includes("salad") || n.includes("quinoa") || n.includes("khichdi")) {
    return "healthy_salad_bowl";
  }
  if (n.includes("gulab jamun") || n.includes("rasmalai")) return "gulab_jamun_rasmalai";
  if (n.includes("brownie") || n.includes("custard") || n.includes("chikki")) {
    return "chocolate_brownie_custard";
  }

  if (c.includes("biryani")) return "biryani_veg_paneer";
  if (c.includes("south")) return "masala_dosa";
  if (c.includes("north")) return "paneer_butter_masala";
  if (c.includes("chinese")) return "hakka_noodles";
  if (c.includes("street")) return "pav_bhaji_vada_pav";
  if (c.includes("seafood")) return "seafood_prawn_fish";
  if (c.includes("healthy")) return "healthy_salad_bowl";
  if (c.includes("dessert")) return "gulab_jamun_rasmalai";
  return "paneer_butter_masala";
}

export function getDishImage(dishName: string, cuisine = "", explicitKey?: string): string {
  if (explicitKey && FOOD_IMAGE_BY_KEY[explicitKey]) {
    return FOOD_IMAGE_BY_KEY[explicitKey];
  }
  const key = resolveDishImageKey(dishName, cuisine);
  return FOOD_IMAGE_BY_KEY[key] || paneerButterMasalaImg;
}

const CUISINE_VARIANT_IMAGES: Record<string, string[]> = {
  biryani: [biryaniVegPaneerImg, biryaniMeatImg],
  "south indian": [masalaDosaImg, idliVadaSambarImg, chettinadChickenImg],
  "north indian": [paneerButterMasalaImg, butterChickenRoganImg, choleBhatureParathaImg, dalMakhaniRiceImg],
  chinese: [hakkaNoodlesImg, chilliPaneerManchurianImg, friedRiceImg],
  "street food": [pavBhajiVadaPavImg, streetChaatPuriImg, kathiRollImg],
  seafood: [seafoodPrawnFishImg, coastalThaliImg],
  healthy: [healthySaladBowlImg, idliVadaSambarImg],
  desserts: [gulabJamunRasmalaiImg, chocolateBrownieCustardImg],
};

export function getRestaurantCoverImage(cuisine: string, restaurantSeed = ""): string {
  const pool = CUISINE_VARIANT_IMAGES[cuisine.toLowerCase()];
  if (!pool || pool.length === 0) {
    return paneerButterMasalaImg;
  }
  let hash = 0;
  for (let i = 0; i < restaurantSeed.length; i++) {
    hash = (hash * 31 + restaurantSeed.charCodeAt(i)) >>> 0;
  }
  return pool[hash % pool.length];
}

export interface FoodCategoryMeta {
  id: string;
  label: string;
  queryCategory: string;
  image: string;
}

export const FOOD_CATEGORIES: FoodCategoryMeta[] = [
  { id: "biryani", label: "Biryani", queryCategory: "Biryani", image: biryaniVegPaneerImg },
  { id: "south-indian", label: "South Indian", queryCategory: "South Indian", image: masalaDosaImg },
  { id: "north-indian", label: "North Indian", queryCategory: "North Indian", image: paneerButterMasalaImg },
  { id: "chinese", label: "Chinese", queryCategory: "Chinese", image: hakkaNoodlesImg },
  { id: "street-food", label: "Street Food", queryCategory: "Street Food", image: streetChaatPuriImg },
  { id: "snacks", label: "Snacks", queryCategory: "Snacks", image: pavBhajiVadaPavImg },
  { id: "paneer", label: "Paneer", queryCategory: "Paneer", image: chilliPaneerManchurianImg },
  { id: "healthy", label: "Healthy Food", queryCategory: "Healthy", image: healthySaladBowlImg },
  { id: "seafood", label: "Seafood", queryCategory: "Seafood", image: seafoodPrawnFishImg },
  { id: "desserts", label: "Desserts", queryCategory: "Desserts", image: gulabJamunRasmalaiImg },
];
