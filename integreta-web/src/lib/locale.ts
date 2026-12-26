import "server-only";

import { cookies } from "next/headers";
import { LOCALE_COOKIE, parseLocale, type Locale } from "@/lib/i18n";

/** Dibaca server, sama seperti readSession() - alasan file terpisah dari
 * i18n.ts adalah "server-only" di atas: i18n.ts sendiri (kamus terjemahan)
 * juga dipakai dari komponen klien seperti LanguageToggle. */
export async function readLocale(): Promise<Locale> {
  return parseLocale((await cookies()).get(LOCALE_COOKIE)?.value);
}
