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

; Version 0.1.1 and earlier were called Tally, and Tauri's installer finds an
; older copy by its name. Take that copy out first: left in place, it would
; offer the same update again, and uninstalling it later would take this one
; out of "Open with". People's files are not in its folder and stay. Other
; programs are called Tally too, so only a folder with our pyembed counts.
!macro TALLY_REMOVE_FORMER
  Push $R0
  Push $R1
  ReadRegStr $R0 SHCTX "Software\Microsoft\Windows\CurrentVersion\Uninstall\Tally" "InstallLocation"
  StrCpy $R1 $R0 1
  ${If} $R1 == "$\""
    StrCpy $R0 $R0 -1 1
  ${EndIf}
  ${If} $R0 != ""
  ${AndIf} ${FileExists} "$R0\pyembed\*.*"
  ${AndIf} ${FileExists} "$R0\uninstall.exe"
    ; _?= keeps it in its folder, so that ExecWait waits for the end of it
    ExecWait '"$R0\uninstall.exe" /S _?=$R0' $R1
    ${If} $R1 = 0
      Delete "$R0\uninstall.exe"
      RMDir /r "$R0\pyembed"
      RMDir "$R0"
      ; An update makes no shortcuts, because it expects to find the old ones
      StrCpy $UpdateMode 0
    ${EndIf}
    SetOutPath $INSTDIR
  ${EndIf}
  Pop $R1
  Pop $R0
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro TALLY_STOP_ENGINE
  !insertmacro TALLY_REMOVE_FORMER
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro TALLY_STOP_ENGINE
!macroend

; Offer Tally in Explorer's "Open with" list for the data files it reads,
; without taking over what opens them by default (#167). Tauri's own file
; associations would make Tally the default for .csv and .xlsx, so the data
; formats are left out of tauri.conf.json on Windows and listed here
; instead, under OpenWithProgids. .tally keeps its normal association.
!define TALLY_DATA_PROGID "Tally.DataFile"

!macro TALLY_OPEN_WITH EXT
  WriteRegStr SHCTX "Software\Classes\.${EXT}\OpenWithProgids" "${TALLY_DATA_PROGID}" ""
!macroend

!macro TALLY_NOT_OPEN_WITH EXT
  DeleteRegValue SHCTX "Software\Classes\.${EXT}\OpenWithProgids" "${TALLY_DATA_PROGID}"
!macroend

!macro TALLY_DATA_EXTENSIONS MACRO
  !insertmacro ${MACRO} "csv"
  !insertmacro ${MACRO} "tsv"
  !insertmacro ${MACRO} "xlsx"
  !insertmacro ${MACRO} "xls"
  !insertmacro ${MACRO} "ods"
  !insertmacro ${MACRO} "sav"
  !insertmacro ${MACRO} "zsav"
  !insertmacro ${MACRO} "por"
  !insertmacro ${MACRO} "omv"
  !insertmacro ${MACRO} "dta"
  !insertmacro ${MACRO} "sas7bdat"
  !insertmacro ${MACRO} "xpt"
  !insertmacro ${MACRO} "parquet"
!macroend

!macro NSIS_HOOK_POSTINSTALL
  WriteRegStr SHCTX "Software\Classes\${TALLY_DATA_PROGID}" "" "Data file"
  WriteRegStr SHCTX "Software\Classes\${TALLY_DATA_PROGID}\DefaultIcon" "" "$\"$INSTDIR\${MAINBINARYNAME}.exe$\",0"
  WriteRegStr SHCTX "Software\Classes\${TALLY_DATA_PROGID}\shell\open" "FriendlyAppName" "${PRODUCTNAME}"
  WriteRegStr SHCTX "Software\Classes\${TALLY_DATA_PROGID}\shell\open\command" "" "$\"$INSTDIR\${MAINBINARYNAME}.exe$\" $\"%1$\""
  !insertmacro TALLY_DATA_EXTENSIONS TALLY_OPEN_WITH
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  !insertmacro TALLY_DATA_EXTENSIONS TALLY_NOT_OPEN_WITH
  DeleteRegKey SHCTX "Software\Classes\${TALLY_DATA_PROGID}"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
!macroend
