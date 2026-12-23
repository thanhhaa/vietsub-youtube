#!/usr/bin/env bash
# Chạy toàn bộ test: server chia nhiều phần chạy cùng lúc, extension chạy song song với server.
# Chỉ in dòng tổng kết; phần nào đỏ thì in 60 dòng cuối của log phần đó.
# Dùng: scripts/test-all.sh [số phần server, mặc định 3]
set -u
root="$(cd "$(dirname "$0")/.." && pwd)"
parts="${1:-3}"
case "$parts" in ''|*[!0-9]*|0) echo "Số phần phải là số nguyên dương" >&2; exit 2 ;; esac
logs="$(mktemp -d "${TMPDIR:-/tmp}/vietsub-test.XXXXXX")"
names=(); pids=()

cd "$root/server" || exit 2
# Tạo/cập nhật .venv trước một lần, tránh các phần cùng lúc cài đặt.
uv sync --frozen --quiet || { echo "uv sync lỗi" >&2; exit 2; }

for ((i = 0; i < parts; i++)); do
  files=()
  while IFS= read -r f; do files+=("$f"); done < <(find tests -name 'test_*.py' | sort | awk -v n="$parts" -v i="$i" 'NR % n == i')
  [ "${#files[@]}" -eq 0 ] && continue
  uv run --frozen pytest -q -p no:cacheprovider "${files[@]}" >"$logs/server-$i.log" 2>&1 &
  pids+=("$!"); names+=("server-$i")
done
(cd "$root/extension" && exec node --test) >"$logs/extension.log" 2>&1 &
pids+=("$!"); names+=("extension")

rc=0
for k in "${!pids[@]}"; do
  log="$logs/${names[$k]}.log"
  if wait "${pids[$k]}"; then state="XANH"; else state="ĐỎ"; rc=1; fi
  if [ "${names[$k]}" = extension ]; then
    sum="$(awk '/^(#|ℹ) (pass|fail) /{printf "%s %s  ", $2, $3}' "$log")"
  else
    sum="$(tail -n 1 "$log")"
  fi
  echo "$state  ${names[$k]}: $sum"
  [ "$state" = "ĐỎ" ] && tail -n 60 "$log"
done
echo "Log đầy đủ: $logs"
exit "$rc"
