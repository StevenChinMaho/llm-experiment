#!/usr/bin/env bash
# 主力機 2026-11-05 時段：MTP 掃描（IQ4_XS、Q2_K_XL）→ E4 IQ4_XS，12:50 自動收工。
set -uo pipefail
L=~/e4/slot_20261105.log
log() { echo "$(date -Is) $*" | tee -a "$L"; }
[ "$(nvidia-smi --query-gpu=display_active --format=csv,noheader)" = "Disabled" ] || { log "獨顯輸出未關閉，中止"; exit 1; }
[ -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)" ] || { log "GPU 上有其他程式，中止"; exit 1; }
log "開始 MTP 掃描 IQ4_XS"
~/mtptools/run_mtp.sh --models-dir /nvme477/llama/models --model Qwen3.8-27B-UD-IQ4_XS.gguf --out ~/mtp/mtp_main_iq4xs_20261105 --nmax "1 2 3 4 6"
log "開始 MTP 掃描 Q2_K_XL"
~/mtptools/run_mtp.sh --models-dir /nvme477/llama/models --model Qwen3.8-27B-UD-Q2_K_XL.gguf --out ~/mtp/mtp_main_q2kxl_20261105 --nmax "1 2 3 4 6"
log "開始 E4 IQ4_XS"
~/e4/run_e4_batch.sh --root ~/e4/e4_main_iq4xs --quants "UD-IQ4_XS" --budgets "1024 4096 16384" --reps 2 --until 12:50
log "時段結束 rc=$?"
