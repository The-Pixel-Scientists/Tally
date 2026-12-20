; SPDX-License-Identifier: AGPL-3.0-or-later
; Hooks for Tally's NSIS installer (see tauri.conf.json).
;
; Tauri's installer closes a running Tally.exe before it copies files. The
; engine is a separate python.exe from $INSTDIR\pyembed; it exits on its own
; when Tally closes, but stop any that is still there so no file of the
; bundled Python is held open during an upgrade or uninstall.

!macro TALLY_STOP_ENGINE
  nsExec::Exec `powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "Get-Process -ErrorAction SilentlyContinue | Where-Object { $$_.Path -like '$INSTDIR\pyembed\*' } | Stop-Process -Force -ErrorAction SilentlyContinue"`
  Pop $0
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro TALLY_STOP_ENGINE
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro TALLY_STOP_ENGINE
!macroend
