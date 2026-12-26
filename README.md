<p align="center">
  <img src="assets/logo.svg" width="128" alt="Logo do MessageUI">
</p>

<h1 align="center">MessageUI</h1>

<p align="center">
  Mensageiro nativo para Windows com WhatsApp e Telegram.<br>
  Escrito em <a href="https://github.com/liy77/mikasa">Mikasa</a> e <a href="https://github.com/liy77/mocida">MocidaUI</a>, sem Electron e sem navegador embutido.
</p>

---

## O que já funciona (WhatsApp)

| Área | Recursos |
| --- | --- |
| **Conversas** | Lista com fotos, não lidas, fixadas, silenciadas e mensagens temporárias; arquivadas; filtros Não lidas, Favoritas e Grupos; busca |
| **Mensagens** | Chegam em tempo real, inclusive as que você manda pelo celular; confirmações de entrega e leitura; respostas citadas, com salto até a mensagem original; links clicáveis; foto de quem falou nos grupos |
| **Mídia** | Fotos, vídeos com player em liquid glass, áudio com ondas, figurinhas animadas e GIFs; painel Mídia, links e docs |
| **Envio** | Texto, respostas, reações, edição, exclusão, figurinhas, GIFs e status de texto (ainda em teste) |
| **Arquivos** | Fotos, vídeos, áudios e documentos: pelo clipe, arrastando para a janela ou colando com Ctrl+V, com prévia, legenda e "Ver uma vez" (envio real ainda não testado) |
| **Visualização única** | Ícone próprio na lista e na conversa; o conteúdo abre só no celular, porque o WhatsApp não o entrega a aparelhos conectados |
| **Trilho lateral** | Conversas, ligações, status, canais e comunidades, com contadores |
| **Ligações** | Histórico e cartão da ligação que está tocando, com Recusar e Ocultar |
| **Menu da conversa** | Arquivar, silenciar, fixar, marcar como não lida, favoritos e listas |
| **Janela** | Instância única, bandeja, notificações do Windows, temas, papel de parede e acessibilidade (tamanho da fonte, transparência, movimento) |

O **Telegram** entra por QR code (MTProto 2.0) e mostra as conversas.

### O que ainda falta

- Gravar áudio.
- Atender ligações pelo computador: por enquanto, só pelo celular.
- Figurinhas no formato Lottie aparecem paradas.
- Telegram com verificação em duas etapas.

## Rodar

Você precisa de:

- Windows 11;
- `mikasa` no `PATH`, do repositório [mikasa](https://github.com/liy77/mikasa);
- `mui-native`, o host nativo do repositório [mocida](https://github.com/liy77/mocida) (Win32, Direct2D e Direct3D 12, sem SDL);
- `ffmpeg` no `PATH`, usado na conversão de mídia e nas miniaturas de vídeo.

> **Atenção:** o app usa funções recentes do Mikasa e do Mocida. Compile os dois a partir da branch `main`; versões antigas não rodam o app por completo.

Na pasta do projeto:

```sh
mui-native messageui.mika
```

O host nativo recusa um `app.bundle` ao lado da interface.

## Contas

### WhatsApp

Clique em WA no trilho e leia o QR code em **Aparelhos conectados**, no celular. Há espaço para duas contas; a troca fica na foto de perfil, no topo do trilho. Um aparelho pareado com uma versão antiga do app precisa ser removido no celular e pareado de novo para poder enviar.

### Telegram

O app precisa de um `api_id` e um `api_hash` próprios, criados em [my.telegram.org](https://my.telegram.org). Ponha em `.data/telegram.env`:

```
TELEGRAM_API_ID=123456
TELEGRAM_API_HASH=0123456789abcdef0123456789abcdef
```

As variáveis de ambiente com o mesmo nome também servem.

## Seus dados

Sessões, chaves, histórico e mídia ficam só neste computador, em `.data/` (a segunda conta do WhatsApp usa `.data/wa1/`). A pasta não entra no git. Para usar outro lugar, defina `MESSAGEUI_DATA`.

**Não compartilhe essa pasta:** quem tiver os arquivos dela entra na sua conta.

## Como é por dentro

| Arquivo | Papel |
| --- | --- |
| `messageui.mika` | Interface inteira: janela, trilho, lista, conversa e configurações |
| `messageui.sidecar` | Liga os sinais da interface aos programas que rodam por trás |
| `wa_qr.mika` | WhatsApp: pareamento, Noise, Signal, histórico, app-state, mídia e envio |
| `media_up.mika` | Cifra e envia ao servidor os arquivos anexados |
| `outbox.mika`, `views.mika`, `bytes.mika`, `proto.mika` | Módulos comuns: fila de envio, último retrato de cada conversa, bytes e protobuf |
| `tg_qr.mika` | Telegram: MTProto 2.0 e login por QR code |
| `act_msg`, `send_msg`, `stk_send`, `st_send`, `chat_act` | Põem na fila as ações do usuário |
| `chat_search`, `emoji_append`, `gal_open`, `play_clip`, `wall` | Busca, emojis, galeria, reprodução e papel de parede |

- A conexão (`go_wa!`) e o leitor de conversas (`sel@`) são processos residentes. Eles falam com a interface por linhas `SET sinal valor`.
- As linhas entre `BEGIN` e `COMMIT` são aplicadas no mesmo quadro; `DROP` descarta o pacote. Assim, trocar de conversa nunca mistura a antiga com a nova.
- Uma mensagem só aparece como enviada depois que o serviço a aceita.
- `tray: MessageUI` no sidecar ativa a instância única, a bandeja e as notificações.

## Aviso

Projeto independente, sem vínculo com o WhatsApp, a Meta ou o Telegram. Clientes não oficiais podem contrariar os termos de uso desses serviços; use por sua conta e risco.

A fonte Roboto (`assets/fonts`) é distribuída pelo Google.
