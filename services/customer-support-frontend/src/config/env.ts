import { z } from "zod";

const rawUrl = process.env.NEXT_PUBLIC_API_BASE_URL || "/customer-support-api";

export const env = {
  apiBaseUrl: rawUrl.replace(/\/$/, ""),
};
