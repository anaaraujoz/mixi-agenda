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
}


def error_message(code: str) -> str:
    return _MESSAGES.get(code, "Não foi possível concluir a ação.")
