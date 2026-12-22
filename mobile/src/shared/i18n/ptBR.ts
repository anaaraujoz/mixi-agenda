// Mixi-owned text is independent of system language. Never translate user content.
export const locale = "pt-BR";

export const copy = {
  daily: "Hoje",
  weekly: "Semana",
  tasks: "Tarefas",
  settings: "Configurações",
  overdue: "Atrasadas",
  upcoming: "Próximas",
  undated: "Sem data",
  completed: "Concluídas",
  signIn: "Entrar",
  connectGoogle: "Conectar conta do Google",
  scan: "Fotografar página",
  cloudConsent: "O Mixi envia a foto para análise na nuvem. Você autoriza o envio?",
  retake: "Tirar outra foto",
  review: "Revisar alterações",
  ready: "Prontas para sincronizar",
  missing_appointments: "Compromissos que não aparecem na foto",
  uncertain_matches: "Possíveis correspondências",
  conflicts: "Alterações em conflito",
  paper: "Papel",
  googleCalendar: "Google Agenda",
  keep: "Manter",
  remove: "Remover",
  edit: "Editar",
  discard: "Descartar",
  confirm: "Confirmar",
  noChanges: "Nenhuma alteração encontrada",
  syncPending: "Sincronização pendente",
  retry: "Tentar novamente",
  cancel: "Cancelar",
  title: "Título",
  date: "Data",
  time: "Horário",
  notes: "Notas",
  task: "Tarefa",
  appointment: "Compromisso",
  reminder: "Lembrete",
  newNote: "Nova nota",
  record: "Gravar nota",
  typeInstead: "O reconhecimento de voz está indisponível. Digite sua nota.",
  pendingNotes: "Notas para anotar no papel",
  writtenDown: "Já anotei no papel",
  enableNotifications: "Ative as notificações nas configurações para receber lembretes.",
  balanceUnavailable: "Saldo indisponível",
  watchAd: "Assistir ao anúncio",
  buyCredits: "Comprar créditos",
  purchasePending: "Aguardando confirmação do pagamento",
  accessories: "Acessórios",
  owned: "Na sua coleção",
  preview: "Experimentar",
  equip: "Usar",
  unlock: "Desbloquear",
} as const;

const errors = new Map([
  ["VALIDATION_ERROR", "Confira os campos indicados."],
  ["END_BEFORE_START", "O término deve ser depois do início."],
  ["CHECK_SCHEDULE", "Confira a data e o horário."],
  ["UNRECOGNIZED_INPUT", "Não entendi a nota. Tente de novo ou digite o texto."],
  ["GOOGLE_REAUTH_REQUIRED", "Conecte sua conta do Google novamente."],
  ["INVALID_IMAGE", "Não foi possível ler a imagem. Tire outra foto."],
  ["IMAGE_TOO_LARGE", "Escolha uma foto de até 8 MB."],
  ["CLOUD_CONSENT_REQUIRED", "Autorize o envio da foto para análise na nuvem."],
  ["INTERVENING_CONFLICT", "O compromisso mudou no Google Agenda. Compare as versões."],
  ["NO_READY_CHANGES", "Não há alterações prontas para sincronizar."],
  ["SESSION_EXPIRED", "A revisão expirou. Tire outra foto."],
  ["STALE_REVISION", "Os dados mudaram. Confira a versão atual."],
  ["PRICING_UNAVAILABLE", "Preço indisponível. Tente novamente mais tarde."],
  ["BALANCE_UNAVAILABLE", copy.balanceUnavailable],
  ["TERMS_CHANGED", "Confira as novas condições da compra."],
  ["PRICE_CHANGED", "O preço mudou. Confira o novo valor."],
  ["INSUFFICIENT_BALANCE", "Você não tem créditos suficientes."],
]);

export function errorMessage(code: string): string {
  return errors.get(code) ?? "Não foi possível concluir a ação.";
}

export function parseDate(input: string): string | null {
  const parts = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(input);
  if (!parts) return null;
  const [, day, month, year] = parts;
  const leap = +year % 4 === 0 && (+year % 100 !== 0 || +year % 400 === 0);
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  if (!+year || !+day || +day > (days[+month - 1] ?? 0)) return null;
  return `${year}-${month}-${day}`;
}

// Preserve each calendar component, independent of the device time zone.
export function formatDate(iso: string): string {
  const [year, month, day] = iso.split("-");
  const result = `${day}/${month}/${year}`;
  if (parseDate(result) !== iso) throw new RangeError("CHECK_SCHEDULE");
  return result;
}

export function formatInstant(instant: string, timeZone: string): string {
  if (!/T.*(?:Z|[+-]\d\d:\d\d)$/.test(instant)) throw new RangeError("CHECK_SCHEDULE");
  const formatter = new Intl.DateTimeFormat(locale, {
    timeZone, day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  const parts = Object.fromEntries(formatter.formatToParts(new Date(instant))
    .map(({ type, value }) => [type, value]));
  return `${parts.day}/${parts.month}/${parts.year} ${parts.hour}:${parts.minute}`;
}

const number = new Intl.NumberFormat(locale);

export function formatCredits(count: number | null): string {
  if (count === null || !Number.isSafeInteger(count) || count < 0) return copy.balanceUnavailable;
  return count === 1 ? "1 crédito" : `${number.format(count)} créditos`;
}

// Only call with a verified store currency. Null prevents review of unavailable terms.
export function formatPrice(minor: number | null, currency: string): string | null {
  // The API stores minor units in a signed PostgreSQL integer.
  if (minor === null || !Number.isSafeInteger(minor) || minor < 0 ||
      minor > 2_147_483_647 || !/^[A-Z]{3}$/.test(currency)) {
    return null;
  }
  const money = new Intl.NumberFormat(locale, { style: "currency", currency });
  const digits = money.resolvedOptions().maximumFractionDigits;
  if (digits === undefined) return null;
  return money.format(minor / 10 ** digits);
}

export function paperReminder(count: number): string | null {
  if (!Number.isSafeInteger(count) || count <= 0) return null;
  return count === 1
    ? "Você tem 1 nota para anotar no papel."
    : `Você tem ${number.format(count)} notas para anotar no papel.`;
}

// Use a synthetic UTC calendar for Intl weekday/month names, with no device-zone conversion.
const weekdayName = new Intl.DateTimeFormat(locale, { weekday: "long", timeZone: "UTC" });
const calendarMonth = new Intl.DateTimeFormat(locale, { month: "long", timeZone: "UTC" });

function calendarDay(iso: string): number {
  formatDate(iso);
  return Date.parse(iso + "T00:00:00Z");
}

export function weekday(iso: string): string {
  return weekdayName.format(calendarDay(iso));
}

export function monthName(iso: string): string {
  return calendarMonth.format(calendarDay(iso));
}

export function formatWallTime(clock: string): string {
  if (!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(clock)) throw new RangeError("CHECK_SCHEDULE");
  return clock;
}

export function formatShortfall(count: number | null): string | null {
  if (count === null || !Number.isSafeInteger(count) || count <= 0) return null;
  return `${count === 1 ? "Falta" : "Faltam"} ${formatCredits(count)}`;
}
