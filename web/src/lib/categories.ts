import type { Category } from "./types";

export const CATEGORIES: Record<Category, { one: string; many: string; paper: string }> = {
  CONCERT: { one: "Concert", many: "Concerts", paper: "bg-pink" },
  THEATRE: { one: "Theatre", many: "Theatre", paper: "bg-sky" },
  SPORT: { one: "Sport", many: "Sport", paper: "bg-lime" },
};
