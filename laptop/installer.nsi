Unicode true
!include "MUI2.nsh"
Name "PDFMitra"
OutFile "dist\PDFMitra-Setup.exe"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\PDFMitra"
SetCompressor /SOLID lzma
!define MUI_ICON "icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\PDFMitra.exe"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFMitra"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Section
  SetOutPath "$INSTDIR"
  ; an older version that is still open would block the update
  again:
  Delete "$INSTDIR\PDFMitra.exe"
  IfFileExists "$INSTDIR\PDFMitra.exe" 0 free
  MessageBox MB_RETRYCANCEL "Please close PDFMitra, then press Retry." /SD IDCANCEL IDRETRY again
  Abort
  free:
  ; this app was called Offline PDF before: remove that copy
  !define OLD "$LOCALAPPDATA\Programs\Offline PDF"
  old:
  Delete "${OLD}\Offline PDF.exe"
  IfFileExists "${OLD}\Offline PDF.exe" 0 gone
  MessageBox MB_RETRYCANCEL "Please close Offline PDF, then press Retry." /SD IDCANCEL IDRETRY old
  Abort
  gone:
  RMDir /r "${OLD}\_internal"
  Delete "${OLD}\Uninstall.exe"
  RMDir "${OLD}"
  Delete "$SMPROGRAMS\Offline PDF.lnk"
  Delete "$DESKTOP\Offline PDF.lnk"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\OfflinePDF"
  RMDir /r "$INSTDIR\_internal"
  File /r "dist\PDFMitra\*"
  CreateShortcut "$SMPROGRAMS\PDFMitra.lnk" "$INSTDIR\PDFMitra.exe"
  CreateShortcut "$DESKTOP\PDFMitra.lnk" "$INSTDIR\PDFMitra.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "PDFMitra"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "0.6"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\PDFMitra.exe"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\PDFMitra.exe"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\PDFMitra.lnk"
  Delete "$DESKTOP\PDFMitra.lnk"
  DeleteRegKey HKCU "${UNKEY}"
SectionEnd
