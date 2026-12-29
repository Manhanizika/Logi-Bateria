# Lista de compatibilidade do Logi Bateria

Atualizada a cada etapa (versão do programa: 2.20).

> **Nota da 2.20:** novos leitores **somente leitura** para **HyperX Cloud Alpha Wireless, HyperX Cloud Flight Wireless, HyperX Pulsefire Dart (`0951:16e1`)** e **Logitech G435 LIGHTSPEED** (receptor Realtek `046d:0acb`), **implementados sem hardware de teste** (fatos de protocolo do HaloBattery; validados com testes simulados). O G435 usa o modo bootloader do receptor no máximo uma vez a cada 15 minutos, sempre sai do modo remoto/bootloader (com retry no `EXIT`) e mostra porcentagem aproximada pela tensão (sem estado de carga); o Holtek `046d:0adf` nunca é aberto. O Pulsefire Dart mantém o último nível por até 5 minutos quando o dongle não responde e ignora o cabo `16e2`. O Cloud Flight Wireless estima a porcentagem pela tensão (a partir de 4108 mV indica carregando e mostra `--`). O Cloud Alpha Wireless só aceita nível 0–100 e ignora respostas não solicitadas. Também ficam registradas as confirmações em aparelho real pelo usuário do headset **Logitech G533** e do mouse **Warvank X8 via Bluetooth**. O relatório de compatibilidade continua com **13 seções** e aceita leituras sem percentual (`--`). Nenhum perfil, luz, firmware ou pareamento é alterado.

> **Nota da 2.19:** novos leitores **somente leitura** para **Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox V12M**, **implementados sem hardware de teste** (fatos de protocolo de HaloBattery / Wireless-Device-Battery-Monitor, G-Helper, BatteryTray, OpenMouse e BatteryHub; validados com testes simulados): mouses Glorious, mouses/teclados/headsets ASUS, mouses e teclados MSI, ZOWIE EC-CW/DW/U2, mouses e teclados Keychron, Finalmouse UltralightX/Starlight X e Scyrox V12M. O relatório de **Verificar compatibilidade...** agora tem **13 seções**: a **seção 10** é a das marcas adicionais; HID padrão foi para a 11, outros USB conhecidos para a 12 e receptores de marcas desconhecidas para a 13. Nenhum perfil, luz, firmware ou pareamento é alterado.

> **Nota da 2.18:** nova leitura para **controles GameSir (VID 3537)** por USB, receptor 2.4 GHz e Bluetooth LE pareado, **somente leitura** e **implementada sem hardware de teste** (protocolos de projetos abertos e fontes públicas, validados com testes simulados): SAPJoy (Tarantula Pro, NovaPro/Super Nova, T4NPro), FF7A (Nova, Nova Vision, T3XS, Cyclone 3, N3S), FFF0 (Cyclone 2, G7 Pro, G7 Pro 8K) e BLE 8650/865F (Cyclone Pro e G8+ pareado). O relatório de **Verificar compatibilidade...** agora tem **12 seções**: a **seção 9** é a dos controles GameSir; HID padrão foi para a 10, outros USB conhecidos para a 11 e receptores de marcas desconhecidas para a 12. O G8+ sem pareamento BLE não é consultado (use cabo ou receptor USB).

> **Nota da 2.17:** esta versão só mexeu na interface e na comunicação (boas-vindas na primeira execução, janela de novidades uma vez por versão, ajuda/manual e janela de ajuda com F1, link/cópia de SHA-256 na página Sobre, botões de copiar relatório e abrir issue no assistente, e o marcador ≈ com legendas no painel/Configurações); nenhum protocolo, leitor ou aparelho mudou. Vale o que está registrado abaixo.

> **Nota da 2.16:** esta versão só mexeu na interface e na verificação de atualizações sob demanda (ações por aparelho na janela de Configurações, painel de status no clique esquerdo do widget, botões de silêncio temporário nas Configurações e o item "Verificar atualizações..."); nenhum protocolo, leitor ou aparelho mudou. Vale o que está registrado abaixo.

> **Nota da 2.15:** esta versão só mexeu na interface e nas preferências (autonomia estimada em uso de bateria, silêncio temporário e horário silencioso, opções de aparência/ordem manual e assistente "Meu aparelho não aparece" que gera o mesmo relatório de compatibilidade); nenhum protocolo, leitor ou aparelho mudou. Vale o que está registrado abaixo.

> **Nota da 2.14:** esta versão só acrescentou a estimativa de tempo restante para carregar na interface (tooltip, menu e widget); nenhum protocolo, leitor ou aparelho mudou. Vale o que está registrado abaixo.

> **Nota da 2.13:** esta versão corrigiu o fechamento inesperado do app causado por uma condição de corrida no `hidapi 0.16.0` (enumerações/aberturas HID agora serializadas em `logi_hid.py`) e ajustou duas assinaturas de ctypes no leitor HID padrão; nenhum protocolo, leitor ou aparelho mudou. Vale o que está registrado abaixo.

> **Nota da 2.12:** esta versão mexeu só no instalador/desinstalador/atualizador e na verificação do início automático (pasta escolhida registrada para desinstalar/atualizar, desmarcar "Iniciar com o Windows" remove a chave e comparação normalizada de caminhos); nenhum protocolo, leitor ou aparelho mudou. Vale o que está registrado abaixo.

> **Nota da 2.11:** esta versão corrigiu apenas o início automático com o Windows (a opção do menu agora grava `logi_bateria.py` em vez de `logi_ui.py`); nenhum protocolo, leitor ou aparelho mudou. Vale o que está registrado abaixo.

> **Nota da 2.10:** esta versão mexeu só na interface: a janela de configurações foi redesenhada (navegação lateral, tema claro/escuro, pré-visualização ao vivo) e o instalador ganhou um assistente gráfico (com o modo console mantido em `instalar.bat --console`). Nenhum protocolo, leitor ou aparelho mudou nesta etapa; vale o que está registrado abaixo.

> **Nota da 2.9:** os leitores de **JBL Quantum, Sony (DualSense/DualShock 4), Nintendo (Pro Controller/Joy-Con), Razer, Corsair e SteelSeries** são novos, **somente leitura**, e foram validados apenas com testes simulados e fatos de protocolo de fontes públicas (HaloBattery, OpenRazer, drivers do Linux, HID Usage Tables) — **implementado, não verificado em hardware**. O relatório de **Verificar compatibilidade...** agora tem 11 seções: a **seção 7** é a dos aparelhos adicionais (JBL, Sony, Nintendo, Razer, Corsair e SteelSeries); controles WGI/XInput foram para a seção 8, HID padrão para a 9, outros USB conhecidos para a 10 e receptores de marcas desconhecidas para a 11.

> **Nota da 2.7/2.8:** a modularização e as mudanças de desempenho, identidade, diagnóstico e interface não alteraram os protocolos de leitura desta lista. A correlação WGI ↔ XInput agora só é feita quando as duas fontes veem a mesma quantidade de controles; fora disso, mostra-se o XInput aproximado (5/25/60/100%). Componentes QCY aparecem com a identidade (transporte + endereço mascarado + componente), o que também evita duplicatas. Nada disso foi validado em hardware novo nesta etapa; segue valendo "implementado, não verificado" onde indicado.

**Legenda**

- ✅ **Confirmado** em aparelho real.
- 🟡 **Implementado**, mas ainda não confirmado em aparelho real.
- ⬜ **Pendente**: dá para fazer, ainda não foi feito.
- ❓ **Aguardando dados**: precisamos do relatório de compatibilidade do aparelho.
- ❌ **Inviável hoje**: o aparelho não informa a bateria por um caminho que o programa consiga ler.

> Na versão 2.6, tudo o que está marcado com 🟡 nas seções **HyperX**, **8BitDo**, **Bluetooth/BLE e QCY**, **Controles** e **HID padrão** é novo e foi validado só com testes simulados (sem o aparelho físico). O relatório de **Verificar compatibilidade...** mostra os bytes crus de cada tentativa para ajustar o protocolo se precisar.

---

## Logitech

| Status | Aparelho | Observação |
|---|---|---|
| ✅ | Mouses e teclados recentes (HID++ 2.0): G305, PRO X Wireless, PRO X TKL | Dongle Lightspeed. Testados em dois PCs. **Etapa 2.5:** detecção de carga pelos recursos 0x1004 (status 1/2/4), 0x1000 (status 1/2/4), 0x1001 (energia externa + status) e 0x1F20 (flags 0x03/0x07); 100% com carga completa não anima. No 1004, durante a carga mantém o último % real conhecido se o firmware informar só o nível. |
| ✅ | Headset G325 LIGHTSPEED | Pelo dongle USB. **Etapa 2.5:** estado de carga lido no byte 13 da resposta (0x02 = carregando), confirmado em aparelho real por outros projetos (HaloBattery/HeadsetControl); o nosso teste só confirmou o % (70%) e a leitura do campo. |
| 🟡 | **Aparelhos antigos (HID++ 1.0)**: M510, M705, Performance MX, K350, K750 etc. | Lidos pelos registros 0x0D (%) e 0x07 (4 níveis, aparecem com ≈). **Etapa 2.5:** estado de carga pelo 0x0D (bits altos 0x50 = carregando, 0x90 = cheio, 0x30 = descarregando, 0xC0 = erro) e pelo 0x07 (bytes de status 0x21/0x24/0x25 = carregando, 0x22/0x26 = cheio). Só lógica testada; falta um aparelho real. |
| ✅ | **G533** (headset) | Recurso HID++ 0x1F20 (tensão da bateria); a porcentagem é **estimada** (aparece com ≈), com carga pelas flags (0x03 = carregando, 0x07 = cheio) e curva de tensão própria (ADC 4030 mV = 100%, 3399 mV = 1%). **Confirmado em aparelho real pelo usuário** (etapa 2.20). |
| 🟡 | **G733, G935, G933, G633 e PRO X Wireless** (headsets) | Recurso HID++ 0x1F20 (tensão da bateria); a porcentagem é **estimada** (aparece com ≈). **Etapa 2.5:** carga pelas flags (0x03 = carregando, 0x07 = cheio) e curva de tensão própria (ADC 4030 mV = 100%, 3399 mV = 1%). Formato confirmado por outros projetos; falta teste em aparelho. |
| 🟡 | **PRO X 2 LIGHTSPEED** (receptor 0AF7) | Protocolo Centurion, **verificado em aparelho real por outros projetos**; falta o nosso teste. O estado de carga (1 ou 2) já aciona a animação. |
| 🟡 | **PRO X 3 LIGHTSPEED** (0B45) e **G522 LIGHTSPEED** (0B18) | Mesma família Centurion (o G522 usa o report ID 0x50). Sem confirmação em aparelho. |
| ⬜ | G535 | Lê a bateria por outro registro; ainda sem o detalhe do protocolo. |
| 🟡 | **G435 LIGHTSPEED** (receptor Realtek 046D:0ACB, página 0xFFC0) | **Novo na 2.20:** sessão de feature report `0x06` (64 bytes) no modo bootloader do receptor (entrar, modo remoto, pedido de bateria, `REMOTE_OFF` e `EXIT`, com 1 retry), no máximo **uma vez a cada 900 s** (piso mantido ao atualizar a lista; só é esquecido por `invalidate_g435_cache()` ou troca/ausência do receptor). Tensão de 3000–4300 mV no primeiro marcador `06 80 00`, convertida pela curva Li-ion (3300 mV = 0%, 4200 mV = 100%); porcentagem **aproximada** (≈), sem estado de carga. O Holtek `046D:0ADF` nunca é aberto. **Implementado sem hardware de teste.** |
| ⬜ | G335, G432 e G433 | Protocolo ainda não pesquisado. |
| ❌ | Aparelhos de 27 MHz (muito antigos) | Protocolo diferente. |

## HyperX (etapa 2.6)

**Todos os perfis abaixo são somente leitura** (o programa só pergunta a bateria/estado; nenhuma configuração é alterada) e **nenhum foi testado em aparelho real por nós** — os protocolos vêm de documentação pública e de projetos abertos (HaloBattery, HeadsetControl/HyperHeadset, BatteryHub; só fatos de protocolo).

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **Cloud Alpha 2 Wireless** (base USB 03F0:08BE) | Protocolo NGENUITY na página 0xFF13: `50 02` → `51 02 <nível> <estado> ...`. **Etapa 2.6:** a carga passou a ser lida pelo bit 7 do byte 6 (como no HaloBattery), e não mais pelo byte 3; o nível é recusado se passar de 100. |
| 🟡 | **Pulsefire Haste 2 Wireless** (03F0:0D97, 0F98) | NGENUITY universal na página 0xFF00 (`52 01` → `53 01` conexão; `50 02` → `51 02 <nível> <estado>`, estado 1 ou 2 = carregando). Confirmado em aparelho real por outros projetos. |
| 🟡 | **Pulsefire Haste 2 S Wireless** (receptor 03F0:0BB8, cabo 03F0:0AB8) | Mesmo `52 01`/`50 02`, na página 0xFF90 (uso 0xFF00). No cabo, o `52 01` não responde; a bateria é perguntada mesmo assim. |
| 🟡 | **Pulsefire Haste 2 Core Wireless** (0AB5), **Haste 2 Mini** (0DA0) e **Pulsefire Saga Pro** (06BF) | Mesmo `52 01`/`50 02` na página 0xFF00. Testados em hardware pelo BatteryHub (mencionado no HaloBattery). |
| 🟡 | **Cloud III Wireless** (05B7, 0C9D, 0FCC) e **Cloud II Core Wireless** (0995, 0795, 069F) | Família `66`: `66 89` → `66 0D` (nível no byte 4, exige byte 2 ou 3 diferente de 0); `66 8A` → `66 0C` (estado no byte 2: 0 = fora, 1/2 = carregando). |
| 🟡 | **Cloud II Wireless** (03F0:0696, 03F0:018B) e revisão **Kingston** (0951:1718) | Protocolo `06 FF BB 02/03` (resposta `06 FF BB`, nível no byte 7, carga no byte 4) e, na revisão Kingston, `0B 00 BB 02/03`. |
| 🟡 | **Cloud III S Wireless** (03F0:02CC, 03F0:06BE) e **Cloud Stinger 3 Wireless** (03F0:03C6) | Saída `0C 02 03 01 00 <cmd>` (06 = nível, 48 = carga). Resposta `0C` (comando no byte 5, valor no 6) ou `0D` (01 = nível, 0A = carga no byte 4, valor no 5). Carga: 0 = fora, 1/2 = carregando. O Stinger 3 responde a mesma troca segundo o BatteryHub. |
| 🟡 | **Cloud Core Wireless** (03F0/0951:173F, 1740) | Feature report `FF 07 00 FD 04 0C F1 02 01 04 F0 0C`, resposta `FF 12`: tensão em mV nos bytes 11–12 (aceita só 2500–4500), estado no byte 9 (3 = bateria, 5 = carregando). A porcentagem é **estimada** (aparece com ≈) pela curva de 20 pontos do Cloud Flight (5% a 100%) sobre a média das últimas 20 leituras; cache de 5 minutos quando carregando. |
| 🟡 | **Pulsefire Haste Wireless (original)** (receptor 03F0:028E, cabo 03F0:048E) | Relatório de 65 bytes sem ID: `00 51` → `51 00 00 03 <nível> <estado>` (estado 1 ou 2 = carregando; nível 0 ou 0xFF = sem leitura). O cabo é tentado antes do receptor. |
| 🟡 | **Cloud Alpha Wireless** (03F0:098D, 0951:1743/1765) | **Novo na 2.20:** coleção `FF43:0202`; quadros de 31 bytes `21 BB 03` (conexão), `21 BB 0C` (carga; 1 = carregando, 0 = não) e `21 BB 0B` (nível 0–100). Link `21 BB 03 01` = desconectado; respostas não solicitadas (`21 BB 25/26/23`) ignoradas; carga sem nível mantém online com `--`; nível >100 recusado. **Implementado sem hardware de teste.** |
| 🟡 | **Cloud Flight Wireless** (03F0:16C4, 03F0:1723, 03F0:0E90, 0951:1749) | **Novo na 2.20:** coleções `FF53` (preferida) e `FF90`, uso `0303`; pedido de 20 bytes `21 FF 05`; resposta de 15/20 bytes com tensão em big-endian nos bytes 3–4. Porcentagem **estimada** pela curva de 327 pontos (3649–3975 mV; abaixo de 3649 mV usa `round(mV × 0,00125)`; 3976–4107 mV = 100%); a partir de 4108 mV indica carregando sem porcentagem (`--`). **Implementado sem hardware de teste.** |
| 🟡 | **Pulsefire Dart** (0951:16E1; cabo 16E2 não tratado) | **Novo na 2.20:** coleção `FF00:0001` (interface 2 preferida), heartbeat de saída de 65 bytes `00 51`; resposta `51 00 00 03 <nível> <1=carga>` (aceita report ID 0 na frente), nível 0–100. Outros heartbeats (ex.: `51 00 02 EC 05`) ignorados; relatório de saída curto é ignorado; mantém o último nível por até 300 s por chave `(vid, pid, path)` quando o dongle não responde. **Implementado sem hardware de teste.** |

Se o seu headset/mouse HyperX não aparecer, abra **Verificar compatibilidade...** (seção 3): ela lista as interfaces HyperX encontradas e cada envio/resposta, o que basta para ajustar.

## 8BitDo (etapa 2.6)

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **Controles 8BitDo em modo D-input** (USB ou Bluetooth) | **Escuta passiva** (o programa nunca envia nada a esses controles): o nível vem no byte 14 (bits 0–6 = %, bit 7 = carregando) dos relatórios `01` (Bluetooth) ou `04` (USB). Modelos com nome fixo e relatório esperado: SF30 Pro (6000/6100), SN30 Pro (6001/6101), Pro 2 (6003/6006), Pro 3 (6009 — report 0x04 sempre), Ultimate 2 (6012 — report 0x01 sempre). Modelos da BatteryHub (aceitam `01` ou `04`, só com coleção de gamepad): Ultimate 3-mode (202F/202E), Ultimate 2C Wireless (301B/301A/310A), Ultimate 2.4G (3012/3013), Ultimate Bluetooth (6007) e 3106 (nome pelo produto). **A coleção XInput do Windows (`&IG_`/fabricante Microsoft) nunca é aberta**, para não derrubar o XInput. Em modo comum, o controle só manda o nível com jogo/Steam ativo; aí aparece sem leitura até isso acontecer. |
| 🟡 | **Ultimate 2 Wireless no receptor XInput** (2DC8:310B, coleção FF7A:0001) | Consulta somente leitura `81 04 21 01 00 00 06` → resposta `02 04 04 00 21 01 ...` com % no byte 18 (exige resposta com mais de 23 bytes). Antes, pergunta `81 04 00 01` só para diagnóstico (PID do controle). Sem estado de carga documentado. O **Ultimate 2C (310A)** usa a mesma coleção mas **nunca é consultado** (não responde). |
| 🟡 | **Ultimate 3C+ no receptor 2.4 GHz** (2DC8:2069, coleção FFA0:0001) | Consulta `81 85 C0` (64 bytes) → resposta `02 04|05 ...` com `[4] = C0`, tamanho do payload em `[6]` (6 a 46), **CRC-16/MODBUS** em `[8..9]` sobre `[18:18+tamanho]` e nível no byte 21. Sem flag de carga. Só a coleção 0xFFA0 é aberta; o receptor ocioso (2DC8:207D) não é consultado. O quadro foi confirmado em aparelho real pelo relato do HaloBattery (#553); o nosso teste é simulado. |
| ⬜ | Controles 8BitDo em modo XInput que não sejam esses dois receptores | O XInput só dá 4 níveis aproximados (veja "Controles"). |

## Bluetooth e QCY (etapa 2.6)

| Status | Aparelho | Observação |
|---|---|---|
| ✅ | **Qualquer aparelho Bluetooth clássico ou BLE cuja bateria o Windows mostre** | Lida pelas propriedades PnP do Windows (propriedade de bateria e, quando existe, a de "carregando"). O Windows não informa carga para todos, então a animação pode não aparecer. |
| 🟡 | **Aparelhos BLE conectados que só respondem pelo GATT** | Leitura direta do **Battery Service** (0x180F / 0x2A19) nos aparelhos BLE presentes no Windows. Só lê aparelhos conectados (não conecta aparelho dormindo, não pareia), sem cache do Windows. A consulta é repetida a cada 120 s (30 s quando não dá leitura). |
| 🟡 | **Fones QCY** (pelo serviço A001 / característica 1008) | Mostra três itens separados: *(esquerdo)*, *(direito)* e *(estojo)*, cada um com % e estado de carregando (bit 7 de cada byte; byte 0/1/2 = esquerdo/direito/estojo). A leitura real do QCY substitui o valor agregado do Windows. O anúncio BLE (empresa 0x521C), que permitiria ler o estojo com o fone na caixa sem conexão, **não foi implementado** (ficou como opcional/experimental). |
| ❌ | Samsung Galaxy Buds (Buds3 Pro) | Protocolo proprietário, fora do que o Windows informa. |

Os endereços Bluetooth aparecem mascarados no relatório (só os dois últimos pares). A seção 6 do relatório mostra os nós PnP, o que o Windows informa, o resultado do GATT e o que o QCY respondeu.

## Attack Shark e receptores Compx

| Status | Aparelho | Observação |
|---|---|---|
| ✅ | **X3 e X11** (receptor 2.4 GHz Beken) | **Testados e funcionando.** Escuta passiva. **Etapa 2.5:** estados 1 = descarregando, 2 = carga completa (100%, sem animação), 3 = carregando (animação azul); durante a carga usa o % novo quando vem na mensagem e, se não vier, o último conhecido. |
| 🟡 | R1 e X6 (receptor 2.4 GHz Beken) | Mesmo caminho do X3 e X11; sem teste em aparelho real. **Etapa 2.5:** o X6 (modelo 0x10) envia o % em décimos (0x0A = 100%) e é convertido; relatórios de ACK (0x50) são ignorados. |
| 🟡 | Mouses de receptores Compx: R11 Ultra, ATK, VXE, Lamzu, Fantech, Redragon | Consulta de 17 bytes; **etapa 2.5:** byte 7 = no cabo/carregando (anima), aceita feature report 0x08 como alternativa e layouts antigos (sem report ID), e mais IDs de receptores (373B, 3710, 1B1C, 046A, 1115, 11E4, 128E, 25A7). |
| ✅ | **Warvank X8 pelo Bluetooth** | **Confirmado em aparelho real pelo usuário** (etapa 2.20): o Windows mostra a bateria pelo Bluetooth e o programa a repassa. Pelo receptor 2.4 GHz ainda depende do aparelho (seção 13 do relatório). |

## Darmoshark

| Status | Aparelho | Observação |
|---|---|---|
| ✅ | **Darmoshark M3** pelo receptor 2.4 GHz (248a:ff30) | **Testado e funcionando.** Feature report 0x51 na interface 0x008C. O protocolo só informa o % (byte 11), sem estado de carga; o status (byte 2) agora precisa ser 1 (ok). |
| 🟡 | M3S e N3 pelo receptor 2.4 GHz (mesmos IDs: ff30 e ff31) | O nome aparece como "Darmoshark M3/M3S/N3" (dá para renomear). |
| 🟡 | M3, M3S e N3 pelo cabo (248a:ff12, ff18 e ff10) | Mesmo protocolo, sem a etapa de limpeza do buffer. |
| ❓ | Darmoshark M3 V2 com receptor 8K (0bda:ffe0) | Receptor diferente; aguarda relatório. |

## JBL, Sony, Nintendo, Razer, Corsair e SteelSeries (etapa 2.9)

**Todos os modelos desta seção são somente leitura** — o programa só faz consultas de leitura (GET) ou escuta relatórios que o aparelho já envia; nenhuma configuração é alterada, nada é pareado e a coleção XInput `0001:0005` dos 8BitDo continua sem ser aberta. **Nenhum foi testado em aparelho real por nós:** os protocolos vêm de fatos de fontes públicas e projetos abertos (HaloBattery, OpenRazer, drivers do Linux, HID Usage Tables). A **seção 7** do relatório mostra as tentativas de cada leitor.

### JBL Quantum (0ECB)

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **Quantum 350 Wireless** (206B), **360 Wireless** (2115), **610 Wireless** (205C), **800** (203E) e **600 Wireless** (203C) | HIDV1: `GET_FEATURE` 0x68 (conexão, precisa ser 1) e 0x49 (nível 0–100%); o primeiro byte da resposta precisa ser o ID pedido. Sem estado de carga. Tenta até 2 interfaces candidatas. |
| 🟡 | **Quantum 810 Wireless** (2069) | Mesmo HIDV1. Se houver exatamente um receptor 810 físico e a interface 206A estiver presente, aparece como carregando; a coleção 206A **nunca é aberta**. |
| 🟡 | **Quantum 520 Wireless/520X** (218D/218E, 21A7/21A9), **650 Wireless/650X** (2125/2126, 213B/213D), **850 Wireless** (219A/219B) e **950 Wireless/950X** (2127/2128, 213E/2140) | HIDV3 na coleção `FF12` (entrada com ≥16 bytes): pedido `88 00 DD 01 00 01 00 02 00 0D 00`; resposta `86 00 DD 01 00 01 ...` com status de erro no bit 7 do byte 10, feature em `r[11:13]`, tamanho em `r[13]` e valor no byte 15 (bit 7 = carregando, bits 0–6 = %). |
| 🟡 | **Quantum 910 Wireless** (2088) | Escuta passiva na coleção `FF13:0001` por até 1,0 s: report 0x08 com o nível no byte 1. Sem estado de carga. |
| ⬜ | Quantum 100/200/300/400/500 etc. | Modelos sem protocolo de bateria conhecido ou fora das famílias acima. |

### Sony (054C)

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **DualSense Wireless Controller** (0CE6), **DualSense Edge** (0DF2) e **DualShock 4** (05C4, 09CC — os PIDs 05C5 e 0BA0 são ignorados) | Relatório de entrada: USB `0x01` (64 bytes; DualSense nível no byte 53, DS4 no byte 30) e Bluetooth `0x31` (78 bytes, byte 54) / `0x11` (byte 32). Nível em passos de 10% (≈ no menu), com estado de carregando; até 8 leituras inválidas antes de desistir (janela de ~1,2 s por candidata). No Bluetooth só escuta; no USB envia o `GET_FEATURE` de ativação que o driver do Linux usa (0x05 DualSense / 0x02 DS4), ignorando falha. Se o WGI também expuser o controle, pode aparecer um item aproximado a mais. |

### Nintendo (057E)

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **Pro Controller** (2009), **Joy-Con (L)** (2006) e **Joy-Con (R)** (2007) | Somente Bluetooth (o caminho USB é ignorado). Reports `0x30`/`0x21`/`0x31`: nível em `(v & 0xE0) >> 4` (0–8, inválido se >8 → `raw*100//8`) e bit 0x10 = carregando (≈ no menu). Se não houver report 0x30, envia o subcomando `0x02` (informação de dispositivo, 49 bytes, contador 0–15) e relê por até ~0,7 s. |

### Razer (1532)

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **BlackShark V2 HyperSpeed** (0565/056E), **Kraken V4** (056C/056B), **Kraken V4 Pro** (0568), **Kraken Kitty V3 Pro** (0588) e **Barracuda X Chroma** (0574) | Protocolo MediaTek na coleção `FF14` (report 2, 64 bytes): pedido `[0]=02, [2]=60|seq, [6]=04, [9]=80|00, [10]=21|2A, [62]=XOR(0..61)`; resposta validada por sequência, `[8]=80`, domínio, `[10]=cmd`, `[11]=01`, tamanho 1..48 e checksum. `0x21` = nível (%), `0x2A` = carga. Cabo é tentado antes do receptor; o Barracuda X Chroma usa sequência fixa `0x60`. |
| 🟡 | **BlackShark V2 Pro (2023)** (0555/0556/0583), **BlackShark V2 Pro (Xbox)** (0A49) e **Barracuda Pro** (053A) | Linha PA: frames de 64 bytes `FrameQuery` (cmd 0x21 nível / 0x2A carga) e `FrameRemote` para ativar o report; até 4 tentativas com reabertura; resposta com `cmd, 01, tamanho, dados`. O Barracuda Pro tem envelope próprio `P/I` (cmd no byte 13). |
| 🟡 | **BlackShark V2 Pro (2020)** (0528) | Feature report `0xFF` na coleção `FF00:0001`: pedido `FF 0A 00 FD 04 12 F1 02 05` (64 bytes); resposta com prefixo `FF 0F 05 FE 12 04 1F 08 05`, estado no byte 11, tensão em mV nos bytes 12–13 (0 = desligado), nível no byte 14 (≤100), estado 9 = carregando. O PID 052E é ignorado. |

### Corsair (1B1C)

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **Dark Core RGB Pro SE** (1B7F), **M75 Wireless** (1BDC), **Scimitar Elite Wireless SE** (2B00), **M65 RGB Ultra Wireless** (1BA6 receptor / 1BB5 cabo), **Dark Core RGB Pro** (1B81), **Harpoon RGB Wireless** (1B65), **Ironclaw RGB Wireless** (1B66), **K57 RGB Wireless** (1B62) e **Katar Pro Wireless** (1B94) | Protocolo Bragi/Slipstream na coleção `FF42`: pedido de 65 bytes `[0]=00, [1]=TA, [2]=02, [3]=PP`; resposta `SS 02 ST <valor 4 bytes LE>` (ST ≠ 0 = recusa). `TA=08` receptor/cabo ou `09` slot 1; `PP=0F` nível em décimos de % (1..1000; pedido duas vezes, aceita diferença ≤10 décimos), `PP=10` carga (1 = carregando, 2 = bateria, 3 = cheio; nos PIDs com pergunta 0x10, carga ambígua se o valor for igual ao nível). |

### SteelSeries (1038)

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **Arctis Nova 7/7X/7P/7X/Gen 2/edições** (22A1, 227E, 2258, 229E, 22AD, 22A5, 22A9, 22A7, 2298, 220A, 2202, 2206, 22A4, 223A, 227A) | Coleção `FFC0`: `r[0]=0xB0, r[1]=3, r[3]!=0`; nível em `r[2]` (%) ou, nas variantes discretas, `r[2]*25` (4 níveis; ≈ no menu). |
| 🟡 | **Arctis Nova 5/5X, Nova 3P/3X Wireless** (2232, 2253, 2269, 226D) e **Arctis 7+ (PS5/Xbox/Destiny)** (220E, 2212, 2216, 2236) | Nova 5: `r[1]!=2`, nível em `r[3]`, carga em `r[4]==1`. Arctis 7+: `r[0]=B0`, `r[1]!=1`, nível `r[2]<=4 → *25`, carga em `r[3]==1`. |
| 🟡 | **Arctis GameBuds / GameBuds X** (230A/2317) | Lê os dois fones e mostra o menor nível entre os conectados. |
| 🟡 | **Arctis Nova Pro Wireless** (12E0, 12E5, 225D) | Pedido `06 B0`; resposta com `r[15]` 2 ou 8, nível `r[6]*100//8`, carga em `r[15]==2`. |
| 🟡 | **Arctis Pro Wireless** (1290) | `41 AA` (status: 2 desligado, 4 ligado) e `40 AA` (nível 0..4 → *25), com fallback para report ID 0. |
| 🟡 | **Aerox 3/5/9 Wireless, Prime Wireless/Mini e edições** (1838, 1878, 1852, 185C, 1860, 1858, 1874, 1840, 1848; cabos 183A, 187A, 1854, 185E, 1862, 185A, 1876, 1842, 184A) | Pedido `00 D2` (receptor) ou `00 92` (cabo); `v = r[1] & 0x7F`, inválido se 0 ou >100, nível `(v-1)*5` até 21 e `v` acima disso (≈ nos níveis baixos); carga no bit 0x80. Aerox 3/5/9 tem marcador de 100% (`0x7F`). Gen 2 (1890/1892): `[echo, status 0..2, nível]`. |
| 🟡 | **Rival 3 Wireless** (1830), **Rival 3 Wireless Gen 2** (1872) e **Rival 650 Wireless** (1726/172B) | Pedido `00 AA 01`; resposta com `r[m]==0xAA`, nível em `r[m+1]` (≤100), carga em `r[m+3]!=0` (Gen 2 não tem flag de carga) e layout alternativo `[nível, ?, carga]`. |
| 🟡 | **Apex Pro TKL Wireless** (1630/1632) | Escuta passiva na coleção `FFC1`: report `12 VV` (nível em 5 passos + bit 0x80 de carga). |

## Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox (etapa 2.19)

**Todos os modelos desta seção são somente leitura** — o programa só envia as consultas de leitura de nível/carga documentadas para cada família; nenhum perfil, luz, firmware ou pareamento é alterado. **Nenhum foi testado em aparelho real por nós:** os fatos de protocolo vêm de projetos abertos e fontes públicas (HaloBattery / Wireless-Device-Battery-Monitor, G-Helper, BatteryTray, OpenMouse e BatteryHub). A **seção 10** do relatório mostra as tentativas de cada leitor.

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **Glorious** — Model O/O-/D/D- Wireless, Model O 2 Wireless, Model D 2 PRO (e 4K/8KHz), Model O PRO Wireless, Series One PRO Wireless, Series 2 PRO, Model O 2 PRO 4K/8KHz (258A) | Feature report 0 (65 bytes), pedido `00 00 00 02 02 00 83` + zeros; resposta `00 A1 … 83 …`, nível no byte 8 (`0..100`) e carga no byte 7 (`!= 0`). Só coleções de fabricante; o cabo conhecido do modelo marca carregando e o último nível é mantido por até 5 min sem resposta. |
| 🟡 | **ASUS — mouses** (ROG Gladius III/III Wireless/Eva 2, Chakram/Chakram X, Harpe Ace Aim Lab/Mini/Extreme, Harpe II Ace/Extreme, Keris Wireless/Wireless Aimpoint/Eva/II Ace/II Origin/KJP, Pugio II, Spatha X, Strix Impact II/III Wireless, Strix Carry, TUF Gaming M4/Mini Miku, TX, ASUS MD200 e ProArt MD301) | Pedido `00 12 07` (eco `12 07`; nível em `offset+4`, escala 1 ou 25 nos modelos antigos; carga em `offset+9 != 0`; exceções de interface por modelo e Strix Carry com nível em `offset+6`). Receptores **OMNI** (`1ACE`) e **SpeedNova** (`1AD0`) consultam os pareados (`01 A0`) e o mouse pela interface `FF01`; resposta `FF AA` é repetida uma vez como despertar. |
| 🟡 | **ASUS — teclados** (ROG Azoth, Azoth Extreme/SE/X, Strix Scope II 96/RX, Strix Scope RX TKL, Falchion/Falchion RX Low Profile, Strix Morph 96, Azoth 96 HE) | Teclados diretos: `00 12 01` (nível no byte 5; Falchion no 10; carga em `offset+8 == 1`). Receptores OMNI/SpeedNova: `02 12 01` e byte de bateria próprio do modelo (6 ou 11). |
| 🟡 | **ASUS — headsets** (ROG Pelta, ROG Delta II/Phantom Blade Zero, TUF Gaming H3 Wireless, ROG Strix Go 2.4) | Pelta/Delta II na coleção `FF00`: `CC 12 07` (nível), `CC 12 08` (carga) e `CC 12 09` (nível alternativo do Delta II). TUF H3 e Strix Go 2.4 por feature report `0xFF`, tensão em mV convertida para % (TUF H3 em passos de 25%, com ≈). |
| 🟡 | **MSI** — VERSA 300 ELITE WIRELESS (`9E22`), Clutch GM31 Lightweight Wireless (`0D3B`/`0D3C`), Clutch GM41 Lightweight Wireless (`0D4B`/`0D4C`), VERSA PRO WIRELESS (`1FC6`) e STRIKE PRO WIRELESS (`1620`) | Consulta `00 00 0F 20`: resposta `0F 20`, nível no byte 14 (`& 0x7F`, até 100) e carga no bit `0x80`. GM41: escuta passiva `A0 .. 07` com conversão para %. VERSA/STRIKE PRO: `00 00 0D B0 … 05` (nível no byte 9; estado no byte 10: 1 carga, 2 bateria), com cache de 5 min sem resposta. |
| 🟡 | **ZOWIE** — EC-CW (`8005` cabo/`8006` receptor), DW (`800A`) e U2 (`8008`) | EC-CW: `00 A5 03`, tensão em mV nos bytes 0–1 (0 = fora do receptor), nível no byte 3 ou pela curva 4200–3500 mV → 100–0%, carga pelo cabo. DW/U2: `08 B4 15` em `FF03`, resposta `09 .. C8` em `FF04`, tensão `((b1<<8)|b2)*10` mV, nível pela curva e carga inferida pela tendência de tensão (por PID). |
| 🟡 | **Keychron** — mouses M1/M2/M3/M4/M6/M7 8K, M3 Mini/M2 Mini 8K, M6, M5, M3/M3 mini/M2/M2 mini/M1/M6/M7 legados, Nape Pro, Link-KM, Ultra-Link 8K, Link 4K, G3 Air, LM7 Air; teclados K5 Max (`0A50`) e Q6 Ultra 8K (`1260`); receptores TurboLink 8K, Receiver, CANDYSIGN Link e receptores 8K Nordic | Família principal `B3 06` / resposta `B4 06` (nível no byte 20 `& 0x7F`, carga no bit `0x80`), com fallback de feature para output report. Link 4K (`D038`): `01`/`41` com checksum; Nordic 8K (`D05B`/`D078`): `01`/`41`; legado 1K (`D030`/`D031`): `51 06`; teclados: comandos crus `A4`/`A7 31` (diretos ou atrás dos slots `B2` do receptor). Teclados são deduplicados por PID. |
| 🟡 | **Finalmouse** — UltralightX (dongle `361D:0100`) e Starlight X (`361D:0300`/`0301`) | UltralightX: quadros `04 len 80|cmd count payload` nos comandos 36 (link), 38 (nível), 5 (tensão) e 37 (carga). Starlight X: `GET` `01 02 80|cmd 00` (57/96) e leitura da rajada de status no report de entrada `02` (comandos 38, 5, 37 e 36). Tensão convertida pela curva 3,0–4,38 V; sem resposta, mantém o último nível por até 5 min. |
| 🟡 | **Scyrox V12M** (`395A:0006`) | Mouse na coleção `FF00:0002`: pedido de perfil de 64 bytes `08 01 … 09`; resposta (com ou sem report ID 0), nível no byte 20 (até 100) após validação do quadro. Sem perfil ativo, mantém o último nível por até 30 min. Sem estado de carga. |

## GameSir (etapa 2.18)

**Todos os modelos desta seção são somente leitura** — o programa só pergunta o nível/estado de bateria (e, no BLE pareado, ativa a notificação e depois a desliga); nenhum perfil, luz, firmware ou pareamento é alterado. As coleções XInput/IG do controle nunca são abertas. **Nenhum foi testado em aparelho real por nós:** os protocolos vêm de projetos abertos e fontes públicas (Wireless-Device-Battery-Monitor/BatteryHub, open-battery, GamesirBatteryTray, NovaBatteryReader, cyclone2-linux). A **seção 9** do relatório mostra as tentativas de cada leitor.

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **Tarantula Pro, NovaPro/Super Nova e T4NPro** (SAPJoy, página `0xFFA0`) | PIDs `0x100E` (cabo), `0x103E` (receptor compartilhado) e `0x1050` (receptor). Pedido de 32 bytes `07 03 0A 01` + zeros; resposta `06 … 0A 01`, nível no byte 13 (`0..100`, `0xFF` = carregando sem %, acima de 100 limitado a 100) e MAC nos bytes 7–12. O mesmo MAC em cabo e receptor aparece uma vez só (o cabo tem prioridade); o nome vem da *product string*. |
| 🟡 | **Nova, Nova 2, Nova 2 Lite e Nova Lite 2** (`0xFF7A`) | PIDs `0x1098` (receptor), `0x100F` (cabo) e `0x1040` (receptor, não testado) aparecem como **GameSir Nova**. Pedido `01 01` (report ID 0); resposta com nível no byte 18 (`0..100` ou `0xFF` = carregando). Respostas `F4 00` e outros formatos são ignoradas. |
| 🟡 | **Nova Vision** (`0x1141`/`0x10BD`) e **T3XS** (`0x105A`/`0x10BE`) | Mesma consulta `01 01` da linha Nova, mas no byte 18 os bits 0–6 são o percentual e o bit 7 indica carregando. |
| 🟡 | **Cyclone 3** (`0x10ED`/`0x10EF`) e **N3S** (`0x10E8`/`0x10E9`) | Consulta BaseInfo `00 20 00 04 24`; resposta `20 00 23 …`, nível no byte 21 (≤100) e carga no byte 22 (`== 1`). |
| 🟡 | **Cyclone 2** (`0x100B`) | Coleção `FFF0:0040`, report `0x12`: pedido `0F 03`; nível no byte 36 e carga no byte 35 (`== 1`). O receptor ocioso `0x0575` é ignorado. |
| 🟡 | **G7 Pro** (`0x1022`, `0x6700`, `0x6701`) e **G7 Pro 8K** (`0x10C5`, `0x10C6`, `0x10B8`) | Mesma coleção `FFF0:0040`, pedido `0F F2`; nível no byte 36 e carga no bit 0 do byte 35. Uma resposta só de zeros é descartada. |
| 🟡 | **Cyclone Pro** (incluindo pelo dongle `0x1015`) e **G8+ pareado** (Bluetooth LE) | Serviço GATT `8650` / característica `865F`: ativa a notificação, envia `01 01` sem resposta e lê 19 bytes (ou 20 com prefixo `C9`); último byte `0..100` ou `0xFF` = carregando. Só aparelhos já pareados/conectados no Windows. **O G8+ sem pareamento BLE (modo Switch/DS4/Android) não é lido** — use cabo ou receptor USB. |
| 🟡 | **Controles GameSir em modo GIP/Xbox** (G7 Pro, G7 SE, Kaleid etc.) | Cobertos pelo caminho genérico WGI/XInput quando o Windows informa a bateria real; nenhum protocolo de configuração GameSir é usado. |
| 🟡 | **Qualquer GameSir** quando só informa “carregando” sem percentual | O último percentual conhecido é mantido por até 6 horas; se nunca houve leitura, aparece `--` (e não conta como bateria baixa). |

## Controles (etapa 2.6)

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **Controles com bateria vistos pelo Windows.Gaming.Input (WGI)** | Quando há **um** controle no WGI e **um** slot no XInput (sem ambiguidade), o programa usa o percentual **exato** de `RemainingCapacity/FullChargeCapacity` (mWh) e o estado "Charging" (anima). Relatórios com `1000/1000` (placeholder de vários controles Xbox) são descartados. |
| 🟡 | **Xbox e compatíveis, sem fio (XInput)** | Quando o WGI não dá porcentagem ou há mais de um controle (ambiguidade), usa os 4 níveis aproximados do XInput (5%, 25%, 60% e 100%, aparecem com ≈). O XInput não informa se está carregando, então não há animação. Controle **com fio** não tem bateria. |
| 🟡 | **8BitDo Ultimate 2 e Ultimate 3C+ em modo XInput** | Lidos pelo receptor (seções 8BitDo acima); o mesmo controle não aparece duplicado como "Controle 1" aproximado. O Ultimate 2C (310A), que não é consultado, fica com o nível aproximado do XInput. |
| 🟡 | DualSense (PS5), DualSense Edge e DualShock 4 (PS4) | **Novo na 2.9:** lidos pelo caminho HID próprio (USB e Bluetooth), veja a seção 2.9. |
| 🟡 | Switch Pro Controller e Joy-Con (L/R) | **Novo na 2.9:** lidos por Bluetooth pelo caminho HID próprio, veja a seção 2.9. |
| 🟡 | Controles GameSir (USB, receptor 2.4 GHz e BLE) | **Novo na 2.18:** lidos pelo leitor próprio descrito na seção **GameSir** acima. |
| ❌ | Protocolo GIP proprietário do Xbox Wireless Adapter | Não implementado. |

## Caminhos genéricos

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | **Qualquer dispositivo HID com o campo padrão de bateria** (etapa 2.6) | Lê o *Battery Level* padrão do HID (uso 0x06:0x20 ou 0x85:0x65) por **feature report ou input report**, só leitura. A carga vem dos usos padrão (0x44/0x45/0x46/0xD0). A escala usa mínimo/máximo lógicos do descritor (com exceção para Apple 0x05AC, 0–255). Um ícone por VID/PID; aparelhos que já têm leitor próprio não são consultados de novo. Recebe o nome do produto. O receptor MAONO PD200W (352F:040E) é ignorado porque o campo padrão dele é enganoso. |
| 🟡 | **Aparelhos BLE conectados com Battery Service (GATT)** | Veja "Bluetooth e QCY". |
| ⬜ | Aparelhos que só expõem a bateria por coleção vendor sem protocolo conhecido | Aguardando o relatório (seção 13). |
| ❌ | Samsung Galaxy Buds (Buds3 Pro) | Protocolo proprietário, fora do que o Windows informa. |

## Havit

| Status | Aparelho | Observação |
|---|---|---|
| ❌ | **Fuxi-H3** (headset) pelo dongle 2.4 GHz (040B:0897, chip Weltrend/XiiSound) | Nenhum software público conhece o pedido de bateria desse dongle, e o canal dele também serve para atualizar o firmware; por isso o programa não envia nada. O mesmo dongle aparece em headsets Redragon e Rexus. |
| 🟡 | Fuxi-H3 pelo **Bluetooth** | Se o Windows mostrar a bateria em *Configurações → Bluetooth e dispositivos*, o programa também mostra. Falta confirmar no aparelho. |
| ❌ | Fuxi-H3 Plus, Fuxi-H8SE, H2015 Pro, Supernova-2 (IDs 3206 e 373B) | O app da Havit lê a bateria por porta serial USB com troca de chaves criptografada. Não dá para reproduzir sem a chave do app. |
| ❓ | Mouses, teclados e outros headsets Havit | Aguardando o modelo e o relatório de compatibilidade. |

## Outras marcas

| Status | Aparelho | Observação |
|---|---|---|
| 🟡 | Razer (headsets e Barracuda da seção 2.9) | Modelos suportados na seção **Razer** acima; **implementado, não verificado**. Mouses e outros modelos continuam sem suporte. |
| 🟡 | SteelSeries (Arctis e mouses da seção 2.9) | Modelos suportados na seção **SteelSeries** acima; **implementado, não verificado**. Outros modelos continuam sem suporte. |
| 🟡 | Corsair (mouses e K57 da seção 2.9) | Modelos suportados na seção **Corsair** acima; **implementado, não verificado**. Headsets (Virtuoso, HS80...) continuam sem suporte. |
| 🟡 | Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox | **Novo na 2.19:** modelos e protocolos na seção **Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox** acima; **implementado, não verificado**. Modelos fora da lista continuam sem suporte. |
| ⬜ | Pulsar, VGN, Ajazz, Redragon, Aula, MCHOSE e outros mouses/teclados | Sem suporte ainda; aguardando relatório de compatibilidade. |

---

## Como confirmar um item

1. Abra o programa com o aparelho conectado e ligado.
2. Menu → **Verificar compatibilidade...** e mande o arquivo gerado.
3. O aparelho muda de 🟡 para ✅ quando a leitura aparece no widget e confere com o valor real da bateria.

O relatório tem 13 seções: 1) Logitech, 2) headset G325, 3) HyperX (interfaces e trocas), 4) 8BitDo (interfaces, relatórios vistos e respostas dos receptores), 5) mouses de receptor 2.4 GHz, 6) Bluetooth/BLE e QCY, 7) aparelhos adicionais — JBL, Sony, Nintendo, Razer, Corsair e SteelSeries (tentativas e respostas), 8) controles (WGI + XInput), 9) controles GameSir (USB, receptor 2.4 GHz e Bluetooth LE), 10) marcas adicionais — Glorious, ASUS/ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox, 11) bateria por campo HID padrão, 12) outros dispositivos USB de marcas conhecidas e 13) receptores de outras marcas.
