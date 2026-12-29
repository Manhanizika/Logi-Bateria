# Logi Bateria

![CI](https://github.com/Manhanizika/Logi-Bateria/actions/workflows/ci.yml/badge.svg)

Mostra a bateria dos seus periféricos sem fio **ao lado do relógio**, na barra de tarefas do Windows:

```
🎧 80%   🖱 90%   ^  [área de notificação]
```

Funciona no **Windows 10 e 11 (64 bits)**. Não precisa de conta nem de internet, e não envia nada para lugar nenhum: o programa só **lê** a bateria dos dispositivos.

## Baixar e instalar

1. Baixe o pacote mais recente em **[Releases](https://github.com/Manhanizika/Logi-Bateria/releases/latest)** (`LogiBateria-2.20.rar`).
2. Extraia o RAR. A pasta principal traz só `instalar.bat`, `desinstalar.bat` e a subpasta `arquivos\`.
3. Dê duplo clique em **`instalar.bat`** — abre um assistente gráfico com escolha da pasta de instalação, atalho no Menu Iniciar, iniciar com o Windows e abrir ao concluir. Ele instala o Python 3.13 e as bibliotecas necessárias (precisa de internet na instalação; usa `winget`/`pip`) e preserva suas preferências com backup automático.
   - Sem interface: `instalar.bat --console` (modo console em 7 passos).
   - Para remover: `desinstalar.bat` (pergunta se quer apagar também as configurações).
4. **Sem instalar:** o RAR também traz `arquivos\dist\LogiBateria.exe`, que roda direto (ou baixe o `.exe` na página de Releases).

> **Aviso do Windows na primeira vez:** como o programa não tem assinatura digital paga, o SmartScreen pode mostrar "O Windows protegeu o computador". Clique em **Mais informações → Executar assim mesmo**. Alguns antivírus também reclamam de programas feitos com PyInstaller (falso alarme comum).

O manual completo está em [`arquivos/LEIA-ME.md`](arquivos/LEIA-ME.md). Histórico de versões em [`arquivos/CHANGELOG.md`](arquivos/CHANGELOG.md) e compatibilidade em [`arquivos/LISTA-COMPATIBILIDADE.md`](arquivos/LISTA-COMPATIBILIDADE.md).

## O que ele faz

- **Widget na barra de tarefas** com o ícone do tipo de aparelho (headset, mouse, teclado, controle) e a porcentagem; o **clique esquerdo** abre o painel de status e o **clique direito** abre o menu completo. Também funciona no modo bandeja (`--tray`) e relê a bateria sozinho quando um aparelho é conectado.
- **Tempos estimados:** enquanto um aparelho carrega, o tooltip e o menu mostram quanto falta para 100% (ex.: `⚡ (carregando, ≈35 min restantes)`); usando bateria, mostram a autonomia estimada (ex.: `🔋 (≈4 h 30 min restantes)`), sempre com `≈` e só depois de histórico suficiente. O widget no modo completo mostra um sufixo curto (ex.: `≈35m` ou `≈4h30m`), que pode ser desligado em *Aparência → Mostrar tempo estimado no widget*. O modo compacto continua só com ícone e barra.
- **Vários aparelhos:** Logitech (HID++ e HID padrão, incluindo mouses, teclados e headsets), HyperX, 8BitDo (D-input e dongles), GameSir, Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse, Scyrox, Bluetooth/BLE (incluindo QCY), controles Xbox e compatíveis (WGI/XInput), mouses Attack Shark, Darmoshark, Havit e genéricos.
- **JBL Quantum, Sony (DualSense/DualShock 4), Nintendo (Pro Controller/Joy-Con), Razer, Corsair e SteelSeries:** leitura própria, somente leitura — **implementado, não verificado em hardware real**; podem precisar de ajuste. Envie o relatório de **Verificar compatibilidade...** se algum modelo não aparecer.
- **Controles GameSir (VID 3537):** leitura própria, somente leitura, por USB, receptor 2.4 GHz e Bluetooth LE pareado — **implementado, não verificado em hardware real**. Atende Tarantula Pro, NovaPro/Super Nova, T4NPro, Nova/Nova 2/Nova 2 Lite/Nova Lite 2, Nova Vision, T3XS, Cyclone 3, N3S, Cyclone 2, G7 Pro, G7 Pro 8K, Cyclone Pro e G8+ pareado. O G8+ sem pareamento BLE não é lido (use cabo ou receptor USB). Enquanto o controle só informa “carregando” sem percentual, o programa mantém o último valor conhecido; se nunca houve leitura, mostra `--`. Detalhes na seção GameSir de [`arquivos/LISTA-COMPATIBILIDADE.md`](arquivos/LISTA-COMPATIBILIDADE.md) e no relatório (seção 9).
- **Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox:** leitura própria, somente leitura, na fonte **Outras marcas** — **implementado, não verificado em hardware real**. Atende mouses Glorious, mouses/teclados/headsets ASUS, mouses e teclados MSI, ZOWIE EC-CW/DW/U2, mouses e teclados Keychron, Finalmouse UltralightX/Starlight X e Scyrox V12M. Detalhes na seção "Outras marcas" de [`arquivos/LISTA-COMPATIBILIDADE.md`](arquivos/LISTA-COMPATIBILIDADE.md) e no relatório (seção 10).
- **HyperX Cloud Alpha Wireless, Cloud Flight Wireless e Pulsefire Dart + Logitech G435 LIGHTSPEED:** leitura própria, somente leitura — **implementado, não verificado em hardware real**. O G435 usa o receptor Realtek `046D:0ACB` no modo bootloader no máximo uma vez a cada 15 minutos (porcentagem aproximada pela tensão, sem estado de carga; o Holtek `046D:0ADF` nunca é aberto). O Pulsefire Dart mantém o último nível por até 5 minutos sem resposta; o Cloud Flight Wireless estima a porcentagem pela tensão. Detalhes na seção 2.20 de [`arquivos/LISTA-COMPATIBILIDADE.md`](arquivos/LISTA-COMPATIBILIDADE.md). Também confirmados em aparelho real pelo usuário: Logitech **G533** e **Warvank X8 via Bluetooth**.
- **Janela Configurações...** com navegação lateral (*Aparência*, *Dispositivos*, *Avisos*, *Atalhos*, *Preferências*, *Sobre*), tema claro/escuro automático e pré-visualização ao vivo do widget: modo compacto, tempo estimado no widget, animar carga, tamanho, ordenação (ícone, menor bateria, nome ou ordem manual), intervalo, cores, estilo das notificações, silenciar avisos, limite de aviso, horário silencioso, **Testar aviso** e, em *Dispositivos*, todas as ações por aparelho (renomear, mostrar/ocultar, ícone, testar leitura, mover para cima/baixo e limite individual) e o assistente **Meu aparelho não aparece...**. Os botões de silêncio temporário e o limite individual também ficam em *Avisos*.
- **Avisos mais práticos:** no menu *Avisos* (e em *Configurações → Avisos*), **Silenciar por 1 hora**, **Silenciar por 8 horas** e **Silenciar até amanhã (08:00)**, além do horário silencioso opcional (padrão 22:00–07:00) que pode manter o aviso de bateria baixa. Em *Dispositivos → Meu aparelho não aparece...*, um assistente de 4 passos gera o relatório de compatibilidade para enviar na issue do projeto.
- **Primeira execução e novidades:** a primeira abertura mostra uma tela de boas-vindas com os três pontos principais (clique esquerdo = painel de status, clique direito = menu completo e nada é enviado pela internet) e a opção **Não mostrar novamente**. Depois de atualizar, uma janela **Novidades desta versão** aparece uma vez por versão, com botão para abrir o changelog. Tudo em português e offline.
- **Ajuda em qualquer lugar:** item **Ajuda / Manual...** no menu e botão **Ajuda / Manual... (F1)** nas Configurações abrem uma janela de ajuda com seções e botões para o `LEIA-ME.md` e o `CHANGELOG.md` locais (ou o link no GitHub se faltarem). **F1** também abre a ajuda no painel de status, assistente, boas-vindas, novidades e na própria ajuda.
- **Sobre e atualizações:** link clicável da release, botão **Copiar SHA-256** e resultado com horário (“Você está na versão mais recente — verificado manualmente agora às HH:MM”).
- **Assistente de compatibilidade:** botões **Copiar relatório** e **Abrir issue no GitHub** (issue aberta no navegador com versão e sistema preenchidos; nada é enviado automaticamente).
- **Atualizações sob demanda:** os itens **Verificar atualizações...** no menu e em *Sobre* consultam a última release do GitHub somente quando clicados (sem checagem em segundo plano) e mostram link, comparação de versão e SHA-256 dos arquivos; nada do usuário é enviado.
- **Painel de status:** o clique esquerdo no widget mostra um cartão por aparelho com ícone, porcentagem, tempo estimado, última leitura e botões rápidos (Testar leitura, Ocultar, Renomear...), além do acesso às Configurações. O marcador **≈** de percentual aproximado aparece no widget, tooltip, menu, painel e Configurações → Dispositivos, com legendas explicando **Sem resposta recente** (não significa desconectado) e **Oculto ≠ desconectado** (continua sendo lido, só não aparece no widget).
- **Atalhos globais opcionais:** `Ctrl+Alt+B` atualiza agora e `Ctrl+Alt+C` alterna o modo compacto (podem ser trocados ou desligados).
- **Exportar/Importar preferências** em JSON (a exportação mascara MACs e seriais).
- **Diagnóstico:** `--compat` gera `compatibilidade.txt` e `diagnostico.json`; `--json` imprime o diagnóstico estruturado; `--trace` mostra tempos e detalhes de leitura.
- **Privacidade:** tudo fica em `%APPDATA%\LogiBateria` (configurações e logs); MACs e seriais são mascarados em relatórios e logs; o programa nunca grava nos aparelhos (e nunca abre o XInput 8BitDo `0001:0005`).

Veja o manual em [`arquivos/LEIA-ME.md`](arquivos/LEIA-ME.md) para todos os aparelhos, o menu, problemas comuns e o modo de leitura.

## Estrutura do repositório

```
instalar.bat          assistente gráfico (ou --console)
desinstalar.bat       remove o programa, atalhos e opcionalmente as configurações
.github/workflows/    CI (sintaxe, testes e geração do executável)
arquivos/
  logi_*.py           código do programa (logi_core, logi_ui, logi_hidpp, ...)
  instalar.ps1        assistente WinForms e modo console
  instalar_core.ps1    lógica de instalação compartilhada
  atualizar.bat       rotina assistida de atualização
  compilar_exe.bat    gera dist\LogiBateria.exe (PyInstaller)
  executar_testes.bat roda a suíte de testes
  gerar_manifesto.bat gera SHA256SUMS.txt
  tests/              testes (unittest)
  LEIA-ME.md, CHANGELOG.md, LISTA-COMPATIBILIDADE.md
```

O `instalar.bat` da raiz procura o `instalar.ps1` em `arquivos\`; os scripts de build e teste rodam dentro de `arquivos\`.

## Desenvolvimento

Requisitos: Windows 10/11 64 bits e **Python 3.13** (o `hidapi` ainda não tem pacote pronto para 3.14/3.15). Dependências fixadas em `arquivos/requirements.txt` (hidapi, Pillow, pystray).

```powershell
cd arquivos
python -m pip install -r requirements.txt
python -X utf8 -m unittest discover -s tests -v      # 268 testes
python -X utf8 logi_bateria.py                       # roda a partir do código
```

Para gerar o executável, feche o Logi Bateria e rode `arquivos\compilar_exe.bat` (ou `python -m PyInstaller LogiBateria.spec`). Depois de alterar qualquer `logi_*.py`, rode `arquivos\gerar_manifesto.bat` para atualizar o `SHA256SUMS.txt` conferido pelo instalador.

Os `.ps1` do instalador precisam ficar em **UTF-8 com BOM** (o Windows PowerShell 5.1 lê os acentos assim).

## Versão

Atual: **2.20** — novos leitores somente leitura para **HyperX Cloud Alpha Wireless, HyperX Cloud Flight Wireless, HyperX Pulsefire Dart e Logitech G435 LIGHTSPEED**, implementados sem hardware de teste (protocolos públicos do HaloBattery, validados com simulação). O G435 respeita um piso de 15 minutos entre sessões completas e o Pulsefire Dart mantém o último nível por até 5 minutos sem resposta. Também registra as confirmações em aparelho real pelo usuário do **Logitech G533** e do **Warvank X8 via Bluetooth**. Detalhes em [`arquivos/CHANGELOG.md`](arquivos/CHANGELOG.md).

Sem garantia. Use por sua conta e risco.
