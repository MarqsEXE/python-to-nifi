import os
from dotenv import load_dotenv
from bot_service import log_event, monitorar_bot


def main() -> None:
    load_dotenv()

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    nifi_endpoint = os.getenv("NIFI_ENDPOINT", "http://localhost:8085/atendimento")

    if not bot_token:
        raise RuntimeError("A variável TELEGRAM_BOT_TOKEN não foi encontrada no arquivo .env.")

    try:
        monitorar_bot(bot_token=bot_token, nifi_endpoint=nifi_endpoint)
    except KeyboardInterrupt:
        log_event("INFO", "monitoring_stopped")


if __name__ == "__main__":
    main()