import test from "node:test";
import assert from "node:assert/strict";
import {
  locale, copy, errorMessage, formatDate, parseDate, formatInstant, formatCredits,
  formatPrice, paperReminder, weekday, monthName, formatWallTime, formatShortfall,
} from "../src/shared/i18n/ptBR.ts";
import { captureRequest, startSpeech } from "../src/domains/planning/capture/ptBR.ts";

test("pt-BR for typed requests and native speech even on an English device", async () => {
  assert.equal(locale, "pt-BR");
  assert.equal(copy.writtenDown, "Já anotei no papel");
  const calls = [];
  await startSpeech({ start: async language => calls.push(language) });
  assert.deepEqual(calls, ["pt-BR"]);
  for (const source of ["text", "voice_transcript"]) {
    const now = new Date("2027-05-04T03:30:00Z");
    const text = "Reunião com João amanhã às 9h30";
    assert.deepEqual(captureRequest(text, source, now, "America/Manaus"), {
      text, capture_source: source, locale: "pt-BR",
      reference_time: now.toISOString(), timezone: "America/Manaus",
    });
  }
});

test("manual fallback on recognizer failure does not expose native errors", async () => {
  const failure = await startSpeech({ start: async () => { throw Error("private audio"); } });
  assert.equal(failure, copy.typeInstead);
  assert.match(failure, /Digite/);
  assert.equal(errorMessage("END_BEFORE_START"), "O término deve ser depois do início.");
  for (const code of ["provider payload", "constructor", "__proto__"]) {
    assert.equal(errorMessage(code), "Não foi possível concluir a ação.");
  }
});

test("calendar date round trip, no rollover or device offset", () => {
  assert.equal(formatDate("2027-05-04"), "04/05/2027");
  assert.equal(parseDate("04/05/2027"), "2027-05-04");
  assert.equal(parseDate("29/02/2028"), "2028-02-29");
  for (const bad of ["29/02/2027", "31/04/2027", "04/13/2027", "04/05", "00/02/2027"]) {
    assert.equal(parseDate(bad), null);
  }
  assert.throws(() => formatDate("2027-02-29"), RangeError);
});

test("instants follow account zone, midnight in 24-hour time", () => {
  const instant = "2027-05-04T03:30:00Z";
  assert.equal(formatInstant(instant, "America/Sao_Paulo"), "04/05/2027 00:30");
  assert.equal(formatInstant(instant, "America/Manaus"), "03/05/2027 23:30");
  assert.throws(() => formatInstant("2027-05-04", "America/Manaus"), RangeError);
});

test("credit counts never become currency or unknown balances", () => {
  assert.equal(formatCredits(0), "0 créditos");
  assert.equal(formatCredits(1), "1 crédito");
  assert.equal(formatCredits(12345), "12.345 créditos");
  assert.equal(formatCredits(null), "Saldo indisponível");
  assert.equal(formatPrice(499, "BRL").replace(/\s/g, " "), "R$ 4,99");
  assert.match(formatPrice(499, "USD"), /US\$\s4,99/);
  assert.equal(formatPrice(499, "JPY"), "JP¥ 499");
  for (const bad of [null, NaN, -1, 1.1]) assert.equal(formatPrice(bad, "BRL"), null);
  assert.equal(formatPrice(499, ""), null);
});

test("paper notifications omit journal content, zero suppresses delivery", () => {
  assert.equal(paperReminder(0), null);
  assert.equal(paperReminder(1), "Você tem 1 nota para anotar no papel.");
  assert.equal(paperReminder(3), "Você tem 3 notas para anotar no papel.");
});

test("use local time for calendar labels and protect BRL checkout terms", () => {
  assert.equal(weekday("2027-05-04"), "terça-feira");
  assert.equal(monthName("2027-03-01"), "março");
  assert.equal(formatWallTime("09:30"), "09:30");
  assert.throws(() => formatWallTime("25:01"), RangeError);
  assert.equal(formatShortfall(1), "Falta 1 crédito");
  assert.equal(formatShortfall(2), "Faltam 2 créditos");
  assert.equal(formatShortfall(null), null);
  assert.equal(formatPrice(Number.MAX_SAFE_INTEGER, "BRL"), null);
});
