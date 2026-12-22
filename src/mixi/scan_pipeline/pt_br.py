"""Static instruction fragment for the vision adapter and comparison-only normalization."""

from unicodedata import normalize

EXTRACTION_INSTRUCTIONS = """Leia a agenda em português do Brasil (pt-BR).
Transcreva títulos e notas sem traduzir nem remover acentos. Interprete as colunas
dom., seg., ter., qua., qui., sex. e sáb. Use DD/MM/AAAA (04/05 é 4 de maio).
Use o ano do cabeçalho ou do contexto somente quando for inequívoco.
Para datas ausentes, use date=null e date_evidence="absent". Para datas inválidas
ou incertas, use date=null e date_evidence="ambiguous". Não invente datas.
15h30 significa 15:30. Um horário não transforma uma tarefa em compromisso.
“Lembrar 2h antes” indica explicit_reminder_minutes=120.
Mantenha os códigos e os formatos ISO do esquema de saída."""


def matching_text(text: str) -> str:
    return normalize("NFC", text)
