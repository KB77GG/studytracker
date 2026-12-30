Unicode true
RequestExecutionLevel user
AllowSkipFiles off
!include "MUI2.nsh"
!include "x64.nsh"
!define PROGRAM "$LOCALAPPDATA\Programs\${PRODUCT}"
!define REMOVE_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${PRODUCT}"
Name "${PRODUCT}"
OutFile "${OUTPUT}"
InstallDir "${PROGRAM}"
SetCompressor /SOLID lzma
SetCompressorDictSize 32
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${PRODUCT}"
VIAddVersionKey "FileDescription" "${PRODUCT} 安装程序"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "Sage Path"

!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "安装 ${PRODUCT}"
!ifdef TRIAL
  !define MUI_WELCOMEPAGE_TEXT "此试用版只连接这台电脑上的测试服务。$\r$\n$\r$\n服务未启动时，打开应用会显示连接提示。$\r$\n$\r$\n请先退出正在运行的同名应用，再点击「安装」。"
!endif
!define MUI_FINISHPAGE_RUN "$INSTDIR\${PRODUCT}.exe"
!define MUI_FINISHPAGE_RUN_TEXT "打开 ${PRODUCT}"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP|MB_OK "请在 64 位 Windows 上安装学习桌。"
    Abort
  ${EndIf}
FunctionEnd

Section
  SetShellVarContext current
  SetRegView 64
  StrCpy $INSTDIR "${PROGRAM}"
  IfFileExists "$INSTDIR\*.*" 0 install
  ReadRegStr $0 HKCU "${REMOVE_KEY}" "InstallLocation"
  StrCmp $0 "$INSTDIR" known
  MessageBox MB_ICONSTOP|MB_OK "安装文件夹中已有其他内容。为保留原文件，本次安装已停止。"
  Abort
known:
  ; Check for a running copy before replacing any of its files. Never truncate.
  IfFileExists "$INSTDIR\${PRODUCT}.exe" 0 install
  ClearErrors
  FileOpen $1 "$INSTDIR\${PRODUCT}.exe" a
  IfErrors busy
  FileClose $1
install:
  ; Remember the owned location first so even an interrupted copy can retry.
  ClearErrors
  WriteRegStr HKCU "${REMOVE_KEY}" "InstallLocation" "$INSTDIR"
  IfErrors failed
  SetOutPath "$INSTDIR"
  IfErrors failed
  File /r "${PAYLOAD}/*"
  IfErrors failed
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  IfErrors failed
  WriteRegStr HKCU "${REMOVE_KEY}" "DisplayName" "${PRODUCT}"
  WriteRegStr HKCU "${REMOVE_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${REMOVE_KEY}" "DisplayIcon" "$INSTDIR\${PRODUCT}.exe"
  WriteRegStr HKCU "${REMOVE_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${REMOVE_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${REMOVE_KEY}" "NoRepair" 1
  IfErrors failed
  CreateShortcut "$SMPROGRAMS\${PRODUCT}.lnk" "$INSTDIR\${PRODUCT}.exe"
  CreateShortcut "$DESKTOP\${PRODUCT}.lnk" "$INSTDIR\${PRODUCT}.exe"
  Goto done
busy:
  MessageBox MB_ICONSTOP|MB_OK "无法更新正在使用的文件。请退出学习桌后重新安装。"
  Abort
failed:
  MessageBox MB_ICONSTOP|MB_OK "安装未完成。请检查可用空间和文件夹权限后，再次运行安装程序。"
  Abort
done:
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  SetRegView 64
  StrCpy $INSTDIR "${PROGRAM}"
  ReadRegStr $0 HKCU "${REMOVE_KEY}" "InstallLocation"
  StrCmp $0 "$INSTDIR" +2
  Abort
  ClearErrors
  Delete "$INSTDIR\${PRODUCT}.exe"
  IfErrors busy
  !include "remove-files.nsh"
  IfErrors busy
  !include "remove-folders.nsh"
  Delete "$SMPROGRAMS\${PRODUCT}.lnk"
  Delete "$DESKTOP\${PRODUCT}.lnk"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${REMOVE_KEY}"
  Goto done
busy:
  MessageBox MB_ICONSTOP|MB_OK "仍有文件正在使用，请退出学习桌，再重新卸载。"
  Abort
done:
SectionEnd
