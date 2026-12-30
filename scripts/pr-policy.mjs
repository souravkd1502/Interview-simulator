export function allowed(base, head, sameRepo) {
  if (base === "main") return sameRepo && head === "dev";
  return base === "dev" && head !== "main" && head !== "dev";
}
