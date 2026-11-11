#!/usr/bin/env bash
# 主力機 2026-11-06 起：E4 IQ4_XS 接續 → E4 MTP 條件（Q2_K_XL、n_max 4、三種預算）→ 關機。可隨時中止，重跑會接續。
set -uo pipefail
L=~/e4/slot_20261106.log
log() { echo "$(date -Is) $*" | tee -a "$L"; }
[ "$(nvidia-smi --query-gpu=display_active --format=csv,noheader)" = "Disabled" ] || { log "獨顯輸出未關閉，中止"; exit 1; }
[ -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)" ] || { log "GPU 上有其他程式，中止"; exit 1; }
trap 'log "收到中止訊號，不關機"; exit 130' INT TERM HUP
log "開始 E4 IQ4_XS（接續）"
~/e4/run_e4_batch.sh --root ~/e4/e4_main_iq4xs --quants "UD-IQ4_XS" --budgets "1024 4096 16384" --reps 2
log "E4 IQ4_XS 結束 rc=$?"
log "開始 E4 MTP 條件"
~/e4/run_e4_batch.sh --root ~/e4/e4_main_q2kxl_mtp4 --quants "UD-Q2_K_XL" --budgets "1024 4096 16384" --reps 2 --suffix _mtp4 \
  --extra "--spec-type draft-mtp --spec-draft-model /models/MTP/mtp-Qwen3.8-27B-Q4_0.gguf --spec-draft-n-max 4"
log "E4 MTP 條件結束 rc=$?"
log "全部完成，關機"
sleep 60
sudo -n systemctl poweroff || log "沒有免密碼關機權限，主力機維持開機"
