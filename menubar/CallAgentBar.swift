// Call Agent in the menu bar: a status item whose panel shows the page served at /menubar.
// The page does the work; this app supplies the menu bar icon, the frosted glass and the window button.
import Cocoa
import WebKit

let base = ProcessInfo.processInfo.environment["CALLAGENT_URL"] ?? "http://127.0.0.1:47611"

final class AppDelegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate {
    var item: NSStatusItem!
    let popover = NSPopover()
    var web: WKWebView!
    var live = false, ringing = false, clock = "", level: CGFloat = 0, decisions = 0, loaded = false

    func applicationDidFinishLaunching(_ note: Notification) {
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.target = self
        item.button?.action = #selector(clicked)
        item.button?.sendAction(on: [.leftMouseUp, .rightMouseUp])
        item.button?.imagePosition = .imageLeading

        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "bar")
        config.mediaTypesRequiringUserActionForPlayback = []   // call audio may start without a click
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 340, height: 170), configuration: config)
        web.setValue(false, forKey: "drawsBackground")   // let the panel's glass show through
        web.navigationDelegate = self
        web.uiDelegate = self
        let controller = NSViewController()
        controller.view = web
        popover.contentViewController = controller
        popover.contentSize = NSSize(width: 340, height: 170)
        popover.behavior = .transient
        popover.appearance = NSAppearance(named: .vibrantDark)
        load()
        render()
    }

    func load() { web.load(URLRequest(url: URL(string: base + "/menubar")!)) }
    func retrySoon() { loaded = false; render(); DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in self?.load() } }
    func webView(_ w: WKWebView, didFinish navigation: WKNavigation!) { loaded = true; render() }
    func webView(_ w: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { retrySoon() }
    func webView(_ w: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { retrySoon() }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { retrySoon() }

    @objc func clicked() {
        if NSApp.currentEvent?.type == .rightMouseUp { showMenu(); return }
        if popover.isShown { popover.performClose(nil); return }
        guard let button = item.button else { return }
        NSApp.activate(ignoringOtherApps: true)            // so the text fields accept typing
        popover.show(relativeTo: button.bounds, of: button, preferredEdge: .minY)
        popover.contentViewController?.view.window?.makeKey()
    }

    func showMenu() {
        let menu = NSMenu()
        menu.addItem(withTitle: "Open window", action: #selector(openWindow), keyEquivalent: "").target = self
        menu.addItem(withTitle: "Reload", action: #selector(reload), keyEquivalent: "").target = self
        menu.addItem(.separator())
        menu.addItem(withTitle: "Quit Call Agent Bar", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.menu = menu
        item.button?.performClick(nil)
        item.menu = nil
    }
    @objc func openWindow() { open(path: "/") }
    func open(path: String) { if let url = URL(string: base + path) { NSWorkspace.shared.open(url) } }

    // The page asks for the microphone when you take over a call from the panel. macOS still shows its own prompt once.
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo,
                 type: WKMediaCaptureType, decisionHandler: @escaping @MainActor @Sendable (WKPermissionDecision) -> Void) {
        decisionHandler(origin.host == "127.0.0.1" ? .grant : .deny)
    }
    @objc func reload() { load() }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any] else { return }
        if let value = body["level"] as? Double { level = CGFloat(value) }
        if let value = body["live"] as? Bool { live = value }
        if let value = body["ringing"] as? Bool { ringing = value }
        if let value = body["timer"] as? String { clock = value }
        if let value = body["decisions"] as? Int { decisions = value }
        if let value = body["height"] as? Double, value > 60 { popover.contentSize = NSSize(width: 340, height: min(value, 640)) }
        if body["action"] as? String == "openWindow" { open(path: body["path"] as? String ?? "/"); popover.performClose(nil) }
        if body["attention"] as? Bool == true, !popover.isShown { clicked() }   // a decision is waiting: drop the panel
        render()
    }

    // Four bars that move with the voices. A template image, so macOS tints it for light or dark menu bars.
    func render() {
        let size = NSSize(width: 17, height: 16)
        let phase = CGFloat(Date().timeIntervalSinceReferenceDate)
        let image = NSImage(size: size, flipped: false) { [live, level, loaded] _ in
            NSColor.black.setFill()
            for i in 0..<4 {
                let wobble = 0.55 + 0.45 * sin(CGFloat(i) * 1.9 + phase * 9) * sin(CGFloat(i) * 0.6 + phase * 3.3)
                let idle: [CGFloat] = [4, 8, 6, 3]
                var h = live ? 3 + level * wobble * 12 : idle[i]
                if !loaded { h = 2 }
                NSBezierPath(roundedRect: NSRect(x: 1 + CGFloat(i) * 4, y: (16 - h) / 2, width: 2.6, height: h), xRadius: 1.3, yRadius: 1.3).fill()
            }
            return true
        }
        image.isTemplate = true
        item.button?.image = image
        let text = NSMutableAttributedString()
        let font = NSFont.monospacedDigitSystemFont(ofSize: 12.5, weight: .medium)
        if decisions > 0 { text.append(NSAttributedString(string: " ●", attributes: [.foregroundColor: NSColor.systemYellow, .font: font])) }
        if live, !clock.isEmpty { text.append(NSAttributedString(string: " " + clock, attributes: [.font: font])) }
        else if ringing { text.append(NSAttributedString(string: " …", attributes: [.font: font])) }
        item.button?.attributedTitle = text
        item.button?.toolTip = !loaded ? "Call Agent is not running" : live ? "Call in progress" : "Call Agent"
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)   // menu bar only, no Dock icon
app.run()
