## The Windows app's own dark colours (#377, decision 0078; theme.nim, kks_theme.cpp), behind the switch win-dark-ui:
## switched off, nothing changes (the system's colours, the task dialog); on, in dark app mode (KKS_TEST_SYSTEM_DARK
## stands in for Windows' setting) a page's background, its labels, fields and lists take the theme's colours, which
## meet the profile's contrast; the mode followed when it changes; ask, askYesNo and say use the app's own dialog,
## whose keyboard starts on the safe answer. Real windows and messages, so it runs on Windows (CI's windows-test):
##   nim c --os:windows -d:mingw --cpu:amd64 --cc:clang -d:release --app:console -o:test_theme.exe apps/windows/tests/test_theme.nim
import std/[unittest, os, math, strutils, times]
import kkswin/[w32, ui, theme, coursertf]

const H = "<windows.h>"
proc GetDC(h: HWND): HDC {.importc, stdcall, header: H.}
proc ReleaseDC(h: HWND, dc: HDC): int32 {.importc, stdcall, header: H, discardable.}
proc CreateCompatibleDC(dc: HDC): HDC {.importc, stdcall, header: H.}
proc CreateCompatibleBitmap(dc: HDC, w, h: int32): HGDIOBJ {.importc, stdcall, header: H.}
proc SelectObject(dc: HDC, o: HGDIOBJ): HGDIOBJ {.importc, stdcall, header: H, discardable.}
proc DeleteObject(o: HGDIOBJ): int32 {.importc, stdcall, header: H, discardable.}
proc DeleteDC(dc: HDC): int32 {.importc, stdcall, header: H, discardable.}
proc GetPixel(dc: HDC, x, y: int32): DWORD {.importc, stdcall, header: H.}
proc GetTextColor(dc: HDC): DWORD {.importc, stdcall, header: H.}
proc GetSysColor(i: cint): DWORD {.importc, stdcall, header: H.}
type LOGBRUSH {.importc, header: H.} = object
  lbStyle: UINT
  lbColor: DWORD
proc GetObjectW(o: pointer, n: int32, p: pointer): int32 {.importc, stdcall, header: H.}
proc FindWindowExW(parent, after: HWND, cls, title: WideCString): HWND {.importc, stdcall, header: H.}
proc GetWindowTextW(h: HWND, s: WideCString, n: int32): int32 {.importc, stdcall, header: H.}
proc GetPropW(h: HWND, name: WideCString): pointer {.importc, stdcall, header: H.}
proc GetWindowLongPtrW(h: HWND, i: int32): int {.importc, stdcall, header: H.}

var main: HWND

proc mainProc(h: HWND, m: UINT, wp: WPARAM, lp: LPARAM): LRESULT {.stdcall.} =
  if m == WM_COMMAND and dispatchCommand(wp, lp): return 0
  if m == WM_KKS_LATER:
    runLater()
    return 0
  DefWindowProcW(h, m, wp, lp)

proc pump() =
  var msg: MSG
  while PeekMessageW(addr msg, nil, 0, 0, 1) != 0:
    TranslateMessage(addr msg)
    DispatchMessageW(addr msg)

proc lum(c: DWORD): float =
  ## WCAG relative luminance of a COLORREF
  proc ch(v: DWORD): float =
    let s = float(v and 0xFF) / 255
    if s <= 0.04045: s / 12.92 else: pow((s + 0.055) / 1.055, 2.4)
  0.2126 * ch(c) + 0.7152 * ch(c shr 8) + 0.0722 * ch(c shr 16)

proc contrast(a, b: DWORD): float =
  let (x, y) = (lum(a), lum(b))
  (max(x, y) + 0.05) / (min(x, y) + 0.05)

proc brushColour(b: LRESULT): DWORD =
  var lb: LOGBRUSH
  doAssert GetObjectW(cast[pointer](b), int32(sizeof(LOGBRUSH)), addr lb) > 0
  lb.lbColor

proc ctlColour(page: Page, msg: UINT, c: HWND): (DWORD, DWORD) =
  ## what the page answers a control asking for its colours: (text, background brush)
  let sdc = GetDC(page.hwnd)
  let dc = CreateCompatibleDC(sdc)
  let b = SendMessageW(page.hwnd, msg, cast[WPARAM](dc), cast[LPARAM](c))
  result = (GetTextColor(dc), brushColour(b))
  DeleteDC(dc)
  ReleaseDC(page.hwnd, sdc)

proc erased(h: HWND): DWORD =
  ## the colour a window erases its background with (WM_ERASEBKGND into a bitmap of our own)
  let sdc = GetDC(h)
  let dc = CreateCompatibleDC(sdc)
  let bmp = CreateCompatibleBitmap(sdc, 40, 40)
  let old = SelectObject(dc, bmp)
  discard SendMessageW(h, WM_ERASEBKGND, cast[WPARAM](dc), 0)
  result = GetPixel(dc, 5, 5)
  SelectObject(dc, old)
  DeleteObject(bmp)
  DeleteDC(dc)
  ReleaseDC(h, sdc)

proc textOf(h: HWND): string =
  var buf = newWideCString("", 128)
  discard GetWindowTextW(h, buf, 128)
  $buf

hinst = GetModuleHandleW(nil)
makeFonts(96)
block:
  let cls = newWideCString("KKSMain")   # (the app's main window class: the theme follows it)
  var wc = WNDCLASSEXW(cbSize: UINT(sizeof(WNDCLASSEXW)), lpfnWndProc: mainProc, hInstance: hinst,
                       hbrBackground: GetSysColorBrush(COLOR_WINDOW), lpszClassName: cls)
  discard RegisterClassExW(addr wc)
  main = CreateWindowExW(WS_EX_CONTROLPARENT, cls, newWideCString("theme test"), WS_OVERLAPPEDWINDOW or WS_CLIPCHILDREN,
                         0, 0, 800, 600, nil, nil, hinst, nil)
  doAssert main != nil
  laterWindow = main
  ShowWindow(main, SW_SHOW)
  ShowWindow(main, SW_SHOW)

proc makePage(): (Page, HWND, HWND, HWND) =
  let p = newPage(main)
  MoveWindow(p.hwnd, 0, 0, 400, 500, 1)
  let lab = p.label("A label")
  let dim = p.dim("A secondary line")
  let f = p.field("A field", "text")
  discard p.list(@["one", "two"], 80)
  p.layout()
  pump()
  (p, lab, dim, f)

putEnv("KKS_TEST_SYSTEM_DARK", "1")

suite "switched off (KKS_UX_OFF: the path it replaced)":
  test "dark app mode leaves the system's colours":
    putEnv("KKS_UX_OFF", DarkUiSwitch & "," & TextSizeSwitch)
    initTheme()
    check not themeEnabled()
    check not uiDark
    let (p, lab, _, _) = makePage()
    check erased(p.hwnd) == GetSysColor(5)                          # COLOR_WINDOW
    check ctlColour(p, WM_CTLCOLORSTATIC, lab)[1] == GetSysColor(5)
    check themeColor(rSurface) == GetSysColor(5)
    check themeColor(rText) == GetSysColor(8)
    check not refreshTheme()
    p.destroy()

  test "a list is a plain list box (as released)":
    let p = newPage(main)
    let l = p.list(@["one", "two"], 80)
    check (GetWindowLongPtrW(l, -16) and 0x30) == 0                # neither LBS_OWNERDRAWFIXED nor VARIABLE
    p.destroy()
    delEnv("KKS_UX_OFF")

# (after the switched-off suite: initTheme switched off leaves what an earlier start set up, and the app starts once)
suite "on as released (#513: UxOn lists it)":
  test "dark app mode makes the app dark with no KKS_UX":
    delEnv("KKS_UX")
    delEnv("KKS_UX_OFF")
    initTheme()
    check themeEnabled()
    check uiDark

suite "the dark colours (the switch on)":
  test "the palette meets the profile's contrast":
    let c = DarkColours
    for bg in [rWindow, rSurface]:
      check contrast(colorRef(c[rText]), colorRef(c[bg])) >= 7.0       # main text: 7:1 (A1, raised by the profile)
      check contrast(colorRef(c[rDim]), colorRef(c[bg])) >= 4.5        # secondary text
      check contrast(colorRef(c[rBorder]), colorRef(c[bg])) >= 3.0     # edges of fields and buttons (A2)
      check contrast(colorRef(c[rFocus]), colorRef(c[bg])) >= 3.0      # the focus ring (A2)
      check contrast(colorRef(c[rFocus]), colorRef(c[rBorder])) >= 3.0  # every pixel of the ring changes by 3:1 (A23)
      check contrast(colorRef(c[rAccent]), colorRef(c[bg])) >= 3.0     # a ticked box, a chosen radio button (A2)
    for face in [rButton, rHot, rDown, rDanger, rDangerHot, rDangerDown]:
      check contrast(colorRef(c[rText]), colorRef(c[face])) >= 7.0     # a button's label in each of its states
      check contrast(colorRef(c[rBorder]), colorRef(c[rWindow])) >= 3.0
    check contrast(colorRef(c[rAccentText]), colorRef(c[rAccent])) >= 4.5   # the tick and the dot

  test "a page and its controls in dark app mode":
    putEnv("KKS_UX", DarkUiSwitch)
    initTheme()
    check themeEnabled()
    check uiDark
    let (p, lab, dim, f) = makePage()
    let c = DarkColours
    check erased(p.hwnd) == colorRef(c[rWindow])
    check erased(main) == colorRef(c[rWindow])                       # the window holding it too
    check ctlColour(p, WM_CTLCOLORSTATIC, lab) == (colorRef(c[rText]), colorRef(c[rWindow]))
    check ctlColour(p, WM_CTLCOLORSTATIC, dim) == (colorRef(c[rDim]), colorRef(c[rWindow]))
    check ctlColour(p, 0x0133'u32, f) == (colorRef(c[rText]), colorRef(c[rSurface]))   # WM_CTLCOLOREDIT
    check themeColor(rSurface) == colorRef(c[rSurface])
    p.destroy()

  test "a list's rows drawn by the app, the selected one in the selection's colours (#511)":
    # (so the list can take the dark theme for its scroll bar: on Windows 11 26H2 the theme drew a plain list box's
    # selected row white with white text)
    let p = newPage(main)
    MoveWindow(p.hwnd, 0, 0, 400, 500, 1)
    let l = p.list(@["one", "two", "three"], 120)
    p.layout()
    pump()
    check (GetWindowLongPtrW(l, -16) and 0x20) != 0                # LBS_OWNERDRAWVARIABLE
    check (GetWindowLongPtrW(l, -16) and 0x40) != 0                # LBS_HASSTRINGS: its rows' names stay
    SendMessageW(l, LB_SETCURSEL, 0, 0)
    var r0, r1: RECT
    SendMessageW(l, 0x0198'u32, 0, cast[LPARAM](addr r0))           # LB_GETITEMRECT
    SendMessageW(l, 0x0198'u32, 1, cast[LPARAM](addr r1))
    check r0.bottom - r0.top >= 12                                 # (a row as tall as its font's line)
    let sdc = GetDC(l)
    let dc = CreateCompatibleDC(sdc)
    let bmp = CreateCompatibleBitmap(sdc, 400, 200)
    let old = SelectObject(dc, bmp)
    discard SendMessageW(l, 0x0318'u32, cast[WPARAM](dc), 0x4)      # WM_PRINTCLIENT, PRF_CLIENT
    let x = r0.right - 3
    check GetPixel(dc, x, (r0.top + r0.bottom) div 2) == GetSysColor(13)        # COLOR_HIGHLIGHT
    check GetPixel(dc, x, (r1.top + r1.bottom) div 2) == colorRef(DarkColours[rSurface])
    var text = false                                               # (its text drawn on the selection)
    for y in r0.top ..< r0.bottom:
      for xx in r0.left ..< r0.left + 30:
        if GetPixel(dc, xx, y) != GetSysColor(13): text = true
    check text
    SelectObject(dc, old)
    DeleteObject(bmp)
    DeleteDC(dc)
    ReleaseDC(l, sdc)
    p.destroy()

  test "the app mode followed while the app runs, both ways":
    let (p, lab, _, _) = makePage()
    putEnv("KKS_TEST_SYSTEM_DARK", "0")
    check refreshTheme()
    check not uiDark
    check erased(p.hwnd) == GetSysColor(5)
    check erased(main) == GetSysColor(5)       # the window holding it too (its class background followed)
    check ctlColour(p, WM_CTLCOLORSTATIC, lab)[1] == GetSysColor(5)
    check not refreshTheme()                                         # (nothing changed: nothing done)
    putEnv("KKS_TEST_SYSTEM_DARK", "1")
    check refreshTheme()
    check uiDark
    check erased(p.hwnd) == colorRef(DarkColours[rWindow])
    p.destroy()

  test "a question in the app's own dialog: named by its question, the keyboard on the safe answer, Escape keeps":
    let (p, lab, _, f) = makePage()
    SetFocus(f)                                       # (where the keyboard was: it goes back there)
    var seen = ""
    var dialogBg: DWORD = 0
    discard afterMs(900, proc () =
      let d = FindWindowExW(nil, nil, newWideCString("KKSPopup"), newWideCString("Delete this photo?"))
      doAssert d != nil, "no dialog named by its question"
      dialogBg = erased(d)
      seen = textOf(GetFocus())
      PostMessageW(GetFocus(), WM_KEYDOWN, VK_ESCAPE, 0))
    check not ask(main, "Delete this photo?", "It is removed for everyone.", "Delete photo")
    check seen == "Cancel"
    check dialogBg == colorRef(DarkColours[rWindow])
    check GetFocus() == f
    # the named action, in the destructive colour, pressed
    var danger = false
    discard afterMs(900, proc () =
      let d = FindWindowExW(nil, nil, newWideCString("KKSPopup"), newWideCString("Delete this photo?"))
      doAssert d != nil, "no dialog"
      var b: HWND = nil
      let page = FindWindowExW(d, nil, newWideCString("KKSPage"), nil)
      var c = FindWindowExW(page, nil, newWideCString("Button"), nil)
      while c != nil:
        if textOf(c) == "Delete photo": b = c
        c = FindWindowExW(page, c, newWideCString("Button"), nil)
      doAssert b != nil, "no Delete photo button"
      danger = GetPropW(b, newWideCString("kksThemeDanger")) != nil
      SendMessageW(b, 0x00F5'u32, 0, 0))     # BM_CLICK
    check ask(main, "Delete this photo?", "It is removed for everyone.", "Delete photo")
    check danger
    check IsWindowEnabled(main) != 0          # the owner usable again
    # Yes and No as the message box has them: the keyboard on Yes (Enter says yes), Escape says no
    discard afterMs(900, proc () =
      seen = textOf(GetFocus())
      PostMessageW(GetFocus(), WM_KEYDOWN, VK_RETURN, 0))
    check askYesNo(main, "And its tag plate?", "Add the tag plate photo too?")
    check seen == "Yes"
    discard afterMs(900, proc () = PostMessageW(GetFocus(), WM_KEYDOWN, VK_ESCAPE, 0))
    check not askYesNo(main, "And its tag plate?", "Add the tag plate photo too?")
    p.destroy()

  test "a press as the question opens (the second of a double-click) answers nothing":
    discard afterMs(80, proc () =
      let d = FindWindowExW(nil, nil, newWideCString("KKSPopup"), newWideCString("Delete this photo?"))
      doAssert d != nil, "no dialog"
      let page = FindWindowExW(d, nil, newWideCString("KKSPage"), nil)
      var c = FindWindowExW(page, nil, newWideCString("Button"), nil)
      while c != nil:
        if textOf(c) == "Delete photo": SendMessageW(c, 0x00F5'u32, 0, 0)     # BM_CLICK, at once
        c = FindWindowExW(page, c, newWideCString("Button"), nil))
    discard afterMs(1200, proc () = PostMessageW(GetFocus(), WM_KEYDOWN, VK_ESCAPE, 0))
    check not ask(main, "Delete this photo?", "It is removed for everyone.", "Delete photo")

  test "the safe answer is never held back: Cancel pressed as the question opens closes it":
    discard afterMs(80, proc () =
      let d = FindWindowExW(nil, nil, newWideCString("KKSPopup"), newWideCString("Delete this photo?"))
      doAssert d != nil, "no dialog"
      let page = FindWindowExW(d, nil, newWideCString("KKSPage"), nil)
      var c = FindWindowExW(page, nil, newWideCString("Button"), nil)
      while c != nil:
        if textOf(c) == "Cancel": SendMessageW(c, 0x00F5'u32, 0, 0)     # BM_CLICK, at once
        c = FindWindowExW(page, c, newWideCString("Button"), nil))
    let t0 = epochTime()
    check not ask(main, "Delete this photo?", "It is removed for everyone.", "Delete photo")
    check epochTime() - t0 < 0.5                                         # (closed by Cancel, not by a later Escape)

  test "course text in the dark colours: figdraw's dark tokens":
    check "\\red226\\green232\\blue235;" in rtfHead(true)     # ink #E2E8EB
    check "\\red228\\green174\\blue69;" in rtfHead(true)      # alarm #E4AE45
    check rtfHead(false) == RtfHead

  test "the focus ring is at least 2 px at every scale (125 %: 3 device px, not 2)":
    check ringPx(96) == 2
    check ringPx(120) == 3        # 125 %: 2.4 logical px
    check ringPx(144) == 3        # 150 %
    check ringPx(168) == 4        # 175 %
    check ringPx(192) == 4        # 200 %
    for d in 96 .. 288: check float(ringPx(cint(d))) * 96 / float(d) >= 2.0

  test "menus in dark only on the Windows builds where uxtheme's unnamed exports are known":
    check menusKnown(17762) == 0
    check menusKnown(17763) == 1
    check menusKnown(26300) == 1
    check menusKnown(30000) == 0
