# Guia de upgrade de RAM: Lenovo ThinkCentre M93p

## 1. Diagnóstico do computador

| Item | Valor (lido via `dmidecode` e SPD) |
|---|---|
| Modelo | Lenovo ThinkCentre M93p (placa "SHARKBAY", Haswell) |
| BIOS | FBKT53AUS |
| Tipo de memória | **DDR3 UDIMM**, non-ECC, 1333 MT/s |
| Slots | **4** (A-DIMM0, A-DIMM1, B-DIMM0, B-DIMM1), **todos ocupados** |
| Pentes atuais | 4 × 2 GB (Smart Modular `SH564568FH8N0QHSCG` ×3, `SH564568FH8N6PHSFG` ×1) |
| Total | 8 GB |
| Máximo suportado | **32 GB** (8 GB por slot) |
| Disco do sistema | SSD Kingston 120 GB (`/`), HD WDC 500 GB (dados) |

Não há slot livre: o upgrade exige **trocar** pentes.

## 2. Especificação obrigatória do pente

| Item | Compre | Evite |
|---|---|---|
| Geração | **DDR3** | DDR4 |
| Formato | **UDIMM de desktop, 240 pinos** | SO-DIMM (204 pinos), RDIMM, FB-DIMM |
| ECC | **non-ECC** | ECC/Registered (PC3-xxxxxE/R) |
| Voltagem | **1,5 V** | DDR3L 1,35 V (evite misturar) |
| Velocidade | **PC3-12800U (DDR3-1600)** | PC3-8500 |
| Tamanho por pente | 4 GB ou 8 GB | 16 GB (não suportado) |

> [!NOTE]
> O M93p **Tiny** usa SO-DIMM. Pelo SPD, os seus pentes são UDIMM, então a máquina é SFF ou torre.

## 3. Possibilidades

### A) Pentes de 4 GB

| Opção | Comprar | Total | Instalação |
|---|---|---|---|
| A1 | 2 × 4 GB (mantém 2 × 2 GB) | **12 GB** | 4+2 GB no Canal A e 4+2 GB no Canal B |
| A2 | 4 × 4 GB (troca todos) | **16 GB** | 4 GB em cada slot |

Organização aceita pelo Haswell: 1Rx8 (chips 4 Gb) ou 2Rx8 (chips 2 Gb).

### B) Pentes de 8 GB

| Opção | Comprar | Total | Instalação |
|---|---|---|---|
| B1 | 2 × 8 GB (remove os 2 GB) | **16 GB** | A-DIMM0 e B-DIMM0; 2 slots livres |
| B2 | 2 × 8 GB (mantém 2 × 2 GB) | **20 GB** | 8+2 GB em cada canal |
| B3 | 4 × 8 GB | **32 GB** | Exagero para o uso atual |

> [!WARNING]
> O Haswell lista suporte oficial a chips DDR3 de até 4 Gb. Pentes de 8 GB **1Rx8** costumam usar chips de 8 Gb e podem não ser reconhecidos. Prefira **8 GB 2Rx8** (16 chips).

## 4. Recomendação

- **Orçamento apertado:** A1 (2 × 4 GB, 12 GB).
- **Melhor custo-benefício:** B1 (2 × 8 GB 2Rx8, 16 GB), com 2 slots livres para chegar a 32 GB depois.

## 5. Checklist de compra

- [ ] Escrito **DDR3**
- [ ] **PC3-12800U** (1600 MHz)
- [ ] **UDIMM / Desktop** (240 pinos)
- [ ] **1,5 V** (não DDR3L)
- [ ] **non-ECC** (sem E/R no final)
- [ ] Em pentes de 8 GB: **2Rx8** ou 16 chips
- [ ] Mesmo modelo/marca nos dois pentes do mesmo canal
- [ ] Marcas seguras: Kingston, Crucial, Corsair, Samsung, SK Hynix, Micron

## 6. Instalação

1. Desligue, tire da tomada e segure o botão de ligar alguns segundos.
2. Descarregue a estática tocando a carcaça de metal.
3. Abra as travas, remova os pentes antigos e encaixe os novos até as travas fecharem.
4. Siga as cores dos slots do manual do M93p. Distribua um pente por canal primeiro.
5. Ligue e confira: `free -h` e `sudo dmidecode -t memory`.
6. Valide com **memtest86+**, no mínimo uma passada completa.
7. Misturar 1600 com os 2 GB antigos (1333) faz tudo rodar a **1333 MT/s**. A diferença é pequena.

Antes da troca, veja no site da Lenovo se há BIOS mais nova que `FBKT53AUS`.

## 7. Diagnóstico de consumo (antes das otimizações)

| Processo | Uso aprox. |
|---|---|
| Firefox (principal + `Isolated`) | ~2,3 GB |
| Antigravity (+ `language_server`) | ~1 GB |
| Obsidian | ~480 MB |
| R | ~150 MB |
| zram (256 MB, cheio) + swap em disco | 3,2 GB |

## 8. Otimizações

Execute [otimizar_ram.sh](file:///home/vvgfilhos/medhelp/pessoal/infra_pc/otimizar_ram.sh) com:

```bash
sudo bash /home/vvgfilhos/medhelp/pessoal/infra_pc/otimizar_ram.sh
```

O que ele faz:

| Ajuste | Antes | Depois |
|---|---|---|
| zram (zram-tools) | 256 MB, lz4 | ~4 GB (50% da RAM), zstd |
| `vm.swappiness` | 5 | 100 (zram é rápido) |
| `vm.page-cluster` | padrão | 0 |
| `vm.vfs_cache_pressure` | padrão | 50 |
| `earlyoom` | instalado | habilitado |

Para reverter: `sudo cp /etc/default/zramswap.bak /etc/default/zramswap && sudo rm /etc/sysctl.d/99-medhelp-ram.conf && sudo reboot`.

### Ajustes manuais (sem sudo)

- **Firefox:** instale Auto Tab Discard e, em `about:preferences#performance`, reduza o limite de processos de conteúdo.
- Feche o processo `R` quando não for usar.
- Reinicie o Antigravity de vez em quando.

> [!TIP]
> Mesmo com os pentes novos, a zram maior continua útil como colchão de segurança.
