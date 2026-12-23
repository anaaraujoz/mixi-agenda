"""Safe Mixi-authored text for ErrorEnvelope and field_errors."""

LOCALE = "pt-BR"
_MESSAGES = {
    "VALIDATION_ERROR": "Confira os campos indicados.",
    "END_BEFORE_START": "O término deve ser depois do início.",
    "INVALID_IMAGE": "Não foi possível ler a imagem. Tire outra foto.",
    "IMAGE_TOO_LARGE": "Escolha uma foto de até 8 MB.",
    "CLOUD_CONSENT_REQUIRED": "Autorize o envio da foto para análise na nuvem.",
    "UNRECOGNIZED_INPUT": "Não entendi a nota. Tente de novo ou digite o texto.",
    "CHECK_SCHEDULE": "Confira a data e o horário.",
    "GOOGLE_REAUTH_REQUIRED": "Conecte sua conta do Google novamente.",
    "NO_READY_CHANGES": "Não há alterações prontas para sincronizar.",
    "INTERVENING_CONFLICT": "O compromisso mudou no Google Agenda. Compare as versões.",
    "BALANCE_UNAVAILABLE": "Saldo indisponível",
    "PRICING_UNAVAILABLE": "Preço indisponível. Tente novamente mais tarde.",
    "PRICE_CHANGED": "O preço mudou. Confira o novo valor.",
    "TERMS_CHANGED": "Confira as novas condições da compra.",
    "INSUFFICIENT_BALANCE": "Você não tem créditos suficientes.",
    "UNAUTHORIZED": "Faça login novamente para continuar.",
    "FORBIDDEN": "Você não tem permissão para realizar esta ação.",
    "NOT_FOUND": "Item não encontrado.",
    "INTERNAL_ERROR": "Não foi possível concluir a ação.",
    "SERVICE_UNAVAILABLE": "Serviço temporariamente indisponível. Tente novamente em instantes.",
    "UPSTREAM_UNAVAILABLE": "Não foi possível processar a solicitação agora. Tente novamente mais tarde.",
    "IDEMPOTENCY_KEY_REUSED": "Esta confirmação já foi usada com outros dados. Tente novamente.",
    "PROPOSAL_ALREADY_CLAIMED": "Esta alteração já está sendo processada.",
    "STALE_REVISION": "Os dados mudaram. Atualize a tela e tente novamente.",
    "ALREADY_FINALIZED": "Esta revisão já foi finalizada.",
    "SESSION_EXPIRED": "A sessão de leitura expirou. Envie uma nova foto.",
    "INVALID_STATE": "A autorização do Google expirou ou já foi usada. Tente conectar novamente.",
    "OAUTH_EXCHANGE_FAILED": "Não foi possível conectar sua conta do Google. Tente novamente.",
    "INVALID_LOCAL_TIME": "Informe o horário local sem fuso horário.",
    "INVALID_TIMEZONE": "Informe um fuso horário válido.",
    "INVALID_REMINDER_INTERVAL": "Informe um lembrete entre 0 e 40.320 minutos.",
    "CONSENT_VERSION_MISMATCH": "Confira a versão atual do aviso antes de autorizar.",
    "INVALID_REDIRECT_URI": "Endereço de retorno inválido para conexão com o Google.",
}


def error_message(code: str) -> str:
    return _MESSAGES.get(code, "Não foi possível concluir a ação.")
