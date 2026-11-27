#!/usr/bin/env bash
# Python riêng cho vietsub (remove-glossary-add-word-lookup, design D108).
#
# Keychain của macOS tin theo binary Python đọc mục, không theo dự án. Script này:
#   1. cài CPython do uv quản lý (theo server/.python-version) vào ~/.vietsub/python;
#   2. ký lại binary đó kiểu ad-hoc với identifier vietsub.python, để code hash khác mọi bản Python khác;
#   3. tạo lại server/.venv từ binary này rồi `uv sync`.
# Chạy lại được nhiều lần; nâng cấp Python = chạy lại script (macOS sẽ hỏi quyền Keychain lại một lần).
set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL_DIR="${HOME}/.vietsub/python"
IDENTIFIER="vietsub.python"

fail() { echo "Lỗi: $*" >&2; exit 1; }

[[ "$(uname -s)" == "Darwin" ]] || fail "script chỉ dành cho macOS."
command -v uv >/dev/null 2>&1 || fail "chưa có uv (https://docs.astral.sh/uv/)."
command -v codesign >/dev/null 2>&1 || fail "chưa có codesign (cài Xcode Command Line Tools: xcode-select --install)."
[[ -f "${SERVER_DIR}/.python-version" ]] || fail "thiếu ${SERVER_DIR}/.python-version."

VERSION="$(tr -d '[:space:]' < "${SERVER_DIR}/.python-version")"
[[ -n "${VERSION}" ]] || fail ".python-version rỗng."

echo "==> Cài Python ${VERSION} vào ${INSTALL_DIR}"
mkdir -p "${INSTALL_DIR}"
# --no-bin: không đặt lệnh python3.x vào ~/.local/bin. Nếu có, mọi script gọi python3.x trên PATH sẽ chạy
# đúng bản Python mà Keychain tin, mất tác dụng của việc tách riêng.
UV_PYTHON_INSTALL_DIR="${INSTALL_DIR}" uv python install --managed-python --no-bin "${VERSION}"

FOUND="$(UV_PYTHON_INSTALL_DIR="${INSTALL_DIR}" uv python find --managed-python "${VERSION}")"
PYTHON="$("${FOUND}" -c 'import os, sys; print(os.path.realpath(sys.executable))')"
case "${PYTHON}" in
  "${INSTALL_DIR}"/*) ;;
  *) fail "uv trả Python ngoài ${INSTALL_DIR}: ${PYTHON}" ;;
esac

echo "==> Ký lại ${PYTHON} (identifier ${IDENTIFIER})"
codesign --force --sign - --identifier "${IDENTIFIER}" "${PYTHON}"
codesign --verify "${PYTHON}"

echo "==> Tạo lại ${SERVER_DIR}/.venv"
cd "${SERVER_DIR}"
uv venv --clear --python "${PYTHON}" .venv
UV_PYTHON="${PYTHON}" uv sync

VENV_REAL="$(.venv/bin/python -c 'import os, sys; print(os.path.realpath(sys.executable))')"
[[ "${VENV_REAL}" == "${PYTHON}" ]] || fail ".venv đang dùng ${VENV_REAL}, không phải ${PYTHON}."

cat <<MSG

Xong: server dùng ${PYTHON}
- Khởi động lại server: uv run vietsub serve
- Lần đầu server đọc Keychain bằng Python mới, macOS có thể hỏi quyền cho mục "vietsub".
  Chỉ chọn "Always Allow" khi hộp hỏi hiện ngay sau lần chạy này và nhắc tới đường dẫn trên.
MSG
