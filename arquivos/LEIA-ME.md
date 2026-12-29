# Logi Bateria

Mostra a bateria dos seus periféricos sem fio **ao lado do relógio**, na barra de tarefas do Windows:

```
🎧 80%   🖱 90%   ^  [área de notificação]
```

Funciona no **Windows 10 e 11 (64 bits)**. Não precisa de conta nem de internet, e não envia nada para lugar nenhum: o programa só **lê** a bateria dos dispositivos.

---

## Como usar

1. Dê um duplo clique em `LogiBateria.exe`.
2. Em alguns segundos o widget aparece ao lado da área de notificação. Na primeira execução, uma tela de boas-vindas explica os três pontos principais (clique esquerdo, clique direito e que nada é enviado pela internet) e pode ser desligada em **Não mostrar novamente**.
3. **Clique esquerdo no widget** abre o **painel de status** (um cartão por aparelho, com ações rápidas e acesso às Configurações); **clique direito** abre o menu completo. **F1** abre a ajuda nas janelas do programa.

> **Aviso do Windows na primeira vez:** como o programa não tem assinatura digital paga, o SmartScreen pode mostrar "O Windows protegeu o computador". Clique em **Mais informações → Executar assim mesmo**. Alguns antivírus também reclamam de programas feitos com PyInstaller (falso alarme comum). O código-fonte está disponível para quem quiser conferir.

### Novidades da versão 2.20

- **Novos leitores (somente leitura, implementados sem hardware de teste):** **HyperX Cloud Alpha Wireless**, **HyperX Cloud Flight Wireless**, **HyperX Pulsefire Dart** (`0951:16e1`) e **Logitech G435 LIGHTSPEED** (receptor Realtek `046d:0acb`). Protocolos públicos de HaloBattery, validados só com testes simulados. Veja os detalhes em Compatibilidade.
- **Logitech G435 LIGHTSPEED:** usa o modo bootloader do receptor no máximo uma vez a cada **15 minutos** (piso mantido mesmo ao atualizar a lista), sempre sai do modo remoto e do bootloader (com nova tentativa no `EXIT`) e mostra a porcentagem **aproximada** pela tensão da bateria, sem estado de carga. O receptor Holtek `046d:0adf` nunca é aberto.
- **HyperX Pulsefire Dart:** mantém o último nível por até **5 minutos** quando o dongle não responde; o cabo `0951:16e2` não é tratado. **Cloud Flight Wireless:** calcula a porcentagem pela tensão (a partir de 4108 mV indica carregando e mostra `--`). **Cloud Alpha Wireless:** só aceita nível entre 0 e 100% e ignora respostas não solicitadas.
- **Confirmações em aparelho real pelo usuário:** o headset **Logitech G533** e o mouse **Warvank X8 via Bluetooth** (bateria exibida pelo Windows) foram confirmados funcionando.
- O relatório de compatibilidade continua com **13 seções** e agora aceita leituras sem percentual (`--`, por exemplo carregando sem nível).

### Novidades da versão 2.19

- **Novas marcas (somente leitura, sem hardware de teste):** leitura própria para **Glorious**, **ASUS ROG/TUF**, **MSI**, **ZOWIE**, **Keychron**, **Finalmouse** (UltralightX e Starlight X) e **Scyrox V12M** (mouses, teclados e headsets ASUS). Veja a seção **Outras marcas** em Compatibilidade.
- **Nova fonte “Outras marcas”** no Monitor e no `--once`, com cache próprio e identidade mascarada. O leitor HID padrão não consulta de novo os aparelhos atendidos por essas marcas.
- **Relatório com 13 seções:** a nova **seção 10** é a das marcas adicionais; HID padrão passou a ser a 11, outros USB conhecidos a 12 e receptores de outras marcas a 13.
- Nenhum perfil, luz, firmware ou pareamento é alterado: o programa só envia as consultas de leitura documentadas.

### Novidades da versão 2.18

- **Controles GameSir (VID 3537):** nova leitura própria, **somente leitura**, por USB, receptor 2.4 GHz e Bluetooth LE pareado — **implementado sem hardware de teste** (protocolos públicos e testes simulados). Modelos: **Tarantula Pro, NovaPro/Super Nova e T4NPro** (SAPJoy), **Nova, Nova 2, Nova 2 Lite e Nova Lite 2**, **Nova Vision**, **T3XS**, **Cyclone 3**, **N3S**, **Cyclone 2**, **G7 Pro**, **G7 Pro 8K**, **Cyclone Pro** e **G8+ pareado**. Veja a seção **Controles GameSir** em Compatibilidade.
- **Carga sem percentual:** quando o controle só informa “carregando” sem nível (`0xFF`), o último percentual conhecido é mantido por até 6 horas; se nunca houve leitura, aparece **`--`** (e não é tratado como bateria baixa em ordenação, ícone da bandeja nem avisos).
- **Relatório com 12 seções:** a nova **seção 9** é a dos controles GameSir; HID padrão passou a ser a 10, outros USB conhecidos a 11 e receptores de outras marcas a 12.
- **G8+ sem pareamento BLE não é lido** (modo Switch/DS4/Android): use o cabo ou o receptor USB. Nenhum perfil, luz, firmware ou pareamento é alterado; o programa só lê a bateria.

### Novidades da versão 2.17

- **Boas-vindas e novidades:** na primeira execução abre uma tela explicando que o **clique esquerdo** mostra o painel de status, o **clique direito** abre o menu completo e **nada é enviado pela internet**, com a opção **Não mostrar novamente** (se desmarcar, ela volta na próxima abertura). Depois de atualizar, uma janela **Novidades desta versão** mostra o que mudou uma vez por versão, com botões **Abrir changelog**, **Abrir manual** e **Ajuda (F1)**.
- **Ajuda / Manual... em todo lugar:** novo item **Ajuda / Manual...** no menu e botão **Ajuda / Manual... (F1)** nas Configurações. Abre uma janela de ajuda offline com as seções principais e botões para abrir o `LEIA-ME.md` e o `CHANGELOG.md` locais (com fallback para o GitHub). **F1** abre a ajuda nas janelas do programa (painel, Configurações, assistente, boas-vindas, novidades e ajuda).
- **Sobre mais completo:** link clicável para a página da release no GitHub, botão **Copiar SHA-256** ao lado de **Verificar atualizações...** e mensagem com horário da verificação manual: “Você está na versão mais recente (X) — verificado manualmente agora às HH:MM.”. Em falha: “Não foi possível verificar atualizações agora (tentativa manual às HH:MM).”.
- **Assistente de compatibilidade:** novos botões **Copiar relatório** (copia o `compatibilidade.txt` salvo ou gera na hora) e **Abrir issue no GitHub** (abre a página de nova issue com versão e sistema já preenchidos; nada é enviado automaticamente — você revisa e envia).
- **Linguagem visual consistente:** o **≈** de percentual aproximado agora também aparece no painel de status e na página **Dispositivos** (além do menu e tooltip), com legendas explicando **≈**, **Sem resposta recente** (o aparelho não respondeu nos últimos 5 min; não significa desconectado) e **Oculto ≠ desconectado** (continua sendo lido, só não aparece no widget).

### Novidades da versão 2.16

- **Todas as ações por aparelho nas Configurações:** nova página **Dispositivos** (entre Aparência e Avisos). Por aparelho: **Renomear...** (com opção de voltar ao nome original), **Mostrar no widget** / **Ocultar do widget**, **Testar leitura**, **Ícone** (Automático, Fone, Mouse, Teclado, Controle ou Outro), **Mover para cima** / **Mover para baixo** (ativa a ordem manual) e **limite de aviso individual** (com **Usar limite geral**). O assistente **Meu aparelho não aparece...** também está lá. Em **Avisos** ficam os botões **Silenciar por 1 hora**, **Silenciar por 8 horas** e **Silenciar até amanhã (08:00)**, além do limite individual no card **Por aparelho**; em **Preferências**, o atalho **Atualizar agora**.
- **Painel de status no clique esquerdo:** clicar com o **botão esquerdo** no widget abre um painel com um cartão por aparelho visível (ícone, porcentagem, carregando com tempo estimado ou autonomia estimada, última leitura e fonte). Cada cartão tem **Testar leitura**, **Ocultar** e **Renomear...**; o rodapé tem **Configurações...** e **Fechar** (`Esc` fecha e `F5` relê). O painel se atualiza enquanto está aberto. O **botão direito** continua abrindo o menu completo.
- **Verificar atualizações sob demanda:** novo item **Verificar atualizações...** no menu (depois de Verificar compatibilidade...) e botão em **Sobre**. Só consulta o GitHub quando clicado, compara a versão com a atual e mostra o link da release, as novidades e o **SHA-256** dos arquivos `.exe` e `.rar`. Não há checagem automática nem em segundo plano, e nada do usuário é enviado.

### Novidades da versão 2.15

- **Autonomia estimada:** quando um aparelho está usando bateria, o tooltip e o menu estimam quanto tempo falta até 0% (ex.: `🔋 (≈4 h 30 min restantes)`), sempre com `≈`. O cálculo usa a velocidade recente de queda (janela de 90 minutos, pelo menos 20 minutos de histórico e 2 pontos percentuais de queda), arredonda para 15 minutos e só aparece depois de dados suficientes e com leitura atual. O widget no modo completo mostra a forma curta (ex.: `≈4h30m`) ao lado da porcentagem.
- **Avisos mais práticos:** no menu **Avisos** há **Silenciar por 1 hora**, **Silenciar por 8 horas** e **Silenciar até amanhã (08:00)**, com opção de reativar antes; o silêncio não esconde o widget. Em **Configurações → Avisos** (ou pelo submenu do menu) dá para ligar um **horário silencioso** opcional (padrão 22:00–07:00, inclusive atravessando a meia-noite) e escolher se o aviso crítico de bateria baixa continua aparecendo.
- **Aparência e acessibilidade:** em **Aparência** (menu e Configurações) dá para ligar/desligar **Mostrar tempo estimado no widget** (sem mexer no tooltip/menu) e **Animar carga**. A ordenação ganhou **Ordem manual**, com **Mover para cima** e **Mover para baixo** no submenu de cada aparelho em **Dispositivos**; mover um aparelho ativa a ordem manual.
- **Meu aparelho não aparece?** Novo assistente em **Dispositivos → Meu aparelho não aparece...** (4 passos: aparelho ligado/acordado, receptor ou cabo USB, Bluetooth no Windows e gerar relatório). No final ele gera o relatório de compatibilidade, abre o arquivo e explica como enviá-lo.

### Novidades da versão 2.14

- **Tempo estimado para carregar:** quando um aparelho está carregando, o programa estima quanto falta até 100% pela velocidade recente de subida da bateria (últimos 30 minutos, arredondado para 5 minutos). O tempo aparece no tooltip e no menu como `⚡ (carregando, ≈35 min restantes)` — ou `calculando...` enquanto ainda não há dados suficientes — e, de forma discreta, no widget como `≈35m` ao lado da animação de carga. No modo compacto, o widget continua só com ícone e barra.
- **Sempre aproximado:** o valor é zerado quando o aparelho para de carregar, a leitura fica velha, o percentual cai ou chega a 100%, ou há uma lacuna grande entre leituras. Leituras em saltos (aparelhos com ≈) e a desaceleração natural perto de 100% deixam a estimativa menos precisa; o histórico fica só em memória.

### Novidades da versão 2.13

- **Fechamento inesperado corrigido:** o programa podia fechar sozinho (com erro nativo de heap, `0xc0000374`) quando várias fontes consultavam o `hidapi` ao mesmo tempo. O `hid_init()` do `hidapi 0.16.0` libera/regrava o erro global sem lock; um novo wrapper (`logi_hid.py`) serializa enumerações e aberturas HID, mantendo as leituras de cada aparelho em paralelo. O leitor HID padrão também teve duas assinaturas de ctypes ajustadas para a API do Windows.

### Novidades da versão 2.12

- **Desinstalar e atualizar em pasta personalizada:** o instalador agora guarda a pasta escolhida em `HKCU\Software\LogiBateria`; o `desinstalar.bat` remove o programa de onde ele foi instalado e o `atualizar.bat` mostra a versão instalada e usa o destino certo.
- **Iniciar com o Windows:** desmarcar a opção no assistente (ou usar `--sem-autostart`) agora desliga de verdade a inicialização automática, removendo a chave do registro. O app também confere o caminho sem diferenciar maiúsculas/minúsculas.
- **Assistente:** a tela de boas-vindas verifica a versão instalada na pasta escolhida (`--destino`), não apenas no caminho padrão.

### Novidades da versão 2.11

- **Início com o Windows corrigido:** a opção **Iniciar com o Windows** do menu gravava o caminho errado (`logi_ui.py`, um módulo interno que não abre o programa) e por isso o Logi Bateria não abria ao ligar o PC. Agora ela aponta para `logi_bateria.py`, o ponto de entrada correto, e mostra o estado ligado/desligado certo. Quem já estava na 2.10 deve atualizar e desligar e ligar a opção uma vez no menu (ou reinstalar com a opção marcada) para regravar o caminho.

### Novidades da versão 2.10

- **Configurações redesenhadas:** a janela *Configurações...* agora tem navegação lateral em cinco páginas (*Aparência*, *Avisos*, *Atalhos*, *Preferências* e *Sobre*), acompanha o tema claro/escuro do Windows e usa cartões, interruptores, seletor segmentado, ajuste passo a passo e paleta de cores próprios. A pré-visualização do widget fica ao vivo sobre uma faixa que imita a barra de tarefas; há **Testar aviso**, captura de atalho pelo teclado e importar/exportar preferências sem sair da janela.
- **Instalador com assistente gráfico:** dois cliques em `instalar.bat` abrem um assistente (boas-vindas → opções → progresso → conclusão), com escolha da pasta de instalação, atalho no Menu Iniciar, início com o Windows e abrir ao concluir. Ele avisa se o Logi Bateria estiver aberto e oferece fechá-lo, mostra o progresso e o registro ao vivo e termina com um resumo. O modo console continua disponível com `instalar.bat --console` (e é o usado pelo `atualizar.bat`).
- **Registro da instalação:** `%LOCALAPPDATA%\LogiBateria\instalacao.log`, fora da pasta do programa.
- **Pacote e projeto organizados:** ao extrair o RAR (ou abrir a pasta do projeto), a pasta principal mostra apenas `instalar.bat`, `desinstalar.bat` e a subpasta `arquivos\` (instalador, módulos, executável, `atualizar.bat` e documentação). O `instalar.bat` da pasta principal encontra o instalador sozinho.

### Novidades da versão 2.9

- **Mais aparelhos:** JBL Quantum, Sony DualSense/DualShock 4, Nintendo Switch Pro/Joy-Con, Razer, Corsair e SteelSeries ganharam leitura própria, somente leitura. **Implementado, não verificado em hardware real** (veja a seção 2.9 em Compatibilidade).
- **Configurações...:** nova janela no topo do menu, com **pré-visualização ao vivo** do widget, onde dá para mudar aparência, ordenação, intervalo, notificações e atalhos, além de exportar/importar as preferências e abrir a pasta de dados.
- **Notificações mais discretas:** em *Avisos → Estilo das notificações* escolha **Normal**, **Discreta** (o aviso some em poucos segundos) ou **Só visual** (nenhuma notificação do Windows).
- **Atalhos globais opcionais:** `Ctrl+Alt+B` atualiza agora e `Ctrl+Alt+C` alterna o modo compacto; podem ser desligados ou trocados em *Preferências → Atalhos de teclado* ou na janela de configurações.
- **Preferências em arquivo:** *Preferências → Exportar/Importar preferências...* grava um JSON com MACs e seriais mascarados e valida tudo ao importar.
- **Menu reorganizado:** *Configurações...*, *Dispositivos*, *Avisos*, *Aparência*, *Preferências* e, no fim, as ações do dia a dia.
- **Mais robusto:** um único processo PowerShell persistente atende PnP, GATT e WGI (com fallback automático se ele falhar), o log de erros gira ao passar de 512 KB (2 backups) e uma fonte travada não é relançada enquanto a tentativa anterior não terminar.
- **Instalador e atualização:** `instalar.bat` confere o SHA-256 dos arquivos (`SHA256SUMS.txt`), preserva e faz backup das preferências antigas e confere a cópia instalada; `atualizar.bat` conduz a atualização (Python ou `.exe`) com verificação de integridade; `gerar_manifesto.bat` gera o manifesto.

---

## O que tem no menu

| Item | Para que serve |
|---|---|
| **Configurações...** | Abre a janela de configurações com navegação lateral (**Aparência**, **Dispositivos**, **Avisos**, **Atalhos**, **Preferências** e **Sobre**), tema claro/escuro automático e **pré-visualização ao vivo** do widget. Em *Aparência*: modo compacto, tamanho, ordenação, intervalo de atualização e cores. Em *Dispositivos*: todas as ações por aparelho (renomear, mostrar/ocultar, ícone, testar leitura, mover para cima/baixo e limite individual), o assistente **Meu aparelho não aparece...** e a legenda de **≈**, **Sem resposta recente** e **Oculto ≠ desconectado**. Em *Avisos*: estilo das notificações, silenciar, **Silenciar por 1 hora / 8 horas / até amanhã (08:00)**, limite de aviso (geral e por aparelho) e **Testar aviso**. Em *Atalhos*: ligar/desligar e capturar novas combinações. Em *Preferências*: exportar/importar preferências, abrir a pasta de dados e **Atualizar agora**. Em *Sobre*: **Gerar relatório**, **Verificar atualizações...**, link clicável da release e **Copiar SHA-256**. O rodapé tem **Ajuda / Manual... (F1)**. |
| **Dispositivos** | **Meu aparelho não aparece...** (assistente de 4 passos que termina gerando o relatório de compatibilidade). Para cada dispositivo: *Mostrar no widget* (ocultar/exibir), *Testar leitura* (consulta só a fonte daquele aparelho e mostra o resultado e o tempo), *Renomear...* (ex.: "G325 LIGHTSPEED" → "Fone"), *Ícone* (fone, mouse, teclado, controle ou bateria genérica) e, quando visível, *Mover para cima* / *Mover para baixo* (ativa a ordem manual). Todas essas ações também estão em **Configurações → Dispositivos**. |
| **Avisos** | **Estilo das notificações** (Normal, Discreta ou Só visual), **Silenciar por 1 hora**, **Silenciar por 8 horas**, **Silenciar até amanhã (08:00)** (também em *Configurações → Avisos*), **Horário silencioso** (ativar 22:00–07:00 e manter ou não o aviso de bateria baixa), *Silenciar todos os avisos* e **com quantos % o programa avisa para carregar** (padrão: 15%). Dá para escolher um valor geral (5% a 50%, ou digitar outro de 1 a 99) e, se quiser, **um valor diferente para cada aparelho** (também ajustável em *Configurações → Avisos*). Também liga ou desliga, por dispositivo, o aviso de **bateria baixa** e o de **bateria carregada** (chegou a 100%). |
| **Aparência** | **Modo compacto** (só ícones com uma barrinha de nível; passe o mouse para ver o %), **Mostrar tempo estimado no widget** (o tooltip e o menu continuam mostrando), **Animar carga**, **Tamanho** (80% a 140%), **cores** do texto e da bateria baixa, **Ordenar dispositivos** (ícone, menor bateria primeiro, nome ou **ordem manual**), **Atualizar a cada** (15 s a 5 min) e **Monitor** (em qual tela fica o widget). |
| **Preferências** | **Exportar preferências...** e **Importar preferências...** (arquivo JSON sanitizado), **Atalhos de teclado** (ligar/desligar os atalhos globais) e **Abrir pasta de dados**. |
| **Atualizar agora** | Força uma leitura na hora (atalho padrão: `Ctrl+Alt+B`). |
| **Iniciar com o Windows** | Abre o programa sozinho quando você liga o PC. |
| **Verificar compatibilidade...** | Gera o relatório em texto (`compatibilidade.txt`) e o diagnóstico em JSON (`diagnostico.json`) com tudo o que o programa enxerga (veja abaixo). |
| **Verificar atualizações...** | Consulta a última release no GitHub **somente ao clicar** (sem checagem em segundo plano) e mostra se há versão mais nova, o link, as novidades e o SHA-256 dos arquivos `.exe` e `.rar`. Nada é enviado pelo Logi Bateria. |
| **Ajuda / Manual...** | Abre a janela de ajuda offline (também com **F1** nas janelas do programa), com seções principais e botões para abrir o `LEIA-ME.md` e o `CHANGELOG.md` locais. |
| **Sair** | Fecha o programa. |

O **clique esquerdo** no widget abre o painel de status; o **clique direito** abre o menu. O item **Dispositivos** só aparece quando há algum aparelho conhecido. O modo compacto também tem atalho global: `Ctrl+Alt+C` (os dois atalhos podem ser desligados ou trocados em *Preferências → Atalhos de teclado*; se outro programa já usar a combinação, ela é ignorada).

**Como ler o widget**

- **Painel de status (clique esquerdo):** abre uma janela com um cartão por aparelho visível (ícone, porcentagem, tempo estimado de carga ou autonomia, última leitura e fonte, além de **Testar leitura**, **Ocultar** e **Renomear...**). O rodapé tem **Configurações...** e **Fechar** (`Esc` fecha, `F5` relê e `F1` abre a ajuda); o painel se atualiza enquanto está aberto. O rodapé também explica **≈** (percentual aproximado), **Sem resposta recente** (não significa desconectado) e **Oculto ≠ desconectado** (continua sendo lido, só não aparece no widget).
- **Percentual aproximado (≈):** aparelhos com 4 níveis (controles XInput e equivalentes) mostram `≈` antes da porcentagem no widget, no tooltip, no menu, no painel de status e na página Dispositivos das Configurações. Os mesmos sinais de `≈` também marcam os tempos estimados.
- **Vermelho:** bateria no limite de aviso (ou abaixo dele). O número muda conforme o limite que você escolheu em **Avisos**.
- **Autonomia estimada:** quando o aparelho está usando bateria, depois de histórico suficiente (pelo menos 20 min e 2 pontos de queda), o tooltip e o menu mostram `🔋 (≈4 h 30 min restantes)` e o widget no modo completo mostra `≈4h30m`; é sempre aproximado (`≈`) e some quando a leitura fica velha.
- **Bateria azul que enche:** o aparelho está **carregando**. A animação sobe do nível atual até 100% e recomeça ao lado de **cada** aparelho que estiver carregando; no modo compacto, a barrinha de nível faz o mesmo. Ela só anima enquanto algo está carregando e para quando o aparelho fica esmaecido (sem resposta) ou quando a carga chega a 100%. No menu, o aparelho aparece como "(carregando, ≈35 min restantes)" — ou "(carregando, calculando...)" enquanto ainda não há leitura suficiente — e o modo completo do widget mostra o tempo curto (ex.: "≈35m") ao lado da animação. O tempo é aproximado: o histórico começa quando o aparelho entra em carga e é zerado ao parar de carregar, quando a leitura envelhece, o percentual cai ou há uma lacuna grande entre leituras.
- **Estado de carga:** é lido junto com a porcentagem em todos os protocolos que informam esse estado (Logitech HID++ 2.0 e 1.0, G325, headsets Centurion, os perfis HyperX que informam carga, Attack Shark, receptores Compx, controles 8BitDo em D-input, o Ultimate 3-mode e os controles vistos pelo Windows.Gaming.Input). Os protocolos que só informam a porcentagem (Darmoshark, Bluetooth do Windows, XInput, bateria BLE padrão, receptores do Ultimate 2/3C+ e campo HID padrão quando não há uso de carga) aparecem sem a animação. Na 2.9, os novos leitores de JBL, Sony, Nintendo, Razer, Corsair e SteelSeries mostram a carga quando o protocolo do aparelho informa esse estado. Na 2.18, os controles GameSir também informam carga quando o protocolo traz esse estado (Nova Vision/T3XS, Cyclone 3/N3S, FFF0, BLE e SAPJoy/Nova quando o aparelho manda `FF` = carregando sem percentual). Na 2.19, os novos leitores de Glorious, ASUS, MSI, ZOWIE, Keychron, Finalmouse e Scyrox mostram a carga quando o protocolo do aparelho informa esse estado (no ZOWIE DW/U2 ela é inferida pela tendência de tensão). Na 2.20, o Cloud Alpha Wireless, o Cloud Flight Wireless e o Pulsefire Dart informam carga quando o protocolo traz esse estado; o G435 mostra só a porcentagem aproximada pela tensão, sem animação de carga. O programa atualiza a leitura a cada 60 segundos por padrão (configurável em *Aparência → Atualizar a cada*), a cada 15 segundos enquanto algum aparelho está carregando e a cada 30 segundos para o G325. **Atualizar agora** no menu força a leitura na hora, e conectar/desconectar um USB também dispara uma leitura. Passe o mouse sobre o widget para ver a hora da última leitura e a fonte de cada aparelho.
- **Esmaecido:** o dispositivo não responde há alguns minutos (desligado, dormindo ou fora de alcance). Depois de 2 horas sem resposta, ele some.

---

## Compatibilidade

| Tipo de dispositivo | Situação |
|---|---|
| **Mouses e teclados Logitech sem fio** (receptor Unifying, Bolt ou Lightspeed, ou Bluetooth) | **Modelos recentes (HID++ 2.0):** lidos, com detecção de carga (recurso 0x1004, 0x1000, 0x1001 ou 0x1F20); testados G305, PRO X Wireless e PRO X TKL. **Modelos antigos (HID++ 1.0, como M510, M705, Performance MX e K350):** lidos pelos registros de bateria do receptor (0x0D e 0x07), também com detecção de carga. Os que só informam 4 níveis aparecem com **≈** (valores aproximados: 5%, 20%, 50% e 90%). Os antigos ainda **não foram testados em aparelho real**. Aparelhos de 27 MHz não são suportados. |
| **Headset Logitech G325 LIGHTSPEED** (receptor USB) | **Testado e funcionando**, inclusive o estado de carga (a animação aparece enquanto carrega). |
| **Headsets Logitech G** | **G733, G935, G933, G633 e PRO X Wireless:** lidos pelo recurso de tensão da bateria (0x1F20); a porcentagem é **estimada** (aparece com ≈ no menu). **G533:** mesmo recurso 0x1F20, **confirmado em aparelho real pelo usuário** (etapa 2.20). **PRO X 2, PRO X 3 e G522:** lidos pelo receptor USB (protocolo Centurion), com protocolo documentado e verificado em aparelho real por outros projetos. Todos informam o estado de carga. **G435 LIGHTSPEED (novo na 2.20):** lido pelo receptor Realtek `046d:0acb` no modo bootloader, com porcentagem aproximada pela tensão e sem estado de carga — **implementado sem hardware de teste**. Os demais ainda não foram testados em aparelho real por nós. G535, G335, G432, G433 e outros: ainda não suportados. |
| **Qualquer dispositivo Bluetooth, de qualquer marca** | Funciona **se o Windows mostrar a bateria dele** em *Configurações → Bluetooth e dispositivos*. Se o Windows não mostra, o programa também não consegue. O Windows não informa estado de carga, então não há animação. |
| **Aparelhos BLE conectados** (fones, mouses, teclados) | **Novo na 2.6:** além do que o Windows informa, o programa lê direto o **Battery Service** (0x180F / 0x2A19) dos aparelhos BLE conectados. Só lê quem já está conectado; não pareia nem acorda aparelho dormindo. Sem estado de carga. **Implementado, não verificado em aparelho real.** |
| **Fones QCY** | **Novo na 2.6:** mostra **esquerdo, direito e estojo** separados, com o estado de carregando de cada um (serviço A001 / característica 1008, leitura de cada componente e do anúncio do próprio fone). O anúncio BLE do estojo com o fone na caixa **não** foi implementado. **Implementado, não verificado em aparelho real.** |
| **Controles com bateria vistos pelo Windows** | **Novo na 2.6:** quando há um só controle no Windows.Gaming.Input e um só slot no XInput (sem ambiguidade), o programa mostra o **% exato** e o estado de carregando. Senão, cai no XInput aproximado abaixo. **Implementado, não verificado em aparelho real.** |
| **Controles Xbox e compatíveis (sem fio)** | Deve funcionar, mas só com 4 níveis (aparecem como 5%, 25%, 60% e 100%). O XInput não informa se está carregando. Controle **com fio** não tem bateria. |
| **Controles 8BitDo** | **Novo na 2.6:** em modo **D-input** (USB ou Bluetooth), o programa só **escuta** o relatório que o controle já envia (o nível vem no byte 14; bit 7 = carregando). **Ultimate 2** e **Ultimate 3C+** em modo XInput são lidos pelo **receptor** USB, por uma consulta de leitura. A interface XInput do Windows **nunca é aberta** (para não derrubar o controle). Em modo comum, o controle só manda o nível com jogo/Steam aberto. **Implementado, não verificado em aparelho real.** |
| **Controles GameSir** | **Novo na 2.18:** leitura própria, somente leitura, por USB, receptor 2.4 GHz e Bluetooth LE pareado (veja "Controles GameSir" abaixo). O G8+ sem pareamento BLE não é lido. **Implementado, não verificado em aparelho real.** |
| **Headsets e mouses HyperX** | **Novo na 2.6:** a maioria dos modelos sem fio recentes tem leitura própria pelo receptor/base USB, com ou sem estado de carga (veja "HyperX" abaixo). Modelos fora da lista continuam sem suporte, e **nada disso foi testado em aparelho real por nós**. |
| **Mouses Attack Shark X3, X11, R1 e X6** (pelo receptor 2.4 GHz) | Leitura **direta**, sem programa extra, baseada em protocolos documentados pela comunidade, com os estados dormindo/descarregando/carga completa/carregando. O X6 usa o nível em décimos e é convertido para %. **Ainda não foi testada com os aparelhos reais.** |
| **Mouses de receptores Compx** (ATK, VXE, Lamzu, Fantech, Redragon, Attack Shark R11 Ultra etc.) | Leitura direta pela consulta de 17 bytes da família Compx, com o indicador de cabo/carregando (byte 7); aceita também dongles que só respondem como feature report e layouts antigos. Não testada com os aparelhos reais. |
| **Mouses Darmoshark M3, M3S e N3** (receptor 2.4 GHz ou cabo) | Leitura **direta**, baseada em protocolo documentado pela comunidade. **Ainda não foi testada com o aparelho real.** O M3, o M3S e o N3 compartilham os mesmos IDs, então o nome aparece como "Darmoshark M3/M3S/N3" (renomeie pelo menu). O protocolo Telink não informa estado de carga: a animação não aparece. |
| **Qualquer aparelho HID com o campo padrão de bateria** | **Novo na 2.6:** mouses, teclados e controles de qualquer marca que anunciem o uso padrão de bateria (0x06:0x20 ou 0x85:0x65) no descritor HID são lidos por feature report ou input report, só leitura. Aparelhos que já têm leitor próprio no programa (Logitech, HyperX, 8BitDo, GameSir, Glorious, ASUS, MSI, ZOWIE, Keychron, Finalmouse, Scyrox, Attack Shark, Darmoshark, JBL, Sony, Nintendo, Razer, Corsair e SteelSeries) não são consultados de novo. O receptor MAONO PD200W é ignorado porque o campo dele é enganoso. **Implementado, não verificado em aparelho real.** |
| **Headsets Havit** (Fuxi-H3 e outros) | **Pelo dongle 2.4 GHz: não suportado.** Nenhum programa público sabe pedir a bateria desse dongle. **Pelo Bluetooth:** se o Windows mostrar a bateria do headset, o programa também mostra. |
| **Mouses genéricos de marcas pequenas** (ex.: Warvank X8) | **Depende do aparelho.** A maioria dos mouses baratos não informa a bateria ao PC pelo receptor 2.4 GHz. No modo Bluetooth, se o Windows mostrar a bateria do mouse, o programa também mostra (veja abaixo). O **Warvank X8 via Bluetooth** foi **confirmado em aparelho real pelo usuário** (etapa 2.20); pelo receptor 2.4 GHz continua dependendo do aparelho. |
| **JBL Quantum, Sony DualSense/DualShock 4, Nintendo Switch Pro/Joy-Con, Razer, Corsair e SteelSeries** | **Novo na 2.9:** leitura própria por HID, somente leitura, para os modelos listados na seção 2.9 abaixo. **Implementado, não verificado em aparelho real.** |
| **Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox** | **Novo na 2.19:** leitura própria, somente leitura, para os modelos listados em "Outras marcas" abaixo (mouses, teclados e headsets ASUS). **Implementado, não verificado em aparelho real.** |
| **HyperX Cloud Alpha Wireless, Cloud Flight Wireless e Pulsefire Dart; Logitech G435 LIGHTSPEED** | **Novo na 2.20:** leitura própria, somente leitura, para os modelos listados em "Cloud Alpha Wireless, Cloud Flight Wireless, Pulsefire Dart e G435" abaixo. **Implementado, não verificado em aparelho real.** |
| **Mouses e teclados sem fio de outras marcas não listadas** | **Não suportado.** Cada marca tem protocolo próprio. |
| **Dispositivos com fio** | Não têm bateria para mostrar. |

"Deve funcionar" significa que a leitura é feita pelo mesmo caminho dos modelos testados, mas **não foi testada** em todos os aparelhos. Na versão 2.6, tudo o que está marcado como "implementado, não verificado" foi validado apenas com testes simulados e com protocolos públicos de outros projetos (HaloBattery, HeadsetControl/HyperHeadset, BatteryHub, OpenQCY, Quicky). Na 2.9, os aparelhos JBL, Sony, Nintendo, Razer, Corsair e SteelSeries também foram validados só com testes simulados e fatos de protocolo de fontes públicas (HaloBattery, OpenRazer, drivers do Linux, HID Usage Tables); o relatório de **Verificar compatibilidade...** mostra as tentativas de cada um (seção 7) para ajustar se precisar. Na 2.18, os controles GameSir seguem a mesma regra (protocolos de Wireless-Device-Battery-Monitor/BatteryHub, open-battery, GamesirBatteryTray, NovaBatteryReader e cyclone2-linux; tentativas na seção 9). Na 2.19, os leitores de Glorious, ASUS, MSI, ZOWIE, Keychron, Finalmouse e Scyrox também foram validados só com testes simulados (HaloBattery / Wireless-Device-Battery-Monitor, G-Helper, BatteryTray, OpenMouse e BatteryHub; tentativas na seção 10). Na 2.20, o HyperX Cloud Alpha Wireless, o Cloud Flight Wireless, o Pulsefire Dart e o Logitech G435 LIGHTSPEED foram validados só com testes simulados e fatos de protocolo do HaloBattery (tentativas na seção 3 para os HyperX e na seção 1 para o G435).

### HyperX (etapa 2.6)

Todos os perfis HyperX são **somente leitura**: o programa só pergunta o nível e o estado de carga, sem alterar nenhuma configuração do aparelho. O headset/mouse precisa estar ligado e conectado pelo **receptor ou base USB** (pelo Bluetooth vale só o caminho do Windows).

| Modelos | Como é lido |
|---|---|
| **Cloud Alpha 2 Wireless** (base USB 03F0:08BE) | Protocolo NGENUITY na interface de fabricante: informa o nível e o estado (a carga é lida pelo bit 7 de um dos bytes da resposta). |
| **Pulsefire Haste 2 Wireless** (0D97, 0F98), **Haste 2 S Wireless** (receptor 0BB8, cabo 0AB8), **Haste 2 Core Wireless** (0AB5), **Haste 2 Mini** (0DA0) e **Pulsefire Saga Pro** (06BF) | Protocolo NGENUITY universal (`50 02` → nível + estado). Informa o estado de carga. |
| **Cloud III Wireless** (05B7, 0C9D, 0FCC) e **Cloud II Core Wireless** (0995, 0795, 069F) | Família `66`: nível e estado de carga. |
| **Cloud II Wireless** (0696, 018B) e revisão **Kingston** (0951:1718) | Protocolo `06 FF BB` / `0B 00 BB`: nível e estado de carga. |
| **Cloud III S Wireless** (02CC, 06BE) e **Cloud Stinger 3 Wireless** (03C6) | Troca `0C 02 03 01 00 <cmd>`: nível e estado de carga. |
| **Cloud Core Wireless** (173F, 1740) | Feature report próprio: a resposta traz a tensão da bateria em mV; a porcentagem é **estimada** (aparece com ≈ no menu) por uma curva de 20 pontos. Estado de carga (3 = bateria, 5 = carregando). |
| **Pulsefire Haste Wireless (original)** (receptor 028E, cabo 048E) | Relatório de 65 bytes: nível e estado de carga. O cabo é tentado antes do receptor. |
| **Cloud Alpha Wireless** (03F0:098D, 0951:1743/1765) | **Novo na 2.20:** coleção `FF43:0202`, pedidos de 31 bytes `21 BB 03` (conexão), `21 BB 0C` (carga) e `21 BB 0B` (nível 0–100). Informa o estado de carga; carga sem nível mostra `--`. |
| **Cloud Flight Wireless** (03F0:16C4, 03F0:1723, 03F0:0E90, 0951:1749) | **Novo na 2.20:** coleção `FF53` (ou `FF90`), uso `0303`, pedido de 20 bytes `21 FF 05`; resposta de 15/20 bytes com tensão em mV. A porcentagem é **estimada** (≈) pela curva de tensão; a partir de 4108 mV indica carregando e mostra `--`. |
| **Pulsefire Dart** (0951:16E1, sem fio; o cabo 16E2 não é tratado) | **Novo na 2.20:** coleção `FF00:0001`, heartbeat de 65 bytes `00 51`; resposta `51 00 00 03 <nível> <1=carga>`. Mantém o último nível por até 5 min se o dongle não responder. |

Modelos HyperX fora da tabela (outros modelos e revisões) ainda não são suportados. O programa só lê a bateria; se o NGENUITY estiver aberto, não há problema.

Se o headset ou mouse HyperX não aparecer, abra **Verificar compatibilidade...**: a seção 3 lista as interfaces HyperX encontradas, os comandos enviados e as respostas recebidas.

### 8BitDo (etapa 2.6)

O programa **nunca abre a coleção XInput do Windows** desses controles (a que aparece com `&IG_` ou fabricante Microsoft), porque abrir essa coleção derruba o XInput do controle. Só são usadas as coleções de jogo em D-input e as coleções de fabricante dos receptores.

- **Modo D-input (USB ou Bluetooth):** o programa apenas **escuta** os relatórios que o controle já envia; não manda nada. O nível vem no byte 14 (bits 0–6 = %, bit 7 = carregando) dos relatórios `01` (Bluetooth) ou `04` (USB). Modelos com nome fixo: SF30 Pro, SN30 Pro, Pro 2, Pro 3 e Ultimate 2. Também são reconhecidos os IDs da família Ultimate (Ultimate 3-mode, Ultimate 2C Wireless, Ultimate 2.4G, Ultimate Bluetooth e outros). Em modo comum, o controle só manda o nível com um jogo ou o Steam aberto; sem isso ele aparece sem leitura.
- **Ultimate 2 no receptor XInput** (2DC8:310B): o programa faz uma consulta de leitura na coleção de fabricante do receptor (`FF7A:0001`) e lê o nível no byte 18. O receptor não informa estado de carga. O **Ultimate 2C (310A)**, que usa a mesma coleção mas não responde à consulta, **nunca é perguntado** e fica com o nível aproximado do XInput.
- **Ultimate 3C+ no receptor 2.4 GHz** (2DC8:2069): consulta na coleção `FFA0:0001` (`81 85 C0`); a resposta é validada por CRC e traz o nível no byte 21. Sem estado de carga. O receptor ocioso (2DC8:207D) não é consultado.
- Controles 8BitDo em modo XInput fora desses receptores ficam com os 4 níveis aproximados do XInput. Outros modelos D-input sem protocolo conhecido ficam no caminho do campo HID padrão, se anunciarem bateria.

**Implementado, não verificado em aparelho real.** A seção 4 do relatório mostra as interfaces encontradas, marca as que são voltadas ao XInput (nunca abertas), os relatórios vistos e as respostas dos receptores.

### Bluetooth/BLE e QCY (etapa 2.6)

- **Windows:** qualquer aparelho Bluetooth clássico ou BLE cuja bateria o Windows mostre em *Configurações → Bluetooth e dispositivos* é lido pelas propriedades do sistema, incluindo o estado de carregando quando o Windows informa.
- **GATT (BLE conectado):** para aparelhos BLE já conectados ao Windows que não expõem a bateria nas propriedades, o programa lê direto o **Battery Service** (0x180F / 0x2A19), sem cache do Windows. A consulta é repetida a cada 120 s (30 s quando não dá leitura). O programa **não conecta** aparelho dormindo e não pareia nada.
- **QCY:** pelo serviço A001 / característica 1008, cada componente aparece separado: *QCY ... (esquerdo)*, *(direito)* e *(estojo)*, com o estado de carregando próprio de cada um. A leitura real substitui o valor agregado que o Windows mostrava. O anúncio BLE do QCY (empresa 0x521C), que permitiria ler o estojo com o fone na caixa, **não foi implementado**.
- Os endereços Bluetooth aparecem **mascarados** no relatório (só os dois últimos pares). **Implementado, não verificado em aparelho real.**

### Controles Xbox e compatíveis (etapa 2.6)

- **Windows.Gaming.Input:** quando há **um** controle visível no Windows e **um** slot no XInput (sem ambiguidade), o programa usa o percentual **exato** informado pelo Windows e o estado de carregando. Relatórios com 1000/1000 (valor de reserva de vários controles Xbox) são descartados.
- **XInput:** quando o Windows não dá porcentagem ou há mais de um controle, o programa usa os 4 níveis aproximados (5%, 25%, 60% e 100%, com ≈). O XInput não informa se está carregando. Controle **com fio** não tem bateria.
- **8BitDo Ultimate 2 e Ultimate 3C+ em XInput:** o nível exato vem do receptor (acima) e o controle não aparece duplicado como "Controle 1" aproximado.
- O protocolo GIP proprietário do Xbox Wireless Adapter não é implementado. DualSense, DualShock 4 e Switch Pro são lidos pelo caminho HID próprio descrito na seção 2.9 (e não pelo WGI/XInput). Controles GameSir em modo GIP/Xbox entram por aqui quando o Windows informa a bateria real; os demais caminhos GameSir estão na seção seguinte.

### Controles GameSir (etapa 2.18)

Tudo aqui é **somente leitura**: o programa só pergunta o percentual e o estado de carga (no Bluetooth LE pareado, ativa a notificação, envia `01 01` e depois desliga a notificação). Nenhum perfil, luz, firmware ou pareamento é alterado, e as coleções XInput/IG do controle nunca são abertas. **Implementado sem hardware de teste:** os protocolos vêm de projetos abertos e fontes públicas (Wireless-Device-Battery-Monitor/BatteryHub, open-battery, GamesirBatteryTray, NovaBatteryReader, cyclone2-linux) e foram validados com testes simulados. Se algum modelo não aparecer, abra **Verificar compatibilidade...**: a **seção 9** mostra as tentativas de cada leitor.

| Modelos | Como é lido |
|---|---|
| **Tarantula Pro, NovaPro/Super Nova e T4NPro** (SAPJoy, página `FFA0`) | PIDs `100E` (cabo), `103E` (receptor compartilhado) e `1050` (receptor). Pedido de 32 bytes `07 03 0A 01` + zeros; resposta `06 … 0A 01`; bateria no byte 13 (`0..100`, `FF` = carregando sem percentual; acima de 100 é limitado a 100) e MAC nos bytes 7–12. Cabo e receptor com o mesmo MAC aparecem uma vez só (o cabo tem prioridade); o nome vem do produto. |
| **Nova, Nova 2, Nova 2 Lite e Nova Lite 2** (`FF7A`) | PIDs `1098` (receptor), `100F` (cabo) e `1040` (receptor, não testado), sempre com o nome **GameSir Nova**. Pedido `01 01`; nível no byte 18 (`0..100` ou `FF` = carregando). Respostas `F4 00` são ignoradas. |
| **Nova Vision** (`1141`/`10BD`) e **T3XS** (`105A`/`10BE`) | Mesma consulta `01 01`; no byte 18, os bits 0–6 são o percentual e o bit 7 indica carregando. |
| **Cyclone 3** (`10ED`/`10EF`) e **N3S** (`10E8`/`10E9`) | Consulta BaseInfo `00 20 00 04 24`; resposta `20 00 23 …`, nível no byte 21 (≤100) e carga no byte 22 (`== 1`). |
| **Cyclone 2** (`100B`) | Coleção `FFF0:0040`: pedido `0F 03`; resposta do report `0x12`, nível no byte 36 e carga no byte 35 (`== 1`). O receptor ocioso `0575` é ignorado. |
| **G7 Pro** (`1022`, `6700`, `6701`) e **G7 Pro 8K** (`10C5`, `10C6`, `10B8`) | Mesma coleção `FFF0:0040`: pedido `0F F2`; nível no byte 36 e carga no bit 0 do byte 35. Resposta só de zeros é descartada. |
| **Cyclone Pro** (inclusive pelo dongle `1015`) e **G8+ pareado** | Bluetooth LE, serviço `8650` / característica `865F`: notificação de 19 bytes (ou 20 com prefixo `C9`), último byte `0..100` ou `FF` = carregando. Só aparelhos já pareados/conectados no Windows. O **G8+ sem pareamento BLE** (Switch/DS4/Android) não é lido — use o cabo ou o receptor USB. |
| **Controles GameSir em modo GIP/Xbox** (G7 Pro, G7 SE, Kaleid etc.) | Lidos pelo caminho genérico WGI/XInput quando o Windows informa a bateria real. |

Quando o controle só informa “carregando” sem percentual, o último valor conhecido é mantido por até 6 horas (por aparelho); se nunca houve leitura, aparece `--`.

### Outras marcas: Glorious, ASUS ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox (etapa 2.19)

Tudo aqui é **somente leitura** e **implementado sem hardware de teste** (validado só com testes simulados e fatos de protocolo de projetos/fontes públicas, como HaloBattery / Wireless-Device-Battery-Monitor, G-Helper, BatteryTray, OpenMouse e BatteryHub). O aparelho precisa estar ligado e conectado; se não aparecer, abra **Verificar compatibilidade...**: a **seção 10** mostra as tentativas e respostas de cada leitor.

| Modelos | Como é lido |
|---|---|
| **Glorious** (Model O/O-/D/D- Wireless, Model O 2 Wireless, Model D 2 PRO e 4K/8KHz, Model O PRO Wireless, Series One PRO Wireless, Series 2 PRO, Model O 2 PRO 4K/8KHz) | Feature report 0 (65 bytes), pedido `00 00 00 02 02 00 83` + zeros; resposta `00 A1 … 83 …`, nível no byte 8 (`0..100`) e carga no byte 7 (`!= 0`). Só coleções de fabricante; o cabo conhecido do modelo marca carregando e o último nível é mantido por até 5 min sem resposta. |
| **ASUS ROG/TUF — mouses** (Gladius III/III Wireless/Eva 2, Chakram/Chakram X, Harpe Ace Aim Lab/Mini/Extreme/Harpe II Ace/Extreme, Keris Wireless/Wireless Aimpoint/II Ace/II Origin/KJP/Eva, Pugio II, Spatha X, Strix Impact II/III Wireless, Strix Carry, TUF M4/Mini Miku, TX, ASUS MD200 e ProArt MD301) | Pedido `00 12 07` (eco `12 07`; escala 1 ou 25 nos modelos antigos; nível em `offset+4`, carga em `offset+9 != 0`; exceções de interface por modelo e Strix Carry com nível em `offset+6`). Receptores **OMNI** (`1ACE`) e **SpeedNova** (`1AD0`) consultam os pareados (`01 A0`) e o mouse pela interface `FF01`. |
| **ASUS ROG/TUF — teclados** (Azoth, Azoth Extreme/SE/X, Strix Scope II 96/RX, Strix Scope RX TKL, Falchion/RX Low Profile, Morph 96, Azoth 96 HE) | Teclados diretos: pedido `00 12 01` (nível no byte 5; Falchion no 10; carga em `offset+8 == 1`). Receptores OMNI/SpeedNova pelo pedido `02 12 01` e byte de bateria próprio de cada modelo (6 ou 11). |
| **ASUS ROG — headsets** (ROG Pelta, ROG Delta II/Phantom Blade Zero, TUF Gaming H3 Wireless, ROG Strix Go 2.4) | Pelta/Delta II na coleção `FF00`: `CC 12 07` (nível), `CC 12 08` (carga) e `CC 12 09` (nível alternativo do Delta II). TUF H3 e Strix Go 2.4 por feature report `0xFF`, com tensão em mV convertida para % (no TUF H3 em passos de 25%, com ≈). |
| **MSI** (VERSA 300 ELITE WIRELESS, Clutch GM31 Lightweight Wireless, Clutch GM41 Lightweight Wireless, VERSA PRO WIRELESS, STRIKE PRO WIRELESS) | Consulta `00 00 0F 20`: resposta `0F 20`, nível no byte 14 (`& 0x7F`, até 100) e carga no bit `0x80`. O GM41 usa escuta passiva `A0 .. 07` com conversão para %. VERSA/STRIKE PRO: `00 00 0D B0 … 05` (nível no byte 9; estado no byte 10: 1 carga, 2 bateria), com cache de 5 min sem resposta. |
| **ZOWIE** (EC-CW, DW e U2) | EC-CW (`8005` cabo/`8006` receptor): `00 A5 03`, tensão em mV nos bytes 0–1 (0 = fora do receptor), nível no byte 3 ou pela curva 4200–3500 mV → 100–0%, carga pelo cabo. DW (`800A`) e U2 (`8008`): `08 B4 15` em `FF03`, resposta `09 .. C8` em `FF04`, tensão `((b1<<8)|b2)*10` mV, nível pela curva e carga inferida pela tendência de tensão. |
| **Keychron** (mouses M1–M7 8K, M6, M5, M3/M3 mini, M2/M2 mini, M4, Nape Pro, Link-KM, Ultra-Link 8K, Link 4K, G3 Air, LM7 Air; teclados K5 Max e Q6 Ultra 8K; receptores TurboLink 8K, Receiver, CANDYSIGN Link e receptores 8K Nordic) | Família principal: `B3 06` / resposta `B4 06` (nível no byte 20 `& 0x7F`, carga no bit `0x80`), com fallback de feature para output report. Link 4K: `01`/`41` com checksum; Nordic 8K: `01`/`41`; legado 1K: `51 06`; teclados: comandos crus `A4`/`A7 31` (diretos ou atrás dos slots `B2` do receptor). Teclados são deduplicados por PID. |
| **Finalmouse** (UltralightX e Starlight X) | UltralightX (dongle `0100`): quadros `04 len 80|cmd count payload` nos comandos 36 (link), 38 (nível), 5 (tensão) e 37 (carga). Starlight X (`0300`/`0301`): `GET` `01 02 80|cmd 00` (57/96) e leitura da rajada de status no report de entrada `02`. Tensão convertida pela curva 3,0–4,38 V; sem resposta, mantém o último nível por até 5 min. |
| **Scyrox V12M** (`395A:0006`) | Pedido de perfil de 64 bytes `08 01 … 09` na coleção `FF00:0002`; nível no byte 20 (até 100) após validação do quadro. Sem perfil ativo, mantém o último nível por até 30 min. Sem estado de carga. |

### Cloud Alpha Wireless, Cloud Flight Wireless, Pulsefire Dart e Logitech G435 (etapa 2.20)

Tudo aqui é **somente leitura** e **implementado sem hardware de teste** (validado só com testes simulados e fatos de protocolo do HaloBattery). O aparelho precisa estar ligado e conectado; se não aparecer, abra **Verificar compatibilidade...**: os HyperX aparecem na **seção 3** e o G435 na **seção 1**.

| Modelos | Como é lido |
|---|---|
| **HyperX Cloud Alpha Wireless** (`03F0:098D`, `0951:1743`, `0951:1765`) | Coleção `FF43:0202`: conexão (`21 BB 03`), carga (`21 BB 0C`; 1 = carregando, 0 = não) e nível (`21 BB 0B`; 0–100). Link desconectado encerra a leitura; respostas não solicitadas são ignoradas; carga sem nível mantém o aparelho online com `--`. |
| **HyperX Cloud Flight Wireless** (`03F0:16C4`, `03F0:1723`, `03F0:0E90`, `0951:1749`) | Coleções `FF53` (preferida) e `FF90`, uso `0303`; pedido de 20 bytes `21 FF 05`. Resposta de 15 ou 20 bytes com tensão em big-endian nos bytes 3–4; a porcentagem é **estimada** (≈) pela curva de 327 pontos (3649–3975 mV; 3976–4107 mV = 100%) e, a partir de 4108 mV, indica carregando sem percentual (`--`). |
| **HyperX Pulsefire Dart** (`0951:16E1`) | Coleção `FF00:0001`, preferência pela interface 2; heartbeat de saída de 65 bytes `00 51` + zeros. Resposta `51 00 00 03 <nível> <1=carga>` (aceita report ID 0 na frente), nível 0–100. Outros heartbeats são ignorados; o último nível é mantido por até **5 minutos** se o dongle não responder. O cabo `16E2` não é tratado. |
| **Logitech G435 LIGHTSPEED** (receptor Realtek `046D:0ACB`) | Página `FFC0`, feature report `0x06` de 64 bytes (o Holtek `046D:0ADF` nunca é aberto). Sessão: entra no bootloader, liga o modo remoto, pede a bateria, lê a tensão em mV (3000–4300 mV; primeiro marcador `06 80 00`), desliga o modo remoto e sai do bootloader mesmo em falha. A porcentagem é **estimada** (≈) pela curva Li-ion (3300 mV = 0% a 4200 mV = 100%) e não há estado de carga. Entre sessões completas há um piso de **15 minutos** (900 s); uma sessão sem tensão também arma o piso e omite o aparelho até a próxima janela. |

### Campo de bateria HID padrão (etapa 2.6)

Muitos aparelhos HID de qualquer marca anunciam o **uso padrão de bateria** no descritor (página 0x06, uso 0x20; ou página 0x85, uso 0x65). O programa procura esse campo por **feature report** ou **input report** e só lê, sem enviar comandos de configuração. A escala usa o mínimo e o máximo lógicos do descritor (com exceção dos aparelhos Apple 0x05AC, que usam 0–255). Se o aparelho informar o uso padrão de carga (0x44, 0x45, 0x46 ou 0xD0), o estado também aparece. Aparelhos que já têm leitor próprio no programa não são consultados de novo, e o receptor MAONO PD200W (352F:040E) é ignorado porque o campo padrão dele é enganoso.

### JBL Quantum, Sony, Nintendo, Razer, Corsair e SteelSeries (etapa 2.9)

Tudo aqui é **somente leitura** e **implementado sem hardware de teste** (validado só com testes simulados e fatos de protocolo de projetos/fontes públicas, como HaloBattery, OpenRazer, drivers do Linux e HID Usage Tables). O aparelho precisa estar ligado e conectado; se não aparecer, abra **Verificar compatibilidade...**: a **seção 7** mostra as tentativas e respostas de cada leitor.

| Marca / modelos | Como é lido |
|---|---|
| **JBL Quantum 350, 360, 600, 610, 800 e 810 Wireless** | HIDV1: consulta `GET_FEATURE` 0x68 (conexão) e 0x49 (nível 0–100%). No 810, se houver um só receptor 810 físico e a interface 206A estiver presente, aparece como carregando; a coleção 206A **nunca é aberta**. Nos demais não há estado de carga. |
| **JBL Quantum 520/520X, 650/650X, 850 e 950/950X Wireless** | HIDV3: pedido `88 00 DD 01 00 01 00 02 00 0D 00` e resposta `86 00 DD 01 00 01 ...`; nível no byte 15 (bit 7 = carregando, bits 0–6 = %). |
| **JBL Quantum 910 Wireless** (0ECB:2088) | Escuta passiva na coleção `FF13:0001`: report 0x08, nível no byte 1. Sem estado de carga. |
| **Sony DualSense, DualSense Edge e DualShock 4** (USB e Bluetooth) | Relatório de entrada do controle: USB `0x01` (DualSense byte 53, DS4 byte 30) e Bluetooth `0x31` (byte 54) / `0x11` (byte 32). O nível vem em passos de 10% (aparece com **≈** no menu), com estado de carregando. No Bluetooth o programa **só escuta** (não ativa o modo "full"); no USB envia o pedido de ativação de leitura usado pelo driver do Linux. O PID 05C5 e o 0BA0 (não são DualShock 4) são ignorados. Se o Windows também mostrar o controle pelo WGI/XInput, pode aparecer um segundo item aproximado: use *Dispositivos → Mostrar no widget* para ocultar o que não quiser. |
| **Nintendo Switch Pro Controller e Joy-Con (L/R)** (somente Bluetooth) | Reports `0x30`/`0x21`/`0x31` (byte 2: nível em 8 passos + bit de carregando; aparece com ≈ no menu). Se o controle não enviar os relatórios sozinho, o programa envia um pedido de informação de dispositivo (subcomando `0x02`, 49 bytes). O caminho USB não é usado. |
| **Razer BlackShark V2 HyperSpeed, Kraken V4, Kraken V4 Pro, Kraken Kitty V3 Pro e Barracuda X Chroma** | Protocolo MediaTek na coleção `FF14` (report 2, 64 bytes): GET `0x21` (nível) e `0x2A` (carga), com conferência de sequência, domínio e checksum. O Barracuda X Chroma usa sequência fixa. |
| **Razer BlackShark V2 Pro (2023/Xbox), Barracuda Pro e BlackShark V2 Pro (2020)** | Linha PA (frames de 64 bytes, comandos `0x21`/`0x2A`; o Barracuda Pro usa envelope próprio `P/I`) e, no modelo 2020 (0x0528), feature report `0xFF` com o pedido `FF 0A 00 FD 04 12 F1 02 05` (nível no byte 14; mV zerado = desligado). |
| **Corsair Dark Core RGB Pro/SE, M75 Wireless, Scimitar Elite Wireless SE, M65 RGB Ultra Wireless, Harpoon RGB Wireless, Ironclaw RGB Wireless, K57 RGB Wireless e Katar Pro Wireless** | Protocolo Bragi/Slipstream na coleção `FF42`: pedido `00 TT 02 PP` (sem report ID) — `PP=0F` nível em décimos de % (lido duas vezes; aceita diferença de até 1 ponto), `PP=10` estado de carga. `TT=09` para o aparelho no receptor e `08` para o receptor/cabo. |
| **SteelSeries Arctis Nova 7/7X/7P/Gen 2/edições, Nova 5/5X, Nova 3P/3X, Arctis 7+, GameBuds e GameBuds X** | Coleção `FFC0`, resposta `0xB0`: Nova 7 (nível no byte 3), Nova 5 (byte 3, carga no byte 4), Arctis 7+ (4 níveis no byte 2), GameBuds (dois fones; mostra o menor nível entre os conectados). |
| **SteelSeries Arctis Nova Pro Wireless e Arctis Pro Wireless** | Nova Pro: pedido `06 B0` (nível no byte 6 em oitavos, carga no byte 15). Pro Wireless: `41 AA` (status) e `40 AA` (nível 0–4 em passos de 25%), com fallback para o report ID 0. |
| **SteelSeries Aerox 3/5/9, Prime Wireless/Mini, Rival 3 Wireless, Rival 650 Wireless e Apex Pro TKL Wireless** | Aerox/Prime: `00 D2` (receptor) ou `00 92` (cabo); Rival 3/650: `00 AA 01`; Apex Pro TKL: escuta passiva `12 VV` na coleção `FFC1`. Nos Aerox/Prime, valores até 21 são faixas de 5% (≈ no menu) e acima disso já são porcentagem direta; o Aerox 3/5/9 tem marcador de 100%. |

### Mouses Attack Shark (X3, X11, R1, X6...)

O receptor 2.4 GHz desses mouses **envia sozinho** a bateria (nível e estado de carga) em mensagens curtas; o Logi Bateria apenas **escuta**, sem enviar nada. Por isso:

- O mouse precisa estar **ligado e conectado pelo receptor 2.4 GHz** (ou pelo cabo, no X11). No modo Bluetooth este caminho não vale.
- O valor aparece **depois da primeira mensagem do mouse**. Se ele estava parado, mexa-o; o número surge em poucos segundos. Quando o mouse "dorme", o último valor fica esmaecido, com a hora da leitura.
- Cada mensagem traz o **modelo** do mouse: o X3 aparece como *Attack Shark X3*, o X11 como *Attack Shark X11* e o X6 como *Attack Shark X6* (o X6 envia o nível em décimos; o programa converte para %). Um modelo desconhecido aparece como *Attack Shark (modelo 0x..)*; use **Dispositivos → Renomear...** para dar o nome certo.
- Enquanto o mouse **carrega**, o nível pode não vir na mensagem; o programa mostra o último nível conhecido com a animação de carga azul, e **100%** (sem animação) quando a carga termina.
- Mouses de outras marcas que usam receptores **Compx** (ATK, VXE, Lamzu, Fantech, Redragon, Attack Shark R11 Ultra etc.) são lidos por uma consulta de leitura de bateria; a resposta indica se o mouse está no cabo/carregando.

Os protocolos vêm de projetos abertos da comunidade (attack-shark-x11-battery, mouse-client-x11, OpenMouse e HaloBattery). **Nenhum dos dois caminhos foi testado com os aparelhos reais.** Se o seu mouse não aparecer, abra **Verificar compatibilidade...**: a seção 5 lista os receptores encontrados e as mensagens que o mouse enviou, e enviar esse arquivo basta para ajustar.

### Headsets Havit (Fuxi-H3 e outros)

O dongle 2.4 GHz do Fuxi-H3 (USB `040B:0897`, o mesmo de alguns headsets Redragon e Rexus) só envia teclas de volume e mudo ao Windows. O pedido de bateria dele não é conhecido por nenhum software público, e o canal que ele usa também serve para **atualizar o firmware**; por isso o Logi Bateria **não envia nada** a esse dongle.

O que dá para fazer:

- **Bluetooth:** pareie o headset e abra *Configurações → Bluetooth e dispositivos*. Se a porcentagem aparecer ali, o Logi Bateria também a mostra, sem nenhuma configuração.
- **Relatório:** abra **Verificar compatibilidade...**. A seção 13 identifica o dongle e escuta, só para leitura, o que ele envia. Esse arquivo ajuda se algum dia surgir um método para ler a bateria.

### Mouses Darmoshark (M3, M3S, N3)

O receptor 2.4 GHz desses mouses tem uma interface de configuração (que o Windows chama de "leitor de código de barras") onde o programa **pede** a bateria e lê a resposta. Alguns detalhes:

- **Mexa o mouse** antes de olhar: se ele estiver dormindo, o receptor responde que não há leitura, e o valor aparece quando o mouse acordar. Um valor antigo fica esmaecido, com a hora.
- O receptor guarda a última resposta; o programa limpa esse buffer antes de cada pedido para não mostrar um número velho.
- Pelo cabo (M3, M3S ou N3 ligados por USB) o pedido é o mesmo, sem a etapa de limpeza.
- O protocolo Telink só informa a porcentagem, sem estado de carga; por isso o mouse não mostra a animação de carregamento.
- Se não aparecer, abra **Verificar compatibilidade...**: a seção 5 mostra a interface do receptor e, passo a passo, o que ele respondeu ao pedido (inclusive quando o Windows não deixa abrir a interface).

O protocolo vem de projetos abertos (darmoshark-m3-configurator, SwarlexBattery e darmoshark-battery). **Não foi testado com os aparelhos reais.**

### Mouses genéricos (Warvank e outras marcas pequenas)

Mouses baratos costumam ter **só o LED** para indicar a bateria, sem avisar o PC. Para saber se o seu pode ser lido:

1. **Pelo Bluetooth:** pareie o mouse e abra *Configurações → Bluetooth e dispositivos*. Se o Windows mostra a porcentagem da bateria ali, o Logi Bateria também a mostra, sem nenhuma configuração extra.
2. **Pelo receptor 2.4 GHz:** conecte o receptor, mexa o mouse e abra **Verificar compatibilidade...**. A seção 13 lista os receptores de marcas desconhecidas (com VID e PID) e as mensagens que eles enviaram, e a seção 11 mostra se o aparelho anunciou o campo padrão de bateria. Se a bateria aparecer lá e o programa não mostrar, dá para acrescentar o suporte; se não aparecer nada, o aparelho não informa a bateria por esse caminho.

Em qualquer dos casos, o arquivo do relatório (só nomes e códigos de dispositivo) é o que permite pedir suporte a um modelo novo.

### Seu dispositivo não aparece?

1. Ligue o dispositivo, mexa nele (mouses "dormem") e espere uns segundos.
2. Abra o menu e clique em **Dispositivos → Meu aparelho não aparece...**: o assistente em 4 passos confere se o aparelho está ligado/acordado, receptor ou cabo USB, Bluetooth no Windows e, no final, gera o relatório de compatibilidade, abre o arquivo e explica como enviá-lo. Você também pode usar **Verificar compatibilidade...** diretamente. Abre um arquivo de texto com o que o programa viu: cada dispositivo marcado com **[OK]** (bateria lida) ou **[--]** (visto, mas sem como ler a bateria). O relatório tem 13 seções: 1) Logitech, 2) headset G325, 3) HyperX, 4) 8BitDo, 5) mouses de receptor 2.4 GHz, 6) Bluetooth/BLE e QCY, 7) aparelhos adicionais (JBL, Sony, Nintendo, Razer, Corsair e SteelSeries), 8) controles (WGI + XInput), 9) controles GameSir (USB, receptor 2.4 GHz e Bluetooth LE), 10) marcas adicionais (Glorious, ASUS/ROG/TUF, MSI, ZOWIE, Keychron, Finalmouse e Scyrox), 11) campo HID padrão de bateria, 12) outros dispositivos USB de marcas conhecidas e 13) receptores de outras marcas. Junto é gravado `diagnostico.json` com os mesmos dados em formato estruturado (aparelho, %, fonte, transporte, identidade mascarada, protocolo e tempo de cada fonte).
3. Para um diagnóstico mais fundo, rode no terminal `python logi_bateria.py --trace` (ou `LogiBateria.exe` com a mesma opção, se houver console) para ver tempos e bytes crus, ou `--json` para imprimir o diagnóstico. Também dá para usar **Dispositivos → (aparelho) → Testar leitura**.
4. Se quiser pedir suporte, envie `compatibilidade.txt` e/ou `diagnostico.json`. Eles contêm só nomes de dispositivos, sem números de série, e os endereços Bluetooth aparecem mascarados; o log de erros também mascara MACs e seriais.

---

## Arquivos e privacidade

Tudo fica na pasta `%APPDATA%\LogiBateria` (cole esse caminho na barra do Explorador de Arquivos):

- `logi_bateria_config.json`: suas preferências (nomes, dispositivos ocultos, cores, avisos, estilo das notificações, atalhos).
- `logi_bateria_config.backup-AAAAMMDD-HHMMSS.json`: cópias de segurança automáticas das preferências, feitas pelo instalador/atualizador (mantém as 3 últimas).
- `logi_bateria_erro.log`: erros, se houver (MACs e seriais mascarados). Ao passar de 512 KB, gira para `logi_bateria_erro.log.1` e `.2`.
- `compatibilidade.txt`: o último relatório em texto.
- `diagnostico.json`: o último diagnóstico em JSON (MACs e seriais mascarados).

O programa lê a bateria dos dispositivos e não altera nenhuma configuração deles, não pareia e não conecta aparelhos dormindo. Além das consultas de leitura dos receptores Logitech: ele envia à base do HyperX Cloud Alpha 2 Wireless dois pedidos de leitura (estado da conexão e bateria); aos receptores dos mouses HyperX, os pedidos de nível e estado; ao receptor do 8BitDo Ultimate 2, as consultas de diagnóstico e de bateria; ao receptor do Ultimate 3C+, a consulta de bateria; e, nos aparelhos BLE conectados, lê a característica de bateria do GATT (e, nos QCY, a característica dos componentes). Em controles 8BitDo em D-input, no Attack Shark, no JBL Quantum 910, no DualSense/DualShock 4 por Bluetooth e no Apex Pro TKL, o programa só escuta o que o aparelho já envia. Na 2.9, os leitores de JBL, Sony, Nintendo, Razer, Corsair e SteelSeries só fazem consultas de leitura (no Nintendo, quando o controle não envia o nível sozinho, é enviado o pedido de informação de dispositivo, subcomando 0x02); a coleção XInput `0001:0005` dos 8BitDo nunca é aberta. Na 2.18, os controles GameSir só recebem os pedidos de leitura de bateria/estado (SAPJoy 32 bytes, FF7A `01 01` e BaseInfo, FFF0 `0F 03`/`0F F2` ou, no BLE pareado, notificação + `01 01`), sem alterar perfil, luz, firmware ou pareamento; a coleção XInput/IG deles nunca é aberta. Na 2.19, Glorious, ASUS, MSI, ZOWIE, Keychron, Finalmouse e Scyrox só recebem as consultas de leitura de nível/carga documentadas para cada modelo (Glorious `83`, ASUS `12 07`/`12 01`/`CC 12`/`A0`/feature `FF`, MSI `0F 20`/`0D B0`, ZOWIE `A5 03`/`B4 15`, Keychron `B3 06`/`01`/`41`/`51 06`/`A4`/`A7 31`/`B2`, Finalmouse `36`/`38`/`5`/`37`/`57`/`96` e Scyrox `08 01 ... 09`), sem alterar perfil, luz, firmware ou pareamento. Na 2.20, o Cloud Alpha Wireless recebe `21 BB 03`, `21 BB 0C` e `21 BB 0B`; o Cloud Flight Wireless `21 FF 05`; o Pulsefire Dart `00 51`; e o G435 LIGHTSPEED a sessão de leitura do receptor Realtek (ENTRAR no bootloader, modo remoto, pedido de bateria, `REMOTE_OFF` e `EXIT` no máximo uma vez a cada 15 minutos), sem alterar perfil, luz, firmware ou pareamento.

---

## Problemas comuns

- **O widget não aparece:** veja o arquivo `logi_bateria_erro.log`. Para usar um único ícone na bandeja no lugar do widget, crie um atalho para o `.exe` e acrescente ` --tray` no fim do campo **Destino**.
- **Barra de tarefas na vertical:** o widget não funciona nela; o programa usa o ícone na bandeja automaticamente.
- **Widget em outro monitor:** *Aparência → Monitor*. É preciso que a opção "Mostrar a barra de tarefas em todos os monitores" esteja ligada no Windows. Esse recurso é novo e foi menos testado.
- **Atualizações do Windows 11** às vezes mudam a barra de tarefas e podem esconder o widget. Se acontecer, use o modo bandeja (`--tray`).
- **Aparece um ícone de bateria no lugar do mouse, do fone ou do teclado:** o programa não reconheceu o tipo do aparelho. Abra o menu, vá em **Dispositivos → (o aparelho) → Ícone** e escolha o certo; a escolha fica salva. Nos aparelhos Logitech o tipo é lido do próprio aparelho; nos demais (Bluetooth, outras marcas) o programa adivinha pelo nome.
- **Atalhos de teclado não funcionam:** outro programa pode já usar a combinação (`Ctrl+Alt+B` ou `Ctrl+Alt+C`). Troque ou desligue em *Preferências → Atalhos de teclado* (ou na janela **Configurações...**).
- **As notificações somem rápido demais (ou não aparecem):** veja *Avisos → Estilo das notificações*: **Normal** (8 s), **Discreta** (3 s) ou **Só visual** (nenhuma notificação do Windows; o aviso só aparece em `--trace`).
- **Dois widgets:** o programa abre uma cópia só; se vir dois, um deles é de uma versão antiga. Feche pelo menu (*Sair*) e abra de novo. Se o **Iniciar com o Windows** ainda abrir uma versão antiga, desligue e ligue a opção de novo no menu para atualizar o atalho.
- **O assistente de instalação não abre, fecha sozinho ou é bloqueado:** use o modo console com `instalar.bat --console`; ele faz a mesma instalação sem janela gráfica. O registro completo fica em `%LOCALAPPDATA%\LogiBateria\instalacao.log` (e o botão *Abrir registro* na tela de erro do assistente).
- **Aparelho novo (JBL, Sony, Nintendo, Razer, Corsair, SteelSeries) não aparece:** confira se o modelo está na seção 2.9 e envie o relatório de **Verificar compatibilidade...** (seção 7). Esses leitores foram feitos sem hardware de teste e podem precisar de ajuste.
- **Aparelho Glorious, ASUS, MSI, ZOWIE, Keychron, Finalmouse ou Scyrox não aparece:** confira se o modelo está na seção **Outras marcas** acima e envie o relatório de **Verificar compatibilidade...** (seção 10). Esses leitores também foram feitos sem hardware de teste e podem precisar de ajuste.
- **HyperX Cloud Alpha Wireless, Cloud Flight Wireless, Pulsefire Dart ou Logitech G435 LIGHTSPEED não aparece:** confira o modelo e a conexão (nos HyperX, receptor/base USB; no Dart, o cabo `16E2` não é lido; no G435, o receptor Realtek `046D:0ACB`) e envie o relatório de **Verificar compatibilidade...** (seção 3 para os HyperX, seção 1 para o G435). Depois de uma leitura, o G435 só repete a sessão completa após 15 minutos. Esses leitores foram feitos sem hardware de teste e podem precisar de ajuste.

---

## Instalar a partir do pacote (RAR)

Ao extrair o pacote, a pasta principal mostra só duas coisas:

- **`instalar.bat`** — duplo clique abre o assistente gráfico (ou use `instalar.bat --console` para o modo console);
- **`desinstalar.bat`** — remove o programa e os atalhos;
- a subpasta **`arquivos\`** — instalador (`instalar.ps1`, `instalar_core.ps1`), módulos Python, documentação, `dist\LogiBateria.exe` (para usar direto, sem instalar), `atualizar.bat` e arquivos de build/testes.

Não separe o `instalar.bat` da subpasta `arquivos\`: ele procura o `instalar.ps1` primeiro na própria pasta (layout do projeto) e depois em `arquivos\` (layout do pacote).

---

## Instalar com o Python (alternativa ao .exe)

Se preferir não usar o `.exe` (por exemplo, por causa do antivírus), dá para instalar a partir do código:

1. Coloque `logi_bateria.py`, todos os módulos `logi_*.py` (`logi_core.py`, `logi_hid.py`, `logi_hidpp.py`, `logi_ble.py`, `logi_hyperx.py`, `logi_8bitdo.py`, `logi_mice.py`, `logi_hidstd.py`, `logi_extra.py`, `logi_gamesir.py`, `logi_brands.py`, `logi_compat.py`, `logi_ui.py`), `requirements.txt`, `icone.ico`, `instalar.bat`, `instalar.ps1`, `instalar_core.ps1` e, se tiver, `SHA256SUMS.txt` na mesma pasta. No pacote já organizado, os módulos, `requirements.txt`, `icone.ico` e os dois `.ps1` ficam em `arquivos\`, com o `instalar.bat` na pasta principal — o lançador entende os dois formatos.
2. Dê duplo clique em `instalar.bat`. Abre um **assistente gráfico** que pergunta a pasta de instalação e o que configurar (atalho no Menu Iniciar, iniciar com o Windows, abrir ao concluir) e depois mostra o progresso em 7 passos: confere a integridade dos arquivos com `SHA256SUMS.txt` (quando o arquivo está presente), procura o **Python 3.13** (e o instala pelo `winget`, se faltar), instala as bibliotecas das versões fixas de `requirements.txt`, preserva as preferências antigas (migra de `%LOCALAPPDATA%\LogiBateria\app` ou da pasta do instalador se ainda não houver config em `%APPDATA%\LogiBateria`, e faz um backup automático), copia o programa para a pasta escolhida (subpasta `app`) conferindo o SHA-256 de cada cópia, recria o atalho no Menu Iniciar, remove o atalho antigo da pasta Inicializar (que abria uma versão velha em dobro) e abre o programa, se você quiser. Se o Logi Bateria estiver aberto na hora de instalar, o assistente oferece fechá-lo. O registro fica em `%LOCALAPPDATA%\LogiBateria\instalacao.log`.
3. Para remover: `desinstalar.bat` (na pasta principal do pacote). Ele apaga o programa (inclusive se você escolheu outra pasta na instalação) e os atalhos (Menu Iniciar e pasta Inicializar), e pergunta se você quer apagar também as configurações.

**Modo console (sem janela):** use `instalar.bat --console` em um Prompt de Comando (ou `instalar.ps1 -Console`). Ele faz as mesmas 7 etapas, pergunta a pasta e as opções no terminal e aceita atalhos para scripts: `--yes` (usa os padrões sem perguntar), `--destino <pasta>`, `--no-launch`, `--sem-atalho`, `--sem-autostart` (desliga a inicialização automática), `--sem-deps` e `--no-pause`. Exemplos: `instalar.bat --console --yes` ou `instalar.bat --console --destino D:\Apps\LogiBateria`. Se o PowerShell bloquear o `.ps1`, rode `powershell -NoProfile -ExecutionPolicy Bypass -File arquivos\instalar.ps1 --console`.

Use o **Python 3.13**: as versões mais novas (3.14 e 3.15) ainda não têm o pacote pronto do `hidapi`, e a instalação das bibliotecas falha. Se o `winget` não existir no seu Windows, o próprio instalador mostra o passo a passo para instalar o Python à mão.

Se o pacote trouxer `SHA256SUMS.txt` (gerado por `gerar_manifesto.bat`) e algum arquivo não conferir, o instalador para e avisa que o download pode estar incompleto ou alterado. Sem o manifesto, ele apenas avisa que a conferência de origem foi pulada e continua, conferindo a cópia instalada.

---

## Atualizar para uma versão nova (rotina assistida)

Baixe o pacote da versão nova, extraia numa pasta e dê duplo clique em `atualizar.bat` (dentro da subpasta `arquivos\`, tanto no pacote quanto na pasta do projeto). Ele mostra a versão nova e a instalada e oferece:

1. **Atualizar a instalação com Python:** chama `instalar.bat --console --no-pause --destino "<pasta instalada>"` da pasta nova (usando a pasta registrada pelo instalador), que faz backup das preferências, copia e confere os arquivos. Se o Logi Bateria estiver aberto, o instalador pergunta se pode fechá-lo.
2. **Atualizar um executável `LogiBateria.exe`:** procura `dist\LogiBateria.exe` (ou `LogiBateria.exe` na pasta), confere o SHA-256 contra o arquivo `.sha256` que veio junto e **não instala se o hash não bater**. Depois pergunta o destino: arraste o `LogiBateria.exe` antigo para a janela (ou pressione Enter para usar `%LOCALAPPDATA%\LogiBateria\LogiBateria.exe`). O executável antigo é guardado como `LogiBateria.exe.bak` e a cópia nova é conferida de novo.
3. **Só fazer backup das preferências:** copia `logi_bateria_config.json` para `logi_bateria_config.backup-AAAAMMDD-HHMMSS.json` (mantém as 3 cópias mais recentes).

As preferências ficam em `%APPDATA%\LogiBateria` e continuam valendo em qualquer uma das formas de instalação. Para conferir um executável por conta própria: `certutil -hashfile LogiBateria.exe SHA256` e compare com o hash do arquivo `.sha256`. Se você usa o atalho de **Iniciar com o Windows** apontando para um `.exe` que mudou de lugar, desligue e ligue a opção no menu para atualizar o atalho.

---

## Para quem quer gerar o executável (documentação de build)

**Ambiente:** Windows 10/11 64 bits e Python **3.13** (o `hidapi` ainda não tem pacote pronto para 3.14/3.15). As dependências estão fixadas em `requirements.txt` (hidapi 0.16.0, Pillow 13.0.0, pystray 0.19.5) e o PyInstaller usado é o 6.22.3.

**Arquivos na pasta do projeto:** a pasta principal traz apenas `instalar.bat`, `desinstalar.bat` (e a pasta oculta `.github\` com o fluxo de CI); o restante fica em `arquivos\`: `logi_bateria.py`, os módulos `logi_core.py`, `logi_hid.py`, `logi_hidpp.py`, `logi_ble.py`, `logi_hyperx.py`, `logi_8bitdo.py`, `logi_mice.py`, `logi_hidstd.py`, `logi_extra.py`, `logi_gamesir.py`, `logi_brands.py`, `logi_compat.py`, `logi_ui.py`, `icone.ico`, `versao_info.txt`, `requirements.txt`, `LogiBateria.spec`, `compilar_exe.bat`, `executar_testes.bat`, `gerar_manifesto.bat`, `instalar.ps1`, `instalar_core.ps1`, `atualizar.bat`, `SHA256SUMS.txt`, os manuais e as pastas `tests\`, `dist\` e `pacotes\` (RARs gerados) — o `logi_bateria.py` importa os módulos; o PyInstaller os embute sozinho no `.exe`. Rode os scripts de build (`compilar_exe.bat`, `executar_testes.bat`, `gerar_manifesto.bat`) dentro de `arquivos\` (ou dê duplo clique neles): eles usam a própria pasta. Os três arquivos do instalador (`instalar.bat`, `instalar.ps1` e `instalar_core.ps1`) precisam ficar juntos; edite os `.ps1` como **UTF-8 com BOM** para o Windows PowerShell 5.1 ler os acentos. No pacote distribuído para envio (RAR), a pasta principal traz apenas `instalar.bat` e `desinstalar.bat`, e todo o resto — incluindo `instalar.ps1`, `instalar_core.ps1`, `atualizar.bat` e `dist\LogiBateria.exe` — fica na subpasta `arquivos\`.

**Passo a passo:**

1. Antes de compilar, rode `executar_testes.bat` (ou `python -X utf8 -m unittest discover -s tests -v`): ele compila todos os módulos com `py_compile` e executa os testes de lógica, fixtures de protocolo e recursos das versões 2.8 a 2.20 (268 testes).
2. Confira a versão em `logi_core.py` (`APP_VERSION`), em `instalar_core.ps1` (`$script:LogiVersion`) e em `versao_info.txt` (`filevers`/`prodvers` e `FileVersion`/`ProductVersion`, no formato `2.20.0.0`).
3. **Feche o Logi Bateria** (clique no widget → *Sair*, ou encerre o `LogiBateria.exe` no Gerenciador de Tarefas): com o executável em uso, o PyInstaller não consegue substituir `dist\LogiBateria.exe` (erro de permissão).
4. Dê duplo clique em `compilar_exe.bat`. Ele instala/atualiza o PyInstaller e as dependências, gera `dist\LogiBateria.exe` com `--onefile --noconsole --icon icone.ico --version-file versao_info.txt --hidden-import pystray._win32` e grava o SHA-256 em `dist\LogiBateria.exe.sha256`. O comando manual equivalente está em `LogiBateria.spec` / `.github\workflows\ci.yml`:
   `python -m PyInstaller --noconfirm --clean --onefile --noconsole --name LogiBateria --icon icone.ico --version-file versao_info.txt --hidden-import pystray._win32 logi_bateria.py`
5. Valide o executável: `dist\LogiBateria.exe --version` (se rodar pelo terminal, a saída vai para o console; o `.exe` é `--noconsole`), abra o app e confira o widget, o log em `%APPDATA%\LogiBateria\logi_bateria_erro.log` e `--compat`/`--json`.
6. Para distribuir o código-fonte, rode `gerar_manifesto.bat` **depois da última alteração em qualquer `logi_*.py`**: ele grava `SHA256SUMS.txt` com o SHA-256 dos módulos Python, que o instalador confere. Distribua junto `instalar.bat`, `instalar.ps1`, `instalar_core.ps1`, `desinstalar.bat`, `atualizar.bat`, `gerar_manifesto.bat`, `requirements.txt`, `icone.ico`, `versao_info.txt`, `LEIA-ME.md`, `CHANGELOG.md` e os módulos.

A CI do GitHub Actions (`.github\workflows\ci.yml`, `windows-latest`, Python 3.13) repete a verificação de sintaxe (incluindo `logi_extra.py`, `logi_gamesir.py` e `logi_brands.py`), a suíte de testes e a geração do executável. O arquivo `LogiBateria.spec` é o spec gravado pelo PyInstaller e pode ser usado com `python -m PyInstaller LogiBateria.spec`; os `.bat` são a forma mais simples para quem só quer gerar o `.exe`.

Sem garantia. Use por sua conta e risco.
