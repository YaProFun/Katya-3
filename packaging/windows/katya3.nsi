; Установщик Кати для Windows 10/11 (64-бит).
; Собирается tools/build_win.sh:  makensis -DVERSION=0.12.0 -DSTAGE=… -DOUT=… katya3.nsi
;
; • Ставится в профиль пользователя (%LOCALAPPDATA%\Programs\Katya) — права администратора не нужны.
; • Полный (по умолчанию): внутри Python и все библиотеки, при установке ничего не скачивается.
; • Компактный (-DONLINE=1, меньше 30 МБ): внутри Python и программа, библиотеки скачиваются с PyPI при установке
;   по закреплённому списку requirements-win.lock; при переустановке уже скачанные сохраняются.
; • Настройки — %APPDATA%\YaPro_Katya_3, модели и голоса — %LOCALAPPDATA%\YaPro_Katya_3, заметки — «Документы\YaPro_Katya_3».
;   Эти папки и ключ Uninstall\YaPro_Katya_3 — служебные: по ним обновление находит прежнюю установку и настройки,
;   поэтому их имена не меняются вместе с видимым названием «Катя».
; • Обновление из виджета: Katya-Setup-X.Y.Z-full.exe /S /UPDATE — тихо, с прежним выбором автозапуска и ярлыка,
;   в конце запускает новую версию сам.

Target amd64-unicode      ; 64-битный установщик (Катя и так только для 64-битной Windows)
ManifestDPIAware true
SetCompressor /SOLID lzma
SetCompressorDictSize 64
RequestExecutionLevel user

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "Sections.nsh"

!ifndef VERSION
  !error "нужен -DVERSION=X.Y.Z"
!endif

Name "Катя"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\Katya"
BrandingText "Катя ${VERSION}"
!ifdef ONLINE
ShowInstDetails show
!else
ShowInstDetails nevershow
!endif
ShowUninstDetails nevershow

VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1049 "ProductName" "Катя"
VIAddVersionKey /LANG=1049 "FileDescription" "Установщик Кати — голосового ассистента"
VIAddVersionKey /LANG=1049 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1049 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1049 "CompanyName" "Катя"
VIAddVersionKey /LANG=1049 "LegalCopyright" "Катя"

!define PYW   "$INSTDIR\python\pythonw.exe"
!define APPPY "$INSTDIR\app\ui\app.py"
!define RUNKEY "Software\Microsoft\Windows\CurrentVersion\Run"
!define UNKEY  "Software\Microsoft\Windows\CurrentVersion\Uninstall\YaPro_Katya_3"
; переустановка вручную — в ту же папку, что выбрали в прошлый раз (обновление из программы и так передаёт /D=)
InstallDirRegKey HKCU "${UNKEY}" "InstallLocation"
!define WV2    "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"

!define MUI_ICON "${STAGE}\katya3.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${STAGE}\welcome.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "${STAGE}\header.bmp"
!define MUI_UNICON "${STAGE}\katya3.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Установка Катя ${VERSION}"
!ifdef ONLINE
!define MUI_WELCOMEPAGE_TEXT "Катя — голосовой ассистент с персонажами. Он слушает имя, отвечает голосом, открывает программы и сайты, ведёт заметки и помнит главное о вас.$\r$\n$\r$\nЭто компактный установщик: во время установки он скачает библиотеки (около 100 МБ) — нужен интернет, займёт 2–5 минут. Права администратора не нужны.$\r$\n$\r$\nПосле запуска подключите «мозг» — модель на вашем сервере или в интернете: мастер в студии проведёт по шагам.$\r$\n$\r$\n"
!else
!define MUI_WELCOMEPAGE_TEXT "Катя — голосовой ассистент с персонажами. Он слушает имя, отвечает голосом, открывает программы и сайты, ведёт заметки и помнит главное о вас.$\r$\n$\r$\nУстановка займёт минуту и не требует прав администратора. После запуска подключите «мозг» — модель на вашем сервере или в интернете: мастер в студии проведёт по шагам.$\r$\n$\r$\n"
!endif
!define MUI_COMPONENTSPAGE_NODESC
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Запустить Катя"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
; выбор папки (24.10, совет пользователя: «чтоб был выбор диска куда ставить»); путь с русскими буквами — предупреждаем
!define MUI_DIRECTORYPAGE_TEXT_TOP "Куда установить Катю. Лучше папка, в пути к которой только латинские буквы и цифры — например, C:\Katya или D:\Katya: часть библиотек речи не открывает файлы по пути с русскими буквами."
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE DirLeave
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Russian"

Var IsUpdate
Var PyKeep        ; №1226: обновление, а Python с библиотеками тот же — его не переписываем (см. PythonSame)
Var StepT0      ; №1270: шаги тихого обновления по времени — update-steps.txt, ядро кладёт их в журнал и пульс
Var StepTxt
Var StepNow
Var NoLaunch      ; /NOLAUNCH (№1196): запущены с правами администратора — новую версию запустит сторож Катя, без этих прав

; №1270 (02.12, Windows 10: «опять перезапуск при обновлении занял минут 5»): от «Останавливаюсь» до запуска новой
; версии — 4 минуты, а из чего они, не видно. Отмечаем шаги (мс от начала): stop — Катя остановлен, app — программа
; заменена, py — Python и библиотеки (если трогали), done — перед запуском новой версии; keep=1 — Python не трогали.
!macro STEP NAME
  System::Call 'kernel32::GetTickCount()i .s'
  Pop $StepNow
  IntOp $StepNow $StepNow - $StepT0
  StrCpy $StepTxt "$StepTxt ${NAME}=$StepNow"
!macroend

; ---------- остановить запущенный Катя (только его pythonw/python, другие программы на Python не трогаем) ----------
!macro KILL_PIDFILE FILE
  ClearErrors
  FileOpen $1 "${FILE}" r
  ${IfNot} ${Errors}
    FileRead $1 $2
    FileClose $1
    ${If} $2 != ""
      ; номер мог остаться от прошлого сеанса и достаться другой программе (даже самому установщику) —
      ; поэтому завершаем, только если под этим номером сейчас python/pythonw. Без /T (дерева процессов): установщик
      ; запущен из окна Катя, он его потомок — /T убивал и сам установщик («нажимаю „Далее“ — и всё исчезает»,
      ; отчёты №126, №131 и комментарии 19–20.10). Остальные python Катя гасит stop_katya3.py по папке.
      nsExec::Exec 'taskkill /F /IM pythonw.exe /FI "PID eq $2"'
      Pop $0
      nsExec::Exec 'taskkill /F /IM python.exe /FI "PID eq $2"'
      Pop $0
    ${EndIf}
  ${EndIf}
!macroend

!macro STOP_KATYA3
  ; сначала по номерам процессов, которые записал сам Катя, затем — все его python по пути: своим же Python
  ; (ui/stop_katya3.py). Раньше — PowerShell с -ExecutionPolicy Bypass: антивирусы (Kaspersky) видели в этом вирус
  !insertmacro KILL_PIDFILE "$LOCALAPPDATA\YaPro_Katya_3\ui.pid"
  !insertmacro KILL_PIDFILE "$LOCALAPPDATA\YaPro_Katya_3\core.pid"
  ${If} ${FileExists} "$INSTDIR\python\python.exe"
    InitPluginsDir                                ; сценарий — из самого установщика: у прежней версии его ещё нет
    File "/oname=$PLUGINSDIR\stop_katya3.py" "${STAGE}\app\ui\stop_katya3.py"
    nsExec::Exec '"$INSTDIR\python\python.exe" -X utf8 "$PLUGINSDIR\stop_katya3.py" "$INSTDIR"'
    Pop $0
  ${EndIf}
  Sleep 700
!macroend


!ifndef PYSTAMP
  !define PYSTAMP ""
!endif
; №1226 (01.12, Windows 10: «автоматический перезапуск после обновления очень долго, 5–10 минут… я не выдерживал и
; запускал вручную»): обновление переписывало папку python целиком — тысячи файлов библиотек, каждый проверяет антивирус.
; Python и библиотеки меняются редко; build_win.sh кладёт в python\katya-python.stamp отпечаток (Python, его сборка,
; vcruntime, requirements-win.lock) и передаёт его сюда (-DPYSTAMP). Тихое обновление (/UPDATE), отпечаток тот же и
; главные файлы на месте — папку python не трогаем: ставится только app (секунды). Иначе, и при обычной
; установке или переустановке, — как раньше, целиком (она же чинит то, что мог убрать антивирус).
; №1237 (01.12: «обновился — опять перезапускался минут 10, хотя вы писали, что исправили»): обновление из программы
; ставит КОМПАКТНЫЙ установщик (-lite), а пропуск был только в полном. Компактный распаковывал python и каждый раз
; заново звал pip (библиотеки ~100 МБ — с медленной сетью это минуты). Теперь и он: отпечаток тот же — ни python, ни
; pip; после удачного pip отпечаток записывается (InstallLibs), со следующего обновления — секунды.
Function PythonSame
  StrCpy $PyKeep "0"
  StrCmp "${PYSTAMP}" "" done
  StrCmp $IsUpdate "1" 0 done
  IfFileExists "$INSTDIR\python\python.exe" 0 done
  IfFileExists "$INSTDIR\python\pythonw.exe" 0 done
  IfFileExists "$INSTDIR\python\Lib\site-packages\webview\__init__.py" 0 done
  IfFileExists "$INSTDIR\python\Lib\site-packages\numpy\__init__.py" 0 done
  ClearErrors
  FileOpen $0 "$INSTDIR\python\katya-python.stamp" r
  IfErrors done
  FileRead $0 $1
  FileClose $0
  StrCmp $1 "${PYSTAMP}" 0 done
  StrCpy $PyKeep "1"
  done:
FunctionEnd

Function LaunchApp
  Exec '"${PYW}" -X utf8 "${APPPY}"'
FunctionEnd

!ifdef ONLINE
Function InstallLibs
  DetailPrint "Скачиваю библиотеки — около 100 МБ, 2–5 минут. Окно можно не трогать."
  retry:
  nsExec::ExecToLog '"$INSTDIR\python\python.exe" -X utf8 -m pip install --disable-pip-version-check --no-warn-script-location --no-cache-dir --progress-bar off --only-binary=:all: --find-links "$INSTDIR\app\wheels" -r "$INSTDIR\app\requirements-win.lock"'
  Pop $0
  ${If} $0 == "error"
    ; python.exe не запустился вовсе (19.10: «код error» — интернет тут ни при чём): обычно его убрал антивирус
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Не запустился Python в папке Кати — скорее всего, антивирус убрал или блокирует его файлы (это ложная тревога).$\r$\n$\r$\nДобавьте папку в исключения антивируса и нажмите «Повторить»:$\r$\n$INSTDIR$\r$\n$\r$\nИли возьмите полный установщик — он ничего не скачивает: github.com/YaProFun/Katya-3/releases/latest → Katya-Setup-${VERSION}-full.exe" /SD IDCANCEL IDRETRY retry
    Abort "Python не запустился — установка не завершена."
  ${ElseIf} $0 != "0"
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Не удалось скачать библиотеки Катя (код $0).$\r$\n$\r$\nПроверьте интернет и нажмите «Повторить». Не выходит (прокси, блокировки) — полный установщик ничего не скачивает: github.com/YaProFun/Katya-3/releases/latest → Katya-Setup-${VERSION}-full.exe" /SD IDCANCEL IDRETRY retry
    Abort "Библиотеки не скачались — установка не завершена."
  ${EndIf}
  DetailPrint "Библиотеки готовы."
  ${If} "${PYSTAMP}" != ""                        ; №1237: те же Python и библиотеки — следующее обновление их не тронет
    FileOpen $0 "$INSTDIR\python\katya-python.stamp" w
    FileWrite $0 "${PYSTAMP}"
    FileClose $0
  ${EndIf}
FunctionEnd
!endif

; ---------- проверка после установки: файлы на месте и библиотеки грузятся (антивирус ничего не убрал) ----------
Function SelfCheck
  ${If} $IsUpdate == "1"
    Return                                        ; тихое обновление — проверит сторож при запуске
  ${EndIf}
  DetailPrint "Проверяю, что всё на месте…"
  StrCpy $0 "error"
  ${If} ${FileExists} "$INSTDIR\python\python.exe"
    StrCpy $R9 ""
    IfSilent 0 +2
      StrCpy $R9 " --quiet"                     ; тихая установка — без окон
    nsExec::ExecToLog '"$INSTDIR\python\python.exe" -X utf8 "$INSTDIR\app\ui\selfcheck.py"$R9'
    Pop $0
  ${EndIf}
  ${If} $0 == "0"
    DetailPrint "Проверка пройдена."
    Return
  ${EndIf}
  ${If} $0 == "2"
    Return                                        ; что делать, уже объяснила сама проверка (окном)
  ${EndIf}
  ; Python не запускается вовсе — скорее всего, его файлы убрал антивирус
  MessageBox MB_YESNO|MB_ICONEXCLAMATION "Похоже, антивирус не даёт запуститься файлам Катя (это ложная тревога).$\r$\n$\r$\nЕсли у вас Kaspersky, ESET, Dr.Web, Avast или другой антивирус — откройте его, найдите «Исключения» и добавьте туда папку:$\r$\n$INSTDIR$\r$\nЗатем запустите этот установщик ещё раз.$\r$\n$\r$\nЕсли антивирус — только Защитник Windows, нажмите «Да»: откроются его настройки, там «Исключения» → «Добавить исключение» → «Папка»." /SD IDNO IDNO selfcheck_done
  ; сами исключения не добавляем: скрытый PowerShell, добавляющий исключения Защитника — поведение вирусов (за это Kaspersky и убирал Катя)
  ExecShell "open" "windowsdefender://threatsettings"
  MessageBox MB_OK|MB_ICONINFORMATION "В открывшемся окне: «Исключения» → «Добавление или удаление исключений» → «Добавить исключение» → «Папка» → выберите:$\r$\n$INSTDIR$\r$\n$\r$\nПотом запустите установщик Кати ещё раз: он вернёт убранные файлы." /SD IDOK
  selfcheck_done:
FunctionEnd

Section "Катя" SecMain
  SectionIn RO
  System::Call 'kernel32::GetTickCount()i .s'
  Pop $StepT0
  StrCpy $StepTxt ""
!ifdef ONLINE
  AddSize 420000                                  ; библиотеки, которые скачаются при установке (~420 МБ на диске)
!endif
  !insertmacro STOP_KATYA3
  !insertmacro STEP "stop"
  ; старые файлы программы убираем целиком (настройки, модели и заметки лежат в других папках)
!ifdef ONLINE
  Call PythonSame
  ${If} $PyKeep == "1"
    DetailPrint "Python и библиотеки не изменились — обновляю только программу."
  ${Else}
    Delete "$INSTDIR\python\katya-python.stamp"   ; отпечаток — только после удачного pip (InstallLibs)
  ${EndIf}
  RMDir /r "$INSTDIR\app"                         ; компактный: скачанные прошлой установкой библиотеки оставляем
  SetOutPath "$INSTDIR"
  File /r "${STAGE}\app"
  ${If} $PyKeep != "1"
    File /r "${STAGE}\python"
  ${EndIf}
!else
  Call PythonSame
  ${If} $PyKeep != "1"
    RMDir /r "$INSTDIR\python"
  ${Else}
    DetailPrint "Python и библиотеки не изменились — обновляю только программу."
  ${EndIf}
  RMDir /r "$INSTDIR\app"
  SetOutPath "$INSTDIR"
  File /r "${STAGE}\app"                         ; программа — первой: при сжатии одним потоком пропуск python ниже
  ${If} $PyKeep != "1"                            ; не распаковывает его зря
    File /r "${STAGE}\python"
  ${EndIf}
!endif
  File "${STAGE}\katya3.ico"
  !insertmacro STEP "app"
!ifdef ONLINE
  ${If} $PyKeep != "1"
    Call InstallLibs
    !insertmacro STEP "py"
  ${EndIf}
!endif
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  Call SelfCheck

  ; меню «Пуск» (26.12: видимое имя — только «Катя», без старого YaPro_Katya_3)
  CreateShortcut "$SMPROGRAMS\Катя.lnk" "${PYW}" '-X utf8 "${APPPY}"' "$INSTDIR\katya3.ico" 0 SW_SHOWNORMAL "" "Голосовой ассистент"
  ; 27.10: «у меня три такие иконки висят, зачем и в чём разница» — в «Пуске» один Катя, студия и диагностика — в папке
  Delete "$SMPROGRAMS\YaPro_Katya_3 — студия.lnk"
  Delete "$SMPROGRAMS\YaPro_Katya_3 — диагностика.lnk"
  CreateDirectory "$SMPROGRAMS\Катя — инструменты"
  CreateShortcut "$SMPROGRAMS\Катя — инструменты\Студия — настройки Кати.lnk" "${PYW}" '-X utf8 "${APPPY}" --settings' "$INSTDIR\katya3.ico" 0 SW_SHOWNORMAL "" "Настройки Кати: персонажи, голос, мозг"
  CreateShortcut "$SMPROGRAMS\Катя — инструменты\Диагностика — если Катя не запускается.lnk" "${PYW}" '-X utf8 "$INSTDIR\app\ui\doctor.py"' "$INSTDIR\katya3.ico" 0 SW_SHOWNORMAL "" "Если Катя не запускается: отчёт на рабочий стол"
  ; прежние ярлыки со старым именем (обновление поверх 1.0.2 и раньше) убираем — чтобы в «Пуске» не было двух Кать
  Delete "$SMPROGRAMS\YaPro_Katya_3.lnk"
  RMDir /r "$SMPROGRAMS\YaPro_Katya_3 — инструменты"

  ; ссылки katya3:// и файлы .katya3 открываются в Катю
  WriteRegStr HKCU "Software\Classes\katya3" "" "URL:YaPro_Katya_3"
  WriteRegStr HKCU "Software\Classes\katya3" "URL Protocol" ""
  WriteRegStr HKCU "Software\Classes\katya3\DefaultIcon" "" "$INSTDIR\katya3.ico"
  WriteRegStr HKCU "Software\Classes\katya3\shell\open\command" "" '"${PYW}" -X utf8 "${APPPY}" "%1"'
  WriteRegStr HKCU "Software\Classes\.katya3" "" "Katya3.Settings"
  WriteRegStr HKCU "Software\Classes\YaPro_Katya_3.Settings" "" "Настройки Кати"
  WriteRegStr HKCU "Software\Classes\YaPro_Katya_3.Settings\DefaultIcon" "" "$INSTDIR\katya3.ico"
  WriteRegStr HKCU "Software\Classes\YaPro_Katya_3.Settings\shell\open\command" "" '"${PYW}" -X utf8 "${APPPY}" "%1"'

  ; «Приложения и возможности»
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "Катя"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "Катя"
  WriteRegStr HKCU "${UNKEY}" "URLInfoAbout" "https://github.com/YaProFun/Katya-3"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\katya3.ico"
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNKEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
  ${If} $IsUpdate != "1"                          ; №1270: обход всей папки (десятки тысяч файлов Python, каждый смотрит
    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2        ; антивирус) — только при установке; при обновлении размер почти тот же
    IntFmt $0 "0x%08X" $0
    WriteRegDWORD HKCU "${UNKEY}" "EstimatedSize" "$0"
  ${EndIf}

  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd

Section "Запускать вместе с Windows" SecAuto
  WriteRegStr HKCU "${RUNKEY}" "Катя" '"${PYW}" -X utf8 "${APPPY}" --autostart'
SectionEnd

Section "Ярлык на рабочем столе" SecDesk
  CreateShortcut "$DESKTOP\Катя.lnk" "${PYW}" '-X utf8 "${APPPY}"' "$INSTDIR\katya3.ico" 0 SW_SHOWNORMAL "" "Голосовой ассистент"
  Delete "$DESKTOP\YaPro_Katya_3.lnk"
SectionEnd

Section "-Завершение"
  ${IfNot} ${SectionIsSelected} ${SecAuto}
    DeleteRegValue HKCU "${RUNKEY}" "Катя"
  ${EndIf}
  ${IfNot} ${SectionIsSelected} ${SecDesk}
    Delete "$DESKTOP\Катя.lnk"
    Delete "$DESKTOP\YaPro_Katya_3.lnk"
  ${EndIf}
  Delete "$LOCALAPPDATA\YaPro_Katya_3\update.run"       ; метка «идёт установка» для сторожа обновления (ui/app.py relaunch_script)
  ${If} $IsUpdate == "1"                          ; №1270: шаги — ядро прочтёт после запуска (updater._check_pending)
    !insertmacro STEP "done"
    ClearErrors
    FileOpen $R6 "$LOCALAPPDATA\YaPro_Katya_3\update-steps.txt" w
    ${IfNot} ${Errors}
      FileWrite $R6 "v=${VERSION} keep=$PyKeep$StepTxt"
      FileClose $R6
    ${EndIf}
  ${EndIf}
  ${If} $IsUpdate == "1"
  ${AndIf} $NoLaunch != "1"
    Call LaunchApp                              ; обновили из виджета — запускаемся новой версией
  ${EndIf}
SectionEnd

; (после секций: здесь уже известны их номера)
; есть ли в пути буквы не из ASCII (кириллица в имени пользователя): преобразование в US-ASCII заменило символ -> $R9 = 1
!macro NONASCII PATH
  StrCpy $R9 0
  System::Call 'kernel32::WideCharToMultiByte(i 20127, i 0, w "${PATH}", i -1, p 0, i 0, p 0, *i 0 R9) i .R8'
!macroend

; №537 (04.11, «ругается на путь»): человек обновлялся установщиком с сайта поверх Катя, который давно стоит и работает
; в папке профиля с русским именем, — и получал страшный вопрос. Катя уже здесь — не спрашиваем: ставим поверх, как обновление.
; Новая папка с русскими буквами — вопрос понятнее: что будет, что нажать.
Function DirLeave
  ${If} ${FileExists} "$INSTDIR\app\ui\app.py"
    Return
  ${EndIf}
  !insertmacro NONASCII "$INSTDIR"
  ${If} $R9 <> 0
    MessageBox MB_YESNO|MB_ICONQUESTION "В пути к папке есть русские буквы:$\r$\n$INSTDIR$\r$\n$\r$\nКатя будет работать, но надёжнее папка латиницей — например, C:\Katya или D:\Katya: часть библиотек речи не открывает файлы по пути с русскими буквами; Катя это обходит, но с латиницей надёжнее.$\r$\n$\r$\n«Да» — ставить сюда.$\r$\n«Нет» — выбрать другую папку." /SD IDYES IDYES +2
    Abort
  ${EndIf}
FunctionEnd

Function .onInit
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Katya3Setup") p .r1 ?e'
  Pop $0
  ${If} $0 == 183
    MessageBox MB_OK|MB_ICONINFORMATION "Установщик Кати уже запущен." /SD IDOK
    Abort
  ${EndIf}
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/UPDATE" $R1
  ${If} ${Errors}
    StrCpy $IsUpdate "0"
  ${Else}
    StrCpy $IsUpdate "1"
  ${EndIf}
  ClearErrors
  ${GetOptions} $R0 "/NOLAUNCH" $R1
  ${If} ${Errors}
    StrCpy $NoLaunch "0"
  ${Else}
    StrCpy $NoLaunch "1"
  ${EndIf}
  ; новая установка, а папка по умолчанию — с русскими буквами (C:\Users\Иван\…): та же папка коротким именем 8.3
  ; (C:\Users\B03C~1\…), а если коротких имён на диске нет — C:\Katya. Обновление ставится туда, где стоит (/D=)
  ${If} $IsUpdate == "0"
  ${AndIfNot} ${FileExists} "$INSTDIR\app\ui\app.py"
    !insertmacro NONASCII "$INSTDIR"
    ${If} $R9 <> 0
      GetFullPathName /SHORT $R7 "$LOCALAPPDATA"
      !insertmacro NONASCII "$R7"
      ${If} $R7 != ""
      ${AndIf} $R9 == 0
        StrCpy $INSTDIR "$R7\Programs\Katya"
      ${Else}
        StrCpy $INSTDIR "C:\Katya"
      ${EndIf}
    ${EndIf}
  ${EndIf}
  ; обновление или переустановка — сохраняем прежний выбор автозапуска и ярлыка на рабочем столе
  ${If} ${FileExists} "$INSTDIR\app\ui\app.py"
    ReadRegStr $R2 HKCU "${RUNKEY}" "Катя"
    ${If} $R2 == ""
      !insertmacro UnselectSection ${SecAuto}
    ${EndIf}
    ${IfNot} ${FileExists} "$DESKTOP\Катя.lnk"
    ${AndIfNot} ${FileExists} "$DESKTOP\YaPro_Katya_3.lnk"
      !insertmacro UnselectSection ${SecDesk}
    ${EndIf}
  ${EndIf}
FunctionEnd

; установка не удалась — метку сторожа убираем: пусть он вернёт прежнюю версию, а не ждёт 10 минут
Function .onInstFailed
  Delete "$LOCALAPPDATA\YaPro_Katya_3\update.run"
FunctionEnd

; ---------- WebView2 (окно виджета и студии). В Windows 11 есть всегда, в Windows 10 — почти всегда ----------
Function .onInstSuccess
  ${If} $IsUpdate == "1"
    Return
  ${EndIf}
  SetRegView 32                                 ; WebView2 записан в 32-битной ветке (WOW6432Node)
  ReadRegStr $0 HKLM "SOFTWARE\Microsoft\EdgeUpdate\Clients\${WV2}" "pv"
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    ReadRegStr $0 HKCU "Software\Microsoft\EdgeUpdate\Clients\${WV2}" "pv"
  ${EndIf}
  SetRegView 64
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    MessageBox MB_YESNO|MB_ICONINFORMATION "Для окна виджета нужен компонент Microsoft Edge WebView2 — на этом компьютере его нет.$\r$\n$\r$\nАссистент будет работать и без него (настройки откроются в браузере), но лучше установить. Открыть страницу загрузки Microsoft?" /SD IDNO IDNO +2
      ExecShell "open" "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
  ${EndIf}
FunctionEnd

; ---------- удаление ----------
Section "Uninstall"
  !insertmacro STOP_KATYA3
  Delete "$SMPROGRAMS\Катя.lnk"
  Delete "$SMPROGRAMS\YaPro_Katya_3.lnk"
  Delete "$SMPROGRAMS\YaPro_Katya_3 — студия.lnk"
  Delete "$SMPROGRAMS\YaPro_Katya_3 — диагностика.lnk"
  RMDir /r "$SMPROGRAMS\Катя — инструменты"
  RMDir /r "$SMPROGRAMS\YaPro_Katya_3 — инструменты"
  Delete "$DESKTOP\Катя.lnk"
  Delete "$DESKTOP\YaPro_Katya_3.lnk"
  DeleteRegValue HKCU "${RUNKEY}" "Катя"
  DeleteRegKey HKCU "Software\Classes\katya3"
  DeleteRegKey HKCU "Software\Classes\.katya3"
  DeleteRegKey HKCU "Software\Classes\YaPro_Katya_3.Settings"
  DeleteRegKey HKCU "${UNKEY}"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app"
  Delete "$INSTDIR\katya3.ico"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  MessageBox MB_YESNO|MB_ICONQUESTION "Удалить также настройки, вход в аккаунт и скачанные модели и голоса (около 0,5 ГБ)?$\r$\n$\r$\nПапка «Документы\YaPro_Katya_3» с заметками и памятью ассистента останется в любом случае." /SD IDNO IDNO +3
    RMDir /r "$APPDATA\YaPro_Katya_3"
    RMDir /r "$LOCALAPPDATA\YaPro_Katya_3"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd
