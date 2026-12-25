# MessageUI

Mensageiro de mesa. O código do app é Mikasa e MocidaUI. No Windows o host é o `mui-native` do Mocida Native (Win32, Direct2D e Direct3D 12), sem SDL.

## Rodar

Com o `mui-native` do repositório mocida e o arquivo da interface:

```sh
mui-native messageui.mika
```

O host nativo recusa um `app.bundle` ao lado da interface. Os ícones ficam em `assets/icons/*.png`. O `backend.mika` não é carregado por este host. A janela usa `titlebar: custom`: sem a barra azul do Windows e sem uma segunda faixa com o título do app.

## Contas

- WhatsApp: o botão WA no trilho abre a área de QR da conversa. A sessão só conta como conectada se o servidor aceitar o pareamento.
- Telegram: o botão TG pede `TELEGRAM_API_ID` e `TELEGRAM_API_HASH`. Sem esses valores a tela diz o que falta. Não coloque credenciais no repositório.
- Cada conta troca a lista, a conversa e o estado da conexão.

Sessões ficam em `~/.local/share/messageui`, ou em `MESSAGEUI_DATA`. Esses arquivos não entram no git.

O envio só é marcado como enviado se o serviço aceitar a mensagem.
