# python-to-nifi

Integração de sistemas distribuídos para abertura automatizada de chamados de Pessoa Física (PF) e Pessoa Jurídica (PJ), conectando um Bot do Telegram, um serviço em Python e um pipeline HTTP no Apache NiFi.

## Arquitetura do Sistema

O projeto utiliza o **Apache NiFi** como middleware para desacoplar a captura das mensagens (script Python) do roteamento e envio das notificações finais ao Telegram:

```text
Cliente (Telegram Bot)
   │  Mensagem: Nome;CPF_ou_CNPJ;"mensagem escrita"
   ▼
Script Python (main.py / bot_service.py)
   │  Polling (getUpdates + offset) + Parsing + HTTP POST (JSON)
   ▼
Apache NiFi (Process Group: Atendimento_Distribuido)
   ├─ HandleHttpRequest (porta 8085 /atendimento) ──► HandleHttpResponse (200 OK)
   └─ EvaluateJsonPath ──► RouteOnAttribute
                              ├── PF (11 dígitos) ──► ReplaceText - PF ──┐
                              └── PJ (14 dígitos) ──► ReplaceText - PJ ──┴─► InvokeHTTP
                                                                                  │
                                                                                  ▼
                                                              Notificação formatada (Telegram)
```

## Estrutura do Repositório

```text
python-to-nifi/
├── nifi/
│   └── nifi-flow.json       # Fluxo exportado do Apache NiFi (sem credenciais)
├── main.py                  # Carregamento do .env (load_dotenv) e inicialização do monitorar_bot
├── bot_service.py           # Polling no Telegram, parse_mensagem, logs JSON (log_event) e POST ao NiFi
├── .env.example             # Modelo das variáveis de ambiente necessárias
├── .gitignore               # Ignora .env, ambiente virtual e arquivos temporários
└── README.md
```

## Componentes do Pipeline no Apache NiFi

O fluxo definido em `nifi/nifi-flow.json` (Process Group **`Atendimento_Distribuido`**, NiFi `2.11.0`) é composto por um *Controller Service* e sete processadores:

| Componente | Tipo | Função no fluxo |
|---|---|---|
| **`StandardHttpContextMap`** | Controller Service | Correlaciona cada requisição HTTP recebida com a respectiva resposta síncrona. |
| **`HandleHttpRequest`** | Processor | Escuta requisições na porta `8085`, no caminho `/atendimento`, e encaminha o FlowFile em paralelo para resposta e processamento. |
| **`HandleHttpResponse`** | Processor | Devolve o status HTTP `200` ao script Python de forma síncrona. |
| **`EvaluateJsonPath`** | Processor | Extrai `$.nome`, `$.documento`, `$.documento_digitos` e `$.mensagem` para os atributos `cliente.nome`, `cliente.doc`, `cliente.doc_digitos` e `cliente.mensagem`. |
| **`RouteOnAttribute`** | Processor | Classifica o documento via regex em `cliente.doc_digitos`: `PF` (`^[0-9]{11}$`) para 11 dígitos e `PJ` (`^[0-9]{14}$`) para 14 dígitos. |
| **`ReplaceText - PF`** | Processor | Monta o payload JSON do Telegram para chamados de Pessoa Física. |
| **`ReplaceText - PJ`** | Processor | Monta o payload JSON do Telegram para chamados de Pessoa Jurídica. |
| **`InvokeHTTP`** | Processor | Executa o `POST` (`application/json`) para o endpoint `sendMessage` da API do Telegram. |

## Pré-requisitos

- **Java JDK 21** configurado no ambiente local
- **Apache NiFi 2.11.0** em execução local (`https://localhost:8443/nifi`)
- **Python 3** com as bibliotecas `requests` e `python-dotenv`
- **Bot do Telegram** criado via `@BotFather` (Token e `chat_id` de destino)

## Como Executar

### 1. Clonar o repositório

```bash
git clone https://github.com/MarqsEXE/python-to-nifi.git
cd python-to-nifi
```

### 2. Importar e configurar o fluxo no Apache NiFi

1. Inicie o Apache NiFi localmente e acesse `https://localhost:8443/nifi`.
2. Crie um novo Process Group importando o arquivo `nifi/nifi-flow.json`.
3. Entre no Process Group **`Atendimento_Distribuido`**, abra **Controller Services** e ative o **`StandardHttpContextMap`**.
4. Nos processadores **`ReplaceText - PF`** e **`ReplaceText - PJ`**, substitua `CLIENTE_ID_AQUI` pelo `chat_id` de destino no Telegram.
5. No processador **`InvokeHTTP`**, substitua `SEU_TOKEN_AQUI` pelo token real do seu Bot na propriedade `HTTP URL`:
   ```text
   https://api.telegram.org/botSEU_TOKEN_AQUI/sendMessage
   ```
6. Inicie (**Start**) todos os 7 processadores.

### 3. Configurar e executar o script Python

1. Crie e ative um ambiente virtual (opcional) e instale as dependências:
   ```bash
   pip install -r requirements.txt
   ```
2. Crie o arquivo `.env` na raiz do projeto com base no `.env.example`:
   ```env
   TELEGRAM_BOT_TOKEN=SEU_TOKEN_AQUI
   NIFI_ENDPOINT=http://localhost:8085/atendimento
   ```
3. Inicie o monitoramento:
   ```bash
   python main.py
   ```

## Formato das Mensagens e Comportamento

O script lê mensagens novas via polling no endpoint `getUpdates` (avançando o cursor com `offset = update_id + 1`) e executa `parse_mensagem` esperando o formato:

```text
Nome;CPF_ou_CNPJ;"mensagem escrita"
```

- A função utiliza `split(";", 2)`, valida os três campos e as aspas duplas da demanda e gera `documento_digitos` contendo apenas dígitos numéricos.
- A validação de quantidade de dígitos (11 para PF ou 14 para PJ) é responsabilidade do `RouteOnAttribute` no Apache NiFi.
- Todos os eventos são registrados no terminal em **JSON estruturado** pela função `log_event`:
  - `waiting_for_messages`: início do monitoramento.
  - `sent_to_nifi`: requisição POST realizada ao endpoint do NiFi, exibindo os campos `status` (código HTTP recebido) e `data` (payload enviado).
  - `message_ignored`: entrada fora do padrão, exibindo `reason` e `message`.
  - `nifi_send_failed` (e demais eventos de erro): falhas de rede ou comunicação.

### Exemplos de Teste

**Pessoa Física (CPF — 11 dígitos):**
- Entrada: `Maria Silva;12345678901;"Problema no acesso ao sistema"`
- Notificação no Telegram:
  `Abertura de chamado PF, dados do cliente: Nome: Maria Silva | CPF: 12345678901 | Demanda: Problema no acesso ao sistema`

**Pessoa Jurídica (CNPJ — 14 dígitos):**
- Entrada: `Tech Solucoes Ltda;12345678000199;"Solicitacao de suporte corporativo"`
- Notificação no Telegram:
  `Abertura de chamado PJ, dados da empresa: Nome: Tech Solucoes Ltda | CNPJ: 12345678000199 | Demanda: Solicitacao de suporte corporativo`

## Auditoria (Data Provenance)

Para inspecionar o ciclo de vida completo de cada FlowFile no Apache NiFi, abra **View data provenance** nos processadores do fluxo e verifique a sequência de eventos: `RECEIVE` (`HandleHttpRequest`), `ATTRIBUTES_MODIFIED` (`EvaluateJsonPath`), `ROUTE` (`RouteOnAttribute`), `CONTENT_MODIFIED` (`ReplaceText`) e `SEND` (`InvokeHTTP`).

## Integrantes do Grupo

1. Marques Andrei de Jesus Oliveira
2. Lauana de Souza Santos
3. Lucas Ricardo Aragão Azevedo
4. Mariana Penalva Mattos Britto
5. Helena Passos Farias