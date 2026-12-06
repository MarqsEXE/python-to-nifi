import json
import re
import time
from datetime import datetime

import requests


def log_event(level: str, event: str, **details: object) -> None:
    record = {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "level": level,
        "event": event,
        **details,
    }
    print(json.dumps(record, ensure_ascii=False))


def parse_mensagem(texto: str) -> dict:
    """
    Valida e extrai dados do formato estrito: Nome;CPF_ou_CNPJ;"mensagem escrita"
    """
    partes = texto.strip().split(";", 2)
    if len(partes) != 3:
        raise ValueError("Formato inválido: esperados 3 campos separados por ';'.")

    nome = partes[0].strip()
    documento = partes[1].strip()
    mensagem_bruta = partes[2].strip()

    if not nome or not documento:
        raise ValueError("Nome ou documento vazio.")

    if not (mensagem_bruta.startswith('"') and mensagem_bruta.endswith('"') and len(mensagem_bruta) >= 2):
        raise ValueError('A demanda deve estar entre aspas duplas: "mensagem escrita".')

    mensagem = mensagem_bruta[1:-1].strip()
    documento_digitos = re.sub(r"\D", "", documento)

    return {
        "nome": nome,
        "documento": documento,
        "documento_digitos": documento_digitos,
        "mensagem": mensagem,
    }


def monitorar_bot(bot_token: str, nifi_endpoint: str) -> None:
    if not bot_token:
        raise ValueError("TELEGRAM_BOT_TOKEN não configurado.")
    if not nifi_endpoint:
        raise ValueError("NIFI_ENDPOINT não configurado.")

    telegram_api = f"https://api.telegram.org/bot{bot_token}/getUpdates"
    offset = None
    log_event("INFO", "waiting_for_messages")

    while True:
        try:
            params = {"timeout": 30}
            if offset is not None:
                params["offset"] = offset

            resp = requests.get(telegram_api, params=params, timeout=35)
            resp.raise_for_status()
            updates = resp.json().get("result", [])

            for update in updates:
                offset = update["update_id"] + 1
                texto = update.get("message", {}).get("text", "")
                if not texto:
                    continue

                try:
                    payload = parse_mensagem(texto)
                    nifi_resp = requests.post(nifi_endpoint, json=payload, timeout=10)
                    log_event(
                        "INFO",
                        "sent_to_nifi",
                        status=nifi_resp.status_code,
                        data=payload,
                    )
                except ValueError as err:
                    log_event(
                        "WARNING",
                        "message_ignored",
                        reason=str(err),
                        message=texto,
                    )
                except requests.RequestException as err:
                    log_event("ERROR", "nifi_send_failed", error=str(err))

        except requests.RequestException as err:
            log_event("ERROR", "telegram_poll_failed", error=str(err))
            time.sleep(3)