import js from "@eslint/js";

export default [
  { ignores: ["**/.*", "**/dist/", "**/build/", "**/venv/", "**/env/"] },
  js.configs.recommended,
];
