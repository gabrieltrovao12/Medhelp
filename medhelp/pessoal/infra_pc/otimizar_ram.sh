#!/usr/bin/env bash
# Otimização de RAM (Linux Mint 22.3, 8 GB). Rodar com: sudo bash otimizar_ram.sh
# Reversível: o backup do zramswap fica em /etc/default/zramswap.bak
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Execute com sudo: sudo bash $0"; exit 1
fi

echo "[1/4] zram-tools: 50% da RAM (~4 GB) com zstd"
[[ -f /etc/default/zramswap && ! -f /etc/default/zramswap.bak ]] && cp /etc/default/zramswap /etc/default/zramswap.bak
cat > /etc/default/zramswap <<'EOF'
ALGO=zstd
PERCENT=50
PRIORITY=100
EOF

echo "[2/4] swappiness para zram (valores altos favorecem zram em vez de descartar cache)"
cat > /etc/sysctl.d/99-medhelp-ram.conf <<'EOF'
vm.swappiness=100
vm.page-cluster=0
vm.vfs_cache_pressure=50
EOF
sysctl --system >/dev/null

echo "[3/4] Reiniciando zram"
swapoff /dev/zram0 2>/dev/null || true
systemctl restart zramswap.service

echo "[4/4] earlyoom ativo (evita travamento total por falta de memória)"
systemctl enable --now earlyoom.service >/dev/null 2>&1 || true

echo; echo "=== Resultado ==="
swapon --show
free -h
sysctl vm.swappiness vm.page-cluster vm.vfs_cache_pressure
