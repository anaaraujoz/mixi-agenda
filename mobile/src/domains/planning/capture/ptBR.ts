import { copy, locale } from "../../../shared/i18n/ptBR.ts";

export function captureRequest(text: string, capture_source: "text" | "voice_transcript",
                               now: Date, timezone: string) {
  return { text, capture_source, locale, reference_time: now.toISOString(), timezone };
}

// The caller checks permission and explains any cloud processing first.
export async function startSpeech(adapter: { start(language: string): Promise<void> }) {
  try {
    await adapter.start(locale);
    return null;
  } catch {
    return copy.typeInstead;
  }
}
