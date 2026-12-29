# Histórico de versões — Logi Bateria

## 2.20 — HyperX Cloud Alpha Wireless, Cloud Flight Wireless, Pulsefire Dart e Logitech G435 LIGHTSPEED

### Novos leitores HyperX (`logi_hyperx.py`, somente leitura)
- **Cloud Alpha Wireless** (`03F0:098D` e revisões `0951:1743`/`0x1765`): coleção `0xFF43:0x0202`. Envia quadros de 31 bytes `21 BB 03` (conexão), `21 BB 0C` (carga) e `21 BB 0B` (nível `0..100`). O link `21 BB 03 01` indica desconectado e encerra a leitura; respostas não solicitadas (`21 BB 25/26/23`) são ignoradas; carga fora de `0/1` é tratada como não carregando; carga sem nível mantém o aparelho online com `--`; nível acima de 100 é recusado. Aceita resposta com report ID deslocado. **Implementado sem hardware de teste** (fatos de HaloBattery, validado com simulação).
- **Cloud Flight Wireless** (`03F0:16C4`, `03F0:1723`, `03F0:0E90` e `0951:1749`): coleções `0xFF53` (preferida) e `0xFF90`, uso `0x0303`. Pedido de 20 bytes `21 FF 05` + zeros; resposta de 15 ou 20 bytes com tensão em big-endian nos bytes 3–4. A porcentagem é estimada pela curva de 327 pontos para 3649–3975 mV (abaixo de 3649 mV usa `round(mV × 0,00125)`; 3976–4107 mV = 100%); a partir de 4108 mV o protocolo indica carregando e o nível fica `None` (mostrado como `--`). **Implementado sem hardware de teste** (fatos de HaloBattery, validado com simulação).
- **Pulsefire Dart** (`0951:16E1`, somente wireless; o cabo `16E2` não é tratado): coleção `0xFF00:0x0001`, com preferência pela interface 2. Heartbeat de saída de 65 bytes `00 51` + zeros; resposta `51 00 00 03 <nível> <1=carga>` (aceita report ID 0 na frente), nível `0..100`. Outros heartbeats (ex.: `51 00 02 EC 05`) são ignorados. Retém o último nível por até 300 s por `(vid, pid, path)` quando o dongle não responde (`_HYPERX_DART_CACHE`); `invalidate_hyperx_cache()` limpa esse cache. Relatório de saída curto demais é ignorado. **Implementado sem hardware de teste** (fatos de HaloBattery, validado com simulação).
- `hyperx_diagnose()` e as seções 1 e 8 do relatório de compatibilidade agora formatam leitura sem percentual (`pct=None`) como `--`, inclusive quando há apenas o estado “carregando”.

### Logitech G435 LIGHTSPEED (`logi_hidpp.py`, somente leitura)
- Suporte ao receptor Realtek **`046D:0ACB`** na página **`0xFFC0`** (o Holtek `046D:0ADF` nunca é aberto). A sessão usa feature report `0x06` de 64 bytes: entra no modo bootloader (`06 01 03`), liga o modo remoto (`06 04 03 …`), pede a bateria (`… 06 00 01 00 31`), faz polling (até 1 s) da tensão em mV no primeiro marcador `06 80 00` (faixa 3000–4300 mV, `u16` little-endian), depois sempre envia `REMOTE_OFF` e `EXIT` (`06 08 03`, com 1 nova tentativa se o primeiro falhar) mesmo em caso de erro de leitura.
- A porcentagem é **aproximada** (curva Li-ion de 3300 mV = 0% a 4200 mV = 100%; 3840 mV = 56%) e não há estado de carga. O primeiro marcador inválido não é resgatado por um marcador posterior.
- **Piso de 900 s (15 min)** entre sessões completas, protegido por lock global e mantido mesmo em `invalidate_hidpp_cache()` (só esquecido por `invalidate_g435_cache()` ou troca/ausência do path do receptor). Falha ao abrir ou no primeiro `ENTER` não arma o piso; sessão aceita sem tensão arma o piso e omite o aparelho; dentro do piso, devolve o último nível conhecido sem abrir o HID. `scan()` integra `scan_g435(infos)` ao final. **Implementado sem hardware de teste** (fatos de HaloBattery, validado com simulação).

### Integração, documentação e testes
- `ui.invalidate_all_caches()` agora também chama `invalidate_hyperx_cache()`; `ui._probe_source()` para transporte `hyperx` invalida o cache HyperX antes de chamar `scan_hyperx()`. `HEADSET_MODELS` inclui `"g435"` (`device_kind` = headset).
- **Confirmações em aparelho real pelo usuário:** Logitech **G533** (headset) e **Warvank X8 via Bluetooth** (bateria exibida pelo Windows). Registrado em `LISTA-COMPATIBILIDADE.md`, `LEIA-ME.md` e `README.md`.
- **Testes:** novo `tests/test_v220_features.py` com 58 testes (parsers/frames HyperX e G435, leitores com HID simulado, piso de 900 s, cache do Dart, integração de `scan_hyperx`/`scan`/UI/relatórios, PIDs e guarda HID padrão). Suíte com **268 testes**. Atualizados `tests/test_v218_features.py` e `tests/test_v219_features.py` (versão 2.20), `logi_core.py`, `logi_compat.py`, `logi_ui.py`, `versao_info.txt` e `instalar_core.ps1`.

## 2.19 — Novas marcas: Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox

### Novo módulo `logi_brands.py` (somente leitura)
- Novo módulo para leitura independente de sete marcas, com parsers puros separados do acesso ao hardware e **somente leitura**: o programa só envia as consultas de bateria documentadas, sem alterar perfil, luz, firmware, pareamento ou configuração. **Implementado, não verificado em aparelho real:** os fatos de protocolo vêm de projetos abertos e fontes públicas (HaloBattery / Wireless-Device-Battery-Monitor, G-Helper, BatteryTray, OpenMouse, BatteryHub) e foram validados com testes simulados.
- **Glorious (VID 258A):** feature report 0 (65 bytes), pedido `00 00 00 02 02 00 83` + zeros; resposta `00 A1 … 83 …`, nível no byte 8 (`0..100`) e carga no byte 7 (`!= 0`). Só coleções de fabricante (`usage_page >= 0xFF00`). Atende Model O/O-/D/D- Wireless, Model O 2 Wireless, Model D 2 PRO (inclusive 4K/8KHz), Model O PRO Wireless, Series One PRO Wireless, Series 2 PRO e Model O 2 PRO 4K/8KHz; o cabo conhecido do modelo (`PID` com fio) marca carregando, e o último nível é mantido por até 5 min sem resposta.
- **ASUS ROG/TUF (VID 0B05):** mouses por `00 12 07` (eco `12 07`; nível em `offset+4`, escala 1 ou 25 nos modelos antigos; carga em `offset+9 != 0`; exceções de interface e Strix Carry com nível em `offset+6`); teclados diretos por `00 12 01` (nível no byte 5, Falchion no 10; carga em `offset+8 == 1`); receptores **OMNI** (`1ACE`) e **SpeedNova** (`1AD0`) com lista de pareados `01 A0`; **Harpe II Ace/Extreme** (`1AD0`/`1C69`); teclados Azoth, Azoth X, Strix Scope II 96, Falchion RX e Morph 96; headsets **ROG Pelta** e **ROG Delta II** (`CC 12 07/08/09` na coleção `FF00`), **TUF Gaming H3 Wireless** e **ROG Strix Go 2.4** por feature report `0xFF`. Nos pedidos OMNI há nova tentativa quando o aparelho responde `FF AA` (acordando).
- **MSI (VID 0DB0):** consulta `00 00 0F 20` (65 bytes), resposta `0F 20` com nível no byte 14 (`& 0x7F`, até 100) e carga no bit `0x80` — VERSA 300 ELITE WIRELESS (interface `FF0D`), Clutch GM31 Lightweight Wireless (`FF00:0001`); Clutch GM41 Lightweight Wireless (`FF10:0006`) por escuta passiva `A0 .. 07` com conversão para %; VERSA PRO WIRELESS e STRIKE PRO WIRELESS por `00 00 0D B0 … 05` (nível no byte 9, estado no byte 10: 1 carga / 2 bateria), com cache de 5 min quando o aparelho não responde.
- **ZOWIE (VID 04A5):** EC-CW (`0x8005` cabo, `0x8006` receptor) por pedido `00 A5 03` (65 bytes), resposta com tensão em mV nos bytes 0–1 (0 = mouse fora do receptor), nível no byte 3 quando válido ou pela curva de tensão (4200–3500 mV → 100–0%), carga pelo cabo; DW (`0x800A`) e U2 (`0x8008`) por `08 B4 15` na coleção `FF03` e resposta `09 .. C8` na `FF04`, tensão em `((b1<<8)|b2)*10` mV, nível pela curva e carga inferida pela tendência de tensão (por PID).
- **Keychron (VID 3434):** família principal `B3 06` / resposta `B4 06` (nível no byte 20 `& 0x7F`, carga no bit `0x80`), com fallback de feature para output report; mouses e receptores Ultra-Link 8K, M5, Nape Pro, Link-KM, M6/M6 8K, M1/M2/M3/M4/M7 8K, TurboLink 8K, Receiver e CANDYSIGN Link; **Link 4K** (`D038`) por `01`/`41` com checksum; linha **Nordic 8K** (`D05B`/`D078`, G3 Air, LM7 Air); legado 1K (`D030`/`D031`) por `51 06`; teclados K5 Max (`0A50`) e Q6 Ultra 8K (`1260`), diretamente ou atrás dos receptores com slots `B2`. Teclados são deduplicados por PID.
- **Finalmouse (VID 361D):** **UltralightX** (dongle `0100`) com quadros `04 len 80|cmd count payload` nas comandos 36 (link), 38 (status/nível), 5 (tensão em mV) e 37 (carga); **Starlight X** (`0300`/`0301`) com `GET` `01 02 80|cmd 00` (57/96) e leitura da rajada de status no report de entrada `02` (comandos 38, 5, 37 e 36). Tensão convertida pela curva `3,0–4,38 V`; se o link indica mouse desconectado, o valor antigo é mantido por até 5 min.
- **Scyrox V12M (VID 395A, PID 0006):** pedido de perfil de 64 bytes `08 01 … 09` na coleção `FF00:0002`; resposta de perfil (com ou sem report ID 0), nível no byte 20 (até 100) após validação dos campos do quadro; se não houver perfil ativo, o último nível é mantido por até 30 min. Sem estado de carga.

### Integração, interface e relatório
- **Nova fonte “Outras marcas”** na leitura paralela (depois de *GameSir* e antes de *Compx*), com cache próprio invalidado a cada atualização/hotplug. Os aparelhos têm transporte (`glorious`, `asus`, `msi`, `zowie`, `keychron`, `finalmouse`, `scyrox`), âncora mascarada, protocolo registrado e ícone de mouse/teclado/headset.
- O leitor HID padrão deixa de abrir os aparelhos atendidos por estas marcas (`logi_brands.owns_hid`), evitando consultas duplicadas.
- **Relatório de compatibilidade:** nova **seção 10) Marcas adicionais** (Glorious, ASUS/ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox). As seções seguintes passaram a ser 11) HID padrão, 12) outros USB conhecidos e 13) receptores de outras marcas — o relatório agora tem **13 seções**. A fonte também entrou no `--once`, no Monitor, na ajuda e no `diagnostico.json`.
- **Testes:** novo `tests/test_v219_features.py` com 32 testes (parsers de cada marca, limites e quadros inválidos, tabelas de PIDs, cache/retenção, integração nas fontes, relatório, `owns_hid`, cache e versão). Suíte com **210 testes**. Atualizados `tests/test_v218_features.py`, `tests/test_v28_features.py`, `instalar_core.ps1`, `executar_testes.bat` e a CI para incluir `logi_brands.py`.

## 2.18 — Controles GameSir (USB, receptor 2.4 GHz e Bluetooth LE)

### Novo leitor GameSir (somente leitura)
- Novo módulo `logi_gamesir.py` para controles **GameSir (VID 3537)**, com os parsers puros separados do acesso ao hardware. **Implementado, não verificado em aparelho real**: os protocolos vêm de projetos abertos e fontes públicas (Wireless-Device-Battery-Monitor/BatteryHub, open-battery, GamesirBatteryTray, NovaBatteryReader, cyclone2-linux) e foram validados com testes simulados.
- **SAPJoy (página `0xFFA0`):** Tarantula Pro, NovaPro/Super Nova e T4NPro — PIDs `0x100E` (cabo), `0x103E` (receptor compartilhado) e `0x1050` (receptor). Pedido de 32 bytes `07 03 0A 01` + zeros; resposta `06 … 0A 01`, com bateria no byte 13 (`0..100`, `0xFF` = carregando sem percentual; acima de 100 o app limita a 100) e MAC nos bytes 7–12. Vínculos com o mesmo MAC são deduplicados e o cabo (`0x100E`) tem prioridade sobre o receptor; o nome vem da *product string*.
- **Família FF7A — linha Nova (`0xFF7A`):** Nova/Nova 2/Nova 2 Lite/Nova Lite 2 (`0x1098` receptor, `0x100F` cabo e `0x1040` receptor) aparecem como **GameSir Nova**; Nova Vision (`0x1141`/`0x10BD`) e T3XS (`0x105A`/`0x10BE`) usam o bit 7 do byte 18 como carga e os bits 0–6 como percentual. Pedido `01 01` no report ID 0 (até 64 bytes); respostas `F4 00` e outros formatos são ignoradas.
- **Cyclone 3 e N3S (`0xFF7A`):** `0x10ED`/`0x10EF` (**GameSir Cyclone 3**) e `0x10E8`/`0x10E9` (**GameSir N3S**) — pedido `00 20 00 04 24`; resposta `20 00 23 …`, percentual no byte 21 e carga no byte 22 (`== 1`).
- **Cyclone 2, G7 Pro e G7 Pro 8K (`0xFFF0`, uso `0x0040`):** **Cyclone 2** (`0x100B`; o receptor ocioso `0x0575` é ignorado), **G7 Pro** (`0x1022`, `0x6700`, `0x6701`) e **G7 Pro 8K** (`0x10C5`, `0x10C6`, `0x10B8`). Pedido `0F 03` (Cyclone 2) ou `0F F2` (G7); resposta do report `0x12` com percentual no byte 36 e carga no byte 35 (`== 1` no Cyclone 2; bit 0 no G7). No G7, uma resposta só de zeros é descartada.
- **Bluetooth LE (serviço `8650` / característica `865F`):** **Cyclone Pro** (incluindo o dongle `0x1015`, que indica o caminho BLE) e **G8+ pareado**. Ativa a notificação, envia `01 01` sem resposta e lê a notificação de 19 bytes (ou 20 com prefixo `C9`): último byte `0..100` ou `0xFF` = carregando sem percentual. O acesso usa o GATT do Windows por `ctypes` (`BluetoothApis.dll`/`SetupApi`), só em aparelhos já pareados/conectados; depois a notificação é desligada. O **G8+ sem pareamento BLE** (modo Switch/DS4/Android) não é lido — use o cabo ou o receptor USB.
- **Controles GameSir em modo GIP/Xbox:** continuam cobertos pelo caminho genérico WGI/XInput quando o Windows informa a bateria real; nenhum protocolo de configuração GameSir é usado.

### Bateria, interface e integração
- **Percentual mantido durante a carga:** quando o controle só informa “carregando” sem percentual (`0xFF`, ou no caso BLE), o último percentual conhecido é mantido por até 6 horas por chave estável do aparelho. Se nunca houve leitura, a interface mostra **`--`** em vez de um valor inventado; ordenação por bateria, ícone da bandeja, avisos e `--once` foram ajustados para lidar com percentual ausente (o aparelho não é tratado como “bateria baixa”).
- **Nova fonte “GameSir”** na leitura paralela (depois de *Extras* e antes de *Compx*), com cache BLE próprio invalidado a cada atualização/hotplug e prazo interno (~8 s) para caber no orçamento das fontes. O fallback HID padrão deixa de abrir os PIDs GameSir e as coleções XInput/IG nunca são abertas. Nomes e protocolos ficam registrados com transporte `gamesir`, âncora mascarada (MAC/serial nunca aparecem inteiros) e ícone de controle.
- **Relatório de compatibilidade:** nova **seção 9) Controles GameSir**, com as tentativas de cada leitor e avisos de modelos ainda não mapeados. As seções seguintes passaram a ser 10) HID padrão, 11) outros USB conhecidos e 12) receptores de outras marcas (o relatório agora tem 12 seções). A fonte também entrou no `--once`, no assistente e no `diagnostico.json`.
- **Testes:** novo `tests/test_v218_features.py` com os parsers (limites, `0xFF`, bit 7, frames inválidos, prefixo `C9`), tabelas de PIDs, filtro de XInput, retenção de percentual, cache/prazo do BLE, estruturas Win32 do GATT, deduplicação SAPJoy, integração nas fontes e relatório, e guardas de `pct=None` na interface. Suíte com **178 testes**.

## 2.17 — Ajuda e comunicação: boas-vindas, novidades, manual e relatórios

### Boas-vindas e novidades
- **Tela de boas-vindas na primeira execução** (janela Tk própria): explica os três pontos principais — **clique esquerdo** no widget abre o painel de status, **clique direito** abre o menu completo e **nada é enviado pela internet** (o programa só lê a bateria; não há conta, telemetria nem checagem automática). Tem a opção **Não mostrar novamente** (marcada por padrão; desmarcada, a tela volta na próxima abertura), além dos botões **Abrir manual** e **Ajuda (F1)**.
- **Novidades desta versão:** ao abrir depois de atualizar, uma janela mostra as notas da versão atual (`CHANGELOG.md` local, com resumo embutido de reserva convertido de Markdown para texto), botões **Abrir changelog**, **Abrir manual**, **Ajuda (F1)** e **Fechar**. A última versão vista fica em `seen_version` nas preferências, então a janela aparece uma vez por versão.
- Novos campos persistidos em `Config`: `welcome_seen` (padrão `False`; preferências antigas sem a chave contam como já vistas) e `seen_version` (validado por `parse_version`), com `mark_welcome_shown()`, `mark_version_seen()`, `welcome_pending()`, `version_news_pending()` e `startup_notice()`. `logi_bateria.py` chama `maybe_show_startup_notice()` uma vez ao abrir.

### Ajuda / Manual e F1
- Novo item **Ajuda / Manual...** no menu (depois de Verificar atualizações...) e botão **Ajuda / Manual... (F1)** no rodapé das Configurações.
- Janela de ajuda offline com seções em português (como usar, tempos estimados e ≈, Sem resposta recente, Oculto ≠ desconectado, privacidade e atalhos) e botões **Abrir LEIA-ME.md** e **Abrir changelog**. O manual e o changelog locais abrem pelo `os.startfile` quando existem (o instalador já copia `LEIA-ME.md` para a pasta `app`), com fallback para o link no GitHub se o arquivo faltar.
- Atalho **F1** abre a ajuda nas janelas do programa: painel de status, Configurações, assistente de compatibilidade, boas-vindas, novidades e a própria ajuda; `Esc` fecha.

### Página Sobre e verificação de atualizações
- Link clicável **Abrir página da release no GitHub** (aponta para a release verificada ou para a página `latest`).
- Botão **Copiar SHA-256** ao lado de **Verificar atualizações...** (habilitado quando a release informa o hash; copia `LogiBateria.exe SHA-256: ...` e, se houver, `LogiBateria.rar SHA-256: ...`).
- Mensagem de resultado mais clara e com horário: **“Você está na versão mais recente (X) — verificado manualmente agora às HH:MM.”**, **“Atualização disponível: versão Y ...”** e, em falha, **“Não foi possível verificar atualizações agora (tentativa manual às HH:MM).”**. Continua tudo sob clique manual.

### Assistente de compatibilidade
- Novos botões **Copiar relatório** (lê o `compatibilidade.txt` salvo ou gera o relatório na hora, em segundo plano, e copia para a área de transferência) e **Abrir issue no GitHub** (abre `issues/new` com título e corpo pré-preenchidos com a versão do Logi Bateria e o sistema operacional, e instruções para anexar o relatório). Nada é enviado automaticamente: o navegador só abre e o usuário revisa e envia.
- Atalho **F1** abre a ajuda também no assistente.

### Linguagem visual consistente
- O marcador **≈** de percentual aproximado (controles XInput e aparelhos equivalentes) agora aparece também no **painel de status** (porcentagem do cartão) e na página **Dispositivos** das Configurações, além do rótulo do menu e do tooltip, onde já era usado.
- Legendas explicativas (`APPROX_HINT`, `STALE_HINT`, `HIDDEN_HINT`) no rodapé do painel e no card **Como ler esta página** em Configurações → Dispositivos: **“≈ = percentual aproximado (4 níveis do XInput)”**, **“Sem resposta recente = ... não significa desconectado”** e **“Oculto ≠ desconectado: o aparelho continua sendo lido e só não aparece no widget”**.
- Na página Dispositivos, cada aparelho indica **Percentual aproximado (≈)**, **Oculto do widget ≠ desconectado** e **Sem resposta recente (não significa desconectado)** quando for o caso.
- Privacidade mantida: somente leitura, sem telemetria, sem checagem automática; `open_url` e as consultas externas só rodam por clique manual.

### Testes e versão
- Testes novos em `tests/test_v217_features.py` (23 testes): primeira execução, `welcome_seen`/`seen_version`, preferências antigas, aviso de novidades uma vez por versão, sanitização, `maybe_show_startup_notice`, textos de boas-vindas, notas do CHANGELOG e Markdown, seções de ajuda, manual/changelog locais, `open_help`/`open_url`/clipboard, item de ajuda no menu, link da release, `update_sha256_text`, mensagem com horário HH:MM, cópia de SHA-256 no Sobre, botões do assistente, `assistant_report_text`, `build_issue_url`, `device_settings_info`, marcador ≈ no painel/Configurações/tooltip e legendas.
- Teste de ordem do menu em `tests/test_v29_features.py` atualizado com **Ajuda / Manual...**: 157 testes no total.
- Versão 2.17 (`APP_VERSION`, `instalar_core.ps1`, `versao_info.txt` 2.17.0.0), `SHA256SUMS.txt` regenerado e `dist\LogiBateria.exe` recompilado.

## 2.16 — Ações nas Configurações, painel de status e atualização sob demanda

### Configurações com todas as ações
- Nova seção **Dispositivos** (entre Aparência e Avisos) na janela de Configurações. No card **Assistente de compatibilidade** fica o botão **Meu aparelho não aparece...**.
- No card **Aparelhos**, cada aparelho conhecido reúne as ações que antes só existiam no menu do widget: **Renomear...** (com **Voltar ao nome original**), **Mostrar no widget** / **Ocultar do widget**, **Testar leitura**, **Ícone** (Automático, Fone, Mouse, Teclado, Controle ou Outro), **Mover para cima** / **Mover para baixo** (ativa a ordem manual) e o **limite de aviso individual** por aparelho, com **Usar limite geral**.
- Em **Avisos**, os botões **Silenciar por 1 hora**, **Silenciar por 8 horas** e **Silenciar até amanhã (08:00)** passam a ficar também dentro das Configurações, junto do card **Por aparelho** com o limite individual (ajuste passo a passo e "Usar limite geral") e os avisos de bateria baixa/carregada.
- Em **Preferências**, novo atalho **Atualizar agora** para forçar uma leitura.

### Painel de status ao clicar no widget
- O **clique esquerdo** no widget agora abre um painel de status (janela Tk própria) em vez do menu nativo comprido. Cada aparelho visível aparece em um cartão com ícone, porcentagem, estado (carregando com tempo estimado ou autonomia estimada), última leitura e fonte.
- Cada cartão traz os botões rápidos **Testar leitura**, **Ocultar** e **Renomear...**; o rodapé tem **Configurações...** e **Fechar** (também fecha com `Esc`, e `F5` solicita nova leitura). O painel se atualiza a cada segundo enquanto aberto.
- O **clique direito** continua abrindo o menu completo (nativo) com todas as opções.

### Verificação de atualizações sob demanda
- Novo item **Verificar atualizações...** no menu superior (depois de **Verificar compatibilidade...**) e botão equivalente na página **Sobre** das Configurações.
- A consulta à API pública de releases do GitHub só acontece quando o usuário clica: não há verificação automática nem em segundo plano. Timeout de 8 segundos e comparação numérica de versão (`parse_version`/`is_newer_version`).
- O resultado mostra se há versão mais nova, o link da release, até 700 caracteres das notas e o **SHA-256** dos arquivos `.exe` e `.rar` (lidos do campo `digest` dos assets da API ou, como alternativa, do texto da release). Em caso de falha, explica o erro e aponta a página de releases. Nenhum dado do usuário é enviado; a requisição é um GET anônimo (`User-Agent: LogiBateria/<versão>`).

### Testes e versão
- Testes novos em `tests/test_v216_features.py` (comparação de versões, extração de SHA-256 dos assets e do corpo da release, mensagem com link/SHA-256, `fetch_latest_release` com mock de sucesso e erro, checagem só ao clicar, ações por aparelho via Config, seção Dispositivos, entradas do painel de status e roteamento clique esquerdo/direito do widget): 134 testes no total; teste do menu em `tests/test_v29_features.py` atualizado.
- Versão 2.16 (`APP_VERSION`, `instalar_core.ps1`, `versao_info.txt` 2.16.0.0), `SHA256SUMS.txt` regenerado e `dist\LogiBateria.exe` recompilado.

## 2.15 — Autonomia estimada, silêncio prático e ajustes de aparência

### Autonomia estimada
- Enquanto um aparelho está **usando bateria**, o tooltip e o menu passam a mostrar a autonomia estimada (ex.: `🔋 (≈4 h 30 min restantes)`), sempre com `≈`. O cálculo reaproveita a regressão linear da estimativa de carga com janela mais larga (90 minutos), mínimo de 20 minutos de histórico e queda de pelo menos 2 pontos percentuais; arredonda para 15 minutos e tem teto de 72 horas. Só aparece depois de histórico suficiente e com leitura atual; é zerado ao colocar para carregar, quando o percentual sobe ou há lacuna grande entre leituras.
- O widget no modo completo mostra a autonomia de forma curta (ex.: `≈4h30m`) ao lado da porcentagem, controlável por **Mostrar tempo estimado no widget**.

### Avisos mais práticos
- Menu **Avisos**: **Silenciar por 1 hora**, **Silenciar por 8 horas** e **Silenciar até amanhã (08:00)**, com indicação do horário em que os avisos voltam e opção **Reativar avisos agora**. O silêncio temporário vale para todos os avisos, sem esconder o widget.
- **Horário silencioso** opcional configurável em **Configurações → Avisos** (padrão 22:00–07:00, inclusive atravessando a meia-noite), com a opção **Avisar bateria baixa mesmo assim** (mantém o aviso crítico de bateria baixa durante o período).
- O botão **Testar aviso** e o menu respeitam o silêncio temporário e o horário silencioso.

### Aparência e ordem manual
- Em **Aparência** (menu e Configurações): **Mostrar tempo estimado no widget** (o tooltip e o menu continuam mostrando o tempo) e **Animar carga** (desliga a animação e deixa o desenho parado).
- Nova ordenação **Ordem manual** em **Ordenar dispositivos**, com **Mover para cima** e **Mover para baixo** no submenu de cada aparelho em **Dispositivos**; mover um aparelho ativa a ordem manual. As ordenações por ícone, menor bateria e nome continuam.

### Assistente "Meu aparelho não aparece"
- Novo item **Dispositivos → Meu aparelho não aparece...**: assistente em 4 passos (aparelho ligado/acordado, receptor ou cabo USB, Bluetooth no Windows e gerar relatório) que termina executando o relatório de compatibilidade, abre o arquivo e explica como enviá-lo na issue do projeto.

### Testes e versão
- Testes novos em `tests/test_v215_features.py` (autonomia e arredondamento, silêncio temporário, horário silencioso, ordem manual, toggles de widget/aparência, menu e assistente): 123 testes no total.
- Versão 2.15 (`APP_VERSION`, `instalar_core.ps1`, `versao_info.txt` 2.15.0.0), `SHA256SUMS.txt` regenerado e `dist\LogiBateria.exe` recompilado.

## 2.14 — Tempo estimado para carregar

### Estimativa
- O programa agora estima quanto falta para a bateria chegar a 100% quando um aparelho está carregando: usa a velocidade recente de subida do percentual (regressão linear simples dos últimos 30 minutos) e arredonda para 5 minutos. Leituras em saltos (aparelhos com ≈) e a desaceleração natural perto de 100% deixam o valor aproximado, sempre exibido com `≈`.
- A estimativa aparece no **tooltip** e no **menu** como `⚡ (carregando, ≈35 min restantes)` — ou `⚡ (carregando, calculando...)` enquanto ainda não há dados suficientes — e, de forma discreta, no **widget** como `≈35m` ao lado da animação de carga, apenas no modo completo; o modo compacto continua só com ícone e barra.
- Só é exibida enquanto o aparelho está carregando e a leitura está atual (dentro do limite de leitura velha). O histórico é zerado ao parar de carregar, quando o percentual cai ou chega a 100%, quando a leitura envelhece, em saltos grandes de tempo entre leituras e ao esquecer o aparelho; fica apenas em memória e recomeça ao reabrir o programa.

### Testes e versão
- Testes novos em `tests/test_v214_features.py` cobrindo o estimador (subida linear, saltos aproximados, leituras repetidas, estagnação, resets, ausência de percentual/100%) e a exibição no menu, no tooltip e no widget (modo completo e compacto).
- Versão 2.14 (`APP_VERSION`, `instalar_core.ps1`, `versao_info.txt` 2.14.0.0), `SHA256SUMS.txt` regenerado e `dist\LogiBateria.exe` recompilado.

## 2.13 — Correção do fechamento inesperado (corrida no hidapi)

### Causa e correção
- Corrigido o fechamento súbito do programa (`0xc0000374`, `STATUS_HEAP_CORRUPTION`) causado por chamadas simultâneas ao `hidapi 0.16.0` no Windows. O `hid_init()`, chamado a cada `hid.enumerate()` e na abertura de aparelhos, libera/regrava o erro global (`last_global_error_str`) sem lock; com as fontes rodando em paralelo e a verificação de hotplug, duas threads podiam liberar o mesmo ponteiro e corromper o heap nativo.
- Novo módulo `logi_hid.py`: todas as enumerações, aberturas (`open`/`open_path`) e consultas de erro global passam por um lock único; leituras/escritas de cada aparelho continuam em paralelo. Os oito módulos que falavam com o `hidapi` passaram a usar o wrapper.
- `logi_hidstd.py`: corrigida a assinatura de `HidP_GetValueCaps`/`HidP_GetButtonCaps` (contagem em `USHORT`, não `ULONG`), conforme a API do Windows.

### Testes e versão
- Testes novos em `tests/test_v213_features.py` verificando a serialização de enumeração/abertura, o encaminhamento do `device`, o uso do wrapper por todos os módulos e as assinaturas HIDP.
- Versão 2.13 (`APP_VERSION`, `instalar_core.ps1`, `versao_info.txt` 2.13.0.0), `SHA256SUMS.txt` regenerado e `dist\LogiBateria.exe` recompilado.

## 2.12 — Instalador: desinstalação, atualização e início automático

### Instalador e desinstalador
- O instalador registra a pasta escolhida em `HKCU\Software\LogiBateria` (`InstallDir` e `Version`). O `desinstalar.bat` usa essa pasta para apagar o programa mesmo quando a instalação foi feita fora do caminho padrão, remove a chave de registro e só apaga a pasta se ela ficar vazia.
- O `atualizar.bat` lê a pasta registrada: mostra a versão realmente instalada e já sugere o destino certo ao chamar o instalador (`--destino`).
- Desmarcar **Iniciar com o Windows** (ou usar `--sem-autostart`) agora **remove** a chave `LogiBateria` da inicialização automática em vez de deixá-la ligada; o resumo final informa "início com o Windows desativado". Se a chave existente for de outro caminho, o assistente avisa que marcar substitui e desmarcar desliga.
- A tela de boas-vindas do assistente confere a versão instalada na pasta escolhida (`--destino`), não só no caminho padrão.
- `autostart_enabled()` no app compara os caminhos normalizados (sem diferenciar maiúsculas/minúsculas nem barras), evitando mostrar "desligado" para uma inicialização ativa.

### Testes e versão
- Testes novos em `tests/test_v212_features.py` cobrindo a comparação normalizada do início automático.
- Versão 2.12 (`APP_VERSION`, `instalar_core.ps1`, `versao_info.txt` 2.12.0.0), `SHA256SUMS.txt` regenerado e `dist\LogiBateria.exe` recompilado.

## 2.11 — Correção do início automático com o Windows

### Início automático
- **Corrigido o "Iniciar com o Windows" no menu do widget:** `_autostart_command()` em `logi_ui.py` gravava o caminho de `logi_ui.py` (módulo interno, que não abre o programa) em `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`; agora grava `logi_bateria.py`, o ponto de entrada real. O menu também passa a mostrar corretamente o estado ligado/desligado.
- **Quem já tinha o valor errado:** o instalador (`instalar_core.ps1`) reconhece a chave antiga apontando para `logi_ui.py` como inicialização do Logi Bateria e, ao atualizar com a opção marcada, regrava o caminho certo. Pelo menu do app, basta desligar e ligar **Iniciar com o Windows** depois de atualizar.
- Testes novos em `tests/test_v211_features.py` cobrindo o comando gerado (Python e `.exe`) e a gravação/leitura no registro do Windows.
- Versão 2.11 (`APP_VERSION`, `instalar_core.ps1`, `versao_info.txt` 2.11.0.0), `SHA256SUMS.txt` regenerado e `dist\LogiBateria.exe` recompilado.

## 2.10 — Configurações redesenhadas e instalador com assistente

### Configurações (janela nova)
- Janela **Configurações...** redesenhada em `logi_ui.py`: navegação lateral em cinco páginas (*Aparência*, *Avisos*, *Atalhos*, *Preferências*, *Sobre*), tema claro/escuro conforme o Windows (`AppsUseLightTheme`), ícones do Segoe MDL2 Assets, cartões com bordas sutis e layout DPI-aware.
- **Aparência** com pré-visualização ao vivo do widget (modo compacto, tamanho, cores, ordenação, intervalo) sobre uma faixa que imita a barra de tarefas (escura ou clara conforme o tema do Windows) e controles próprios (interruptores, seletor segmentado, passo a passo para intervalo e limite, seletor de cores).
- **Avisos** com estilo das notificações, silenciar tudo, limite geral e por aparelho e **Testar aviso**; **Atalhos** com captura da combinação pelo teclado (`Esc` cancela); **Preferências** com exportar/importar preferências na própria janela e abrir a pasta de dados; **Sobre** com a descrição do programa e o botão *Gerar relatório* de compatibilidade.
- Rodapé com estado **Salvo ✓**; `Esc` fecha a janela e a roda do mouse rola a página (barra de rolagem fina própria).
- `SettingsWindow.close()` limpa imagens e referências antes de fechar, evitando erros do Pillow ao destruir a janela.

### Instalador com assistente gráfico
- `instalar.ps1` (novo) abre um **assistente WinForms** (760×560) em cinco telas — boas-vindas, opções, progresso, conclusão e erro — com tema claro/escuro, ícone do programa, barra de título escura no Windows 11 e botões *Voltar*, *Continuar*, *Instalar*, *Concluir*.
- Tela de opções: pasta de instalação (**Escolher...**), atalho no Menu Iniciar, iniciar com o Windows (respeita uma chave `Run` existente de outro caminho) e abrir ao concluir; informa se já existe instalação na pasta escolhida e qual versão será atualizada; se o Logi Bateria estiver aberto, oferece **Fechar agora** antes de instalar; valida pasta relativa, raiz de unidade e pasta que contém o próprio instalador.
- A instalação roda em processo separado (`-Worker -JobFile`) com progresso em JSON: barra de progresso, percentual, etapa atual e registro ao vivo; a janela não pode ser fechada no meio; a tela final mostra destino, atalhos, cópia das preferências, registro e próximo passo; erros mostram a mensagem e o caminho do registro.
- `instalar_core.ps1` (novo) concentra a lógica usada pelo assistente e pelo console: conferência SHA-256 (`SHA256SUMS.txt`), Python 3.13 e bibliotecas (`winget`/`pip`), preservação e backup das preferências (3 backups), cópia conferida por hash, atalho no Menu Iniciar, remoção do atalho antigo da pasta Inicializar e chave `Run` (HKCU).
- `instalar.bat` virou lançador: dois cliques abrem o assistente sem deixar janela preta; `instalar.bat --console` mantém o modo console em 7 passos (usado pelo `atualizar.bat`, com `--no-pause`). Opções para os dois modos: `--yes`, `--destino <pasta>`, `--no-launch`, `--sem-atalho`, `--sem-autostart`, `--sem-deps`, `--no-pause`.
- Registro da instalação em `%LOCALAPPDATA%\LogiBateria\instalacao.log` (fora da pasta de instalação); erros também são anotados nele.
- Opções de teste do assistente: `--auto` (percorre as telas e fecha sozinho) e `--snap-dir <pasta>` (capturas de tela), além de `LOGI_INSTALLER_THEME=light|dark`.

### Versão e documentação
- Versão 2.10 (`APP_VERSION`, `instalar_core.ps1`, `versao_info.txt` 2.10.0.0), `SHA256SUMS.txt` regenerado e `dist\LogiBateria.exe` recompilado.
- **Pacote e projeto organizados:** no RAR de distribuição e na pasta do projeto a pasta principal traz apenas `instalar.bat`, `desinstalar.bat` e a subpasta `arquivos\` (instalador, módulos, `dist\LogiBateria.exe`, `atualizar.bat`, documentação e arquivos de build/testes; no projeto, `.github\` fica oculta na raiz e os RARs gerados ficam em `arquivos\pacotes\`). O `instalar.bat` da pasta principal procura o `instalar.ps1` na própria pasta e depois em `arquivos\`; o `atualizar.bat`, quando está em `arquivos\`, usa o `instalar.bat` da pasta acima.
- **Clique no quadradinho das opções:** o clique no ícone da caixa de seleção do assistente (`Criar atalho no Menu Iniciar`, `Iniciar com o Windows` e `Abrir o Logi Bateria ao concluir`) usava a variável do botão fora de escopo e gerava erro; agora usa `.GetNewClosure()` e alterna marcar/desmarcar também pelo quadradinho.

## 2.9 — Mais aparelhos, robustez, configurações e instalador

### Mais aparelhos (implementado, não verificado em hardware)
- Novo módulo `logi_extra.py`, somente leitura, integrado às fontes (`SOURCES`), ao `--once`, ao `--json`/`--compat` (seção 7 do relatório e fonte "Extras" do diagnóstico) e ao `Testar leitura`:
  - **JBL Quantum**: HIDV1 (350, 360, 600, 610, 800 e 810; o 810 aparece como carregando quando há receptor 206A e um só receptor 810 físico — a coleção 206A nunca é aberta), HIDV3 (520/520X, 650/650X, 850, 950/950X) e 910 por escuta passiva.
  - **Sony**: DualSense, DualSense Edge e DualShock 4 por USB e Bluetooth (níveis de 10 em 10%, com carga; no Bluetooth só escuta; no USB envia o GET_FEATURE de ativação do driver do Linux).
  - **Nintendo**: Pro Controller e Joy-Con (L/R) por Bluetooth (8 níveis, com carga; subcomando de informação de dispositivo quando necessário).
  - **Razer**: MediaTek (BlackShark V2 HyperSpeed, Kraken V4/V4 Pro, Kraken Kitty V3 Pro, Barracuda X Chroma), linha PA (BlackShark V2 Pro 2023/Xbox), Barracuda Pro e BlackShark V2 Pro 2020.
  - **Corsair**: Dark Core RGB Pro/SE, M75 Wireless, Scimitar Elite Wireless SE, M65 RGB Ultra Wireless, Harpoon RGB Wireless, Ironclaw RGB Wireless, K57 RGB Wireless e Katar Pro Wireless (protocolo Bragi/Slipstream).
  - **SteelSeries**: Arctis Nova 7/7X/7P/Gen 2/edições, Nova 5/5X, Nova 3P/3X, Arctis 7+, GameBuds, Nova Pro Wireless, Arctis Pro Wireless, Aerox 3/5/9, Prime Wireless/Mini, Rival 3/650 Wireless e Apex Pro TKL Wireless.
- `logi_extra.owns_hid` impede o leitor HID padrão de consultar de novo esses aparelhos; nomes novos reconhecidos pelo `device_kind` (headset, mouse, teclado, controle).
- **Sem hardware de teste:** protocolos validados com testes simulados e fixtures; podem precisar de ajuste.

### Desempenho e robustez
- **Host PowerShell persistente** (`_PsHost`): um único processo atende PnP, GATT e WGI, com marcadores de início/fim e timeout por pedido; em falha o processo é encerrado, cai no modo avulso (`-EncodedCommand`) e fica 60 s sem tentar abrir outro host. `LOGI_NO_PS_HOST=1` desliga o host.
- **Rotação do log**: `logi_bateria_erro.log` gira ao passar de 512 KB, mantendo 2 backups (`.1` e `.2`); MACs e seriais continuam mascarados em cada linha.
- **Fontes travadas**: uma fonte que estourar o orçamento não é relançada enquanto a thread anterior estiver viva (registrado em `--trace`); o registro é limpo quando ela termina.
- Testes novos em `tests/test_v29_features.py` (parsers dos novos protocolos, rotação de log, fonte travada, host PowerShell com mocks, preferências, atalhos, notificações e menus): 66 testes no total.

### Interface e configurações
- **Configurações...** no topo do menu: janela Tk com **pré-visualização ao vivo** do widget (modo compacto, tamanho, cores, ordenação, intervalo), abas de avisos/notificações, atalhos, exportar/importar e abrir a pasta de dados.
- Menu reorganizado: *Configurações...*, *Dispositivos*, *Avisos*, *Aparência*, *Preferências* (*Exportar preferências...*, *Importar preferências...*, *Atalhos de teclado*, *Abrir pasta de dados*) e, no fim, *Atualizar agora*, *Iniciar com o Windows*, *Verificar compatibilidade...* e *Sair*.
- **Estilo das notificações** (*Avisos → Estilo das notificações*): **Normal** (8 s), **Discreta** (o ícone some em 3 s) ou **Só visual** (sem notificação).
- **Atalhos globais opcionais** (`RegisterHotKey` do Win32, em thread própria): `Ctrl+Alt+B` atualiza agora e `Ctrl+Alt+C` alterna o modo compacto; podem ser desligados ou trocados no menu ou na janela de configurações. Combinações já usadas por outro programa são ignoradas.
- **Exportar/Importar preferências** em JSON: a exportação mascara MACs/seriais (`redact_text`) e a importação valida todos os campos com `Config._merge` (notificação, atalhos, limiares, intervalo, ícones...).

### Instalador e distribuição
- `instalar.bat` mais guiado (7 passos): confere os arquivos com `SHA256SUMS.txt` quando presente, preserva/migra preferências antigas (`%APPDATA%\LogiBateria`, `%LOCALAPPDATA%\LogiBateria\app` ou pasta do instalador) com backup automático (mantém os 3 últimos), copia os módulos (incluindo `logi_extra.py`), confere o SHA-256 de cada cópia instalada, recria atalhos e devolve código de erro em falhas.
- `atualizar.bat`: rotina de atualização manual assistida — atualiza a instalação Python chamando `instalar.bat` ou substitui um `LogiBateria.exe` após conferir o `.sha256`, guardando o executável antigo como `.bak` e fazendo backup das preferências.
- `gerar_manifesto.bat`: gera `SHA256SUMS.txt` com os módulos Python.
- `executar_testes.bat` e CI (`.github/workflows/ci.yml`) incluem `logi_extra.py`; `versao_info.txt` atualizado para 2.9.0.0; documentação de instalação, atualização e build no `LEIA-ME.md`.

## 2.8 — Desempenho, diagnóstico e experiência

### Leitura mais rápida
- Fontes de bateria consultadas **em paralelo** (`run_parallel_sources`), com orçamento total de 9 s; ordem de prioridade preservada (Logitech, HyperX, 8BitDo, Compx, Darmoshark, Centurion, Bluetooth/BLE, Controles, HID padrão).
- Timeout de ping HID++ por slot reduzido de 0,8 s para 0,18 s (com uma segunda tentativa lenta só quando nada respondeu), leitura com espera dinâmica e cache de slots ocupados/nomes por 120 s (invalidado em hotplug/suspensão).
- Bloqueio do PowerShell (`_powershell*`) agora registra tempo em `--trace`; timeouts de Bluetooth/BLE/WGI ajustados (PnP 12 s, GATT 12 s, WGI 8 s).
- Resultado medido nesta máquina (Logitech G305 + G325): primeira atualização ~4,6 s (antes ~10,5 s em sequência), seguintes ~1,5 s.

### Eventos e agendamento
- Vigia de hotplug USB/BLE (assinatura dos HID a cada 3 s, só com resumo hash do path) e detecção de retomada da suspensão (salto no relógio): limpa caches e força atualização imediata, tanto no widget quanto na bandeja.
- Intervalo configurável em *Aparência → Atualizar a cada* (15, 30, 60, 120 ou 300 s; padrão 60 s), validado em `Config` (10–600 s).
- Intervalo adaptativo: 15 s enquanto algum aparelho com leitura recente está carregando.
- Caches de Bluetooth/BLE e WGI invalidáveis por `invalidate_caches()`.

### Identidade física
- `register_identity`/`device_identity` guardam (transporte, âncora/receptor, slot) com MAC/serial **já mascarados**; usado por Logitech (slot/direto), Centurion, Bluetooth/BLE e componentes QCY (esquerdo/direito/estojo), controles WGI/XInput, HyperX, 8BitDo (D-input e dongles), Compx e HID padrão.
- Correlação WGI ↔ XInput só quando as duas listas têm o mesmo tamanho (emparelhamento por slot); caso contrário usa XInput aproximado sem inventar associação. Vários controles WGI de mesmo nome recebem sufixo `#2`, etc.

### Diagnóstico
- `--compat` grava `compatibilidade.txt` e `diagnostico.json`; `--json` imprime o diagnóstico estruturado (aparelhos, %, fonte, transporte, âncora/slot mascarados, protocolo, tempos por fonte).
- `--trace` executa o modo de leitura detalhado (use `--gui` para abrir a interface junto) e mostra tempos e bytes crus de HID++, 8BitDo, Compx e PowerShell.
- `log_error` e os relatórios passam por `redact_text` (MACs e `DEV_...` mascarados).
- **Dispositivos → (aparelho) → Testar leitura**: consulta só a fonte daquele aparelho, mostrando resultado, fonte e tempo.

### Interface
- Tooltip nativo do widget com cada aparelho, hora da última leitura e fonte (além do texto da bandeja).
- Ordenação configurável (*Aparência → Ordenar dispositivos*: ícone, menor bateria primeiro ou nome), aplicada ao widget e ao menu.
- Tema claro/escuro automático mantido (segue `SystemUsesLightTheme` da barra de tarefas).
- Componentes de fones QCY exibidos como `Nome (esquerdo)`, `(direito)` e `(estojo)`, cada um com sua identidade.

## 2.7 — Base sustentável

- Código dividido em módulos mantendo `logi_bateria.py` como entrada e build onefile: `logi_core.py`, `logi_hidpp.py`, `logi_ble.py`, `logi_hyperx.py`, `logi_8bitdo.py`, `logi_mice.py`, `logi_hidstd.py`, `logi_compat.py`, `logi_ui.py`.
- Testes em `tests/` com `unittest` (regressão lógica, fixtures de protocolo com quadros dourados, descritor HID e transporte simulado), `executar_testes.bat` e CI GitHub Actions (`windows-latest`, `.github/workflows/ci.yml`).
- `--version` e versão embutida no executável (`versao_info.txt` via `--version-file` do PyInstaller); SHA-256 do executável gerado em `dist\LogiBateria.exe.sha256`.
- `requirements.txt` com versões fixas (hidapi 0.16.0, Pillow 13.0.0, pystray 0.19.5; PyInstaller 6.22.3 para compilar).
- `instalar.bat` atualizado para os módulos, instalação via `requirements.txt`, remoção do atalho antigo da pasta Inicializar e preservação do início automático; `desinstalar.bat` também remove esse atalho antigo.
- `CHANGELOG.md` e `LEIA-ME.md` atualizados.

## 2.6 — HyperX, 8BitDo, Bluetooth/BLE, QCY, controles e HID padrão

- Suporte somente leitura a headsets/mouses HyperX, controles 8BitDo (D-input passivo e dongles Ultimate 2 / 3C+), Battery Service BLE (0x180F/0x2A19), fones QCY (componentes esquerdo/direito/estojo), controles via Windows.Gaming.Input (WGI) e campo HID padrão de bateria.
- Relatório de compatibilidade com 10 seções e bytes crus das tentativas.
- Lista de compatibilidade e LEIA-ME revisados.
