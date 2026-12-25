# MessageUI

Mensageiro de mesa. O código do app é Mikasa e MocidaUI. No Windows o host é o `mui-native` do Mocida Native (Win32, Direct2D e Direct3D 12), sem SDL.

## Rodar

Com o `mui-native` do repositório mocida e o arquivo da interface:

```sh
mui-native messageui.mika
```

O host nativo recusa um `app.bundle` ao lado da interface. Os ícones ficam em `assets/icons/*.png`. O `backend.mika` não é carregado por este host. A janela usa `titlebar: custom`: sem a barra azul do Windows e sem uma segunda faixa com o título do app.

## Contas

- WhatsApp: o botão WA no trilho abre a área de QR da conversa. A sessão só conta como conectada se o servidor aceitar o pareamento. Depois do login, `wa_qr.mika`:
  - decifra o histórico que o celular envia (Signal `pkmsg`, zlib) e mostra as 10 conversas mais recentes;
  - guarda cada parte do histórico em `.data/wa-hist-<tipo>-<ordem>.z` antes de confirmar a mensagem (`receipt` + `ack`, e `hist_sync` para o histórico);
  - lê a agenda do celular pelo app-state `critical_unblock_low` (chaves em `.data/wa-appkeys.txt`, nomes em `.data/wa-names.txt`), então as conversas aparecem com o nome salvo no celular.
- Telegram: login por QR code (MTProto 2.0, `tg_qr.mika`). O app precisa de um `api_id` e `api_hash` próprios, criados em [my.telegram.org](https://my.telegram.org). Ponha em `.data/telegram.env`:

  ```
  TELEGRAM_API_ID=123456
  TELEGRAM_API_HASH=0123456789abcdef0123456789abcdef
  ```

  As variáveis de ambiente com o mesmo nome também servem. `.data/` não entra no git; a chave da sessão fica em `.data/tg-session.txt`. Contas com verificação em duas etapas ainda não entram por aqui.
- Cada conta troca a lista, a conversa e o estado da conexão.
- Conversa aberta (`sel`, um job curto do `wa_qr.mika` que só lê o histórico salvo):
  - as 30 mensagens mais recentes, com resposta citada (`contextInfo.quotedMessage`) acima do texto;
  - fotos baixadas e decifradas (HKDF `WhatsApp Image Keys`) depois do texto, guardadas em `.data/wa-img-<id>.png`;
  - visualização única aparece marcada, sem abrir a mídia (o WhatsApp não manda essas mídias para aparelhos conectados);
  - em grupos onde só administradores enviam (`<announcement/>`), o campo de mensagem fica desativado.
- Perfil no topo do trilho: foto, nome e número da conta, atalho para configurações e troca entre duas contas do WhatsApp. A conta 2 guarda sessão, histórico e fotos em `.data/wa1/`.

Sessões ficam em `~/.local/share/messageui`, ou em `MESSAGEUI_DATA`. Esses arquivos não entram no git.

O envio só é marcado como enviado se o serviço aceitar a mensagem.
