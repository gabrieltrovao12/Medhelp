# Relatório Técnico de Memória RAM — Lenovo ThinkCentre M93p

**Data do diagnóstico:** 05/12/2026  
**Sistema operacional:** Linux Mint (`x86_64`) `[CONFIRMADO NO PC]`  
**Modo de execução:** Somente leitura (nenhuma alteração em BIOS, arquivos de sistema, pacotes ou módulos do kernel).

> **Legenda de rastreabilidade:**
> - `[CONFIRMADO NO PC]` — obtido diretamente de comandos executados nesta máquina (`lscpu`, `free -h`, `dmidecode`, `lshw`, leitura direta do SPD em `/sys/bus/i2c/devices/0-005[0-3]/eeprom`).
> - `[CONFIRMADO EM FONTE]` — obtido de documentação oficial (Lenovo PSREF, Lenovo HMM, changelog oficial da BIOS Lenovo, Intel ARK, datasheet oficial Kingston).
> - `[INFERIDO]` — dedução técnica fundamentada (com raciocínio explícito).

---

## 1. Resumo executivo

Seu **Lenovo ThinkCentre M93p SFF Pro** (`i5-4570`, 4 slots 240-pin UDIMM, até 32 GB) está com **todos os 4 slots ocupados por 4 pentes Smart de 2 GB DDR3-1333 1,5 V** (total 8 GB; 3 pentes `1Rx8` e 1 pente antigo `2Rx8`) `[CONFIRMADO NO PC]`.  
A sua **Kingston `KVR16LN11/8` (8 GB DDR3L-1600 CL11 1,35 V / 1,5 V 2Rx8)** ainda não está instalada e é **100% compatível** com o PC `[CONFIRMADO EM FONTE]`.  
**O que comprar (recomendação direta):** compre **mais 1 pente de 8 GB DDR3L-1600 (PC3L-12800) ou DDR3-1600 (PC3-12800) UDIMM 240-pin, Non-ECC Unbuffered, CL11, 2Rx8** — idealmente outro **`Kingston KVR16LN11/8`** — e aposente os pentes Smart de 2 GB para rodar **16 GB (2× 8 GB) em Dual Channel simétrico a 1600 MT/s** nos slots `DIMM 2` e `DIMM 4` `[CONFIRMADO EM FONTE]` `[INFERIDO]`.  
Se quiser aproveitar parte dos Smart com a Kingston agora (sem gastar ou chegando a 20 GB), eles funcionam juntos a **1,5 V**, mas **derrubam a velocidade para 1333 MT/s** e exigem atenção ao balanceamento de canais e à exclusão do pente Smart mais antigo (`2Rx8`, 2010) `[CONFIRMADO NO PC]` `[INFERIDO]`.  
**Evite absolutamente:** memórias **SO-DIMM** (notebook), **ECC / Registered (RDIMM)**, pentes **1Rx8 de 8 GB de alta densidade** (incomuns/problemáticos em Haswell) e qualquer pente de 16 GB por módulo `[CONFIRMADO EM FONTE]`.

---

## 2. Ficha de cada pente atual

### 2.1. Inventário completo por slot

Os 4 slots estão ocupados (`4 × 2 GB = 8 GB`; `free -h` exibe `7,6 GiB` utilizáveis porque a GPU integrada Intel HD Graphics 4600 reserva parte da memória) `[CONFIRMADO NO PC]`.

> **Nota técnica sobre tensão no SMBIOS:** O PC usa **SMBIOS 2.7** (`dmidecode -t memory`), que ainda não incluía os campos de tensão mínima/configurada/máxima (introduzidos no SMBIOS 2.8) `[CONFIRMADO NO PC]`. A tensão nominal suportada por cada pente foi lida diretamente do **byte 6 do chip SPD** (`/sys/bus/i2c/devices/0-005[0-3]/eeprom`), onde `0x00` indica **somente 1,5 V (DDR3 padrão, sem suporte a 1,35 V / 1,25 V)** `[CONFIRMADO NO PC]`. A tensão configurada em operação (**1,5 V**) é `[INFERIDO]` porque tanto os 4 pentes quanto o IMC desktop do `i5-4570` exigem 1,5 V para DDR3 padrão.

> **Nota sobre fabricante no `dmidecode` e `lshw`:** Os pentes `0-0050` a `0-0052` gravam o JEDEC ID `0x01 0x94` (Banco 2, ID `0x14` com bit de paridade ímpar = **Smart Modular Technologies**), que a BIOS imprime como `0114` e o `lshw` traduz incorretamente como `AMD`. O pente `0-0053` (de 2010) grava `0x7F 0x94` (erro clássico de SPDs antigos da Smart que gravaram o byte de continuação literal `0x7F` em vez do contador `0x01`), impresso pela BIOS como `1214` `[CONFIRMADO NO PC]` `[INFERIDO]`.

| Campo | Slot 1 (`ChannelA-DIMM0` / `BANK 0`) | Slot 2 (`ChannelA-DIMM1` / `BANK 1`) | Slot 3 (`ChannelB-DIMM0` / `BANK 2`) | Slot 4 (`ChannelB-DIMM1` / `BANK 3`) |
| :--- | :--- | :--- | :--- | :--- |
| **Endereço SPD (I2C)** | `0-0050` `[CONFIRMADO NO PC]` | `0-0051` `[CONFIRMADO NO PC]` | `0-0052` `[CONFIRMADO NO PC]` | `0-0053` `[CONFIRMADO NO PC]` |
| **Status** | Ocupado `[CONFIRMADO NO PC]` | Ocupado `[CONFIRMADO NO PC]` | Ocupado `[CONFIRMADO NO PC]` | Ocupado `[CONFIRMADO NO PC]` |
| **Capacidade** | 2 GB (2048 MB) `[CONFIRMADO NO PC]` | 2 GB (2048 MB) `[CONFIRMADO NO PC]` | 2 GB (2048 MB) `[CONFIRMADO NO PC]` | 2 GB (2048 MB) `[CONFIRMADO NO PC]` |
| **Tipo** | DDR3 (PC3, **não** DDR3L) `[CONFIRMADO NO PC]` | DDR3 (PC3, **não** DDR3L) `[CONFIRMADO NO PC]` | DDR3 (PC3, **não** DDR3L) `[CONFIRMADO NO PC]` | DDR3 (PC3, **não** DDR3L) `[CONFIRMADO NO PC]` |
| **Formato** | DIMM (240-pin UDIMM) `[CONFIRMADO NO PC]` | DIMM (240-pin UDIMM) `[CONFIRMADO NO PC]` | DIMM (240-pin UDIMM) `[CONFIRMADO NO PC]` | DIMM (240-pin UDIMM) `[CONFIRMADO NO PC]` |
| **Buffering** | Unbuffered (UDIMM, byte 3 = `0x02`) `[CONFIRMADO NO PC]` | Unbuffered (UDIMM, byte 3 = `0x02`) `[CONFIRMADO NO PC]` | Unbuffered (UDIMM, byte 3 = `0x02`) `[CONFIRMADO NO PC]` | Unbuffered (UDIMM, byte 3 = `0x02`) `[CONFIRMADO NO PC]` |
| **ECC (Total × Data Width)** | Non-ECC (`64 bits` × `64 bits`) `[CONFIRMADO NO PC]` | Non-ECC (`64 bits` × `64 bits`) `[CONFIRMADO NO PC]` | Non-ECC (`64 bits` × `64 bits`) `[CONFIRMADO NO PC]` | Non-ECC (`64 bits` × `64 bits`) `[CONFIRMADO NO PC]` |
| **Velocidade nominal** | 1333 MT/s (PC3-10600, `tCK=1,500 ns`) `[CONFIRMADO NO PC]` | 1333 MT/s (PC3-10600, `tCK=1,500 ns`) `[CONFIRMADO NO PC]` | 1333 MT/s (PC3-10600, `tCK=1,500 ns`) `[CONFIRMADO NO PC]` | 1333 MT/s (PC3-10600, `tCK=1,500 ns`) `[CONFIRMADO NO PC]` |
| **Velocidade configurada** | 1333 MT/s `[CONFIRMADO NO PC]` | 1333 MT/s `[CONFIRMADO NO PC]` | 1333 MT/s `[CONFIRMADO NO PC]` | 1333 MT/s `[CONFIRMADO NO PC]` |
| **Tensão (Mín / Config / Máx)** | Nom. 1,5 V (SPD `0x00`) `[CONFIRMADO NO PC]` / Config. **1,5 V** `[INFERIDO]` / SMBIOS 2.7 não reporta | Nom. 1,5 V (SPD `0x00`) `[CONFIRMADO NO PC]` / Config. **1,5 V** `[INFERIDO]` / SMBIOS 2.7 não reporta | Nom. 1,5 V (SPD `0x00`) `[CONFIRMADO NO PC]` / Config. **1,5 V** `[INFERIDO]` / SMBIOS 2.7 não reporta | Nom. 1,5 V (SPD `0x00`) `[CONFIRMADO NO PC]` / Config. **1,5 V** `[INFERIDO]` / SMBIOS 2.7 não reporta |
| **Rank e organização** | **1Rx8** (1 rank, 8 chips de 2 Gb / 256 MB) `[CONFIRMADO NO PC]` | **1Rx8** (1 rank, 8 chips de 2 Gb / 256 MB) `[CONFIRMADO NO PC]` | **1Rx8** (1 rank, 8 chips de 2 Gb / 256 MB) `[CONFIRMADO NO PC]` | **2Rx8** (2 ranks, 16 chips de 1 Gb / 128 MB) `[CONFIRMADO NO PC]` |
| **Fabricante (Módulo / DRAM)** | Smart Modular (`0x01 0x94`) `[CONFIRMADO NO PC]` | Smart Modular (`0x01 0x94`) `[CONFIRMADO NO PC]` | Smart Modular (`0x01 0x94`) `[CONFIRMADO NO PC]` | Smart Modular (`0x7F 0x94` legado) `[CONFIRMADO NO PC]` `[INFERIDO]` |
| **Part Number** | `SH564568FH8N0QHSCG` `[CONFIRMADO NO PC]` | `SH564568FH8N0QHSCG` `[CONFIRMADO NO PC]` | `SH564568FH8N0QHSCG` `[CONFIRMADO NO PC]` | `SH564568FH8N6PHSFG` `[CONFIRMADO NO PC]` |
| **Número de Série (SPD / DMI)** | `027B1785` / `02122313` `[CONFIRMADO NO PC]` | `03A63854` / `03165684` `[CONFIRMADO NO PC]` | `04D45641` / `04218665` `[CONFIRMADO NO PC]` | `79810000` / `12120000` `[CONFIRMADO NO PC]` |
| **Data de fabricação (SPD)** | 2012, Semana 16 (`2012-W16`, loc `0x06`) `[CONFIRMADO NO PC]` | 2012, Semana 24 (`2012-W24`, loc `0x06`) `[CONFIRMADO NO PC]` | 2011, Semana 33 (`2011-W33`, loc `0x06`) `[CONFIRMADO NO PC]` | 2010, Semana 22 (`2010-W22`, loc `0x06`) `[CONFIRMADO NO PC]` |

### 2.2. Decodificação dos Part Numbers Smart Modular

A SMART Modular não disponibiliza mais datasheets públicos nem tabela oficial de decodificação para esses part numbers OEM legados (`SH564568...`). Portanto, **todos os parâmetros elétricos e de organização abaixo foram confirmados diretamente nos 256 bytes do SPD EEPROM** `[CONFIRMADO NO PC]`, enquanto a correspondência de cada bloco de letras do part number é `[INFERIDO]` pela comparação direta entre os dois módulos:

1. **`SH564568FH8N0QHSCG`** (3 unidades instaladas em `ChannelA-DIMM0`, `ChannelA-DIMM1`, `ChannelB-DIMM0`):
   - **Densidade por chip:** `2 Gb` (2048 Mb = 256 MB, organização 256M×8, 8 bancos, 15 linhas × 10 colunas) `[CONFIRMADO NO PC]`.
   - **Número de chips:** `8 chips` (Single-Sided / 1 face populada) `[CONFIRMADO NO PC]`.
   - **Classe / Tensão:** **PC3-10600U** (DDR3-1333, **1,5 V apenas** — NÃO é PC3L) `[CONFIRMADO NO PC]`.
   - **Rank:** **1Rx8** (Single Rank) `[CONFIRMADO NO PC]`.
   - **Latências JEDEC (SPD):**
     - A **1333 MT/s (`1,500 ns`)**: **CL9-9-9-24** (`tAA = 13,125 ns`, `tRCD = 13,125 ns`, `tRP = 13,125 ns`, `tRAS = 36,000 ns`, `tRC = 49,125 ns`, `tRFC = 160,000 ns`) `[CONFIRMADO NO PC]`.
     - A **1066 MT/s (`1,875 ns`)**: **CL7-7-7-20** `[CONFIRMADO NO PC]`.
     - CLs programáveis: `6, 7, 8, 9` `[CONFIRMADO NO PC]`.
   - **Atenção:** anúncios de lojas online listam erroneamente `SH564568FH8N0QHSCG` como "ECC". O SPD e o `dmidecode` **comprovam que o pente é Non-ECC (`64/64 bits`)** `[CONFIRMADO NO PC]`.

2. **`SH564568FH8N6PHSFG`** (1 unidade instalada em `ChannelB-DIMM1`):
   - **Densidade por chip:** `1 Gb` (1024 Mb = 128 MB, organização 128M×8, 8 bancos, 14 linhas × 10 colunas) `[CONFIRMADO NO PC]`.
   - **Número de chips:** `16 chips` (Dual-Sided / 8 chips por face) `[CONFIRMADO NO PC]`.
   - **Classe / Tensão:** **PC3-10600U** (DDR3-1333, **1,5 V apenas** — NÃO é PC3L) `[CONFIRMADO NO PC]`.
   - **Rank:** **2Rx8** (Dual Rank) `[CONFIRMADO NO PC]`.
   - **Latências JEDEC (SPD):**
     - A **1333 MT/s (`1,500 ns`)**: **CL9-9-9-24** (`tAA = 13,125 ns`, `tRCD = 13,125 ns`, `tRP = 13,125 ns`, `tRAS = 36,000 ns`, `tRC = 49,125 ns`, **`tRFC = 110,000 ns`** por usar chips de menor densidade 1 Gb) `[CONFIRMADO NO PC]`.
     - A **1066 MT/s (`1,875 ns`)**: **CL7-7-7-20** `[CONFIRMADO NO PC]`.
     - CLs programáveis: `6, 7, 8, 9` `[CONFIRMADO NO PC]`.

3. **Leitura comparativa dos blocos do Part Number `[INFERIDO]`:**
   - `SH` = SMART Modular, módulo UDIMM DDR3 desktop; `564568` = 2 GB (256M×64, 64-bit Non-ECC, chips ×8); `FH8` = DDR3 1,5 V, 8 bancos; `N0Q` vs `N6P` = diferencia o arranjo **1Rx8 (8× 2 Gb)** do **2Rx8 (16× 1 Gb)**; `HS` = DDR3-1333 CL9 (`PC3-10600`); `CG`/`FG` = revisão de PCB/die + RoHS (`G` = lead-free) `[INFERIDO]`.

### 2.3. Ficha do pente comprado (ainda fora do PC) — Kingston `KVR16LN11/8`

Como este módulo ainda não está instalado no PC, os dados abaixo vêm do **datasheet oficial da Kingston** (`VALUERAM1409-001.C00`, 05/10/2021): [Kingston KVR16LN11_8.pdf](https://www.kingston.com/datasheets/KVR16LN11_8.pdf) `[CONFIRMADO EM FONTE]`.

- **Capacidade:** 8 GB (1G × 64-bit) `[CONFIRMADO EM FONTE]`
- **Tipo / Classe:** DDR3L-1600 (`PC3L-12800`), **dual-voltage 1,35 V e 1,5 V** (`VDD` / `VDDQ` = 1,35 V e 1,5 V) `[CONFIRMADO EM FONTE]`
- **Formato / Buffering / ECC:** 240-pin UDIMM (desktop), Unbuffered, Non-ECC `[CONFIRMADO EM FONTE]`
- **Rank e organização (datasheet):** **2Rx8** (16 chips de 512M × 8-bit = 4 Gb cada, 8 bancos) `[CONFIRMADO EM FONTE]` *(nota do próprio datasheet: revisões físicas do mesmo part number podem variar combinação de DRAM ou altura do PCB entre 18,75 mm e 30,00 mm, mantendo compatibilidade — conferir na etiqueta física)*
- **Latências JEDEC:** DDR3-1600 **CL11-11-11** (`tRASmin = 35 ns`, `tRCmin = 48,125 ns`, `tRFCmin = 260 ns`); CLs programáveis `11, 10, 9, 8, 7, 6` (a 1333 MT/s opera em **CL9-9-9** `[INFERIDO]` pela latência nominal de ~13,125 ns) `[CONFIRMADO EM FONTE]`.

---

## 3. Especificações do PC (com fontes)

### 3.1. Identificação da máquina
- **Modelo / Chassi:** Lenovo ThinkCentre **M93p SFF Pro** (Small Form Factor Pro — desktop compacto com fonte interna, **usa pentes 240-pin UDIMM de desktop, NÃO SO-DIMM**) `[CONFIRMADO NO PC]` `[CONFIRMADO EM FONTE]`.
  - **Observação sobre Machine Type:** A etiqueta do gabinete informa `10A9-000WBP`, enquanto o SMBIOS da placa-mãe informa `Product Name: 10A8S22600` (`Serial: PE010ENF`) `[CONFIRMADO NO PC]`. Segundo o Manual de Manutenção e o PSREF da Lenovo, **tanto `10A8` quanto `10A9` são o mesmo modelo M93p SFF Pro** (Capítulo 9 do HMM: *machine types 10A2, 10A3, 10A8, 10A9, 10AH, 10AJ, 10AM, and 10AN*), com a mesma placa-mãe de 4 slots DDR3 UDIMM `[CONFIRMADO EM FONTE]`. A diferença indica provável troca de placa-mãe ou recondicionamento usando uma placa de `10A8` `[INFERIDO]`.
- **Placa-mãe / Chipset:** `LENOVO SHARKBAY` (plataforma Intel Shark Bay / chipset Intel Q87 Express) `[CONFIRMADO NO PC]` `[CONFIRMADO EM FONTE]`.
- **Processador:** **Intel Core i5-4570 @ 3,20 GHz** (Turbo até 3,60 GHz, 4 núcleos / 4 threads, arquitetura Haswell, Family 6 Model 60 Stepping 3, Socket FCLGA1150, 6 MB L3, Intel HD Graphics 4600) `[CONFIRMADO NO PC]` `[CONFIRMADO EM FONTE]`.
- **BIOS atual:** `LENOVO FBKT53AUS` (`09/27/2013`, revisão 1.53, EC 1.13, UEFI suportado) `[CONFIRMADO NO PC]`.

### 3.2. Especificações oficiais de memória do ThinkCentre M93p SFF Pro + i5-4570
- **Tipo físico e protocolo:** **DDR3 / DDR3L UDIMM 240 pinos** (desktop padrão) `[CONFIRMADO EM FONTE]`.
- **Velocidade máxima suportada:** **1600 MT/s (PC3-12800 / PC3L-12800)**; também aceita 1333 MT/s (PC3-10600) `[CONFIRMADO EM FONTE]`.
- **Tensão suportada:** **1,5 V** (padrão DDR3) e **DDR3L (1,35 V) operando a 1,5 V** na plataforma desktop Haswell — a Intel ARK especifica literalmente para o i5-4570: `DDR3-1333/1600, DDR3L-1333/1600 @ 1.5V` `[CONFIRMADO EM FONTE]`. Pentes DDR3L dual-voltage (como o `KVR16LN11/8`, certificado JEDEC para 1,35 V e 1,5 V) funcionam normalmente `[CONFIRMADO EM FONTE]`.
- **Número de slots e capacidades:** **4 slots 240-pin DIMM**, aceitando módulos de **2 GB, 4 GB ou 8 GB por slot**, até o **máximo total de 32 GB** (`dmidecode` tipo 16 também confirma `Maximum Capacity: 32 GB`, `Number Of Devices: 4`) `[CONFIRMADO NO PC]` `[CONFIRMADO EM FONTE]`.
- **ECC e Registered:** **NÃO aceita ECC nem Registered (RDIMM)**. Apenas **Non-ECC Unbuffered (UDIMM)** — confirmado pela Intel ARK (`ECC Memory Supported: No`), pelo HMM da Lenovo (`DDR3 UDIMMs`) e pelo `dmidecode` (`Error Correction Type: None`) `[CONFIRMADO NO PC]` `[CONFIRMADO EM FONTE]`.
- **Limites do processador (Intel ARK — Core i5-4570):**
  - Tipos de memória: `DDR3-1333/1600, DDR3L-1333/1600 @ 1.5V` `[CONFIRMADO EM FONTE]`
  - Capacidade máxima: `32 GB` `[CONFIRMADO EM FONTE]`
  - Canais de memória: `2` (Dual Channel, com suporte a **Intel Flex Memory Technology** para modo assimétrico) `[CONFIRMADO EM FONTE]`
  - Banda máxima teórica: `25,6 GB/s` (Dual Channel DDR3-1600) `[CONFIRMADO EM FONTE]`
  - Suporte a ECC: `Não` `[CONFIRMADO EM FONTE]`

### 3.3. Regras oficiais de ocupação de slots e Dual Channel (M93p SFF Pro — 10A8 / 10A9)
Conforme o **Hardware Maintenance Manual do ThinkCentre M83 e M93/p** (Capítulo 9, página 158 — específico para Machine Types `10A8` e `10A9`) `[CONFIRMADO EM FONTE]`:

| Quantidade de UDIMMs | `DIMM 1` | `DIMM 2` | `DIMM 3` | `DIMM 4` | Observação |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **1 UDIMM** | — | **X** | — | — | Single Channel |
| **2 UDIMMs** | — | **X (1º)** | — | **X (2º)** | **Dual Channel** (pares primários de cada canal) |
| **3 UDIMMs** | **X (3º)** | **X (1º)** | — | **X (2º)** | Flex Mode (assimétrico) |
| **4 UDIMMs** | **X (3º)** | **X (1º)**\* | **X (4º)** | **X (2º)** | Dual Channel (4 slots) |

*\*Nota: na tabela impressa da página 158 do PDF da Lenovo há um erro tipográfico mostrando "X, 2" em DIMM 2 na linha de 4 UDIMMs (em vez de "X, 1" como nas linhas de 2 e 3 UDIMMs).*  
*Mapeamento de canais:* Pela regra de 2 UDIMMs (`DIMM 2` + `DIMM 4` para Dual Channel) somada ao SMBIOS (`ChannelA-DIMM0/1` e `ChannelB-DIMM0/1`), **Canal A = `DIMM 1` + `DIMM 2`** e **Canal B = `DIMM 3` + `DIMM 4`** `[CONFIRMADO NO PC]` `[CONFIRMADO EM FONTE]` `[INFERIDO]`. *(Confirme a serigrafia `DIMM1–DIMM4` diretamente na placa-mãe ao abrir o gabinete.)*

### 3.4. Atualizações de BIOS relacionadas à memória
- **BIOS instalada:** `FBKT53AUS` (27/09/2013) `[CONFIRMADO NO PC]`.
- **Última BIOS oficial disponível:** `FBKTDFA` `[CONFIRMADO EM FONTE]`.
- **Análise do changelog oficial (`fbjydfusa.txt`):** Entre a `FBKT53A` e a `FBKTDFA` **não há nenhum item listado explicitamente como correção de compatibilidade de RAM/DIMM/MRC/SPD** `[CONFIRMADO EM FONTE]`. Contudo, existem diversas revisões marcadas apenas como *"Maintenance Release"*, correções de suspensão S3 (`FBKTDAA`), atualizações de microcode da CPU Haswell `306C3` (o stepping exato do seu i5-4570: `FBKT64A`, `FBKT90A`, `FBKTC9A`) e correções críticas de segurança (`CVE-2017-5715` / Spectre etc.) `[CONFIRMADO EM FONTE]`.
- **Recomendação prática:** Não é obrigatório atualizar a BIOS antes de testar a Kingston `KVR16LN11/8`, mas se ocorrer qualquer instabilidade ou falha de POST ao instalar pentes novos de 8 GB, atualizar da `FBKT53AUS` (2013) para a versão mais recente `FBKTDFA` é uma boa medida (fora do escopo somente leitura deste relatório).

### 3.5. Fontes oficiais consultadas
1. **Lenovo PSREF — ThinkCentre M93p SFF Pro (`10A8` / `10A9`):** [https://psref.lenovo.com/Product/ThinkCentre/ThinkCentre_M93p_SFF_Pro](https://psref.lenovo.com/Product/ThinkCentre/ThinkCentre_M93p_SFF_Pro)
2. **Lenovo ThinkCentre M83 and M93/p Hardware Maintenance Manual (HMM, Cap. 9 p. 158):** [https://download.lenovo.com/pccbbs/thinkcentre_pdf/m83m93p_hmm.pdf](https://download.lenovo.com/pccbbs/thinkcentre_pdf/m83m93p_hmm.pdf)
3. **Lenovo BIOS Changelog (`FBKT` até `FBKTDFA`):** [https://download.lenovo.com/pccbbs/thinkcentre_bios/fbjydfusa.txt](https://download.lenovo.com/pccbbs/thinkcentre_bios/fbjydfusa.txt)
4. **Intel ARK — Core i5-4570 (SKU 75043):** [https://www.intel.com/content/www/us/en/products/sku/75043/intel-core-i54570-processor-6m-cache-up-to-3-60-ghz.html](https://www.intel.com/content/www/us/en/products/sku/75043/intel-core-i54570-processor-6m-cache-up-to-3-60-ghz.html)
5. **Kingston Datasheet Oficial — `KVR16LN11/8` (`VALUERAM1409-001.C00`):** [https://www.kingston.com/datasheets/KVR16LN11_8.pdf](https://www.kingston.com/datasheets/KVR16LN11_8.pdf)

---

## 4. Tabela de compatibilidade

### 4.1. Compatibilidade pente a pente

| Pente | Compatível com o PC? | Compatível com os outros pentes? | Velocidade em que vai rodar | Tensão em que vai rodar | Risco | Justificativa |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Smart #1** `SH564568FH8N0QHSCG` (2 GB, 1Rx8, 2012-W16) `[CONFIRMADO NO PC]` | **Sim** `[CONFIRMADO NO PC]` | **Sim** com Smart #2/#3; **Condicional** com Kingston 8 GB `[INFERIDO]` | **1333 MT/s** (CL9) `[CONFIRMADO NO PC]` | **1,5 V** `[CONFIRMADO NO PC]` `[INFERIDO]` | **Baixo** (entre Smart) / **Médio** (misto com Kingston) | DDR3-1333 1,5 V Non-ECC UDIMM 1Rx8. Já opera estável no PC; misturado à Kingston derruba todo o sistema para 1333 MT/s e mistura chips 2 Gb + 4 Gb `[CONFIRMADO NO PC]` `[INFERIDO]`. |
| **Smart #2** `SH564568FH8N0QHSCG` (2 GB, 1Rx8, 2012-W24) `[CONFIRMADO NO PC]` | **Sim** `[CONFIRMADO NO PC]` | **Sim** com Smart #1/#3; **Condicional** com Kingston 8 GB `[INFERIDO]` | **1333 MT/s** (CL9) `[CONFIRMADO NO PC]` | **1,5 V** `[CONFIRMADO NO PC]` `[INFERIDO]` | **Baixo** (entre Smart) / **Médio** (misto com Kingston) | Idêntico ao Smart #1 em organização (`1Rx8`), chips (8× 2 Gb) e timings JEDEC (`9-9-9-24`, `tRFC=160 ns`) `[CONFIRMADO NO PC]`. |
| **Smart #3** `SH564568FH8N0QHSCG` (2 GB, 1Rx8, 2011-W33) `[CONFIRMADO NO PC]` | **Sim** `[CONFIRMADO NO PC]` | **Sim** com Smart #1/#2; **Condicional** com Kingston 8 GB `[INFERIDO]` | **1333 MT/s** (CL9) `[CONFIRMADO NO PC]` | **1,5 V** `[CONFIRMADO NO PC]` `[INFERIDO]` | **Baixo** (entre Smart) / **Médio** (misto com Kingston) | Mesmo part number e SPD dos Smart #1 e #2; bom candidato se você precisar manter um par de 2 GB idênticos `[CONFIRMADO NO PC]`. |
| **Smart #4** `SH564568FH8N6PHSFG` (2 GB, **2Rx8**, 2010-W22) `[CONFIRMADO NO PC]` | **Sim** `[CONFIRMADO NO PC]` | **Baixa afinidade** com Kingston 8 GB `[INFERIDO]` | **1333 MT/s** (CL9) `[CONFIRMADO NO PC]` | **1,5 V** `[CONFIRMADO NO PC]` `[INFERIDO]` | **Médio-Alto** (se misturado com Kingston) | Pente mais antigo (2010), **2Rx8** com 16 chips de 1 Gb (`tRFC=110 ns`) e SPD com JEDEC ID legado (`0x7F 0x94`). **Deve ser o primeiro a ser removido** ao fazer upgrade `[CONFIRMADO NO PC]` `[INFERIDO]`. |
| **Kingston** `KVR16LN11/8` (8 GB, **DDR3L-1600**, 2Rx8, CL11) `[CONFIRMADO EM FONTE]` | **Sim** `[CONFIRMADO EM FONTE]` | **Sim** com outra 8 GB DDR3L/DDR3-1600; **Condicional** com Smart `[INFERIDO]` | **1600 MT/s** (CL11) sozinha/com pares 1600; **1333 MT/s** (CL9) se misturada aos Smart `[CONFIRMADO EM FONTE]` `[INFERIDO]` | **1,5 V** na placa desktop Haswell (suporta 1,35 V e 1,5 V por padrão JEDEC) `[CONFIRMADO EM FONTE]` | **Muito baixo** (sozinha ou em par igual) / **Médio** (mista com Smart) | 100% dentro do limite de 8 GB/slot, 2Rx8 (16× 4 Gb), Non-ECC UDIMM, dual-voltage 1,35 V/1,5 V e CL programável 6–11 `[CONFIRMADO EM FONTE]`. |

### 4.2. Análise técnica aprofundada

1. **Convivência Kingston DDR3L 1600 + Smart 2 GB 1333:**
   - **Velocidade efetiva:** O controlador de memória do `i5-4570` nivela todos os módulos pelo mais lento. Qualquer combinação que inclua um pente Smart de 1333 MT/s fará **toda a RAM (incluindo a Kingston)** rodar a **1333 MT/s (CL9-9-9)** `[CONFIRMADO EM FONTE]` `[INFERIDO]`. A Kingston `KVR16LN11/8` suporta CL9 nativamente segundo seu datasheet (`Programmable CAS Latency: 11, 10, 9, 8, 7, 6`) `[CONFIRMADO EM FONTE]`.
   - **Tensão aplicada pela placa:** Todos os 4 slots DDR3 compartilham a mesma linha de alimentação (`VDDQ`). Como o `i5-4570` desktop especifica `DDR3L-1333/1600 @ 1.5V` e os Smart operam exclusivamente a `1,5 V`, a placa aplicará **1,5 V** a todos os pentes `[CONFIRMADO EM FONTE]` `[INFERIDO]`. Isso é **seguro** para a `KVR16LN11/8`, pois seu datasheet oficial certifica operação contínua tanto em **1,35 V** quanto em **1,5 V** `[CONFIRMADO EM FONTE]`.
   - **Estabilidade:** Funciona na maioria dos casos em placas Intel Q87, **porém** misturar 3 densidades diferentes de chip (`4 Gb` na Kingston + `2 Gb` nos Smart 1Rx8 + `1 Gb` no Smart 2Rx8) e `tRFC` distintos (`260 ns` vs `160 ns` vs `110 ns`) aumenta a chance de o treinamento de memória (MRC) falhar no POST ou gerar instabilidade sob carga `[INFERIDO]`. Se misturar, **retire obrigatoriamente o Smart #4 (`SH564568FH8N6PHSFG`, 2Rx8, 2010)** `[INFERIDO]`.
   - **Dual Channel com capacidades diferentes (Intel Flex Memory Technology):** O `i5-4570` possui **Intel Flex Mode** `[CONFIRMADO EM FONTE]`:
     - Exemplo **12 GB** (`DIMM 2` = Kingston 8 GB no Canal A; `DIMM 4` + `DIMM 3` = 2× 2 GB Smart no Canal B): os primeiros **8 GB** (4 GB do Canal A + 4 GB do Canal B) rodam em **Dual Channel**, e os **4 GB restantes** da Kingston rodam em **Single Channel** `[CONFIRMADO EM FONTE]` `[INFERIDO]`.
     - Exemplo **14 GB** (`DIMM 2` = Kingston 8 GB + `DIMM 1` = Smart 2 GB = 10 GB no Canal A; `DIMM 4` + `DIMM 3` = 2× 2 GB Smart = 4 GB no Canal B): apenas **8 GB** rodam em Dual Channel e **6 GB** em Single Channel `[INFERIDO]`.
     - **Atenção importante:** Se você instalar apenas **1× Kingston 8 GB sozinha** em `DIMM 2`, terá **8 GB em Single Channel a 1600 MT/s** (metade da largura de banda do Dual Channel). Nesse caso específico — **enquanto não chega um segundo pente de 8 GB** — usar **12 GB** (`8 GB` no `DIMM 2` + `2× 2 GB Smart 1Rx8` em `DIMM 4` e `DIMM 3`) entrega **mais capacidade (12 GB vs 8 GB)** e **Dual Channel nos primeiros 8 GB** (em 1333 MT/s), o que na prática de uso diário no Linux Mint é superior a 8 GB Single Channel `[INFERIDO]`.

2. **Em quais slots cada pente deve ficar:**
   - **2 pentes iguais (ex.: 2× 8 GB Kingston — ideal):** **`DIMM 2`** (Canal A) e **`DIMM 4`** (Canal B) `[CONFIRMADO EM FONTE]`.
   - **Temporariamente (1× Kingston 8 GB + 2× Smart 2 GB 1Rx8 = 12 GB):**
     - Canal A: **`DIMM 2`** = Kingston 8 GB (`DIMM 1` vazio).
     - Canal B: **`DIMM 4`** = Smart 2 GB `1Rx8`, **`DIMM 3`** = Smart 2 GB `1Rx8`.
     - *(Motivo: maximiza a porção simétrica — 4 GB no Canal B casando com 4 GB do Canal A = 8 GB em Dual Channel — e deixa o pente mais antigo `2Rx8` de fora `[INFERIDO]`.)*
   - **4 pentes mistos (2× 8 GB + 2× 2 GB Smart 1Rx8 = 20 GB):**
     - Canal A: **`DIMM 2`** = 8 GB, **`DIMM 1`** = 2 GB Smart `1Rx8` (total 10 GB).
     - Canal B: **`DIMM 4`** = 8 GB, **`DIMM 3`** = 2 GB Smart `1Rx8` (total 10 GB).
     - *(Resultado: 20 GB em **Dual Channel 100% simétrico**, porém limitado a 1333 MT/s `[INFERIDO]`.)*

3. **Vale a pena manter os Smart de 2 GB ou substituí-los?**
   - **Compensa substituí-los.** Pentes de 2 GB DDR3-1333 têm 14–16 anos de fabricação (`2010–2012`), ocupam slots valiosos por pouquíssima capacidade, impedem a placa de operar em **1600 MT/s** e obrigam a misturar densidades/ranks diferentes `[CONFIRMADO NO PC]` `[INFERIDO]`. Um segundo pente de **8 GB DDR3L-1600** resolve tudo de vez (16 GB Dual Channel simétrico a 1600 MT/s). Guarde os 3 Smart `1Rx8` apenas como reserva de diagnóstico (ou para uso temporário de 12 GB até o segundo pente chegar).

---

## 5. Cenários de compra e recomendação final

### 5.1. Especificação exata a procurar na compra
- **Tipo:** `DDR3L` (**PC3L-12800**, dual-voltage `1,35 V / 1,5 V` — preferível por casar 100% com sua Kingston) **ou** `DDR3` (`PC3-12800`, `1,5 V`) `[CONFIRMADO EM FONTE]`
- **Formato físico:** **UDIMM 240 pinos** (memória de desktop / computador de mesa) `[CONFIRMADO EM FONTE]`
- **Buffering e ECC:** **Non-ECC, Unbuffered** (`U` no código JEDEC, ex.: `PC3L-12800U` ou `PC3-12800U`) `[CONFIRMADO EM FONTE]`
- **Velocidade e latência:** **1600 MHz (1600 MT/s), CL11** (`11-11-11`) `[CONFIRMADO EM FONTE]`
- **Capacidade por pente:** **8 GB** (recomendado) ou **4 GB** (máximo suportado pela placa: 8 GB/slot) `[CONFIRMADO EM FONTE]`
- **Rank e organização:** Para pentes de **8 GB**, dê preferência absoluta a **`2Rx8`** (16 chips de 4 Gb, 8 por face), idêntico à sua `KVR16LN11/8`; para pentes de **4 GB**, **`1Rx8`** ou **`2Rx8`** funcionam no Haswell (`i5-4570` suporta chips de até 4 Gb em 8 GB `2Rx8` e 4 GB `1Rx8`) `[CONFIRMADO EM FONTE]` `[INFERIDO]`.

### 5.2. O que EVITAR terminantemente
- ❌ **SO-DIMM (204 pinos):** é de notebook / M93p **Tiny** — fisicamente não encaixa no M93p SFF Pro `[CONFIRMADO EM FONTE]`.
- ❌ **ECC / Registered / Buffered (`RDIMM`, `LRDIMM`, `PC3-12800R`, `PC3-12800E`):** incompatível com o Core i5-4570 e chipset Q87 `[CONFIRMADO EM FONTE]`.
- ❌ **Pentes de 16 GB por módulo:** excedem o limite de 8 GB por slot do M93p / i5-4570 `[CONFIRMADO EM FONTE]`.
- ❌ **Pentes de 8 GB `1Rx8` (8 chips de 8 Gb) ou `1Rx16`:** densidade de chip de 8 Gb não é padrão para DDR3 Haswell e frequentemente não dá vídeo `[INFERIDO]`.
- ❌ **Memórias "AMD Only" (chips ×4 / alta densidade de servidor reembalados):** comuns em marketplaces baratos — incompatíveis com controladores Intel Core `[INFERIDO]`.
- ❌ **DDR3-1333 (PC3-10600) em compra nova:** só faz sentido se estiver muito mais barata e você aceitar perder os 1600 MT/s; em geral custa o mesmo que 1600 MT/s.

### 5.3. Comparativo dos 3 cenários

| Critério | Cenário A: Manter base Smart + pentes compatíveis (sem usar a Kingston) | Cenário B: Combinar Smart + Kingston + 1 pente novo de 8 GB | Cenário C (RECOMENDADO): Padronizar em pentes iguais à Kingston |
| :--- | :--- | :--- | :--- |
| **O que comprar** | 2× 4 GB DDR3-1333/1600 UDIMM Non-ECC (1,5 V ou DDR3L) | **1× 8 GB** DDR3L-1600 CL11 2Rx8 (ex.: `KVR16LN11/8`) | **1× 8 GB** DDR3L-1600 CL11 2Rx8 (ex.: `KVR16LN11/8`) *(ou +3× p/ 32 GB)* |
| **O que manter dos atuais** | 2× 2 GB Smart `1Rx8` (retirar 1× `1Rx8` e o `2Rx8` de 2010) | Kingston 8 GB + 2× 2 GB Smart `1Rx8` (retirar 1× `1Rx8` e o `2Rx8` de 2010) | Apenas a **Kingston 8 GB** (aposentar os 4 Smart de 2 GB) |
| **Capacidade total** | **12 GB** (`4+2` / `4+2`) | **20 GB** (`8+2` / `8+2`) | **16 GB** (`8` / `8`) *(expansível p/ 32 GB depois)* |
| **Velocidade final** | **1333 MT/s** (CL9) | **1333 MT/s** (CL9) | **1600 MT/s** (CL11 — velocidade máxima do PC) |
| **Dual Channel** | Simétrico (12 GB) | Simétrico (20 GB) | **Simétrico (16 GB) na banda máxima (25,6 GB/s)** |
| **Configuração de slots** | `DIMM 2`/`DIMM 4`: 4 GB; `DIMM 1`/`DIMM 3`: 2 GB Smart | `DIMM 2`/`DIMM 4`: 8 GB; `DIMM 1`/`DIMM 3`: 2 GB Smart | **`DIMM 2` e `DIMM 4`**: 8 GB (`DIMM 1` e `DIMM 3` livres) |
| **Prós** | Aproveita 2 Smart; Dual Channel simétrico. | Maior capacidade (20 GB) gastando o mesmo que o Cenário C; Dual Channel simétrico. | Máxima velocidade (1600 MT/s), menor risco de instabilidade, menor carga elétrica no IMC (2 slots), 2 slots livres p/ futuro upgrade a 32 GB. |
| **Contras** | **Desperdiça a Kingston 8 GB já comprada**; trava em 1333 MT/s; 4 slots cheios. | **Cai para 1333 MT/s**; mistura marcas/densidades (4 Gb + 2 Gb) em 4 slots (risco moderado de instabilidade/POST). | 4 GB a menos que o Cenário B (16 GB vs 20 GB), embora 16 GB já atenda com folga a maioria dos usos no Linux Mint. |
| **Custo-benefício** | **Ruim** (compra 2 pentes e ignora o de 8 GB já pago). | **Bom** apenas se você usar >15 GB de RAM com frequência (VMs/Docker/datasets pesados). | **Excelente (melhor escolha geral)** — compra apenas 1 pente de 8 GB. |

### 5.4. Recomendação final
- **Escolha principal: Cenário C (2× 8 GB = 16 GB @ 1600 MT/s).** Compre **1 pente idêntico (`Kingston KVR16LN11/8`)** ou equivalente 8 GB DDR3L-1600 CL11 2Rx8, instale os dois em **`DIMM 2` e `DIMM 4`** e retire os 4 pentes Smart de 2 GB.
- **Alternativa sem custo extra:** Se você comprar esse mesmo 1 pente de 8 GB e, no futuro, perceber que 16 GB estão no limite, você pode **testar o Cenário B (20 GB)** adicionando **2 dos pentes Smart `1Rx8` (`SH564568FH8N0QHSCG`)** em `DIMM 1` e `DIMM 3` (mantendo fora o `2Rx8` de 2010) e rodar um teste de estabilidade (`memtest86+`), ciente de que a velocidade cairá para 1333 MT/s.

### 5.5. Exemplos de Part Numbers compatíveis (conferir antes de comprar)
> ⚠️ **Aviso importante:** Os códigos abaixo são **exemplos de referência de fabricantes conhecidos** (`[CONFIRMADO EM FONTE]`). Antes de comprar (especialmente usados ou em marketplaces), **confira na etiqueta/anúncio** se é exatamente **UDIMM 240 pinos, Non-ECC, Unbuffered, 2Rx8 (para 8 GB), 1600 MHz CL11** — evite falsificações e confira política de devolução.

- **8 GB DDR3L-1600 (`PC3L-12800U`, 1,35 V / 1,5 V, 2Rx8, CL11) — prioridade máxima (mesma tensão/perfil da sua Kingston):**
  - **Kingston ValueRAM:** `KVR16LN11/8` *(opção ideal — idêntica à que você já comprou)* `[CONFIRMADO EM FONTE]`
  - **Crucial (Micron):** `CT102464BD160B` `[CONFIRMADO EM FONTE]`
  - **SK Hynix:** `HMT41GU6AFR8A-PB` `[CONFIRMADO EM FONTE]`
- **8 GB DDR3-1600 (`PC3-12800U`, 1,5 V, 2Rx8, CL11) — também compatível (rodará a 1,5 V junto com a `KVR16LN11/8`):**
  - **Kingston ValueRAM:** `KVR16N11/8` `[CONFIRMADO EM FONTE]`
  - **Samsung:** `M378B1G73QH0-CK0` `[CONFIRMADO EM FONTE]`
- **4 GB DDR3L/DDR3-1600 (`PC3L/PC3-12800U`, 1Rx8, CL11) — apenas caso opte pelo Cenário A:**
  - **Kingston ValueRAM:** `KVR16LN11/4` `[CONFIRMADO EM FONTE]`
  - **Crucial (Micron):** `CT51264BD160B` `[CONFIRMADO EM FONTE]`
  - **Samsung:** `M378B5173QH0-CK0` `[CONFIRMADO EM FONTE]`

---

## 6. Comandos executados e saídas relevantes

### 6.1. `lscpu` (trecho relevante)
```text
Arquitetura:                  x86_64
CPU(s):                       4
ID de fornecedor:             GenuineIntel
Nome do modelo:               Intel(R) Core(TM) i5-4570 CPU @ 3.20GHz
Família da CPU:               6
Modelo:                       60
Thread(s) per núcleo:         1
Núcleo(s) por soquete:        4
Step:                         3
CPU MHz máx.:                 3600,0000
L3:                           6 MiB (1 instância)
```

### 6.2. `free -h`
```text
               total       usada       livre    compart.  buff/cache  disponível
Mem.:          7,6Gi       6,2Gi       603Mi       896Mi       2,0Gi       1,4Gi
Swap:           16Gi       3,2Gi        13Gi
```

### 6.3. `sudo dmidecode -t system`, `-t baseboard`, `-t bios` (trechos relevantes)
```text
System Information
	Manufacturer: LENOVO
	Product Name: 10A8S22600
	Version: ThinkCentre M93p
	Serial Number: PE010ENF
	SKU Number: LENOVO_PN_10A8S22600

Base Board Information
	Manufacturer: LENOVO
	Product Name: SHARKBAY
	Version: NOK

BIOS Information
	Vendor: LENOVO
	Version: FBKT53AUS
	Release Date: 09/27/2013
	BIOS Revision: 1.53
	Firmware Revision: 1.13
```

### 6.4. `sudo dmidecode -t memory` (resumo dos Handles `0x0041`, `0x0042`, `0x0045`, `0x0047`, `0x0049`)
```text
SMBIOS 2.7 present.

Physical Memory Array (Handle 0x0041)
	Error Correction Type: None
	Maximum Capacity: 32 GB
	Number Of Devices: 4

ChannelA-DIMM0 (BANK 0): 2 GB | DIMM | DDR3 | 64/64 bits | Speed: 1333 MT/s | Config: 1333 MT/s | Mfg: 0114 | S/N: 02122313 | P/N: SH564568FH8N0QHSCG | Rank: 1
ChannelA-DIMM1 (BANK 1): 2 GB | DIMM | DDR3 | 64/64 bits | Speed: 1333 MT/s | Config: 1333 MT/s | Mfg: 0114 | S/N: 03165684 | P/N: SH564568FH8N0QHSCG | Rank: 1
ChannelB-DIMM0 (BANK 2): 2 GB | DIMM | DDR3 | 64/64 bits | Speed: 1333 MT/s | Config: 1333 MT/s | Mfg: 0114 | S/N: 04218665 | P/N: SH564568FH8N0QHSCG | Rank: 1
ChannelB-DIMM1 (BANK 3): 2 GB | DIMM | DDR3 | 64/64 bits | Speed: 1333 MT/s | Config: 1333 MT/s | Mfg: 1214 | S/N: 12120000 | P/N: SH564568FH8N6PHSFG | Rank: 2
```

### 6.5. `sudo lshw -class memory` (trecho relevante)
```text
*-memory
     tamanho: 8GiB
   *-bank:0  produto: SH564568FH8N0QHSCG | fabricante: AMD  | serial: 02122313 | slot: ChannelA-DIMM0 | tamanho: 2GiB | largura: 64 bits | clock: 1333MHz
   *-bank:1  produto: SH564568FH8N0QHSCG | fabricante: AMD  | serial: 03165684 | slot: ChannelA-DIMM1 | tamanho: 2GiB | largura: 64 bits | clock: 1333MHz
   *-bank:2  produto: SH564568FH8N0QHSCG | fabricante: AMD  | serial: 04218665 | slot: ChannelB-DIMM0 | tamanho: 2GiB | largura: 64 bits | clock: 1333MHz
   *-bank:3  produto: SH564568FH8N6PHSFG | fabricante: 1214 | serial: 12120000 | slot: ChannelB-DIMM1 | tamanho: 2GiB | largura: 64 bits | clock: 1333MHz
```

### 6.6. Leitura direta dos 4 chips SPD (`/sys/bus/i2c/devices/0-005[0-3]/eeprom`, somente leitura via driver `at24` já carregado)
```text
0-0050: DDR3 UDIMM | 1.5V only (byte6=0x00) | 2 GB | 1Rx8 (8 chips x 2048 Mb) | 64/64-bit Non-ECC | tCK=1.500ns (DDR3-1333) | CL9-9-9-24 (tRFC=160ns) | Smart Modular [0x01 0x94] | P/N: SH564568FH8N0QHSCG | S/N: 027B1785 | 2012-W16
0-0051: DDR3 UDIMM | 1.5V only (byte6=0x00) | 2 GB | 1Rx8 (8 chips x 2048 Mb) | 64/64-bit Non-ECC | tCK=1.500ns (DDR3-1333) | CL9-9-9-24 (tRFC=160ns) | Smart Modular [0x01 0x94] | P/N: SH564568FH8N0QHSCG | S/N: 03A63854 | 2012-W24
0-0052: DDR3 UDIMM | 1.5V only (byte6=0x00) | 2 GB | 1Rx8 (8 chips x 2048 Mb) | 64/64-bit Non-ECC | tCK=1.500ns (DDR3-1333) | CL9-9-9-24 (tRFC=160ns) | Smart Modular [0x01 0x94] | P/N: SH564568FH8N0QHSCG | S/N: 04D45641 | 2011-W33
0-0053: DDR3 UDIMM | 1.5V only (byte6=0x00) | 2 GB | 2Rx8 (16 chips x 1024 Mb)| 64/64-bit Non-ECC | tCK=1.500ns (DDR3-1333) | CL9-9-9-24 (tRFC=110ns) | Smart Modular [0x7F 0x94] | P/N: SH564568FH8N6PHSFG | S/N: 79810000 | 2010-W22
```

---

## 7. O que não consegui confirmar e o que preciso que você verifique

1. **Etiqueta física da sua Kingston `KVR16LN11/8` (pendente):** Como ela ainda não foi instalada no PC, não pude ler o SPD do seu exemplar específico. O datasheet oficial da Kingston contém a nota *"The module defined in this data sheet is one of several configurations available under this part number"*. Peço que verifique (ou envie foto) da etiqueta e conte se há **16 chips (8 de cada lado = `2Rx8`)** e se o código impresso é realmente `KVR16LN11/8` (`1.35V`, `240-pin UDIMM`).
2. **Serigrafia exata dos slots (`DIMM1`, `DIMM2`, `DIMM3`, `DIMM4`) na placa-mãe:** O `dmidecode` usa os rótulos `ChannelA-DIMM0/1` e `ChannelB-DIMM0/1`, enquanto o manual da Lenovo usa `DIMM 1` a `DIMM 4`. Ao abrir o gabinete SFF Pro, confira os números gravados na placa-mãe ao lado dos slots (e as cores das travas) para instalar o par de 8 GB em **`DIMM 2` e `DIMM 4`**. Depois de ligar o PC, rode `sudo dmidecode -t memory` para confirmar que um pente aparece em `ChannelA` e o outro em `ChannelB`.
3. **Tensão medida em tempo real nos slots:** Como a BIOS expõe **SMBIOS 2.7**, o `dmidecode` não informa a tensão configurada/medida. O valor de **1,5 V** foi inferido a partir do SPD dos 4 pentes Smart (`1,5 V only`) e da especificação Intel ARK do `i5-4570`. Se quiser confirmar visualmente, verifique na tela de informações da BIOS/UEFI ao reiniciar.
4. **Fabricante real das pastilhas DRAM nos pentes Smart:** A SMART gravou seu próprio JEDEC ID (`Smart Modular`) também no campo de fabricante de DRAM do SPD (bytes 148–149). Para saber se os chips soldados são Samsung, Hynix, Micron ou Elpida, só olhando a inscrição gravada nos próprios chips pretos ao retirar os pentes — informação meramente informativa, sem impacto na decisão de compra.
5. **Divergência `10A9-000WBP` (etiqueta do gabinete) vs `10A8S22600` (SMBIOS):** Não interfere na compatibilidade de RAM (ambos são M93p SFF Pro com a mesma placa-mãe de 4 slots UDIMM), mas vale registrar para quando for baixar drivers ou BIOS no site da Lenovo (a família de BIOS `FBKT` é a mesma para ambos).

