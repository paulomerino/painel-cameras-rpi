# painel-cameras-rpi

Português · [English](README.md)

Página do projeto: [paulomerino.com.br/laboratorio/painel-de-cameras](https://paulomerino.com.br/laboratorio/painel-de-cameras/)

Transforma um Raspberry Pi antigo (testado num **Pi 1 Model B, ARMv6, ~175 MB de RAM**) num painel de
câmeras IP para uma TV/monitor HDMI: mostra **snapshots** (uma câmera por vez, ou **todas lado a lado**), grava
as fotos em disco e apaga as antigas sozinho. Sem desktop, sem navegador, sem Docker: um script Python que
desenha direto no framebuffer, e o `ffmpeg` para buscar os quadros.

Layout `rodizio` (padrão): uma câmera por vez, em tela cheia, em rodízio.

```
┌──────────────────────────────────────────────────────────────┐
│ Câmera 1        atualizado há 4s            14/11  22:26:38 │  ← barra: nome, idade da imagem, relógio
├──────────────────────────────────────────────────────────────┤
│                                                              │
│                  último snapshot da câmera                   │
│                  (a imagem não é vídeo)                      │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

Layout `grade` (`PAINEL_LAYOUT=grade`): todas as câmeras ao mesmo tempo. Uma câmera que fica offline sai da
tela e as outras ocupam o espaço dela.

```
┌──────────────────────────────────────────────────────────────┐
│ Garagem                 │ Camera 2                29/11  16:49 │
│ atualizado agora        │ atualizado há 5s                     │
├─────────────────────────┼──────────────────────────────────────┤
│                         │                                      │
│    snapshot da câmera 1 │         snapshot da câmera 2         │
│                         │                                      │
└─────────────────────────┴──────────────────────────────────────┘
```

## O que faz

- **Snapshots RTSP** de uma ou mais câmeras, em rodízio (`rodizio`) ou todas ao mesmo tempo, lado a lado
  (`grade`). Chega uma imagem nova a cada ~4–12 s num Pi 1, conforme a câmera e o codec dela: o ritmo segue os
  quadros-chave da câmera (ver "Como funciona" e "Desempenho medido").
- **Barra** com nome da câmera, "atualizado há Ns" e relógio. Mostra **SEM SINAL** se a imagem ficar velha (60 s).
- **Câmera offline sai da grade** (layout `grade`): depois de `PAINEL_OFFLINE_S` segundos (padrão 60) sem quadro
  novo, a câmera sai da tela e as outras usam o espaço (uma câmera sozinha vai para tela cheia). Ela volta
  depois de `PAINEL_VOLTA_QUADROS` quadros seguidos. Se todas as câmeras ficarem offline, todas continuam na
  tela mostrando SEM SINAL.
- **Grava as fotos** em `/var/lib/painel/<câmera>/<AAAA-MM-DD>/<HH-MM-SS>.jpg` (no máximo uma a cada
  `PAINEL_GRAVAR_INTERVALO`, padrão 10 s), com **retenção por idade** (padrão 5 dias) e **limite de tamanho**
  (padrão 8 GB, apaga as mais antigas primeiro).
  As fotos são gravadas na **resolução original da câmera** (ou limitadas com `CAMn_ALTURA_MAX`, por exemplo
  `720`); a TV recebe uma cópia reduzida do mesmo quadro.
- Só grava com o **relógio sincronizado** (o Pi não tem relógio de bateria) e com mais de 2 GB livres.
- A configuração é um único arquivo `/etc/painel-cameras.env` (modo 600), com as senhas fora do código.

> **Não é vídeo ao vivo.** É um quadro parado que se renova a cada ~10 s ou mais. O painel mantém um `ffmpeg`
> conectado por câmera e decodifica **só os quadros-chave** (`-skip_frame nokey`). Decodificar todos os quadros
> não foi testado num Pi 1; se desligar o modo de quadros-chave (`PAINEL_SO_QUADROS_CHAVE=0`), espere um uso de
> CPU muito maior.

## Requisitos

- Raspberry Pi com **Raspberry Pi OS Lite** (Debian 12 *bookworm*) e saída HDMI. Testado em Pi 1 Model B (armv6).
- Câmera(s) IP com **RTSP** (testado com duas câmeras da família Yoosee, `rtsp://IP:554/onvif1`, autenticação
  Digest): uma **H.264** 720p e uma **H.265 (HEVC)** 1080p. H.264 é o caso leve; decodificar HEVC 1080p por
  software num Pi 1 pesa muito (veja em "Desempenho medido" o que ajuda: um substream ou `CAMn_ALTURA_MAX`).
- Acesso `sudo` no Pi. As dependências (`ffmpeg`, `python3-pil`) são instaladas pelo `install.sh`.

## Instalação

No Pi:

```bash
git clone https://github.com/paulomerino/painel-cameras-rpi.git
cd painel-cameras-rpi
sudo ./install.sh
sudo nano /etc/painel-cameras.env                       # coloque IP, usuário e senha da câmera
sudo python3 /usr/local/bin/painel-cameras.py --verificar   # testa uma captura por câmera
sudo systemctl start painel-cameras
```

O serviço fica habilitado no boot. Acompanhe com `journalctl -u painel-cameras -f`.

## Configuração

Tudo fica em `/etc/painel-cameras.env` (veja [`painel-cameras.env.example`](painel-cameras.env.example)).
Uma câmera por prefixo `CAM1_`, `CAM2_`, …; a senha é lida literalmente (sem aspas nem escape).

| Chave | Padrão | O que faz |
|---|---|---|
| `CAMn_HOST` | — (obrigatória) | IP ou nome da câmera |
| `CAMn_USER` / `CAMn_PASS` | — (obrigatórias) | Credenciais RTSP |
| `CAMn_NOME` | `Câmera n` | Nome na barra |
| `CAMn_PORTA` | `554` | Porta RTSP |
| `CAMn_CAMINHO` | `/onvif1` | Caminho do stream (varia por fabricante) |
| `CAMn_TRANSPORTE` | `udp` | `udp` ou `tcp` (ver "Notas técnicas") |
| `CAMn_ALTURA_MAX` | `0` | Altura máxima, em px, das fotos gravadas (`0` = original da câmera). Só reduz, nunca amplia (ex.: `720` transforma um stream 1080p em fotos 720p) |
| `PAINEL_LAYOUT` | `rodizio` | `rodizio` mostra uma câmera por vez, em tela cheia; `grade` mostra todas ao mesmo tempo, lado a lado (2 câmeras = 2 colunas; ignorado com uma câmera só) |
| `PAINEL_OFFLINE_S` | `60` | Segundos sem quadro novo para a câmera contar como offline. No layout `grade`, a câmera offline sai da tela e as outras ocupam o espaço (o `ffmpeg` delas reconecta no novo tamanho, ~30 s); também define o aviso "SEM SINAL" |
| `PAINEL_VOLTA_QUADROS` | `3` | No layout `grade`, quadros seguidos que a câmera offline precisa entregar para voltar à tela (evita a tela alternar) |
| `PAINEL_ROTACAO` | `10` | Segundos de cada câmera na tela (layout `rodizio`) |
| `PAINEL_PAUSA` | `2` | Segundos mínimos entre os quadros que o `ffmpeg` entrega (no Pi 1, `10` é um bom valor; o ritmo real segue os quadros-chave da câmera) |
| `PAINEL_SO_QUADROS_CHAVE` | `1` | `1` decodifica só quadros-chave (leve, necessário no Pi 1); `0` decodifica todos |
| `PAINEL_GRAVAR` | `1` | `0` desliga a gravação |
| `PAINEL_GRAVAR_DIR` | `/var/lib/painel` | Onde guardar as fotos |
| `PAINEL_GRAVAR_INTERVALO` | `10` | Segundos mínimos entre fotos gravadas, por câmera |
| `PAINEL_RETENCAO_DIAS` | `5` | Apaga fotos mais antigas que isso |
| `PAINEL_LIMITE_GB` | `8` | Teto de espaço; passou, apaga as mais antigas |

Depois de mudar o arquivo: `sudo systemctl restart painel-cameras`.

## Como funciona

```
 câmera(s) ──RTSP/UDP──► ffmpeg (fica conectado, só quadros-chave) ──► /run/painel/CAMn.jpg       (RAM, não gasta o SD)
                                                                    │   /run/painel/CAMn.full.jpg  (resolução original)
                                                                    │                │
                                              redesenha a barra 1x/s │                └─► copia para /var/lib/painel/... (se gravar)
                                                                    ▼
                                                  PIL ──► /dev/fb0 (framebuffer) ──► HDMI
```

- Uma thread **por câmera** mantém um `ffmpeg` conectado. Ele decodifica só os quadros-chave
  (`-skip_frame nokey`), pega um quadro a cada `PAINEL_PAUSA` segundos sem nunca repetir um quadro (um quadro
  repetido pareceria "atualizado agora" estando velho) e grava de forma atômica (`-atomic_writing 1`), então o
  painel nunca lê um JPEG pela metade.
- Um vigia reinicia o `ffmpeg` se ele sair ou se ficar `max(45, 4 × PAINEL_PAUSA)` s sem quadro novo, com espera
  crescente de até 60 s enquanto a câmera estiver fora do ar.
- O laço principal reescreve **só as 48 linhas da barra superior** uma vez por segundo (relógio e "atualizado
  há Ns"). A tela inteira só é reescrita quando a imagem muda (quadro novo, troca de câmera, SEM SINAL), mais um
  refresh completo a cada 60 s por segurança.
- Com várias câmeras há um `ffmpeg` por câmera (medido com duas, veja abaixo).
- No layout `grade`, cada `ffmpeg` reduz o quadro para o tamanho da célula dele na tela. Quando o layout muda
  (uma câmera cai ou volta), o `ffmpeg` das câmeras que ficam é reiniciado com o novo tamanho, e a reconexão leva
  cerca de 30 s; esse reinício planejado não conta como falha e renova o prazo de offline. Uma câmera conta como
  offline depois de `PAINEL_OFFLINE_S` s sem quadro novo, contados do último quadro, do último reinício
  planejado ou da partida do painel, o que for mais recente.
- `CAMn_ALTURA_MAX` reduz o quadro uma única vez, logo depois de escolhê-lo e antes das duas saídas JPEG (a foto
  gravada e a cópia da TV saem do quadro menor), então economiza CPU além de disco.
- O console de texto é colocado em modo gráfico (`KD_GRAPHICS`) para não desenhar por cima do painel.
- A limpeza das fotos roda de hora em hora e **não carrega a lista de arquivos na memória**: os nomes já
  ordenam por data, então basta percorrer as pastas em ordem.
- `--verificar` continua fazendo uma única captura avulsa por câmera.

## Desempenho medido (Pi 1 Model B, uma câmera)

| Item | Valor |
|---|---|
| Fluxo da câmera de teste | H.264, 1280×720, 10 fps (`ffprobe`) |
| Tempo até o primeiro quadro após (re)iniciar | ~18–24 s (conectar + esperar um quadro-chave) |
| Quadro novo | a cada ~12 s (segue os quadros-chave da câmera) |
| CPU do `ffmpeg` (contínuo, só quadros-chave) | ~24 % de um núcleo (teste de 90 s) |
| CPU do serviço todo | ~27–29 % de um núcleo (janelas de 60 s); a versão anterior, de uma captura por foto, usava ~60 % com `PAINEL_PAUSA=10` |
| Carga média | ~1 (era ~3,5) |
| Tamanho médio de uma foto | ~200 KB na resolução original (amostra de um quadro: 198 KB; amostra antiga de 6.447 fotos: ~200 KB) |

A RAM não foi medida de novo nesta versão. Avisos do decodificador como `Too short data for FU-A H.264 RTP
packet` aparecem de vez em quando (perda de pacotes UDP); o `ffmpeg` continua rodando, e um quadro danificado
pode mostrar artefatos.

### Duas câmeras, layout `grade` (Pi 1 Model B)

Câmera 1: H.264, 1280×720. Câmera 2: **H.265 (HEVC)**, stream principal 1920×1080 (`/onvif1`) e substream
640×360 (`/onvif2`); os quadros-chave dela vêm a cada ~6 s. Intervalo médio entre fotos gravadas, medido em
janelas de ~6 minutos (uma única sessão, amostras pequenas: trate como ordem de grandeza):

| Configuração da câmera 2 | Câmera 1 | Câmera 2 | Observações |
|---|---|---|---|
| `/onvif1` 1080p, `rodizio` (teste anterior) | ~7 s | ~15 s, irregular | swap em uso (~90 MB), carga ~5, 27 % de espera de disco |
| `/onvif2` (fotos 360p) | 4,1 s | 6,2 s | carga ~2,5, swap ~49 MB |
| `/onvif1` fotos 1080p | 5,2 s | 11,9 s | uma queda de conexão na janela, swap ~82 MB |
| `/onvif1` + `CAM2_ALTURA_MAX=720` | 4,4 s | 6,5 s | fotos 720p nas duas câmeras, carga ~3,6, swap ~72 MB, 57 °C |

O que deixa o Pi 1 lento é decodificar HEVC 1080p por software. Reduzir o quadro para 720p antes de gerar os JPEGs
bastou para a câmera 2 voltar a ~6,5 s por foto, sem abrir mão do stream principal. Logo depois de (re)iniciar, o
primeiro quadro levou cerca de 30 s (câmera 1) e cerca de 45 s ou mais (câmera 2).

## Espaço das fotos

Estimativa com ~200 KB por foto (varia com a cena; à noite, com infravermelho, pode mudar). Com a câmera de
teste, uma foto é gravada a cada ~12 s:

| Intervalo | Fotos por dia | Por dia | 5 dias (padrão) |
|---|---|---|---|
| ~12 s (todo quadro) | ~7.200 | ~1,4 GB | ~7,2 GB |
| 30 s | 2.880 | ~0,6 GB | ~2,9 GB |
| 1 min | 1.440 | ~0,3 GB | ~1,4 GB |

Com o teto padrão de 8 GB, 5 dias de fotos a cada ~12 s ficam no limite: se passar, as fotos mais antigas são
apagadas primeiro. Aumente `PAINEL_GRAVAR_INTERVALO` ou reduza `PAINEL_RETENCAO_DIAS` para ter mais folga.
Várias câmeras e captura mais rápida (por exemplo `PAINEL_PAUSA=4`) multiplicam esses números, e o teto é
compartilhado por todas as câmeras, então com duas câmeras a retenção real pode ficar menor que
`PAINEL_RETENCAO_DIAS`: aumente `PAINEL_LIMITE_GB` se quiser guardar todos os dias.

## Acessar as fotos

Não precisa instalar FTP: o SSH do Pi já traz **SFTP**, com a mesma chave SSH e criptografia.

```bash
scp -r pi@IP-DO-PI:/var/lib/painel/CAM1/2026-11-14 ./fotos
```

Ou use um cliente gráfico em modo **SFTP** (FileZilla, WinSCP). Evite FTP simples: manda a senha sem
criptografia. Não exponha o Pi à internet; para acesso remoto, use uma VPN (WireGuard, Tailscale).

## Notas técnicas (armadilhas já encontradas)

- **RTSP só funcionou em UDP** na câmera de teste. Com `tcp`, o `ffmpeg` falha com
  `Nonmatching transport in server reply`. Se a sua câmera for o contrário, use `CAMn_TRANSPORTE=tcp`.
- **Credencial errada** em algumas câmeras devolve `400 Bad Request` (não `401`); confira usuário e senha
  antes de suspeitar do protocolo. Só o caminho certo do stream funciona; outros passam no `DESCRIBE`
  e falham no `SETUP`.
- **Framebuffer com preenchimento (stride):** numa TV de 1174×624 o stride era 4736 bytes (1184 px), e não
  1174×4. O código calcula o stride lendo `/sys/class/graphics/fb0/stride`.
- **Formato dos pixels:** o fb está em BGRA (vermelho no offset 16), então o painel escreve `BGRX`.
- **O Pi 1 não detecta sub-tensão:** `vcgencmd get_throttled` mostra `0x0` mesmo com a fonte fraca, então
  **não é prova de que a energia está boa**. No nosso caso, alimentar o Pi pela USB de uma TV fez o hub USB
  interno (onde fica o chip de rede) cair e reconectar sob carga, derrubando a rede por segundos
  (`Network is unreachable`) e causando quedas totais. **Use uma fonte de tomada de 5 V, ≥ 1 A (ideal 2 A) e
  um bom cabo.**
- **A TV pode desligar o Pi:** se o HDMI é cortado (por exemplo, por um script de economia de tela), a TV
  pode entrar em espera e cortar a USB que alimenta o Pi. Mantenha a tela ligada.
- **Gravar no cartão SD** escreve centenas de MB por dia; quedas de energia durante a escrita podem
  corromper arquivos ou o cartão. Mais um motivo para uma boa fonte.
- **A senha aparece na linha de comando do `ffmpeg`** e, como ele agora fica conectado o tempo todo, ela fica
  visível em `ps` para qualquer usuário do Pi **o tempo todo**. Veja "Esconder a senha do `ps`" abaixo.
- **RTSP em `tcp` falhou na câmera de teste** (`Nonmatching transport in server reply`), então a conexão
  contínua também usa UDP. Perda de pacotes aparece como avisos do decodificador, não como conexão caída.
- **Pare o serviço antes de sondar uma câmera à mão.** Execuções de `ffprobe` iniciadas com o painel conectado
  não devolveram nada nas câmeras de teste (elas parecem não gostar de sessões extras; não confirmado), e pesam
  muito num Pi 1. Pare o serviço antes e codifique a senha na URL RTSP (URL-encode) se ela tiver caracteres
  especiais.
- **Limitação conhecida:** logo depois de (re)iniciar o painel, a câmera HEVC 1080p costuma levar ~45 s ou mais
  para o primeiro quadro, estourar o vigia de 45 s "sem quadros novos", ser reiniciada e, por isso, ficar fora
  da `grade` nos primeiros minutos. Ela volta sozinha. Com o painel parado, a mesma câmera entregou o primeiro
  quadro em ~15–17 s (duas medições, e reduzir `-analyzeduration`/`-probesize` não mudou isso), então o atraso
  parece vir de as duas câmeras iniciarem juntas num Pi de um núcleo, e não da câmera. Não confirmado.
- **Uma linha "gravação em espera: relógio ainda não sincronizado" a cada ~5 minutos** pode aparecer no log mesmo
  com o relógio sincronizado (a checagem do `timedatectl` pode estourar o tempo com o Pi ocupado); a gravação
  pausa por até 15 s quando isso acontece.

## Segurança e privacidade

- As senhas ficam só em `/etc/painel-cameras.env` (modo 600, dono root). O `.gitignore` bloqueia `*.env`
  (exceto o `.example`), fotos e imagens. **Nunca** versione esse arquivo.
- Mensagens de erro e o modo `--verificar` mascaram a senha.
- As fotos ficam no cartão SD: quem tiver acesso físico a ele vê as imagens.

### Esconder a senha do `ps` (recomendado)

O `ffmpeg` só aceita as credenciais dentro da URL RTSP, então elas vão parar nos argumentos dele. Montar o
`/proc` com `hidepid=2` faz os processos dos outros ficarem invisíveis para quem não é root. **Não** protege
contra o root, e a senha continua na linha de comando do `ffmpeg`.

```bash
sudo cp -p /etc/fstab /etc/fstab.bak
sudo groupadd -r proc                       # quem estiver neste grupo continua vendo todos os processos
GID=$(getent group proc | cut -d: -f3)
# o systemd-logind precisa continuar vendo todos os processos:
sudo mkdir -p /etc/systemd/system/systemd-logind.service.d
printf '[Service]\nSupplementaryGroups=proc\n' | sudo tee /etc/systemd/system/systemd-logind.service.d/hidepid.conf
sudo systemctl daemon-reload && sudo systemctl restart systemd-logind
# persistir nos reboots e aplicar agora:
sudo sed -i -E "s#^proc[[:space:]]+/proc[[:space:]]+proc[[:space:]]+defaults[[:space:]]#proc /proc proc defaults,hidepid=2,gid=$GID #" /etc/fstab
sudo mount -o remount,hidepid=2,gid=$GID /proc
```

Testado no Raspberry Pi OS (Debian 12, systemd 252): depois disso, o `ps` de um usuário comum não mostra mais o
`ffmpeg` do root, e a configuração sobreviveu a um reinício. Para desfazer:
`sudo mount -o remount,hidepid=0 /proc`, restaure o `/etc/fstab` e apague o arquivo `hidepid.conf`.

## Testes

```bash
python3 -m unittest discover -s tests -v
```

Cobrem a leitura da configuração (inclusive senha com `$`, `"` e `\`), a ordem numérica das câmeras, a
máscara da senha, a limpeza de fotos por idade e por tamanho, o comando contínuo do `ffmpeg` (só quadros-chave,
gravação atômica, escape da URL), o redesenho só da barra (a barra isolada é idêntica, byte a byte, ao topo de um
quadro completo), o intervalo entre fotos gravadas, o layout `grade` (geometria das células, desenho com uma
câmera sem imagem), a lógica de offline (sair da tela, voltar após quadros seguidos, tolerância na partida,
reinícios planejados, todas as câmeras offline) e o filtro do `CAMn_ALTURA_MAX`. Precisam do Pillow (no Pi: `python3-pil`) e de **Linux**,
porque o script importa `fcntl`; no Windows, rode no Pi.

## Desinstalar

```bash
sudo ./uninstall.sh          # remove programa e serviço; mantém configuração e fotos
sudo ./uninstall.sh --tudo   # remove também /etc/painel-cameras.env e /var/lib/painel
```

## Licença

[MIT](LICENSE). O `ffmpeg`, o Pillow e a fonte DejaVu **não** fazem parte deste repositório: são instalados
pelo apt e têm as próprias licenças.
