# MessageUI

Mensageiro de mesa. O código do app é Mikasa e MocidaUI. O Astra e o mocida entram só como runtime, fora deste repositório.

## Rodar

Com o host `astra` do Astra GUI e as bibliotecas do mocida no caminho:

```sh
export MOCIDA_LIB_DIR=/caminho/para/mocida/build/linux/release-shared
export LD_LIBRARY_PATH="$MOCIDA_LIB_DIR:$LD_LIBRARY_PATH"
ASTRA_MUI_PATH="$PWD/messageui.mika" astra gui
```

O host carrega o `backend.mika` ao lado da interface e registra `assets/icons/*.svg`.

## Contas

- WhatsApp: o ícone do WhatsApp no trilho abre o login real por QR de aparelho conectado. A sessão só conta como conectada se o servidor aceitar o pareamento.
- Telegram: o ícone do Telegram lê `TELEGRAM_API_ID` e `TELEGRAM_API_HASH`. Sem esses valores a tela diz o que falta. Não coloque credenciais no repositório.
- Cada ícone de conta no trilho troca a lista, a conversa e o estado da conexão.

Sessões ficam em `~/.local/share/messageui`, ou em `MESSAGEUI_DATA`. Esses arquivos não entram no git.

O envio só é marcado como enviado se o serviço aceitar a mensagem.
