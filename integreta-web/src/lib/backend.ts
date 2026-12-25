import "server-only";

export const FASTAPI_BASE_URL = process.env.FASTAPI_BASE_URL ?? "http://localhost:8000";
export const ADMIN_API_KEY = process.env.ADMIN_API_KEY ?? "";
